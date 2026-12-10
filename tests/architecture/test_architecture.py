"""Structural and fixture tests for `tools/architecture_lint.py` (`A-01`, `A-02`)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tools.architecture_lint import ArchitectureViolation, lint_package, main

REPO_ROOT = Path(__file__).resolve().parents[2]
LINTER_SCRIPT = REPO_ROOT / "tools" / "architecture_lint.py"
SRC_PACKAGE = REPO_ROOT / "src" / "empty_mode_eval"
FIXTURES_ROOT = REPO_ROOT / "tests" / "fixtures" / "architecture"
VALID_FIXTURE = FIXTURES_ROOT / "valid"
INVALID_FIXTURES = FIXTURES_ROOT / "invalid"


def _assert_diagnostic_contract(violation: ArchitectureViolation, expected_rule: str) -> None:
    formatted = violation.format()
    assert violation.rule_id == expected_rule
    assert f"[{expected_rule}]" in formatted
    assert f"{violation.file_path}:{violation.line}:" in formatted
    assert "Fix:" in formatted
    assert "docs/design-docs/design.md" in formatted
    assert "ARCHITECTURE.md" in formatted


def test_repository_source_tree_passes_architecture_lint() -> None:
    """The live `src/empty_mode_eval` tree must satisfy `A-01` and `A-02`."""
    violations = lint_package(SRC_PACKAGE)
    assert violations == []
    assert main([str(SRC_PACKAGE)]) == 0


def test_valid_six_component_fixture_passes_a01_and_a02() -> None:
    """The complete 6-component valid fixture tree passes both direct and CLI lint."""
    violations = lint_package(VALID_FIXTURE)
    assert violations == []

    completed = subprocess.run(
        [sys.executable, str(LINTER_SCRIPT), str(VALID_FIXTURE)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0
    assert "Architecture lint passed" in completed.stdout
    assert completed.stderr == ""


def test_invalid_reverse_layer_import_fixture_fails_with_a01_diagnostic() -> None:
    """Reverse-layer imports (`contracts -> config`, `config -> cli`) fail with `A-01`."""
    fixture = INVALID_FIXTURES / "reverse_layer_import"
    violations = lint_package(fixture)
    assert len(violations) == 2

    by_file = {violation.file_path: violation for violation in violations}
    assert set(by_file) == {"contracts.py", "config.py"}
    for violation in violations:
        _assert_diagnostic_contract(violation, "A-01")
        assert violation.line == 3

    completed = subprocess.run(
        [sys.executable, str(LINTER_SCRIPT), str(fixture)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 1
    assert "contracts.py:3: [A-01]" in completed.stderr
    assert "config.py:3: [A-01]" in completed.stderr
    assert "Fix:" in completed.stderr
    assert "docs/design-docs/design.md" in completed.stderr


def test_invalid_undeclared_component_fixture_fails_with_a01_diagnostic() -> None:
    """Undeclared subpackages or modules under `empty_mode_eval/` fail with `A-01`."""
    fixture = INVALID_FIXTURES / "undeclared_component"
    violations = lint_package(fixture)
    assert len(violations) == 1

    violation = violations[0]
    _assert_diagnostic_contract(violation, "A-01")
    assert violation.file_path == "extra/__init__.py"
    assert violation.line == 1
    assert "Undeclared module or component" in violation.message


def test_invalid_adapter_to_adapter_import_fixture_fails_with_a02_diagnostic() -> None:
    """Cross-imports between `providers.direct_responses` and `providers.copilot_empty` fail."""
    fixture = INVALID_FIXTURES / "adapter_to_adapter_import"
    violations = lint_package(fixture)
    assert len(violations) == 2

    by_file = {violation.file_path: violation for violation in violations}
    assert set(by_file) == {
        "providers/direct_responses.py",
        "providers/copilot_empty.py",
    }
    for violation in violations:
        _assert_diagnostic_contract(violation, "A-02")
        assert violation.line == 3
        assert "violating provider mutual isolation" in violation.message


def test_invalid_vendor_sdk_leak_fixture_fails_with_a02_diagnostic() -> None:
    """Vendor SDK imports (`openai`, `azure.identity`, `copilot`) outside owners fail `A-02`."""
    fixture = INVALID_FIXTURES / "vendor_sdk_leak"
    violations = lint_package(fixture)
    assert len(violations) == 3

    by_file = {violation.file_path: violation for violation in violations}
    assert set(by_file) == {"contracts.py", "config.py", "cli.py"}
    for violation in violations:
        _assert_diagnostic_contract(violation, "A-02")
        assert violation.line == 3

    completed = subprocess.run(
        [sys.executable, str(LINTER_SCRIPT), str(fixture)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 1
    assert "contracts.py:3: [A-02]" in completed.stderr
    assert "config.py:3: [A-02]" in completed.stderr
    assert "cli.py:3: [A-02]" in completed.stderr
    assert "Fix:" in completed.stderr
    assert "docs/design-docs/design.md" in completed.stderr


def test_invalid_copilot_default_cross_import_fixture_fails_with_a02_diagnostic() -> None:
    """Cross-imports involving `providers.copilot_default` fail with `A-02` diagnostics."""
    fixture = INVALID_FIXTURES / "copilot_default_cross_import"
    violations = lint_package(fixture)
    assert len(violations) == 4

    locations = {(violation.file_path, violation.line) for violation in violations}
    assert locations == {
        ("providers/copilot_empty.py", 3),
        ("providers/direct_responses.py", 3),
        ("providers/copilot_default.py", 3),
        ("providers/copilot_default.py", 4),
    }
    for violation in violations:
        _assert_diagnostic_contract(violation, "A-02")
        assert "violating provider mutual isolation" in violation.message

    completed = subprocess.run(
        [sys.executable, str(LINTER_SCRIPT), str(fixture)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 1
    assert "providers/copilot_empty.py:3: [A-02]" in completed.stderr
    assert "providers/direct_responses.py:3: [A-02]" in completed.stderr
    assert "providers/copilot_default.py:3: [A-02]" in completed.stderr
    assert "providers/copilot_default.py:4: [A-02]" in completed.stderr
    assert "Fix:" in completed.stderr
    assert "docs/design-docs/design.md" in completed.stderr


def test_invalid_copilot_default_vendor_sdk_leak_fixture_fails_with_a02_diagnostic() -> None:
    """`openai` and `azure.identity` imports in `providers.copilot_default` fail `A-02`."""
    fixture = INVALID_FIXTURES / "copilot_default_vendor_sdk_leak"
    violations = lint_package(fixture)
    assert len(violations) == 2

    locations = {(violation.file_path, violation.line) for violation in violations}
    assert locations == {
        ("providers/copilot_default.py", 3),
        ("providers/copilot_default.py", 4),
    }
    for violation in violations:
        _assert_diagnostic_contract(violation, "A-02")

    completed = subprocess.run(
        [sys.executable, str(LINTER_SCRIPT), str(fixture)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 1
    assert "providers/copilot_default.py:3: [A-02]" in completed.stderr
    assert "providers/copilot_default.py:4: [A-02]" in completed.stderr
    assert "Fix:" in completed.stderr
    assert "docs/design-docs/design.md" in completed.stderr


def test_invalid_copilot_default_reverse_layer_import_fixture_fails_with_a01_diagnostic() -> None:
    """`providers.copilot_default` importing `cli` fails with an `A-01` diagnostic."""
    fixture = INVALID_FIXTURES / "copilot_default_reverse_layer_import"
    violations = lint_package(fixture)
    assert len(violations) == 1

    violation = violations[0]
    _assert_diagnostic_contract(violation, "A-01")
    assert violation.file_path == "providers/copilot_default.py"
    assert violation.line == 3


def test_vendor_sdk_cross_adapter_imports_fail_with_a02(tmp_path: Path) -> None:
    """Wrong-owner vendor SDK imports across all three provider adapters fail `A-02`."""
    pkg = tmp_path / "empty_mode_eval"
    providers = pkg / "providers"
    providers.mkdir(parents=True)
    (pkg / "__init__.py").write_text('"""Temp pkg."""\n', encoding="utf-8")
    (providers / "__init__.py").write_text('"""Providers."""\n', encoding="utf-8")
    (providers / "direct_responses.py").write_text("import copilot\n", encoding="utf-8")
    (providers / "copilot_empty.py").write_text("import openai\n", encoding="utf-8")
    (providers / "copilot_default.py").write_text("import azure.identity\n", encoding="utf-8")

    violations = lint_package(tmp_path)
    assert len(violations) == 3
    by_file = {violation.file_path: violation for violation in violations}
    assert set(by_file) == {
        "providers/direct_responses.py",
        "providers/copilot_empty.py",
        "providers/copilot_default.py",
    }
    for violation in violations:
        _assert_diagnostic_contract(violation, "A-02")
        assert violation.line == 1


def test_tracked_manifests_contain_no_private_index_urls_or_credentials() -> None:
    """Tracked manifests must not contain private package feeds or credentials."""
    forbidden_substrings = (
        "packagefeedproxy",
        "pkgs.visualstudio.com",
        "UV_DEFAULT_INDEX",
        "://:",
    )
    required_paths = ("pyproject.toml", "uv.lock")
    optional_paths = (".github/workflows/ci.yml",)
    manifest_paths = [
        *(REPO_ROOT / rel_path for rel_path in required_paths),
        *(path for rel_path in optional_paths if (path := REPO_ROOT / rel_path).exists()),
    ]
    for path in manifest_paths:
        content = path.read_text(encoding="utf-8")
        rel_path = path.relative_to(REPO_ROOT).as_posix()
        for forbidden in forbidden_substrings:
            assert forbidden not in content, f"Found forbidden '{forbidden}' in {rel_path}"
