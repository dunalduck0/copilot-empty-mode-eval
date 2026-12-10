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


def _build_handoff_payload(
    root: Path,
    *,
    skill: str = "start-repo",
    status: str = "designed_not_enforced",
    use_forward_slashes: bool = False,
    feature_plans: list[str] | None = None,
    contracts: list[str] | None = None,
    invariants: list[str] | None = None,
    milestones: list[str] | None = None,
) -> dict[str, Any]:
    artifacts: dict[str, Any] = {}
    for key, rel in validator.ARTIFACT_KEY_MAP.items():
        abs_path = str((root / rel).resolve())
        if use_forward_slashes:
            abs_path = abs_path.replace("\\", "/")
        artifacts[key] = abs_path
    if feature_plans is not None:
        artifacts["feature_plans"] = feature_plans

    return {
        "skill": skill,
        "status": status,
        "artifacts": artifacts,
        "contracts": ["C-01", "C-02"] if contracts is None else contracts,
        "invariants": ["A-01"] if invariants is None else invariants,
        "milestones": ["M-01", "M-02"] if milestones is None else milestones,
    }


def _build_complete_handoff(
    root: Path,
    *,
    skill: str = "start-repo",
    use_forward_slashes: bool = False,
    payload_override: dict[str, Any] | None = None,
    trailing_text: str = "",
) -> str:
    payload = (
        payload_override
        if payload_override is not None
        else _build_handoff_payload(
            root, skill=skill, use_forward_slashes=use_forward_slashes
        )
    )
    json_block = json.dumps(payload, indent=2)
    body = "\n".join(
        [
            "### Planning handoff",
            "All 5 planning artifacts are synchronized. The architecture is **designed, not enforced**.",
            "",
            "```planning-handoff-json",
            json_block,
            "```",
        ]
    )
    if trailing_text:
        return f"{body}\n{trailing_text}"
    return body


