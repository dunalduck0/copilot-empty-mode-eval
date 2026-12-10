"""Automated tests for the planning custom agents and agentStop/subagentStop validator."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

try:
    import yaml  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover
    yaml = None

REPO_ROOT = Path(__file__).resolve().parents[2]
LEGACY_REPO_HOOK_PATH = REPO_ROOT / ".github" / "hooks" / "planning-end-hook.json"
LEGACY_SKILL_DIRS = (
    REPO_ROOT / ".github" / "skills" / "start-repo",
    REPO_ROOT / ".github" / "skills" / "plan-feature",
    REPO_ROOT / ".github" / "skills" / "implement-plan",
)
CODE_FEATURE_AGENT_PATH = REPO_ROOT / ".github" / "agents" / "code-feature.agent.md"
AGENTS_DIR = REPO_ROOT / ".github" / "agents"
VALIDATOR_SCRIPT_PATH = REPO_ROOT / ".github" / "hooks" / "scripts" / "validate_planning_handoff.py"

FORBIDDEN_EXECUTION_TOOLS = frozenset(
    {"powershell", "bash", "shell", "execute", "cmd", "terminal", "*"}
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


def _parse_agent_markdown(path: Path) -> tuple[dict[str, Any], str]:
    raw = path.read_text(encoding="utf-8")
    match = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n(.*)\Z", raw, re.DOTALL)
    assert match is not None, f"{path} is missing YAML frontmatter"
    fm_text, body = match.group(1), match.group(2)
    if yaml is not None:
        parsed = yaml.safe_load(fm_text)
        assert isinstance(parsed, dict)
        return cast(dict[str, Any], parsed), body
    # Minimal stdlib fallback when PyYAML is unavailable.
    data: dict[str, Any] = {}
    lines = fm_text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("name:"):
            data["name"] = line.split(":", 1)[1].strip().strip("\"'")
        elif line.startswith("description:"):
            data["description"] = line.split(":", 1)[1].strip().strip("\"'")
        elif line.startswith("target:"):
            data["target"] = line.split(":", 1)[1].strip().strip("\"'")
        elif line.startswith("tools:"):
            inline = line.split(":", 1)[1].strip()
            if inline.startswith("[") and inline.endswith("]"):
                data["tools"] = [
                    x.strip().strip("\"'") for x in inline[1:-1].split(",") if x.strip()
                ]
            else:
                tools_list: list[str] = []
                while i + 1 < len(lines) and lines[i + 1].lstrip().startswith("- "):
                    i += 1
                    tools_list.append(lines[i].lstrip()[2:].strip().strip("\"'"))
                data["tools"] = tools_list
        elif line.startswith("hooks:"):
            hooks: dict[str, list[dict[str, Any]]] = {}
            current_event: str | None = None
            current_entry: dict[str, Any] | None = None
            while i + 1 < len(lines) and (
                lines[i + 1].startswith("  ") or not lines[i + 1].strip()
            ):
                i += 1
                sub = lines[i]
                if not sub.strip():
                    continue
                if re.match(r"^  [A-Za-z0-9_-]+:\s*$", sub):
                    event_name = sub.strip()[:-1]
                    current_event = event_name
                    hooks[event_name] = []
                    current_entry = None
                elif current_event is not None and sub.lstrip().startswith("- "):
                    current_entry = {}
                    hooks[current_event].append(current_entry)
                    k, v = sub.lstrip()[2:].split(":", 1)
                    current_entry[k.strip()] = v.strip().strip("\"'")
                elif current_entry is not None and ":" in sub:
                    k, v = sub.strip().split(":", 1)
                    val_str = v.strip().strip("\"'")
                    current_entry[k.strip()] = int(val_str) if val_str.isdigit() else val_str
            data["hooks"] = hooks
        i += 1
    return data, body


VALID_AGENTS_MD = "# Agent map\n\nRead ARCHITECTURE.md and docs/design-docs/design.md.\n"
VALID_ARCHITECTURE_MD = "# Architecture\n\nLinks to docs/design-docs/design.md.\n"
VALID_DESIGN_MD = (
    "# Design\n\n"
    "## Component diagram\n\n"
    "```mermaid\n"
    "flowchart LR\n"
    '  cli["cli"] --> core["core"]\n'
    "```\n\n"
    "## Components and contracts\n\n"
    "| Contract ID | Component | Owning file / path | Callers (allowed importers) "
    "| Public interface, inputs/outputs, and error behavior |\n"
    "|---|---|---|---|---|\n"
    "| `C-01` | `core` | `src/app/core.py` | `cli` | Core logic |\n"
)
VALID_PLAN_MD = """# Implementation plan

