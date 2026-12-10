"""AST-based architecture linter enforcing A-01 and A-02.

Rules enforced:
- A-01 (Component dependency direction and declared component set):
  Only the declared files for the six components (`contracts`, `config`,
  `providers.direct_responses`, `providers.copilot_empty`,
  `providers.copilot_default`, `cli`) plus package entrypoints (`__init__.py`,
  `__main__.py`, `providers/__init__.py`) may exist under `empty_mode_eval/`,
  and internal imports must match the unified table in
  `docs/design-docs/design.md`.
- A-02 (Provider and vendor SDK isolation):
  `providers.direct_responses`, `providers.copilot_empty`, and
  `providers.copilot_default` must never import one another. `openai` and
  `azure.*` (`azure.identity`) imports are confined to
  `providers/direct_responses.py`, and Copilot SDK (`copilot`) imports are
  confined to `providers/copilot_empty.py` and `providers/copilot_default.py`.
"""

from __future__ import annotations

import argparse
import ast
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

RuleId = Literal["A-01", "A-02"]

DOC_REFERENCE = "docs/design-docs/design.md and ARCHITECTURE.md"

DECLARED_MODULE_NAMES: dict[str, str] = {
    "__init__.py": "__init__",
    "__main__.py": "__main__",
    "contracts.py": "contracts",
    "config.py": "config",
    "providers/__init__.py": "providers.__init__",
    "providers/direct_responses.py": "providers.direct_responses",
    "providers/copilot_empty.py": "providers.copilot_empty",
    "providers/copilot_default.py": "providers.copilot_default",
    "cli.py": "cli",
}

ALLOWED_INTERNAL_IMPORTS: dict[str, frozenset[str]] = {
    "__init__.py": frozenset(),
    "__main__.py": frozenset({"cli"}),
    "contracts.py": frozenset(),
    "config.py": frozenset({"contracts"}),
    "providers/__init__.py": frozenset(),
    "providers/direct_responses.py": frozenset({"contracts", "config"}),
    "providers/copilot_empty.py": frozenset({"contracts", "config"}),
    "providers/copilot_default.py": frozenset({"contracts", "config"}),
    "cli.py": frozenset(
        {
            "contracts",
            "config",
            "providers.direct_responses",
            "providers.copilot_empty",
            "providers.copilot_default",
        }
    ),
}

PROVIDER_COMPONENTS: frozenset[str] = frozenset(
    {
        "providers.direct_responses",
        "providers.copilot_empty",
        "providers.copilot_default",
    }
)

DECLARED_DIRECTORIES: frozenset[str] = frozenset({"", "providers"})

DIRECT_RESPONSES_VENDOR_PREFIXES: tuple[str, ...] = ("openai", "azure")
COPILOT_VENDOR_PREFIXES: tuple[str, ...] = (
    "copilot",
    "github_copilot",
    "microsoft_copilot",
)
COPILOT_VENDOR_OWNER_FILES: frozenset[str] = frozenset(
    {
        "providers/copilot_empty.py",
        "providers/copilot_default.py",
    }
)
BARE_INTERNAL_NAMES: frozenset[str] = frozenset(
    {
        "contracts",
        "config",
        "cli",
        "providers",
        "direct_responses",
        "copilot_empty",
        "copilot_default",
        "__main__",
    }
)


@dataclass(frozen=True)
class ArchitectureViolation:
    """Single architecture violation diagnostic with rule ID, location, and fix."""

    rule_id: RuleId
    file_path: str
    line: int
    message: str
    remediation: str
    doc_ref: str = DOC_REFERENCE

    def format(self) -> str:
        """Render a human- and machine-readable single-line diagnostic."""
        return (
            f"{self.file_path}:{self.line}: [{self.rule_id}] {self.message} "
            f"Fix: {self.remediation} See {self.doc_ref}."
        )


def resolve_package_dir(target: Path) -> Path:
    """Locate the `empty_mode_eval` package directory inside `target`."""
    resolved = target.resolve()
    if resolved.name == "empty_mode_eval" and resolved.is_dir():
        return resolved
    src_candidate = resolved / "src" / "empty_mode_eval"
    if src_candidate.is_dir():
        return src_candidate
    direct_candidate = resolved / "empty_mode_eval"
    if direct_candidate.is_dir():
        return direct_candidate
    return resolved


def _matches_prefix(module_name: str, prefixes: tuple[str, ...]) -> bool:
    return any(module_name == prefix or module_name.startswith(f"{prefix}.") for prefix in prefixes)