def _skill_turn_events(
    skill_name: str,
    final_message: str | None,
    *,
    activation: str = "skill_tool",
    phase: str | None = "final_answer",
    modified_files: bool = True,
) -> list[dict[str, Any]]:
    user_data: dict[str, Any] = {"content": f"Please run {skill_name}"}
    if activation == "slash":
        user_data["content"] = f"/{skill_name} create initial architecture"
    elif activation == "skill_context":
        user_data["transformedContent"] = (
            f'<skill-context name="{skill_name}">Skill body</skill-context>\n'
            f"Please run {skill_name}"
        )

    events: list[dict[str, Any]] = [{"type": "user.message", "data": user_data}]

    if activation == "skill_tool":
        events.append(
            {
                "type": "tool.execution_start",
                "data": {
                    "toolName": "skill",
                    "arguments": {"skill": skill_name},
                },
            }
        )
        events.append({"type": "tool.execution_complete", "data": {"success": True}})
    elif activation == "skill_event":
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

    def test_valid_artifacts_and_complete_handoff_passes_for_all_activation_modes(
        self,
    ) -> None:
        for activation, skill_name, forward_slashes, phase in (
            ("skill_tool", "start-repo", False, "final_answer"),
            ("skill_event", "plan-feature", True, None),
            ("slash", "plan-feature", False, "final_answer"),
            ("skill_context", "start-repo", True, "final_answer"),
        ):
            with self.subTest(activation=activation, skill=skill_name):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    _write_valid_artifacts(root)
                    handoff = _build_complete_handoff(
                        root, skill=skill_name, use_forward_slashes=forward_slashes
                    )
                    transcript = _write_transcript(
                        root / "events.jsonl",
                        _skill_turn_events(
                            skill_name, handoff, activation=activation, phase=phase
                        ),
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

    def test_plain_view_and_file_reads_of_skill_md_do_not_trigger_hook(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Zero planning files on disk and minimal "Done." reply: must still pass
            # because only view / powershell read SKILL.md without invoking the skill.
            events = [
                {
                    "type": "user.message",
                    "data": {"content": "Inspect .github/skills/plan-feature/SKILL.md"},
                },
                {
                    "type": "assistant.message",
                    "data": {
                        "content": "",
                        "toolRequests": [
                            {
                                "name": "view",
                                "arguments": {
                                    "path": ".github/skills/plan-feature/SKILL.md"
                                },
                            },
                            {
                                "name": "powershell",
                                "arguments": {
                                    "command": "Get-Content .github\\skills\\start-repo\\SKILL.md"
                                },
                            },
                        ],
                    },
                },
                {
                    "type": "tool.execution_start",
                    "data": {
                        "toolName": "view",
                        "arguments": {"path": ".github/skills/plan-feature/SKILL.md"},
                    },
                },
                {"type": "tool.execution_complete", "data": {"success": True}},
                {
                    "type": "tool.execution_start",
                    "data": {
                        "toolName": "powershell",
                        "arguments": {
                            "command": "Get-Content .github\\skills\\start-repo\\SKILL.md"
                        },
                    },
                },
                {"type": "tool.execution_complete", "data": {"success": True}},
                {
                    "type": "assistant.message",
                    "data": {"content": "Done.", "phase": "final_answer"},
                },
            ]
            transcript = _write_transcript(root / "events.jsonl", events)
            result = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(result, {})

    def test_prose_mentioning_skill_context_and_skill_md_path_does_not_trigger(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prompt = (
                "Update the validator:\n"
                "- `<skill-context>` injection for `start-repo` / `plan-feature`.\n"
                "- Do NOT trigger when reading `.github/skills/plan-feature/SKILL.md` with `view`."
            )
            events = [
                {
                    "type": "user.message",
                    "data": {
                        "content": prompt,
                        "transformedContent": prompt,
                    },
                },
                {
                    "type": "assistant.message",
                    "data": {"content": "Updated validator.", "phase": "final_answer"},
                },
            ]
            transcript = _write_transcript(root / "events.jsonl", events)
            result = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(result, {})

    def test_missing_or_malformed_or_non_trailing_handoff_json_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)

            # 1. Missing planning-handoff-json fence entirely.
            t_missing = _write_transcript(
                root / "missing_json.jsonl",
                _skill_turn_events(
                    "start-repo",
                    "Created all 5 planning files. Architecture is designed, not enforced.",
                ),
            )
            r_missing = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t_missing)}
            )
            self.assertEqual(r_missing.get("decision"), "block")
            self.assertIn("```planning-handoff-json", r_missing["reason"])
            self.assertIn("designed_not_enforced", r_missing["reason"])

            # 2. Malformed JSON inside fence.
            bad_json_msg = "Summary.\n\n```planning-handoff-json\n{not valid json}\n```"
            t_malformed = _write_transcript(
                root / "malformed_json.jsonl",
                _skill_turn_events("plan-feature", bad_json_msg),
            )
            r_malformed = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t_malformed)}
            )
            self.assertEqual(r_malformed.get("decision"), "block")
            self.assertIn("Malformed JSON", r_malformed["reason"])

            # 3. Trailing prose after the planning-handoff-json fence.
            t_trailing = _write_transcript(
                root / "trailing.jsonl",
                _skill_turn_events(
                    "start-repo",
                    _build_complete_handoff(
                        root, skill="start-repo", trailing_text="Extra text after block."
                    ),
                ),
            )
            r_trailing = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t_trailing)}
            )
            self.assertEqual(r_trailing.get("decision"), "block")
            self.assertIn("very end", r_trailing["reason"])

    def test_relative_paths_inside_handoff_json_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            payload = _build_handoff_payload(root, skill="start-repo")
            payload["artifacts"]["agents"] = "AGENTS.md"
            payload["artifacts"]["verification"] = "docs/verification.md"
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events(
                    "start-repo",
                    _build_complete_handoff(root, payload_override=payload),
                ),
            )
            result = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(transcript)}
            )
            self.assertEqual(result.get("decision"), "block")
            reason = result["reason"]
            self.assertIn("artifacts.agents", reason)
            self.assertIn("artifacts.verification", reason)
            self.assertIn("full absolute path", reason)

    def test_invalid_schema_fields_and_id_lists_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            payload = _build_handoff_payload(
                root,
                skill="start-repo",  # mismatches activated plan-feature
                status="enforced",
                contracts=["C-1", "bad"],
                invariants=[],
                milestones=["M-01", "M-999"],
            )
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events(
                    "plan-feature",
                    _build_complete_handoff(root, payload_override=payload),
                ),
            )
            result = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(transcript)}
            )
            self.assertEqual(result.get("decision"), "block")
            reason = result["reason"]
            self.assertIn("planning-handoff-json.skill", reason)
            self.assertIn("planning-handoff-json.status", reason)
            self.assertIn("planning-handoff-json.contracts", reason)
            self.assertIn("planning-handoff-json.invariants", reason)
            self.assertIn("planning-handoff-json.milestones", reason)

    def test_optional_feature_plans_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            feature_plan = root / "docs/exec-plans/active/plan-auth.md"
            feature_plan.write_text("# Feature plan: auth\n", encoding="utf-8")

            # Valid existing absolute feature_plan path passes (with forward slashes).
            ok_payload = _build_handoff_payload(
                root,
                skill="plan-feature",
                feature_plans=[str(feature_plan.resolve()).replace("\\", "/")],
            )
            t_ok = _write_transcript(
                root / "fp_ok.jsonl",
                _skill_turn_events(
                    "plan-feature",
                    _build_complete_handoff(root, payload_override=ok_payload),
                ),
            )
            self.assertEqual(
                validator.evaluate_hook({"cwd": str(root), "transcriptPath": str(t_ok)}),
                {},
            )

            # Relative, missing, or outside active dir feature_plans fail.
            bad_payload = _build_handoff_payload(
                root,
                skill="plan-feature",
                feature_plans=[
                    "docs/exec-plans/active/plan-auth.md",
                    str((root / "docs/exec-plans/active/plan-missing.md").resolve()),
                    str((root / "AGENTS.md").resolve()),
                ],
            )
            t_bad = _write_transcript(
                root / "fp_bad.jsonl",
                _skill_turn_events(
                    "plan-feature",
                    _build_complete_handoff(root, payload_override=bad_payload),
                ),
            )
            res = validator.evaluate_hook({"cwd": str(root), "transcriptPath": str(t_bad)})
            self.assertEqual(res.get("decision"), "block")
            self.assertIn("feature_plans[0]", res["reason"])
            self.assertIn("feature_plans[1]", res["reason"])
            self.assertIn("feature_plans[2]", res["reason"])

    def test_missing_artifact_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            (root / "docs/verification.md").unlink()
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events(
                    "start-repo", _build_complete_handoff(root, skill="start-repo")
                ),
            )
            result = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(result.get("decision"), "block")
            self.assertIn(
                "Missing required planning artifact: docs/verification.md",
                result["reason"],
            )

    def test_structural_defects_in_artifacts_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            (root / "docs/design-docs/design.md").write_text(
                "# Design\nNo diagram or table.\n", encoding="utf-8"
            )
            (root / "docs/exec-plans/active/plan.md").write_text(
                "# Plan\nNo headings.\n", encoding="utf-8"
            )
            (root / "docs/verification.md").write_text(
                "# Verification\nNo table.\n", encoding="utf-8"
            )
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events(
                    "plan-feature", _build_complete_handoff(root, skill="plan-feature")
                ),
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
                    "plan-feature",
                    _build_complete_handoff(root, skill="plan-feature"),
                    phase="commentary",
                ),
            )
            r3 = validator.evaluate_hook({"cwd": str(root), "transcriptPath": str(t3)})
            self.assertEqual(r3.get("decision"), "block")
            self.assertIn("Silent/empty final assistant response", r3["reason"])

    def test_unrelated_turn_passes_immediately(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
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
            events = _skill_turn_events("start-repo", "Old turn") + [
                {
                    "type": "hook.end",
                    "data": {"hookType": "agentStop", "output": {}},
                },
                {
                    "type": "user.message",
                    "data": {
                        "content": "Mention .github/skills/start-repo/SKILL.md without invoking it."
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

    def test_retry_revalidates_and_caps_at_max_consecutive_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)

            # Attempt 1: incomplete handoff -> block #1.
            attempt1 = _skill_turn_events("plan-feature", "Done.")
            t1 = _write_transcript(root / "attempt1.jsonl", attempt1)
            r1 = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(t1),
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(r1.get("decision"), "block")

            # Attempt 2 (stop_hook_active=True, 1 prior block < MAX_CONSECUTIVE_BLOCKS):
            # Still invalid -> MUST re-validate and block #2 (not blindly allow!).
            attempt2_bad = attempt1 + [
                {
                    "type": "hook.end",
                    "data": {"hookType": "agentStop", "output": r1},
                },
                {
                    "type": "user.message",
                    "data": {"content": r1["reason"]},
                },
                {
                    "type": "assistant.message",
                    "data": {
                        "content": "Still forgot planning-handoff-json.",
                        "phase": "final_answer",
                    },
                },
            ]
            t2_bad = _write_transcript(root / "attempt2_bad.jsonl", attempt2_bad)
            r2_bad = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(t2_bad),
                    "stop_hook_active": True,
                }
            )
            self.assertEqual(r2_bad.get("decision"), "block")

            # Attempt 2 fixed -> passes cleanly with {}.
            attempt2_good = attempt1 + [
                {
                    "type": "hook.end",
                    "data": {"hookType": "agentStop", "output": r1},
                },
                {
                    "type": "user.message",
                    "data": {"content": r1["reason"]},
                },
                {
                    "type": "assistant.message",
                    "data": {
                        "content": _build_complete_handoff(root, skill="plan-feature"),
                        "phase": "final_answer",
                    },
                },
            ]
            t2_good = _write_transcript(root / "attempt2_good.jsonl", attempt2_good)
            r2_good = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(t2_good),
                    "stop_hook_active": True,
                }
            )
            self.assertEqual(r2_good, {})

            # Attempt 3 (2 consecutive blocks == MAX_CONSECUTIVE_BLOCKS) -> allows to break loop.
            attempt3 = attempt2_bad + [
                {
                    "type": "hook.end",
                    "data": {"hookType": "agentStop", "output": r2_bad},
                },
                {
                    "type": "user.message",
                    "data": {"content": r2_bad["reason"]},
                },
                {
                    "type": "assistant.message",
                    "data": {
                        "content": "Still broken on attempt 3.",
                        "phase": "final_answer",
                    },
                },
            ]
            t3 = _write_transcript(root / "attempt3.jsonl", attempt3)
            r3 = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(t3),
                    "stop_hook_active": True,
                }
            )
            self.assertEqual(r3, {})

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
            corrupt = _write_transcript(
                root / "corrupt.jsonl", ["{not valid json", "<<<"]
            )
            self.assertEqual(
                validator.evaluate_hook(
                    {"cwd": str(root), "transcriptPath": str(corrupt)}
                ),
                {},
            )

            # Mixed valid and malformed lines still enforces valid turn events.
            mixed_events: list[dict[str, Any] | str] = [
                "{corrupted line",
                *_skill_turn_events("start-repo", ""),
                "not json either",
            ]
            mixed = _write_transcript(root / "mixed.jsonl", mixed_events)
            res = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(mixed)}
            )
            self.assertEqual(res.get("decision"), "block")

    def test_cli_subprocess_stdin_stdout_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            transcript = _write_transcript(
                root / "events.jsonl",
                _skill_turn_events(
                    "start-repo", _build_complete_handoff(root, skill="start-repo")
                ),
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