## Milestones

### M-01: Enforcement harness
- **Depends on:** none

### M-02: Core implementation
- **Depends on:** M-01

## Progress log

- 2026-12-09 PLAN CREATED
"""
VALID_VERIFICATION_MD = (
    "# Verification\n\n"
    "| Rule / contract | Positive case | Negative case | Command | Expected result |\n"
    "|---|---|---|---|---|\n"
    "| `A-01` | Valid tree | Reverse import | `uv run pytest tests/architecture -q` "
    "| Valid passes, invalid fails |\n"
)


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


def _write_transcript(path: Path, events: Sequence[Mapping[str, Any] | str]) -> Path:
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
    agent: str = "start-repo",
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
        "agent": agent,
        "status": status,
        "artifacts": artifacts,
        "contracts": ["C-01", "C-02"] if contracts is None else contracts,
        "invariants": ["A-01"] if invariants is None else invariants,
        "milestones": ["M-01", "M-02"] if milestones is None else milestones,
    }


def _build_complete_handoff(
    root: Path,
    *,
    agent: str = "start-repo",
    use_forward_slashes: bool = False,
    payload_override: dict[str, Any] | None = None,
    trailing_text: str = "",
) -> str:
    payload = (
        payload_override
        if payload_override is not None
        else _build_handoff_payload(root, agent=agent, use_forward_slashes=use_forward_slashes)
    )
    json_block = json.dumps(payload, indent=2)
    body = "\n".join(
        [
            "### Planning handoff",
            "All 5 planning artifacts are synchronized. "
            "The architecture is **designed, not enforced**.",
            "",
            "```planning-handoff-json",
            json_block,
            "```",
        ]
    )
    if trailing_text:
        return f"{body}\n{trailing_text}"
    return body


def _agent_turn_events(
    final_message: str | None,
    *,
    prompt: str = "Plan the architecture",
    phase: str | None = "final_answer",
    modified_files: bool = True,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = [{"type": "user.message", "data": {"content": prompt}}]

    if modified_files:
        events.append(
            {
                "type": "assistant.message",
                "data": {
                    "content": "Writing planning files now.",
                    "phase": "commentary",
                    "toolRequests": [{"name": "create", "arguments": {"path": "AGENTS.md"}}],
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
    def test_custom_agents_frontmatter_hooks_tools_and_no_repo_wide_hook(self) -> None:
        # Repo-wide planning hook and legacy planning skill directories must be removed.
        self.assertFalse(
            LEGACY_REPO_HOOK_PATH.exists(),
            f"Repo-wide hook should be removed: {LEGACY_REPO_HOOK_PATH}",
        )
        for legacy_dir in LEGACY_SKILL_DIRS:
            self.assertFalse(
                legacy_dir.exists(),
                f"Legacy skill directory should be removed: {legacy_dir}",
            )

        # code-feature custom agent exists and points to the planning custom agents.
        self.assertTrue(CODE_FEATURE_AGENT_PATH.is_file())
        impl_text = CODE_FEATURE_AGENT_PATH.read_text(encoding="utf-8")
        self.assertIn("custom agent", impl_text)

        for agent_name in ("start-repo", "plan-feature"):
            with self.subTest(agent=agent_name):
                agent_path = AGENTS_DIR / f"{agent_name}.agent.md"
                self.assertTrue(agent_path.is_file(), f"Missing {agent_path}")
                fm, body = _parse_agent_markdown(agent_path)

                self.assertEqual(fm.get("name"), agent_name)
                self.assertIsInstance(fm.get("description"), str)
                self.assertTrue(fm["description"].strip())
                self.assertEqual(fm.get("target"), "github-copilot")

                tools = fm.get("tools")
                assert isinstance(tools, list)
                tools_list = cast(list[Any], tools)
                lowered_tools = {str(t).strip().lower() for t in tools_list}
                self.assertTrue({"read", "edit", "search"}.issubset(lowered_tools))
                self.assertTrue(
                    lowered_tools.isdisjoint(FORBIDDEN_EXECUTION_TOOLS),
                    f"{agent_name} must not expose shell/execution tools: {tools_list}",
                )

                hooks = fm.get("hooks")
                assert isinstance(hooks, dict)
                hooks_dict = cast(dict[str, Any], hooks)
                self.assertNotIn("agentStop", hooks_dict)
                stop_entries = hooks_dict.get("Stop")
                assert isinstance(stop_entries, list)
                stop_entries_list = cast(list[Any], stop_entries)
                self.assertGreaterEqual(len(stop_entries_list), 1)
                entry = cast(dict[str, Any], stop_entries_list[0])
                self.assertEqual(entry.get("type"), "command")
                expected_arg = f"validate_planning_handoff.py --agent {agent_name}"
                self.assertIn(expected_arg, str(entry.get("command", "")))
                self.assertIn(expected_arg, str(entry.get("windows", "")))
                self.assertNotIn("timeoutSec", entry)
                self.assertEqual(int(entry.get("timeout", 0)), 15)

                # Latest instructions synced from origin/main (57e6d5eb) with agent schema.
                self.assertIn("```planning-handoff-json", body)
                self.assertIn(f'"agent": "{agent_name}"', body)
                self.assertNotIn('"skill":', body)
                self.assertIn("Exact full absolute file paths on disk", body)
                self.assertIn("single unified Components and contracts table", body)
                self.assertIn("1-to-1", body)
                self.assertIn("M-01", body)
                self.assertIn("Single source of truth for execution status and milestone IDs", body)
                self.assertIn("timeless specifications", body)
                if agent_name == "plan-feature":
                    self.assertIn("plan-<slug>.md", body)

        # Existing 5 artifacts in this repository must pass all checks unfiltered.
        self.assertEqual(validator.validate_planning_artifacts(REPO_ROOT), [])

    def test_agent_resolution_and_unrelated_turns_never_trigger(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Zero planning artifacts on disk and plain reply: without --agent or target agent_name,
            # validator must immediately allow (even if transcript mentions start-repo / .agent.md).
            events = [
                {
                    "type": "user.message",
                    "data": {"content": "Inspect .github/agents/plan-feature.agent.md"},
                },
                {
                    "type": "assistant.message",
                    "data": {"content": "Done.", "phase": "final_answer"},
                },
            ]
            transcript = _write_transcript(root / "events.jsonl", events)

            self.assertEqual(
                validator.evaluate_hook({"cwd": str(root), "transcriptPath": str(transcript)}),
                {},
            )
            self.assertEqual(
                validator.evaluate_hook(
                    {
                        "cwd": str(root),
                        "transcriptPath": str(transcript),
                        "agent_name": "explore",
                    }
                ),
                {},
            )
            self.assertEqual(
                validator.evaluate_hook(
                    {"cwd": str(root), "transcriptPath": str(transcript)},
                    agent="unknown-agent",
                ),
                {},
            )

    def test_agent_stop_valid_artifacts_and_complete_handoff_passes(self) -> None:
        for agent_name, forward_slashes, phase, via_payload in (
            ("start-repo", False, "final_answer", False),
            ("plan-feature", True, None, False),
            ("start-repo", True, "final_answer", True),
            ("plan-feature", False, "final_answer", True),
        ):
            with (
                self.subTest(
                    agent=agent_name, forward_slashes=forward_slashes, via_payload=via_payload
                ),
                tempfile.TemporaryDirectory() as tmp,
            ):
                root = Path(tmp)
                _write_valid_artifacts(root)
                handoff = _build_complete_handoff(
                    root, agent=agent_name, use_forward_slashes=forward_slashes
                )
                transcript = _write_transcript(
                    root / "events.jsonl",
                    _agent_turn_events(handoff, phase=phase),
                )
                payload: dict[str, Any] = {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stopReason": "end_turn",
                    "stop_hook_active": False,
                }
                if via_payload:
                    payload["agent_name"] = agent_name
                    result = validator.evaluate_hook(payload)
                else:
                    result = validator.evaluate_hook(payload, agent=agent_name)
                self.assertEqual(result, {})

    def test_subagent_stop_direct_payload_message_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            valid_handoff = _build_complete_handoff(root, agent="plan-feature")

            # 1. Claude Code subagentStop format (last_assistant_message + agent_name,
            # no transcript).
            r_cc_ok = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "plan-feature",
                    "last_assistant_message": valid_handoff,
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(r_cc_ok, {})

            r_cc_bad = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "plan-feature",
                    "last_assistant_message": "Updated docs without JSON block.",
                    "stop_hook_active": False,
                }
            )
            self.assertEqual(r_cc_bad.get("decision"), "block")
            self.assertIn("```planning-handoff-json", r_cc_bad["reason"])

            # 2. Copilot CLI native subagentStop format (response + agentName/agentType +
            # parent transcript).
            parent_transcript = _write_transcript(
                root / "parent.jsonl",
                _agent_turn_events(valid_handoff),
            )
            r_native_ok = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(parent_transcript),
                    "agentName": "plan-feature",
                    "agentType": "plan-feature",
                    "response": valid_handoff,
                    "stopReason": "end_turn",
                    "stop_hook_active": False,
                },
                agent="plan-feature",
            )
            self.assertEqual(r_native_ok, {})

            # Empty direct response MUST block rather than falling back to parent
            # transcript's valid message!
            r_native_empty = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(parent_transcript),
                    "agentName": "plan-feature",
                    "response": "",
                    "stop_hook_active": False,
                },
                agent="plan-feature",
            )
            self.assertEqual(r_native_empty.get("decision"), "block")
            self.assertIn("Silent/empty final assistant response", r_native_empty["reason"])

            # 3. Fallback to transcriptPath when neither last_assistant_message nor
            # response is provided.
            r_fallback = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(parent_transcript),
                    "agentName": "plan-feature",
                }
            )
            self.assertEqual(r_fallback, {})

    def test_missing_or_malformed_or_non_trailing_handoff_json_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)

            # 1. Missing planning-handoff-json fence entirely.
            t_missing = _write_transcript(
                root / "missing_json.jsonl",
                _agent_turn_events(
                    "Created all 5 planning files. Architecture is designed, not enforced.",
                ),
            )
            r_missing = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t_missing)},
                agent="start-repo",
            )
            self.assertEqual(r_missing.get("decision"), "block")
            self.assertIn("```planning-handoff-json", r_missing["reason"])
            self.assertIn("designed_not_enforced", r_missing["reason"])

            # 2. Malformed JSON inside fence.
            bad_json_msg = "Summary.\n\n```planning-handoff-json\n{not valid json}\n```"
            t_malformed = _write_transcript(
                root / "malformed_json.jsonl",
                _agent_turn_events(bad_json_msg),
            )
            r_malformed = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t_malformed)},
                agent="plan-feature",
            )
            self.assertEqual(r_malformed.get("decision"), "block")
            self.assertIn("Malformed JSON", r_malformed["reason"])

            # 3. Trailing prose after the planning-handoff-json fence.
            t_trailing = _write_transcript(
                root / "trailing.jsonl",
                _agent_turn_events(
                    _build_complete_handoff(
                        root, agent="start-repo", trailing_text="Extra text after block."
                    ),
                ),
            )
            r_trailing = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t_trailing)},
                agent="start-repo",
            )
            self.assertEqual(r_trailing.get("decision"), "block")
            self.assertIn("very end", r_trailing["reason"])

    def test_relative_paths_inside_handoff_json_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            payload = _build_handoff_payload(root, agent="start-repo")
            payload["artifacts"]["agents"] = "AGENTS.md"
            payload["artifacts"]["verification"] = "docs/verification.md"
            transcript = _write_transcript(
                root / "events.jsonl",
                _agent_turn_events(
                    _build_complete_handoff(root, payload_override=payload),
                ),
            )
            result = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(transcript)},
                agent="start-repo",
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
                agent="start-repo",  # mismatches active plan-feature
                status="enforced",
                contracts=["C-1", "bad"],
                invariants=[],
                milestones=["M-01", "M-999"],
            )
            transcript = _write_transcript(
                root / "events.jsonl",
                _agent_turn_events(
                    _build_complete_handoff(root, payload_override=payload),
                ),
            )
            result = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(transcript)},
                agent="plan-feature",
            )
            self.assertEqual(result.get("decision"), "block")
            reason = result["reason"]
            self.assertIn("planning-handoff-json.agent", reason)
            self.assertIn("planning-handoff-json.status", reason)
            self.assertIn("planning-handoff-json.contracts", reason)
            self.assertIn("planning-handoff-json.invariants", reason)
            self.assertIn("planning-handoff-json.milestones", reason)

            # Legacy "skill" key without "agent" must be rejected.
            legacy_payload = _build_handoff_payload(root, agent="plan-feature")
            legacy_payload["skill"] = legacy_payload.pop("agent")
            r_legacy = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "plan-feature",
                    "last_assistant_message": _build_complete_handoff(
                        root, payload_override=legacy_payload
                    ),
                }
            )
            self.assertEqual(r_legacy.get("decision"), "block")
            self.assertIn("planning-handoff-json.agent", r_legacy["reason"])

    def test_optional_feature_plans_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            feature_plan = root / "docs/exec-plans/active/plan-auth.md"
            feature_plan.write_text("# Feature plan: auth\n", encoding="utf-8")

            # Valid existing absolute feature_plan path passes (with forward slashes).
            ok_payload = _build_handoff_payload(
                root,
                agent="plan-feature",
                feature_plans=[str(feature_plan.resolve()).replace("\\", "/")],
            )
            t_ok = _write_transcript(
                root / "fp_ok.jsonl",
                _agent_turn_events(
                    _build_complete_handoff(root, payload_override=ok_payload),
                ),
            )
            self.assertEqual(
                validator.evaluate_hook(
                    {"cwd": str(root), "transcriptPath": str(t_ok)},
                    agent="plan-feature",
                ),
                {},
            )

            # Relative, missing, or outside active dir feature_plans fail.
            bad_payload = _build_handoff_payload(
                root,
                agent="plan-feature",
                feature_plans=[
                    "docs/exec-plans/active/plan-auth.md",
                    str((root / "docs/exec-plans/active/plan-missing.md").resolve()),
                    str((root / "AGENTS.md").resolve()),
                ],
            )
            t_bad = _write_transcript(
                root / "fp_bad.jsonl",
                _agent_turn_events(
                    _build_complete_handoff(root, payload_override=bad_payload),
                ),
            )
            res = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t_bad)},
                agent="plan-feature",
            )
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
                _agent_turn_events(_build_complete_handoff(root, agent="start-repo")),
            )
            result = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": False,
                },
                agent="start-repo",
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
                _agent_turn_events(_build_complete_handoff(root, agent="plan-feature")),
            )
            result = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stop_hook_active": False,
                },
                agent="plan-feature",
            )
            self.assertEqual(result.get("decision"), "block")
            reason = result["reason"]
            self.assertIn("Mermaid", reason)
            self.assertIn("Components and contracts table", reason)
            self.assertIn("## Milestones", reason)
            self.assertIn("## Progress log", reason)
            self.assertIn("verification table", reason)

    def test_timeless_spec_status_headers_and_milestone_ids_block(self) -> None:
        negative_cases = (
            ("ARCHITECTURE.md", "# Architecture\n\nOwner: Mei   Status: proposed\n", "Status:"),
            ("ARCHITECTURE.md", "# Architecture\n\nStatus: blocked\n", "Status:"),
            (
                "ARCHITECTURE.md",
                "# Architecture\n\nOwner: Mei   Status: v1 implemented\n",
                "Status:",
            ),
            (
                "ARCHITECTURE.md",
                "# Architecture\n\n**Enforcement status: not implemented.**\n",
                "Enforcement status:",
            ),
            (
                "docs/design-docs/design.md",
                VALID_DESIGN_MD.replace(
                    "# Design\n", "# Design\n\nOwner: Mei   Status: proposed, not implemented\n"
                ),
                "Status:",
            ),
            (
                "AGENTS.md",
                f"{VALID_AGENTS_MD}\n- Build linter first in `M-01` and run on `M-02`..`M-04`.\n",
                "M-01",
            ),
            (
                "docs/verification.md",
                f"{VALID_VERIFICATION_MD}\nImplemented in M-01..M-08.\n",
                "M-01",
            ),
            ("AGENTS.md", f"{VALID_AGENTS_MD}\n- **Status:** draft\n", "Status:"),
            ("AGENTS.md", f"{VALID_AGENTS_MD}\n| Status: archived |\n", "Status:"),
            # Unclosed or mismatched code fences must not hide violations.
            ("AGENTS.md", f"{VALID_AGENTS_MD}\n```text\nStatus: draft\n~~~\n", "Status:"),
            ("AGENTS.md", f"{VALID_AGENTS_MD}\n~~~text\nM-01\n```\n", "M-01"),
            ("AGENTS.md", f"{VALID_AGENTS_MD}\n~~~~text\nM-01\n~~~\n", "M-01"),
            ("AGENTS.md", f"{VALID_AGENTS_MD}\n```text\nStatus: blocked\n", "Status:"),
        )
        for rel, content, expected in negative_cases:
            with self.subTest(rel=rel, expected=expected), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                _write_valid_artifacts(root)
                (root / rel).write_text(content, encoding="utf-8")
                transcript = _write_transcript(
                    root / "events.jsonl",
                    _agent_turn_events(_build_complete_handoff(root, agent="plan-feature")),
                )
                result = validator.evaluate_hook(
                    {"cwd": str(root), "transcriptPath": str(transcript)},
                    agent="plan-feature",
                )
                self.assertEqual(result.get("decision"), "block")
                self.assertIn(rel, result["reason"])
                self.assertIn(expected, result["reason"])

    def test_timeless_spec_general_prose_and_plan_status_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            (root / "AGENTS.md").write_text(
                VALID_AGENTS_MD
                + "\nSee docs/exec-plans/active/plan.md for execution status and milestones.\n"
                + "The health endpoint may return status: ok when ready.\n"
                + "Never confuse ITEM-01 or ARM-01 identifiers with milestone IDs.\n"
                + "~~~text\nStatus: draft\nM-01\n~~~\n"
                + "~~~~text\n~~~\nStatus: blocked\nM-02\n~~~~\n",
                encoding="utf-8",
            )
            (root / "docs/design-docs/design.md").write_text(
                VALID_DESIGN_MD
                + "\nExits with HTTP status: 200 or status code 2 on failure.\n"
                + '```json\n{"status": "completed", "id": "M-01"}\n```\n'
                + "````markdown\n```\nStatus: proposed\nM-03\n```\n````\n",
                encoding="utf-8",
            )
            (root / "docs/exec-plans/active/plan.md").write_text(
                "Owner: Mei   Status: draft\n\n" + VALID_PLAN_MD,
                encoding="utf-8",
            )
            transcript = _write_transcript(
                root / "events.jsonl",
                _agent_turn_events(_build_complete_handoff(root, agent="start-repo")),
            )
            self.assertEqual(
                validator.evaluate_hook(
                    {"cwd": str(root), "transcriptPath": str(transcript)},
                    agent="start-repo",
                ),
                {},
            )

    def test_silent_empty_final_answer_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            # Case 1: Explicit final_answer with empty content.
            t1 = _write_transcript(
                root / "events_empty.jsonl",
                _agent_turn_events("   \n"),
            )
            r1 = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t1)},
                agent="start-repo",
            )
            self.assertEqual(r1.get("decision"), "block")
            self.assertIn("Silent/empty final assistant response", r1["reason"])

            # Case 2: Turn ends immediately after tool execution with no final message.
            t2 = _write_transcript(
                root / "events_no_final.jsonl",
                _agent_turn_events(None),
            )
            r2 = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t2)},
                agent="start-repo",
            )
            self.assertEqual(r2.get("decision"), "block")
            self.assertIn("Silent/empty final assistant response", r2["reason"])

            # Case 3: Only commentary phase emitted at end.
            t3 = _write_transcript(
                root / "events_commentary.jsonl",
                _agent_turn_events(
                    _build_complete_handoff(root, agent="plan-feature"),
                    phase="commentary",
                ),
            )
            r3 = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t3)},
                agent="plan-feature",
            )
            self.assertEqual(r3.get("decision"), "block")
            self.assertIn("Silent/empty final assistant response", r3["reason"])

    def test_start_repo_existing_artifacts_error_exemption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text(VALID_AGENTS_MD, encoding="utf-8")
            error_msg = (
                "Error: planning artifacts already exist on disk (AGENTS.md). "
                "Stopping without modifying files. "
                "Use `plan-feature` to update existing planning artifacts."
            )
            # Clean error without file modifications (agentStop) -> allowed.
            t_ok = _write_transcript(
                root / "events_ok.jsonl",
                _agent_turn_events(error_msg, modified_files=False),
            )
            self.assertEqual(
                validator.evaluate_hook(
                    {"cwd": str(root), "transcriptPath": str(t_ok)},
                    agent="start-repo",
                ),
                {},
            )

            # Clean error via subagentStop payload -> allowed.
            self.assertEqual(
                validator.evaluate_hook(
                    {
                        "cwd": str(root),
                        "agentName": "start-repo",
                        "response": error_msg,
                    },
                    agent="start-repo",
                ),
                {},
            )

            # Same message, but files WERE modified -> NOT exempt (blocks).
            t_modified = _write_transcript(
                root / "events_mod.jsonl",
                _agent_turn_events(error_msg, modified_files=True),
            )
            r_mod = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t_modified)},
                agent="start-repo",
            )
            self.assertEqual(r_mod.get("decision"), "block")

            # Existing artifacts, no modifications, but silent ending -> NOT exempt (blocks).
            t_silent = _write_transcript(
                root / "events_silent.jsonl",
                _agent_turn_events("", modified_files=False),
            )
            r_silent = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(t_silent)},
                agent="start-repo",
            )
            self.assertEqual(r_silent.get("decision"), "block")

    def test_retry_revalidates_and_caps_at_max_consecutive_blocks(self) -> None:
        for hook_type in ("Stop", "SubagentStop", "agentStop", "subagentStop"):
            with (
                self.subTest(hook_type=hook_type),
                tempfile.TemporaryDirectory() as tmp,
            ):
                root = Path(tmp)
                _write_valid_artifacts(root)

                # Attempt 1: incomplete handoff -> block #1.
                attempt1 = _agent_turn_events("Done.")
                t1 = _write_transcript(root / "attempt1.jsonl", attempt1)
                p1: dict[str, Any] = {
                    "cwd": str(root),
                    "transcript_path": str(t1),
                    "stop_hook_active": False,
                }
                if hook_type in ("SubagentStop", "subagentStop"):
                    p1["last_assistant_message"] = "Done."
                r1 = validator.evaluate_hook(p1, agent="plan-feature")
                self.assertEqual(r1.get("decision"), "block")

                # Attempt 2 (stop_hook_active=True, 1 prior block < MAX_CONSECUTIVE_BLOCKS):
                # Still invalid -> MUST re-validate and block #2 (not blindly allow!).
                attempt2_bad = attempt1 + [
                    {
                        "type": "hook.end",
                        "data": {"hookType": hook_type, "output": r1},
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
                p2_bad: dict[str, Any] = {
                    "cwd": str(root),
                    "transcript_path": str(t2_bad),
                    "stop_hook_active": True,
                }
                if hook_type in ("SubagentStop", "subagentStop"):
                    p2_bad["last_assistant_message"] = "Still forgot planning-handoff-json."
                r2_bad = validator.evaluate_hook(p2_bad, agent="plan-feature")
                self.assertEqual(r2_bad.get("decision"), "block")

                # Attempt 2 fixed -> passes cleanly with {}.
                valid_handoff = _build_complete_handoff(root, agent="plan-feature")
                attempt2_good = attempt1 + [
                    {
                        "type": "hook.end",
                        "data": {"hookType": hook_type, "output": r1},
                    },
                    {
                        "type": "user.message",
                        "data": {"content": r1["reason"]},
                    },
                    {
                        "type": "assistant.message",
                        "data": {
                            "content": valid_handoff,
                            "phase": "final_answer",
                        },
                    },
                ]
                t2_good = _write_transcript(root / "attempt2_good.jsonl", attempt2_good)
                p2_good: dict[str, Any] = {
                    "cwd": str(root),
                    "transcript_path": str(t2_good),
                    "stop_hook_active": True,
                }
                if hook_type in ("SubagentStop", "subagentStop"):
                    p2_good["last_assistant_message"] = valid_handoff
                r2_good = validator.evaluate_hook(p2_good, agent="plan-feature")
                self.assertEqual(r2_good, {})

                # Attempt 3 (2 consecutive blocks == MAX_CONSECUTIVE_BLOCKS) -> allows
                # to break loop.
                attempt3 = attempt2_bad + [
                    {
                        "type": "hook.end",
                        "data": {"hookType": hook_type, "output": r2_bad},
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
                p3: dict[str, Any] = {
                    "cwd": str(root),
                    "transcript_path": str(t3),
                    "stop_hook_active": True,
                }
                if hook_type in ("SubagentStop", "subagentStop"):
                    p3["last_assistant_message"] = "Still broken on attempt 3."
                r3 = validator.evaluate_hook(p3, agent="plan-feature")
                self.assertEqual(r3, {})

        # Without a transcript, stop_hook_active=True allows to prevent infinite loops.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            r_no_transcript_retry = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "plan-feature",
                    "last_assistant_message": "Still incomplete.",
                    "stop_hook_active": True,
                }
            )
            self.assertEqual(r_no_transcript_retry, {})

    def test_malformed_and_missing_transcript_handled_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Missing transcript file (agentStop without direct payload message).
            self.assertEqual(
                validator.evaluate_hook(
                    {"cwd": str(root), "transcriptPath": str(root / "missing.jsonl")},
                    agent="start-repo",
                ),
                {},
            )

            # Completely corrupt JSONL.
            corrupt = _write_transcript(root / "corrupt.jsonl", ["{not valid json", "<<<"])
            self.assertEqual(
                validator.evaluate_hook(
                    {"cwd": str(root), "transcriptPath": str(corrupt)},
                    agent="start-repo",
                ),
                {},
            )

            # Mixed valid and malformed lines still enforces valid turn events.
            mixed_events: list[dict[str, Any] | str] = [
                "{corrupted line",
                *_agent_turn_events(""),
                "not json either",
            ]
            mixed = _write_transcript(root / "mixed.jsonl", mixed_events)
            res = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(mixed)},
                agent="start-repo",
            )
            self.assertEqual(res.get("decision"), "block")

    def test_cli_subprocess_stdin_stdout_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_valid_artifacts(root)
            valid_start = _build_complete_handoff(root, agent="start-repo")
            transcript = _write_transcript(
                root / "events.jsonl",
                _agent_turn_events(valid_start),
            )

            # 1. --agent start-repo with valid agentStop payload -> {}.
            payload = json.dumps(
                {
                    "cwd": str(root),
                    "transcriptPath": str(transcript),
                    "stopReason": "end_turn",
                    "stop_hook_active": False,
                }
            )
            proc = subprocess.run(
                [sys.executable, str(VALIDATOR_SCRIPT_PATH), "--agent", "start-repo"],
                input=payload,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertEqual(json.loads(proc.stdout), {})

            # 2. --agent plan-feature with incomplete subagentStop payload -> block.
            sub_payload = json.dumps(
                {
                    "cwd": str(root),
                    "agentName": "plan-feature",
                    "response": "Done without JSON.",
                    "stop_hook_active": False,
                }
            )
            proc_block = subprocess.run(
                [sys.executable, str(VALIDATOR_SCRIPT_PATH), "--agent", "plan-feature"],
                input=sub_payload,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc_block.returncode, 0, msg=proc_block.stderr)
            self.assertEqual(json.loads(proc_block.stdout).get("decision"), "block")

            # 3. Payload agent_name without --agent flag still works.
            proc_payload_agent = subprocess.run(
                [sys.executable, str(VALIDATOR_SCRIPT_PATH)],
                input=json.dumps(
                    {
                        "cwd": str(root),
                        "agent_name": "plan-feature",
                        "last_assistant_message": "Incomplete.",
                    }
                ),
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc_payload_agent.returncode, 0)
            self.assertEqual(json.loads(proc_payload_agent.stdout).get("decision"), "block")

            # 4. Invalid stdin JSON must still exit 0 with {}.
            proc_bad = subprocess.run(
                [sys.executable, str(VALIDATOR_SCRIPT_PATH), "--agent", "start-repo"],
                input="{broken",
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc_bad.returncode, 0)
            self.assertEqual(json.loads(proc_bad.stdout), {})


if __name__ == "__main__":
    unittest.main()