def _normalize_internal_target(raw_target: str) -> str | None:
    if raw_target == "empty_mode_eval":
        return "__init__"
    if raw_target.startswith("empty_mode_eval."):
        remainder = raw_target.removeprefix("empty_mode_eval.")
    else:
        top_level = raw_target.split(".", maxsplit=1)[0]
        if top_level not in BARE_INTERNAL_NAMES:
            return None
        remainder = raw_target

    if remainder == "direct_responses" or remainder.startswith("direct_responses."):
        return "providers.direct_responses"
    if remainder == "copilot_empty" or remainder.startswith("copilot_empty."):
        return "providers.copilot_empty"
    if remainder == "copilot_default" or remainder.startswith("copilot_default."):
        return "providers.copilot_default"
    if remainder.startswith("providers.direct_responses"):
        return "providers.direct_responses"
    if remainder.startswith("providers.copilot_empty"):
        return "providers.copilot_empty"
    if remainder.startswith("providers.copilot_default"):
        return "providers.copilot_default"
    if remainder == "contracts" or remainder.startswith("contracts."):
        return "contracts"
    if remainder == "config" or remainder.startswith("config."):
        return "config"
    if remainder == "cli" or remainder.startswith("cli."):
        return "cli"
    return remainder


def _extract_import_targets(
    node: ast.Import | ast.ImportFrom,
    rel_posix: str,
) -> tuple[list[str], list[ArchitectureViolation]]:
    targets: list[str] = []
    violations: list[ArchitectureViolation] = []

    if isinstance(node, ast.Import):
        for alias in node.names:
            targets.append(alias.name)
        return targets, violations

    pkg_parts = (
        ["empty_mode_eval", "providers"]
        if rel_posix.startswith("providers/")
        else ["empty_mode_eval"]
    )

    if node.level > 0:
        if node.level > len(pkg_parts):
            violations.append(
                ArchitectureViolation(
                    rule_id="A-01",
                    file_path=rel_posix,
                    line=node.lineno,
                    message=(
                        f"Relative import with level {node.level} escapes the "
                        f"empty_mode_eval package boundary."
                    ),
                    remediation=(
                        "Import only declared modules within empty_mode_eval matching "
                        "the allowed dependency edges."
                    ),
                )
            )
            return targets, violations

        base_parts = pkg_parts[: len(pkg_parts) - node.level + 1]
        module_parts = base_parts + (node.module.split(".") if node.module else [])
        module_prefix = ".".join(module_parts)
        for alias in node.names:
            if module_parts in (["empty_mode_eval"], ["empty_mode_eval", "providers"]):
                targets.append(f"{module_prefix}.{alias.name}")
            else:
                targets.append(module_prefix)
        return targets, violations

    mod = node.module or ""
    for alias in node.names:
        if mod in ("empty_mode_eval", "empty_mode_eval.providers"):
            targets.append(f"{mod}.{alias.name}")
        elif mod:
            targets.append(mod)
        else:
            targets.append(alias.name)
    return targets, violations


def _lint_file_imports(
    file_path: Path,
    rel_posix: str,
) -> list[ArchitectureViolation]:
    violations: list[ArchitectureViolation] = []
    caller_name = DECLARED_MODULE_NAMES[rel_posix]
    allowed_internal = ALLOWED_INTERNAL_IMPORTS[rel_posix]

    try:
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_posix)
    except SyntaxError as exc:
        violations.append(
            ArchitectureViolation(
                rule_id="A-01",
                file_path=rel_posix,
                line=exc.lineno or 1,
                message=f"Syntax error prevented AST architecture analysis: {exc.msg}.",
                remediation="Fix the Python syntax error so the module can be parsed by ast.parse.",
            )
        )
        return violations

    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        targets, rel_violations = _extract_import_targets(node, rel_posix)
        violations.extend(rel_violations)

        for target in targets:
            if _matches_prefix(target, DIRECT_RESPONSES_VENDOR_PREFIXES):
                if rel_posix != "providers/direct_responses.py":
                    violations.append(
                        ArchitectureViolation(
                            rule_id="A-02",
                            file_path=rel_posix,
                            line=node.lineno,
                            message=(
                                f"Component '{caller_name}' imports vendor SDK '{target}', "
                                f"which is confined to 'providers.direct_responses'."
                            ),
                            remediation=(
                                "Move OpenAI and Azure Identity SDK imports to "
                                "src/empty_mode_eval/providers/direct_responses.py and depend "
                                "on empty_mode_eval.contracts instead."
                            ),
                        )
                    )
                continue

            if _matches_prefix(target, COPILOT_VENDOR_PREFIXES):
                if rel_posix not in COPILOT_VENDOR_OWNER_FILES:
                    violations.append(
                        ArchitectureViolation(
                            rule_id="A-02",
                            file_path=rel_posix,
                            line=node.lineno,
                            message=(
                                f"Component '{caller_name}' imports Copilot SDK '{target}', "
                                f"which is confined to 'providers.copilot_empty' and "
                                f"'providers.copilot_default'."
                            ),
                            remediation=(
                                "Move Copilot SDK imports to "
                                "src/empty_mode_eval/providers/copilot_empty.py or "
                                "src/empty_mode_eval/providers/copilot_default.py and depend "
                                "on empty_mode_eval.contracts instead."
                            ),
                        )
                    )
                continue

            internal_target = _normalize_internal_target(target)
            if internal_target is None:
                continue

            if caller_name in PROVIDER_COMPONENTS and (
                internal_target in (PROVIDER_COMPONENTS - {caller_name})
                or internal_target in {"providers", "providers.__init__"}
            ):
                violations.append(
                    ArchitectureViolation(
                        rule_id="A-02",
                        file_path=rel_posix,
                        line=node.lineno,
                        message=(
                            f"Provider adapter '{caller_name}' imports sibling provider "
                            f"'{internal_target}', violating provider mutual isolation."
                        ),
                        remediation=(
                            "Remove cross-provider imports between providers.direct_responses, "
                            "providers.copilot_empty, and providers.copilot_default; share "
                            "contracts only via empty_mode_eval.contracts and "
                            "empty_mode_eval.config."
                        ),
                    )
                )
                continue

            if internal_target not in allowed_internal:
                allowed_list = ", ".join(sorted(allowed_internal)) or "none"
                violations.append(
                    ArchitectureViolation(
                        rule_id="A-01",
                        file_path=rel_posix,
                        line=node.lineno,
                        message=(
                            f"Component '{caller_name}' imports '{internal_target}', which is "
                            f"not in its allowed internal dependencies ({allowed_list})."
                        ),
                        remediation=(
                            f"Remove the import of '{internal_target}' from '{rel_posix}' so "
                            f"internal edges match Callers in docs/design-docs/design.md."
                        ),
                    )
                )

    return violations


