"""Automated tests for the planning agentStop end-hook validator."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK_CONFIG_PATH = REPO_ROOT / ".github" / "hooks" / "planning-end-hook.json"
VALIDATOR_SCRIPT_PATH = (
    REPO_ROOT / ".github" / "hooks" / "scripts" / "validate_planning_handoff.py"
)


def _load_validator_module():
    spec = importlib.util.spec_from_file_location(
        "validate_planning_handoff", VALIDATOR_SCRIPT_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validator = _load_validator_module()


VALID_AGENTS_MD = "# Agent map\n\nRead ARCHITECTURE.md and docs/design-docs/design.md.\n"
VALID_ARCHITECTURE_MD = "# Architecture\n\nLinks to docs/design-docs/design.md.\n"
VALID_DESIGN_MD = """# Design

## Component diagram

```mermaid
flowchart LR
  cli["cli"] --> core["core"]
```

## Components and contracts

| Contract ID | Component | Owning file / path | Callers (allowed importers) | Public interface, inputs/outputs, and error behavior |
|---|---|---|---|---|
| `C-01` | `core` | `src/app/core.py` | `cli` | Core logic |
"""
VALID_PLAN_MD = """# Implementation plan

## Milestones

### M-01: Enforcement harness
- **Depends on:** none

### M-02: Core implementation
- **Depends on:** M-01

## Progress log

- 2026-12-09 PLAN CREATED
"""
VALID_VERIFICATION_MD = """# Verification

