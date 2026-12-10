"""Automated tests for the code-feature custom agent and Stop/SubagentStop validator."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover
    yaml = None

REPO_ROOT = Path(__file__).resolve().parents[2]
LEGACY_IMPLEMENT_PLAN_DIR = REPO_ROOT / ".github" / "skills" / "implement-plan"
LEGACY_IMPLEMENT_FEATURE_AGENT = REPO_ROOT / ".github" / "agents" / "implement-feature.agent.md"
AGENT_PATH = REPO_ROOT / ".github" / "agents" / "code-feature.agent.md"
VALIDATOR_SCRIPT_PATH = (
    REPO_ROOT / ".github" / "hooks" / "scripts" / "validate_implementation_handoff.py"
)


def _load_validator_module():
    spec = importlib.util.spec_from_file_location(
        "validate_implementation_handoff", VALIDATOR_SCRIPT_PATH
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
        return parsed, body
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
                    x.strip().strip("\"'")
                    for x in inline[1:-1].split(",")
                    if x.strip()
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
                    current_event = sub.strip()[:-1]
                    hooks[current_event] = []
                    current_entry = None
                elif current_event is not None and sub.lstrip().startswith("- "):
                    current_entry = {}
                    hooks[current_event].append(current_entry)
                    k, v = sub.lstrip()[2:].split(":", 1)
                    current_entry[k.strip()] = v.strip().strip("\"'")
                elif current_entry is not None and ":" in sub:
                    k, v = sub.strip().split(":", 1)
                    val_str = v.strip().strip("\"'")
                    current_entry[k.strip()] = (
                        int(val_str) if val_str.isdigit() else val_str
                    )
            data["hooks"] = hooks
        i += 1
    return data, body


def _write_plan(
    root: Path,
    *,
    rel_path: str = "docs/exec-plans/active/plan.md",
    progress_lines: list[str] | None = None,
    include_progress_heading: bool = True,
    extra_sections: str = "",
) -> Path:
    target = root / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    parts = [
        "# Implementation plan",
        "",
        "## Milestones",
        "",
        "### M-01: Enforcement harness",
        "- **Depends on:** none",
        "",
    ]
    if include_progress_heading:
        parts.append("## Progress log")
        parts.append("")
        for line in (
            progress_lines
            if progress_lines is not None
            else [
                "- 2026-12-09 PLANNER APPROVED",
                "- 2026-12-09 M-01 STARTED — feat-branch",
                "- 2026-12-09 M-01 DONE — gate: pass — verified: A-01, A-02",
            ]
        ):
            parts.append(line)
    if extra_sections:
        parts.append("")
        parts.append(extra_sections)
    target.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return target


def _write_repo_file(root: Path, rel_path: str, content: str = "# ok\n") -> Path:
    target = root / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def _write_transcript(path: Path, events: list[dict[str, Any] | str]) -> Path:
    lines = [
        item if isinstance(item, str) else json.dumps(item) for item in events
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _build_handoff_payload(
    root: Path,
    *,
    plan: str | None = "docs/exec-plans/active/plan.md",
    agent: str = "code-feature",
    status: str = "completed",
    items: list[str] | None = None,
    changed_files: list[str] | None = None,
    verified_commands: list[str] | None = None,
    blockers: list[str] | None = None,
    use_forward_slashes: bool = False,
) -> dict[str, Any]:
    def _fmt(p: str) -> str:
        resolved = str((root / p).resolve())
        return resolved.replace("\\", "/") if use_forward_slashes else resolved

    plan_val = _fmt(plan) if plan is not None else None
    cf_list = (
        [_fmt("tools/architecture_lint.py"), _fmt("docs/exec-plans/active/plan.md")]
        if changed_files is None
        else changed_files
    )
    return {
        "agent": agent,
        "status": status,
        "plan": plan_val,
        "items": ["M-01"] if items is None else items,
        "changed_files": cf_list,
        "verified_commands": (
            ["uv run python tools/architecture_lint.py"]
            if verified_commands is None
            else verified_commands
        ),
        "blockers": [] if blockers is None else blockers,
    }


def _build_complete_handoff(
    root: Path,
    *,
    payload_override: dict[str, Any] | None = None,
    use_forward_slashes: bool = False,
    trailing_text: str = "",
) -> str:
    payload = (
        payload_override
        if payload_override is not None
        else _build_handoff_payload(root, use_forward_slashes=use_forward_slashes)
    )
    body = "\n".join(
        [
            "## M-01: Enforcement harness",
            "Implemented and verified offline.",
            "",
            "```implementation-handoff-json",
            json.dumps(payload, indent=2),
            "```",
        ]
    )
    return f"{body}\n{trailing_text}" if trailing_text else body


def _agent_turn_events(
    final_message: str | None,
    *,
    prompt: str = "Implement M-01",
    phase: str | None = "final_answer",
    ran_tools: bool = True,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = [
        {"type": "user.message", "data": {"content": prompt}}
    ]
    if ran_tools:
        events.append(
            {
                "type": "assistant.message",
                "data": {
                    "content": "Running checks now.",
                    "phase": "commentary",
                    "toolRequests": [{"name": "powershell", "arguments": {}}],
                },
            }
        )
        events.append(
            {
                "type": "tool.execution_start",
                "data": {"toolName": "powershell", "arguments": {}},
            }
        )
        events.append({"type": "tool.execution_complete", "data": {"success": True}})
    if final_message is not None:
        msg_data: dict[str, Any] = {"content": final_message, "toolRequests": []}
        if phase is not None:
            msg_data["phase"] = phase
        events.append({"type": "assistant.message", "data": msg_data})
    return events


class ImplementationEndHookTests(unittest.TestCase):
    def test_custom_agent_frontmatter_hooks_tools_and_legacy_skill_removed(self) -> None:
        self.assertFalse(
            LEGACY_IMPLEMENT_PLAN_DIR.exists(),
            f"Legacy skill directory should be removed: {LEGACY_IMPLEMENT_PLAN_DIR}",
        )
        self.assertFalse(
            LEGACY_IMPLEMENT_FEATURE_AGENT.exists(),
            f"Legacy agent should be renamed: {LEGACY_IMPLEMENT_FEATURE_AGENT}",
        )
        self.assertTrue(AGENT_PATH.is_file(), f"Missing {AGENT_PATH}")
        fm, body = _parse_agent_markdown(AGENT_PATH)

        self.assertEqual(fm.get("name"), "code-feature")
        self.assertIsInstance(fm.get("description"), str)
        self.assertTrue(fm["description"].strip())
        self.assertEqual(fm.get("target"), "github-copilot")

        tools = fm.get("tools")
        self.assertIsInstance(tools, list)
        lowered_tools = {str(t).strip().lower() for t in tools}
        self.assertEqual(lowered_tools, {"read", "edit", "search", "execute"})

        hooks = fm.get("hooks")
        self.assertIsInstance(hooks, dict)
        self.assertNotIn("agentStop", hooks)
        stop_entries = hooks.get("Stop")
        self.assertIsInstance(stop_entries, list)
        self.assertGreaterEqual(len(stop_entries), 1)
        entry = stop_entries[0]
        self.assertEqual(entry.get("type"), "command")
        expected_arg = "validate_implementation_handoff.py --agent code-feature"
        self.assertIn(expected_arg, str(entry.get("command", "")))
        self.assertIn(expected_arg, str(entry.get("windows", "")))
        self.assertNotIn("timeoutSec", entry)
        self.assertEqual(int(entry.get("timeout", 0)), 15)

        self.assertIn("```implementation-handoff-json", body)
        self.assertIn('"agent": "code-feature"', body)
        self.assertIn("When stuck: fix the harness, not the effort", body)
        self.assertIn("## 5. Closing the plan", body)
        self.assertNotIn("references/when-stuck.md", body)
        self.assertNotIn("references/closing-the-plan.md", body)
        self.assertNotIn("SKILL.md", body)

    def test_unrelated_turns_never_trigger(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            transcript = _write_transcript(
                root / "events.jsonl",
                [
                    {
                        "type": "user.message",
                        "data": {"content": "Inspect .github/agents/code-feature.agent.md"},
                    },
                    {
                        "type": "assistant.message",
                        "data": {"content": "Done.", "phase": "final_answer"},
                    },
                ],
            )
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
                    agent="start-repo",
                ),
                {},
            )

    def test_valid_completed_handoff_passes_for_stop_and_subagent_stop(self) -> None:
        cases = (
            ("docs/exec-plans/active/plan.md", ["M-01"], False, "final_answer", "stop"),
            ("docs/exec-plans/active/plan-auth.md", ["T-02"], True, None, "stop"),
            ("docs/exec-plans/active/plan.md", ["M-01", "M-02"], True, "final_answer", "cc"),
            ("docs/exec-plans/active/plan.md", ["M-01"], False, "final_answer", "native"),
        )
        for plan_rel, items, forward_slashes, phase, mode in cases:
            with self.subTest(plan_rel=plan_rel, items=items, mode=mode):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    done_lines = [f"- 2026-12-09 `{item}` DONE — gate: pass" for item in items]
                    _write_plan(root, rel_path=plan_rel, progress_lines=done_lines)
                    lint_file = _write_repo_file(root, "tools/architecture_lint.py")
                    cf = [str(lint_file.resolve()), str((root / plan_rel).resolve())]
                    if forward_slashes:
                        cf = [p.replace("\\", "/") for p in cf]
                    payload = _build_handoff_payload(
                        root,
                        plan=plan_rel,
                        items=items,
                        changed_files=cf,
                        use_forward_slashes=forward_slashes,
                    )
                    handoff = _build_complete_handoff(root, payload_override=payload)

                    if mode == "stop":
                        transcript = _write_transcript(
                            root / "events.jsonl", _agent_turn_events(handoff, phase=phase)
                        )
                        res = validator.evaluate_hook(
                            {"cwd": str(root), "transcriptPath": str(transcript)},
                            agent="code-feature",
                        )
                    elif mode == "cc":
                        res = validator.evaluate_hook(
                            {
                                "cwd": str(root),
                                "agent_name": "code-feature",
                                "last_assistant_message": handoff,
                                "stop_hook_active": False,
                            }
                        )
                    else:
                        parent_t = _write_transcript(
                            root / "parent.jsonl", _agent_turn_events("Parent message")
                        )
                        res = validator.evaluate_hook(
                            {
                                "cwd": str(root),
                                "transcriptPath": str(parent_t),
                                "agentName": "code-feature",
                                "response": handoff,
                                "stop_hook_active": False,
                            },
                            agent="code-feature",
                        )
                    self.assertEqual(res, {})

    def test_empty_direct_subagent_response_blocks_without_parent_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_plan(root)
            _write_repo_file(root, "tools/architecture_lint.py")
            valid_handoff = _build_complete_handoff(root)
            parent_t = _write_transcript(
                root / "parent.jsonl", _agent_turn_events(valid_handoff)
            )
            res = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "transcriptPath": str(parent_t),
                    "agentName": "code-feature",
                    "response": "",
                },
                agent="code-feature",
            )
            self.assertEqual(res.get("decision"), "block")
            self.assertIn("Silent/empty final assistant response", res["reason"])

    def test_missing_malformed_or_non_trailing_handoff_json_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_plan(root)
            _write_repo_file(root, "tools/architecture_lint.py")

            r_missing = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "code-feature",
                    "last_assistant_message": "Finished M-01.",
                }
            )
            self.assertEqual(r_missing.get("decision"), "block")
            self.assertIn("```implementation-handoff-json", r_missing["reason"])

            r_malformed = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "code-feature",
                    "last_assistant_message": "Done.\n\n```implementation-handoff-json\n{bad}\n```",
                }
            )
            self.assertEqual(r_malformed.get("decision"), "block")
            self.assertIn("Malformed JSON", r_malformed["reason"])

            r_trailing = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "code-feature",
                    "last_assistant_message": _build_complete_handoff(
                        root, trailing_text="Trailing note."
                    ),
                }
            )
            self.assertEqual(r_trailing.get("decision"), "block")
            self.assertIn("very end", r_trailing["reason"])

    def test_progress_log_done_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lint_file = _write_repo_file(root, "tools/architecture_lint.py")

            # 1. Missing Progress log heading.
            _write_plan(root, include_progress_heading=False)
            r_no_heading = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "code-feature",
                    "last_assistant_message": _build_complete_handoff(root),
                }
            )
            self.assertEqual(r_no_heading.get("decision"), "block")
            self.assertIn("## Progress log", r_no_heading["reason"])

            # 2. STARTED / NOT DONE / BLOCKED / different ID / DONE outside Progress log must NOT satisfy DONE.
            _write_plan(
                root,
                progress_lines=[
                    "- 2026-12-09 M-01 STARTED — branch",
                    "- 2026-12-09 M-01 NOT DONE — tests failing",
                    "- 2026-12-09 M-01 BLOCKED — missing fixture",
                    "- 2026-12-09 M-010 DONE — wrong id",
                ],
                extra_sections="## Appendix\n\n- 2026-12-09 M-01 DONE — outside progress log\n",
            )
            r_no_done = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "code-feature",
                    "last_assistant_message": _build_complete_handoff(root),
                }
            )
            self.assertEqual(r_no_done.get("decision"), "block")
            self.assertIn("missing a 'M-01 DONE' entry", r_no_done["reason"])

            # 3. Multiple items where only one has DONE must flag the missing item.
            _write_plan(
                root,
                progress_lines=["- 2026-12-09 M-01 DONE — gate: pass"],
            )
            payload_two = _build_handoff_payload(
                root,
                items=["M-01", "M-02"],
                changed_files=[str(lint_file.resolve())],
            )
            r_partial = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "code-feature",
                    "last_assistant_message": _build_complete_handoff(
                        root, payload_override=payload_two
                    ),
                }
            )
            self.assertEqual(r_partial.get("decision"), "block")
            self.assertIn("missing a 'M-02 DONE' entry", r_partial["reason"])

    def test_invalid_paths_and_schema_fields_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_plan(root)
            outside = Path(tmp).parent / "outside_file.txt"
            payload = {
                "agent": "start-repo",
                "status": "completed",
                "plan": "docs/exec-plans/active/plan.md",
                "items": ["M-1", "bad"],
                "changed_files": [
                    "tools/architecture_lint.py",
                    str((root / "does_not_exist.py").resolve()),
                    str(outside.resolve()),
                ],
                "verified_commands": [],
                "blockers": [""],
            }
            res = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "code-feature",
                    "last_assistant_message": _build_complete_handoff(
                        root, payload_override=payload
                    ),
                }
            )
            self.assertEqual(res.get("decision"), "block")
            reason = res["reason"]
            self.assertIn("implementation-handoff-json.agent", reason)
            self.assertIn("implementation-handoff-json.plan", reason)
            self.assertIn("implementation-handoff-json.items", reason)
            self.assertIn("changed_files[0]", reason)
            self.assertIn("changed_files[1]", reason)
            self.assertIn("changed_files[2]", reason)
            self.assertIn("verified_commands", reason)
            self.assertIn("blockers", reason)

            # Plan path outside docs/exec-plans/active/ must be rejected even if absolute and existing.
            other_md = _write_repo_file(root, "AGENTS.md", "# Map\n")
            bad_plan = _build_handoff_payload(
                root,
                plan=None,
                changed_files=[str(other_md.resolve())],
            )
            bad_plan["plan"] = str(other_md.resolve())
            r_plan = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "code-feature",
                    "last_assistant_message": _build_complete_handoff(
                        root, payload_override=bad_plan
                    ),
                }
            )
            self.assertEqual(r_plan.get("decision"), "block")
            self.assertIn("must reside under", r_plan["reason"])

    def test_blocked_and_needs_approved_plan_early_exit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = _write_plan(root, progress_lines=["- 2026-12-09 PLAN CREATED"])

            # 1. Clean "blocked" with active plan and non-empty blockers passes (no DONE required).
            blocked_ok = _build_handoff_payload(
                root,
                status="blocked",
                plan="docs/exec-plans/active/plan.md",
                items=["M-02"],
                changed_files=[],
                verified_commands=[],
                blockers=["M-01 prerequisite has no DONE entry in Progress log."],
            )
            self.assertEqual(
                validator.evaluate_hook(
                    {
                        "cwd": str(root),
                        "agent_name": "code-feature",
                        "last_assistant_message": _build_complete_handoff(
                            root, payload_override=blocked_ok
                        ),
                    }
                ),
                {},
            )

            # 2. Clean "needs_approved_plan" with plan=None passes even when no plan exists.
            plan_path.unlink()
            needs_ok = _build_handoff_payload(
                root,
                status="needs_approved_plan",
                plan=None,
                items=[],
                changed_files=[],
                verified_commands=[],
                blockers=[
                    "No approved plan found; run start-repo or plan-feature and get user approval first."
                ],
            )
            self.assertEqual(
                validator.evaluate_hook(
                    {
                        "cwd": str(root),
                        "agent_name": "code-feature",
                        "last_assistant_message": _build_complete_handoff(
                            root, payload_override=needs_ok
                        ),
                    }
                ),
                {},
            )

            # 3. "needs_approved_plan" pointing to missing active plan path also passes.
            needs_missing_plan = dict(needs_ok)
            needs_missing_plan["plan"] = str(
                (root / "docs/exec-plans/active/plan.md").resolve()
            )
            self.assertEqual(
                validator.evaluate_hook(
                    {
                        "cwd": str(root),
                        "agent_name": "code-feature",
                        "last_assistant_message": _build_complete_handoff(
                            root, payload_override=needs_missing_plan
                        ),
                    }
                ),
                {},
            )

            # 4. "blocked" or "needs_approved_plan" with empty blockers MUST block.
            for status in ("blocked", "needs_approved_plan"):
                with self.subTest(status=status):
                    empty_blockers = _build_handoff_payload(
                        root,
                        status=status,
                        plan=None,
                        items=[],
                        changed_files=[],
                        verified_commands=[],
                        blockers=[],
                    )
                    res = validator.evaluate_hook(
                        {
                            "cwd": str(root),
                            "agent_name": "code-feature",
                            "last_assistant_message": _build_complete_handoff(
                                root, payload_override=empty_blockers
                            ),
                        }
                    )
                    self.assertEqual(res.get("decision"), "block")
                    self.assertIn("blockers", res["reason"])

            # 5. "blocked" referencing a non-existent plan path blocks.
            blocked_missing_plan = dict(blocked_ok)
            res_missing = validator.evaluate_hook(
                {
                    "cwd": str(root),
                    "agent_name": "code-feature",
                    "last_assistant_message": _build_complete_handoff(
                        root, payload_override=blocked_missing_plan
                    ),
                }
            )
            self.assertEqual(res_missing.get("decision"), "block")
            self.assertIn("does not exist", res_missing["reason"])

    def test_silent_and_commentary_only_transcripts_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_plan(root)
            _write_repo_file(root, "tools/architecture_lint.py")

            for label, events in (
                ("empty", _agent_turn_events("  \n")),
                ("no_final", _agent_turn_events(None)),
                (
                    "commentary_only",
                    _agent_turn_events(_build_complete_handoff(root), phase="commentary"),
                ),
            ):
                with self.subTest(case=label):
                    t = _write_transcript(root / f"{label}.jsonl", events)
                    res = validator.evaluate_hook(
                        {"cwd": str(root), "transcriptPath": str(t)},
                        agent="code-feature",
                    )
                    self.assertEqual(res.get("decision"), "block")
                    self.assertIn("Silent/empty final assistant response", res["reason"])

    def test_retry_revalidates_and_caps_at_max_consecutive_blocks(self) -> None:
        for hook_type in ("Stop", "SubagentStop", "agentStop", "subagentStop"):
            with self.subTest(hook_type=hook_type):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    _write_plan(root)
                    _write_repo_file(root, "tools/architecture_lint.py")

                    attempt1 = _agent_turn_events("Done.")
                    t1 = _write_transcript(root / "attempt1.jsonl", attempt1)
                    p1: dict[str, Any] = {
                        "cwd": str(root),
                        "transcript_path": str(t1),
                        "stop_hook_active": False,
                    }
                    if hook_type in ("SubagentStop", "subagentStop"):
                        p1["last_assistant_message"] = "Done."
                    r1 = validator.evaluate_hook(p1, agent="code-feature")
                    self.assertEqual(r1.get("decision"), "block")

                    # Attempt 2 still invalid -> block #2.
                    attempt2_bad = attempt1 + [
                        {"type": "hook.end", "data": {"hookType": hook_type, "output": r1}},
                        {"type": "user.message", "data": {"content": r1["reason"]}},
                        {
                            "type": "assistant.message",
                            "data": {"content": "Still missing JSON.", "phase": "final_answer"},
                        },
                    ]
                    t2_bad = _write_transcript(root / "attempt2_bad.jsonl", attempt2_bad)
                    p2_bad: dict[str, Any] = {
                        "cwd": str(root),
                        "transcript_path": str(t2_bad),
                        "stop_hook_active": True,
                    }
                    if hook_type in ("SubagentStop", "subagentStop"):
                        p2_bad["last_assistant_message"] = "Still missing JSON."
                    r2_bad = validator.evaluate_hook(p2_bad, agent="code-feature")
                    self.assertEqual(r2_bad.get("decision"), "block")

                    # Attempt 2 fixed -> passes.
                    valid_handoff = _build_complete_handoff(root)
                    attempt2_good = attempt1 + [
                        {"type": "hook.end", "data": {"hookType": hook_type, "output": r1}},
                        {"type": "user.message", "data": {"content": r1["reason"]}},
                        {
                            "type": "assistant.message",
                            "data": {"content": valid_handoff, "phase": "final_answer"},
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
                    self.assertEqual(
                        validator.evaluate_hook(p2_good, agent="code-feature"), {}
                    )

                    # Attempt 3 (2 consecutive blocks == MAX_CONSECUTIVE_BLOCKS) -> allows.
                    attempt3 = attempt2_bad + [
                        {"type": "hook.end", "data": {"hookType": hook_type, "output": r2_bad}},
                        {"type": "user.message", "data": {"content": r2_bad["reason"]}},
                        {
                            "type": "assistant.message",
                            "data": {"content": "Still broken.", "phase": "final_answer"},
                        },
                    ]
                    t3 = _write_transcript(root / "attempt3.jsonl", attempt3)
                    p3: dict[str, Any] = {
                        "cwd": str(root),
                        "transcript_path": str(t3),
                        "stop_hook_active": True,
                    }
                    if hook_type in ("SubagentStop", "subagentStop"):
                        p3["last_assistant_message"] = "Still broken."
                    self.assertEqual(
                        validator.evaluate_hook(p3, agent="code-feature"), {}
                    )

        # Without a transcript, stop_hook_active=True allows to prevent infinite loops.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(
                validator.evaluate_hook(
                    {
                        "cwd": str(root),
                        "agent_name": "code-feature",
                        "last_assistant_message": "Still incomplete.",
                        "stop_hook_active": True,
                    }
                ),
                {},
            )

    def test_malformed_and_missing_transcript_handled_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(
                validator.evaluate_hook(
                    {"cwd": str(root), "transcriptPath": str(root / "missing.jsonl")},
                    agent="code-feature",
                ),
                {},
            )
            corrupt = _write_transcript(root / "corrupt.jsonl", ["{not json", "<<<"])
            self.assertEqual(
                validator.evaluate_hook(
                    {"cwd": str(root), "transcriptPath": str(corrupt)},
                    agent="code-feature",
                ),
                {},
            )
            mixed = _write_transcript(
                root / "mixed.jsonl", ["{corrupted", *_agent_turn_events(""), "bad"]
            )
            res = validator.evaluate_hook(
                {"cwd": str(root), "transcriptPath": str(mixed)},
                agent="code-feature",
            )
            self.assertEqual(res.get("decision"), "block")

    def test_cli_subprocess_stdin_stdout_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_plan(root)
            _write_repo_file(root, "tools/architecture_lint.py")
            transcript = _write_transcript(
                root / "events.jsonl",
                _agent_turn_events(_build_complete_handoff(root)),
            )

            proc_ok = subprocess.run(
                [sys.executable, str(VALIDATOR_SCRIPT_PATH), "--agent", "code-feature"],
                input=json.dumps(
                    {
                        "cwd": str(root),
                        "transcriptPath": str(transcript),
                        "stop_hook_active": False,
                    }
                ),
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stderr)
            self.assertEqual(json.loads(proc_ok.stdout), {})

            proc_block = subprocess.run(
                [sys.executable, str(VALIDATOR_SCRIPT_PATH), "--agent", "code-feature"],
                input=json.dumps(
                    {
                        "cwd": str(root),
                        "agentName": "code-feature",
                        "response": "Done without JSON.",
                        "stop_hook_active": False,
                    }
                ),
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc_block.returncode, 0, msg=proc_block.stderr)
            self.assertEqual(json.loads(proc_block.stdout).get("decision"), "block")

            proc_payload_agent = subprocess.run(
                [sys.executable, str(VALIDATOR_SCRIPT_PATH)],
                input=json.dumps(
                    {
                        "cwd": str(root),
                        "agent_name": "code-feature",
                        "last_assistant_message": "Incomplete.",
                    }
                ),
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc_payload_agent.returncode, 0)
            self.assertEqual(json.loads(proc_payload_agent.stdout).get("decision"), "block")

            proc_bad = subprocess.run(
                [sys.executable, str(VALIDATOR_SCRIPT_PATH), "--agent", "code-feature"],
                input="{broken",
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc_bad.returncode, 0)
            self.assertEqual(json.loads(proc_bad.stdout), {})


if __name__ == "__main__":
    unittest.main()