def lint_package(target: Path) -> list[ArchitectureViolation]:
    """Lint an `empty_mode_eval` package tree and return all violations."""
    package_dir = resolve_package_dir(target)
    violations: list[ArchitectureViolation] = []

    if not package_dir.exists() or not package_dir.is_dir():
        violations.append(
            ArchitectureViolation(
                rule_id="A-01",
                file_path=package_dir.as_posix(),
                line=1,
                message="Package directory 'empty_mode_eval' does not exist.",
                remediation="Create src/empty_mode_eval/__init__.py for the package root.",
            )
        )
        return violations

    init_file = package_dir / "__init__.py"
    if not init_file.is_file():
        violations.append(
            ArchitectureViolation(
                rule_id="A-01",
                file_path="__init__.py",
                line=1,
                message="Missing required package root '__init__.py' under empty_mode_eval/.",
                remediation="Create empty_mode_eval/__init__.py before adding modules.",
            )
        )

    for path in sorted(package_dir.rglob("*")):
        if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
            continue
        rel_posix = path.relative_to(package_dir).as_posix()

        if path.is_dir():
            if rel_posix not in DECLARED_DIRECTORIES:
                has_py_files = any(
                    child.is_file() and child.suffix == ".py" for child in path.rglob("*.py")
                )
                if not has_py_files:
                    violations.append(
                        ArchitectureViolation(
                            rule_id="A-01",
                            file_path=rel_posix,
                            line=1,
                            message=(
                                f"Undeclared package directory '{rel_posix}' under "
                                f"empty_mode_eval/."
                            ),
                            remediation=(
                                "Remove the undeclared directory; only the six declared "
                                "components (contracts, config, providers.direct_responses, "
                                "providers.copilot_empty, providers.copilot_default, cli) "
                                "are permitted."
                            ),
                        )
                    )
            continue

        if path.suffix != ".py":
            continue

        if rel_posix not in DECLARED_MODULE_NAMES:
            violations.append(
                ArchitectureViolation(
                    rule_id="A-01",
                    file_path=rel_posix,
                    line=1,
                    message=(
                        f"Undeclared module or component '{rel_posix}' under empty_mode_eval/ "
                        f"(only contracts, config, providers.direct_responses, "
                        f"providers.copilot_empty, providers.copilot_default, and cli are "
                        f"permitted)."
                    ),
                    remediation=(
                        "Delete the undeclared module/subpackage or move its code into one "
                        "of the six declared components in docs/design-docs/design.md."
                    ),
                )
            )
            continue

        violations.extend(_lint_file_imports(path, rel_posix))

    return violations


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser for `tools/architecture_lint.py`."""
    parser = argparse.ArgumentParser(
        prog="architecture_lint",
        description="Enforce A-01 component dependency direction and A-02 provider/SDK isolation.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=["src/empty_mode_eval"],
        help="Package or repository root paths to lint (default: src/empty_mode_eval).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the architecture linter CLI and return 0 on pass or 1 on violations."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    raw_paths: list[str] = list(args.paths)

    all_violations: list[ArchitectureViolation] = []
    for raw_path in raw_paths:
        all_violations.extend(lint_package(Path(raw_path)))

    if all_violations:
        for violation in all_violations:
            print(violation.format(), file=sys.stderr)
        return 1

    print(f"Architecture lint passed ({len(raw_paths)} target(s) checked: A-01, A-02).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