| Rule / contract | Positive case | Negative case | Command | Expected result |
|---|---|---|---|---|
| `A-01` | Valid tree | Reverse import | `uv run pytest tests/architecture -q` | Valid passes, invalid fails |
"""


def _write_valid_artifacts(root: Path) -> None:
    files = {
        "AGENTS.md": VALID_AGENTS_MD,
        "ARCHITECTURE.md": VALID_ARCHITECTURE_MD,
        "docs/design-docs/design.md": VALID_DESIGN_MD,
        "docs/exec-plans/active/plan.md": VALID_PLAN_MD,
        "docs/verification.md": VALID_VERIFICATION_MD,
    }
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def _write_transcript(path: Path, events: list[dict[str, Any] | str]) -> Path:
    lines: list[str] = []
    for item in events:
        if isinstance(item, str):
            lines.append(item)
        else:
            lines.append(json.dumps(item))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _build_complete_handoff(root: Path, *, use_forward_slashes: bool = False) -> str:
    artifact_lines = []
    for rel in validator.PLANNING_ARTIFACTS:
        abs_path = str((root / rel).resolve())
        if use_forward_slashes:
            abs_path = abs_path.replace("\\", "/")
        artifact_lines.append(f"- `{abs_path}`")

    return "\n".join(
        [
            "### Planning files created",
            *artifact_lines,
            "",
            "### Architecture & contracts",
            "Defined components `core` (`C-01`) and `cli` (`C-02`) with dependency invariant `A-01`.",
            "",
            "### Ordered milestones",
            "- `M-01` (enforcement harness, depends on none) -> `M-02` (core implementation, depends on `M-01`).",
            "",
            "### Planned verification commands",
            "- Run `uv run pytest tests/architecture -q` with positive and negative cases (not yet implemented).",
            "",
            "### Enforcement status",
            "The architecture is **designed, not enforced** until the planned lint/structural tests are implemented, run, and included in the repository gate.",
        ]
    )


def _skill_turn_events(
    skill_name: str,
    final_message: str | None,
    *,
    via_view: bool = False,
    phase: str | None = "final_answer",
    modified_files: bool = True,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = [
        {"type": "user.message", "data": {"content": f"Please run {skill_name}"}}
    ]
    if via_view:
        events.append(
            {
                "type": "tool.execution_start",
                "data": {
                    "toolName": "view",
                    "arguments": {"path": f".github/skills/{skill_name}/SKILL.md"},
                },
            }
        )
        events.append({"type": "tool.execution_complete", "data": {"success": True}})
    else:
        events.append(
            {
                "type": "skill.invoked",
                "data": {"name": skill_name},
            }
        )

    if modified_files:
        events.append(
            {
                "type": "assistant.message",
                "data": {
                    "content": "Writing planning files now.",
                    "phase": "commentary",
                    "toolRequests": [
                        {"name": "create", "arguments": {"path": "AGENTS.md"}}
                    ],
                },
            }
        )
        events.append(
            {
                "type": "tool.execution_start",
                "data": {"toolName": "create", "arguments": {"path": "AGENTS.md"}},
            }
        )
        events.append({"type": "tool.execution_complete", "data": {"success": True}})

    if final_message is not None:
        msg_data: dict[str, Any] = {"content": final_message, "toolRequests": []}
        if phase is not None:
            msg_data["phase"] = phase
        events.append({"type": "assistant.message", "data": msg_data})

    return events


class PlanningEndHookTests(unittest.TestCase):
    def test_hook_config_schema_and_repo_artifacts(self) -> None:
        config = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
        self.assertEqual(config["version"], 1)
        entries = config["hooks"]["agentStop"]
        self.assertIsInstance(entries, list)
        self.assertGreaterEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual(entry["type"], "command")
        self.assertIn("validate_planning_handoff.py", entry["bash"])
        self.assertIn("validate_planning_handoff.py", entry["powershell"])
        # Existing 5 artifacts in this repository must pass structural checks.
        self.assertEqual(validator.validate_planning_artifacts(REPO_ROOT), [])

    def test_valid_artifacts_and_complete_handoff_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events("start-repo", _build_complete_handoff(root)),
            )
            result = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stopReason": "end_turn",
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(result, {})

    def test_plan_feature_via_view_and_forward_slash_full_paths_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            handoff = _build_complete_handoff(root, use_forward_slashes=True)
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events(
                    "plan-feature", handoff, via_view=True, phase=None
                ),
            )
            result = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(result, {})

    def test_relative_only_paths_in_handoff_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            relative_handoff = "\n".join(
                [
                    "Created all 5 files:",
                    "- `AGENTS.md`",
                    "- `ARCHITECTURE.md`",
                    "- `docs/design-docs/design.md`",
                    "- `docs/exec-plans/active/plan.md`",
                    "- `docs/verification.md`",
                    "Architecture contracts `C-01`, `A-01`; ordered milestones `M-01` -> `M-02` (depends on M-01).",
                    "Planned verification command: `uv run pytest tests/architecture -q`.",
                    "The architecture is **designed, not enforced**.",
                ]
            )
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events("start-repo", relative_handoff),
            )
            result = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(result.get("decision"), "block")
            reason = result.get("reason", "")
            self.assertIn("full absolute file paths", reason)
            self.assertIn("AGENTS.md", reason)
            self.assertIn("verification.md", reason)

    def test_partial_full_paths_in_handoff_blocks_missing_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            handoff = _build_complete_handoff(root)
            # Replace only verification.md's full path with a relative path.
            full_verif = str((root / "docs/verification.md").resolve())
            handoff = handoff.replace(full_verif, "docs/verification.md")
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events("plan-feature", handoff),
            )
            result = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(result.get("decision"), "block")
            self.assertIn("verification.md", result.get("reason", ""))
            self.assertNotIn("ARCHITECTURE.md", result.get("reason", ""))

    def test_missing_artifact_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            (root / "docs/verification.md").unlink()
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events("start-repo", _build_complete_handoff(root)),
            )
            result = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(result.get("decision"), "block")
            self.assertIn("Missing required planning artifact: docs/verification.md", result["reason"])

    def test_structural_defects_in_artifacts_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            (root / "docs/design-docs/design.md").write_text("# Design\nNo diagram or table.\n", encoding="utf-8")
            (root / "docs/exec-plans/active/plan.md").write_text("# Plan\nNo headings.\n", encoding="utf-8")
            (root / "docs/verification.md").write_text("# Verification\nNo table.\n", encoding="utf-8")
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events("plan-feature", _build_complete_handoff(root)),
            )
            result = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(result.get("decision"), "block")
            reason = result["reason"]
            self.assertIn("Mermaid", reason)
            self.assertIn("Components and contracts table", reason)
            self.assertIn("## Milestones", reason)
            self.assertIn("## Progress log", reason)
            self.assertIn("verification table", reason)

    def test_silent_empty_final_answer_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            # Case 1: Explicit final_answer with empty content.
            t1 = _write_transcript(
                root / "events_empty.jsonl",
                _skill_turn_events("start-repo", "   \n"),
            )
            r1 = validator.evaluate_hook({"cwd": str(root), "transcriptPath": str(t1)})
            self.assertEqual(r1.get("decision"), "block")
            self.assertIn("Silent/empty final assistant response", r1["reason"])

            # Case 2: Turn ends immediately after tool execution with no final message.
            t2 = _write_transcript(
                root / "events_no_final.jsonl",
                _skill_turn_events("start-repo", None),
            )
            r2 = validator.evaluate_hook({"cwd": str(root), "transcriptPath": str(t2)})
            self.assertEqual(r2.get("decision"), "block")
            self.assertIn("Silent/empty final assistant response", r2["reason"])

            # Case 3: Only commentary phase emitted at end.
            t3 = _write_transcript(
                root / "events_commentary.jsonl",
                _skill_turn_events(
                    "plan-feature", _build_complete_handoff(root), phase="commentary"
                ),
            )
            r3 = validator.evaluate_hook({"cwd": str(root), "transcriptPath": str(t3)})
            self.assertEqual(r3.get("decision"), "block")
            self.assertIn("Silent/empty final assistant response", r3["reason"])

    def test_incomplete_handoff_blocks_missing_sections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            # Lists full absolute paths, but omits architecture/contracts, milestones, verification, and status.
            paths_only = "\n".join(
                f"- {(root / rel).resolve()}" for rel in validator.PLANNING_ARTIFACTS
            )
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events("plan-feature", f"Updated:\n{paths_only}"),
            )
            result = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(transcript)}
            )
            self.assertEqual(result.get("decision"), "block")
            reason = result["reason"]
            self.assertIn("architecture and component contract/invariant summary", reason)
            self.assertIn("ordered milestones", reason)
            self.assertIn("planned verification commands", reason)
            self.assertIn("designed, not enforced", reason)

    def test_unrelated_turn_passes_immediately(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Intentionally create zero planning files and a short/empty response.
            events = [
                {"type": "user.message", "data": {"content": "What is 2 + 2?"}},
                {
                    "type": "assistant.message",
                    "data": {"content": "4", "phase": "final_answer"},
                },
            ]
            transcript = _write_transcript(root / "events.jsonl", events)
            result = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(transcript)}
            )
            self.assertEqual(result, {})

    def test_unrelated_follow_up_turn_after_earlier_skill_turn_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Turn 1 invoked start-repo; Turn 2 is an unrelated turn with missing artifacts.
            events = _skill_turn_events("start-repo", "Old turn") + [
                {
                    "type": "user.message",
                    "data": {
                        "content": "Mention .github/skills/start-repo/SKILL.md without reading it."
                    },
                },
                {
                    "type": "assistant.message",
                    "data": {"content": "Noted.", "phase": "final_answer"},
                },
            ]
            transcript = _write_transcript(root / "events.jsonl", events)
            result = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(transcript)}
            )
            self.assertEqual(result, {})

    def test_start_repo_existing_artifacts_error_exemption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text(VALID_AGENTS_MD, encoding="utf-8")
            error_msg = (
                "Error: planning artifacts already exist on disk (AGENTS.md). "
                "Stopping without modifying files. Use `plan-feature` to update existing planning artifacts."
            )
            # Clean error without file modifications -> allowed.
            t_ok = _write_transcript(
                root / "events_ok.jsonl",
                _skill_turn_events(
                    "start-repo", error_msg, modified_files=False
                ),
            )
            self.assertEqual(
                validator.evaluate_hook({"cwd": str(root), "transcriptPath": str(t_ok)}),
                {},
            )

            # Same message, but files WERE modified -> NOT exempt (blocks).
            t_modified = _write_transcript(
                root / "events_mod.jsonl",
                _skill_turn_events(
                    "start-repo", error_msg, modified_files=True
                ),
            )
            r_mod = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t_modified)}
            )
            self.assertEqual(r_mod.get("decision"), "block")

            # Existing artifacts, no modifications, but silent ending -> NOT exempt (blocks).
            t_silent = _write_transcript(
                root / "events_silent.jsonl",
                _skill_turn_events(
                    "start-repo", "", modified_files=False
                ),
            )
            r_silent = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t_silent)}
            )
            self.assertEqual(r_silent.get("decision"), "block")

    def test_loop_guard_prevents_infinite_loop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events("start-repo", ""),
            )
            # First pass without stop_hook_active blocks.
            first = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(first.get("decision"), "block")

            # Continuation pass with stop_hook_active=True allows cleanly.
            second = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": True,
                }
            )
            self.assertEqual(second, {})

            # Fallback transcript retry counter also prevents infinite loop.
            blocked_events = _skill_turn_events("start-repo", "") + [
                {
                    "type": "hook.end",
                    "data": {
                        "hookType": "agentStop",
                        "output": {"decision": "block", "reason": "attempt 1"},
                    },
                },
                {
                    "type": "hook.end",
                    "data": {
                        "hookType": "agentStop",
                        "output": {"decision": "block", "reason": "attempt 2"},
                    },
                },
            ]
            t_retries = _write_transcript(root / "events_retries.jsonl", blocked_events)
            third = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(t_retries),
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(third, {})

    def test_malformed_and_missing_transcript_handled_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Missing transcript file.
            self.assertEqual(
                validator.evaluate_hook(
                    {"cwd": str(root), "transcriptPath": str(root / "missing.jsonl")}
                ),
                {},
            )

            # Completely corrupt JSONL.
            corrupt = _write_transcript(root / "corrupt.jsonl", ["{not valid json", "<<<"])
            self.assertEqual(
                validator.evaluate_hook({"cwd": str(root), "transcriptPath": str(corrupt)}),
                {},
            )

            # Mixed valid and malformed lines still enforces valid turn events.
            mixed_events: list[dict[str, Any] | str] = [
                "{corrupted line",
                *_skill_turn_events("start-repo", ""),
                "not json either",
            ]
            mixed = _write_transcript(root / "mixed.jsonl", mixed_events)
            res = validator.evaluate_hook({"cwd": str(root), "transcriptPath": str(mixed)})
            self.assertEqual(res.get("decision"), "block")

    def test_cli_subprocess_stdin_stdout_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events("start-repo", _build_complete_handoff(root)),
            )
            payload = json.dumps(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stopReason": "end_turn",
                    "stop_hook_active": False,
                }
            )
            proc = subprocess.run(
                [sys.executable, str(VALIDATOR_SCRIPT_PATH)],
                input=payload,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertEqual(json.loads(proc.stdout), {})

            # Invalid stdin JSON must still exit 0 with {}.
            proc_bad = subprocess.run(
                [sys.executable, str(VALIDATOR_SCRIPT_PATH)],
                input="{broken",
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc_bad.returncode, 0)
            self.assertEqual(json.loads(proc_bad.stdout), {})


if __name__ == "__main__":
    unittest.main()
