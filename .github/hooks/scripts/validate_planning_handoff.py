#!/usr/bin/env python3
"""Copilot agentStop hook validator for start-repo and plan-feature skills.

Reads the agentStop JSON payload from stdin and writes either `{}` (allow) or
`{"decision": "block", "reason": "..."}` to stdout, always exiting 0.
Zero external dependencies (Python 3.12+ standard library only).
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

TARGET_SKILLS: frozenset[str] = frozenset({"start-repo", "plan-feature"})

ARTIFACT_KEY_MAP: dict[str, str] = {
    "agents": "AGENTS.md",
    "architecture": "ARCHITECTURE.md",
    "design": "docs/design-docs/design.md",
    "plan": "docs/exec-plans/active/plan.md",
    "verification": "docs/verification.md",
}

PLANNING_ARTIFACTS: tuple[str, ...] = tuple(ARTIFACT_KEY_MAP.values())

SKILL_FILE_MAP: dict[str, str] = {
    ".github/skills/start-repo/skill.md": "start-repo",
    ".github/skills/plan-feature/skill.md": "plan-feature",
}

WRITE_TOOL_NAMES: frozenset[str] = frozenset(
    {
        "create",
        "edit",
        "write",
        "write_file",
        "apply_patch",
        "str_replace_editor",
        "create_file",
        "edit_file",
        "delete_file",
    }
)

MAX_CONSECUTIVE_BLOCKS = 2

_MERMAID_BLOCK_RE = re.compile(r"```mermaid\b", re.IGNORECASE)
_MILESTONES_HEADING_RE = re.compile(r"^#{1,3}\s+Milestones\b", re.IGNORECASE | re.MULTILINE)
_PROGRESS_LOG_HEADING_RE = re.compile(
    r"^#{1,3}\s+Progress\s+log\b", re.IGNORECASE | re.MULTILINE
)
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:/")
_SLASH_SKILL_RE = re.compile(r"^/(start-repo|plan-feature)(?:\s|$)")
_SKILL_CONTEXT_RE = re.compile(
    r"^<skill-context\b[^>]*\b(?:name|skill)=[\"'](start-repo|plan-feature)[\"'][^>]*>"
    r"|^<skill-context\b[^>]*>(?:(?!</skill-context>).){0,400}"
    r"(?:Base directory for this skill:[^\r\n]*[/\\]\.github[/\\]skills[/\\](start-repo|plan-feature)\b"
    r"|\r?\n---\r?\nname:\s*(start-repo|plan-feature)\b)"
    r"[\s\S]*?</skill-context>",
    re.IGNORECASE | re.MULTILINE,
)
_HANDOFF_JSON_BLOCK_RE = re.compile(
    r"(?:^|\r?\n)```planning-handoff-json[ \t]*\r?\n(.*?)\r?\n```[ \t]*(?=\r?\n|\Z)",
    re.DOTALL,
)
_CONTRACT_ID_RE = re.compile(r"^C-\d{2}$")
_INVARIANT_ID_RE = re.compile(r"^A-\d{2}$")
_MILESTONE_ID_RE = re.compile(r"^M-\d{2}$")

EXPECTED_HANDOFF_SCHEMA_HINT = """Expected trailing fenced block:
```planning-handoff-json
{
  "skill": "start-repo" | "plan-feature",
  "status": "designed_not_enforced",
  "artifacts": {
    "agents": "<full absolute path to AGENTS.md>",
    "architecture": "<full absolute path to ARCHITECTURE.md>",
    "design": "<full absolute path to docs/design-docs/design.md>",
    "plan": "<full absolute path to docs/exec-plans/active/plan.md>",
    "verification": "<full absolute path to docs/verification.md>",
    "feature_plans": ["<optional full absolute path(s) to docs/exec-plans/active/plan-<slug>.md>"]
  },
  "contracts": ["C-01"],
  "invariants": ["A-01"],
  "milestones": ["M-01"]
}
```"""


def strip_win_extended_prefix(path_str: str) -> str:
    if path_str.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path_str[8:]
    if path_str.startswith("\\\\?\\"):
        return path_str[4:]
    return path_str


def normalize_slashes(path_str: str) -> str:
    cleaned = strip_win_extended_prefix(path_str.strip())
    return cleaned.replace("\\", "/")


def _parse_args_dict(raw_args: Any) -> dict[str, Any]:
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str):
        try:
            parsed = json.loads(raw_args)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return {}
    return {}


def _extract_text_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts)
    return ""


def _skill_from_path(path_value: Any) -> str | None:
    if not isinstance(path_value, str) or not path_value.strip():
        return None
    norm = normalize_slashes(path_value).lower().rstrip("/")
    for suffix, skill_name in SKILL_FILE_MAP.items():
        if norm == suffix or norm.endswith("/" + suffix):
            return skill_name
    return None


def _skill_from_tool_call(tool_name: str, args: dict[str, Any]) -> str | None:
    lower_tool = tool_name.strip().lower()
    if lower_tool == "skill":
        for key in ("skill", "name", "skillName"):
            val = args.get(key)
            if isinstance(val, str) and val.strip() in TARGET_SKILLS:
                return val.strip()
    return None


def load_transcript_events(transcript_path: str | None) -> list[dict[str, Any]]:
    """Read JSONL transcript events, skipping malformed lines gracefully."""
    if not transcript_path or not isinstance(transcript_path, str):
        return []
    path = Path(strip_win_extended_prefix(transcript_path))
    if not path.is_file():
        return []
    events: list[dict[str, Any]] = []
    try:
        raw_text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            events.append(obj)
    return events


def _is_user_message_event(event: dict[str, Any]) -> bool:
    ev_type = event.get("type")
    if ev_type == "user.message":
        return True
    if ev_type is None and event.get("role") == "user":
        return True
    return False


def _is_assistant_message_event(event: dict[str, Any]) -> bool:
    ev_type = event.get("type")
    if ev_type == "assistant.message":
        return True
    if ev_type is None and event.get("role") == "assistant":
        return True
    return False


def _agent_stop_hook_decision(event: dict[str, Any]) -> str | None:
    """Return the hook decision ('block', 'allow', or '') for an agentStop hook.end event, or None."""
    if event.get("type") != "hook.end":
        return None
    data = event.get("data")
    if not isinstance(data, dict):
        return None
    hook_type = str(data.get("hookType") or data.get("hook_type") or "")
    if hook_type.lower() not in {"agentstop", "stop"}:
        return None
    output = data.get("output")
    if isinstance(output, str):
        try:
            output = json.loads(output)
        except json.JSONDecodeError:
            output = None
    if isinstance(output, dict) and isinstance(output.get("decision"), str):
        return output["decision"]
    return ""


def _is_continuation_user_message(events: list[dict[str, Any]], user_idx: int) -> bool:
    """Return True when a user.message was injected by a prior agentStop block continuation."""
    for idx in range(user_idx - 1, -1, -1):
        prev = events[idx]
        if _is_user_message_event(prev) or _is_assistant_message_event(prev):
            return False
        decision = _agent_stop_hook_decision(prev)
        if decision is not None:
            return decision == "block"
    return False


def slice_current_turn(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return events from the latest genuine user message (including hook-driven retries)."""
    for idx in range(len(events) - 1, -1, -1):
        if _is_user_message_event(events[idx]) and not _is_continuation_user_message(
            events, idx
        ):
            return events[idx:]
    return list(events)


def slice_latest_attempt(turn_events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return events from the latest user or continuation prompt within the turn."""
    for idx in range(len(turn_events) - 1, -1, -1):
        if _is_user_message_event(turn_events[idx]):
            return turn_events[idx:]
    return list(turn_events)


def count_recent_agent_stop_blocks(events: list[dict[str, Any]]) -> int:
    """Count trailing consecutive agentStop block decisions in the given event sequence."""
    blocks = 0
    for event in reversed(events):
        decision = _agent_stop_hook_decision(event)
        if decision is None:
            continue
        if decision == "block":
            blocks += 1
        else:
            break
    return blocks


def detect_activated_skills(turn_events: list[dict[str, Any]]) -> set[str]:
    """Detect whether start-repo or plan-feature was invoked in the current turn."""
    activated: set[str] = set()
    for event in turn_events:
        ev_type = event.get("type")
        data = event.get("data") if isinstance(event.get("data"), dict) else {}

        if isinstance(ev_type, str) and ev_type.startswith("skill."):
            for key in ("name", "skill", "skillName"):
                val = data.get(key) or event.get(key)
                if isinstance(val, str) and val.strip() in TARGET_SKILLS:
                    activated.add(val.strip())
            source_val = data.get("source") or event.get("source")
            if isinstance(source_val, str) and source_val.startswith("skill-"):
                candidate = source_val[len("skill-") :].strip()
                if candidate in TARGET_SKILLS:
                    activated.add(candidate)
            for key in ("path", "skillPath"):
                matched = _skill_from_path(data.get(key) or event.get(key))
                if matched is not None:
                    activated.add(matched)
            prefix_val = _extract_text_content(data.get("prefix"))
            if prefix_val:
                for ctx_match in _SKILL_CONTEXT_RE.finditer(prefix_val):
                    skill_name = next((g.lower() for g in ctx_match.groups() if g), "")
                    if skill_name in TARGET_SKILLS:
                        activated.add(skill_name)

        elif ev_type == "tool.execution_start":
            tool_name = str(data.get("toolName") or data.get("name") or "")
            args = _parse_args_dict(data.get("arguments"))
            matched = _skill_from_tool_call(tool_name, args)
            if matched is not None:
                activated.add(matched)

        elif ev_type == "assistant.message":
            tool_requests = data.get("toolRequests")
            if isinstance(tool_requests, list):
                for req in tool_requests:
                    if not isinstance(req, dict):
                        continue
                    tool_name = str(req.get("name") or req.get("toolName") or "")
                    args = _parse_args_dict(req.get("arguments"))
                    matched = _skill_from_tool_call(tool_name, args)
                    if matched is not None:
                        activated.add(matched)

        elif _is_user_message_event(event):
            raw_content = _extract_text_content(
                data.get("content") if data else event.get("content")
            ).strip()
            slash_match = _SLASH_SKILL_RE.match(raw_content)
            if slash_match:
                activated.add(slash_match.group(1))
            transformed = _extract_text_content(data.get("transformedContent"))
            if transformed:
                for ctx_match in _SKILL_CONTEXT_RE.finditer(transformed):
                    skill_name = next(
                        (g.lower() for g in ctx_match.groups() if g),
                        "",
                    )
                    if skill_name in TARGET_SKILLS:
                        activated.add(skill_name)

    return activated


def turn_modified_files(turn_events: list[dict[str, Any]]) -> bool:
    """Return True if any file-modifying tool was invoked in the current turn."""
    for event in turn_events:
        ev_type = event.get("type")
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        if ev_type == "tool.execution_start":
            tool_name = str(data.get("toolName") or data.get("name") or "").strip().lower()
            if tool_name in WRITE_TOOL_NAMES:
                return True
        elif ev_type == "assistant.message":
            tool_requests = data.get("toolRequests")
            if isinstance(tool_requests, list):
                for req in tool_requests:
                    if not isinstance(req, dict):
                        continue
                    tool_name = str(req.get("name") or req.get("toolName") or "").strip().lower()
                    if tool_name in WRITE_TOOL_NAMES:
                        return True
    return False


def extract_final_assistant_message(turn_events: list[dict[str, Any]]) -> str:
    """Extract the turn's final user-facing assistant message, or '' if silent."""
    last_tool_idx = -1
    assistant_entries: list[tuple[int, str, str | None, bool]] = []

    for idx, event in enumerate(turn_events):
        ev_type = event.get("type")
        if ev_type in {"tool.execution_start", "tool.execution_complete"}:
            last_tool_idx = idx
            continue

        if ev_type == "assistant.message":
            data = event.get("data") if isinstance(event.get("data"), dict) else {}
            if data.get("parentToolCallId") or data.get("agentId"):
                continue
            content = _extract_text_content(data.get("content"))
            raw_phase = data.get("phase")
            phase = raw_phase.strip().lower() if isinstance(raw_phase, str) and raw_phase.strip() else None
            tool_requests = data.get("toolRequests")
            has_tool_requests = isinstance(tool_requests, list) and len(tool_requests) > 0
            assistant_entries.append((idx, content, phase, has_tool_requests))
        elif ev_type is None and event.get("role") == "assistant":
            content = _extract_text_content(event.get("content"))
            raw_phase = event.get("phase")
            phase = raw_phase.strip().lower() if isinstance(raw_phase, str) and raw_phase.strip() else None
            tool_requests = event.get("toolRequests") or event.get("tool_calls")
            has_tool_requests = isinstance(tool_requests, list) and len(tool_requests) > 0
            assistant_entries.append((idx, content, phase, has_tool_requests))

    if not assistant_entries:
        return ""

    # Prefer explicit final_answer phase messages occurring after the last tool event.
    final_phase_entries = [
        entry for entry in assistant_entries if entry[2] == "final_answer"
    ]
    if final_phase_entries:
        idx, content, _phase, _has_tools = final_phase_entries[-1]
        if idx < last_tool_idx:
            return ""
        return content.strip()

    idx, content, phase, has_tool_requests = assistant_entries[-1]
    if idx < last_tool_idx or has_tool_requests:
        return ""
    if phase is not None and phase != "final_answer":
        return ""
    return content.strip()


def _has_markdown_table(text: str, required_headers: tuple[str, ...]) -> bool:
    """Check for a markdown table whose header row includes all required column labels."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        stripped = line.strip()
        if "|" not in stripped:
            continue
        lower_line = stripped.lower()
        if all(header in lower_line for header in required_headers):
            if i + 1 < len(lines):
                sep_line = lines[i + 1].strip()
                if "|" in sep_line and "---" in sep_line:
                    return True
    return False


def validate_planning_artifacts(workspace_root: Path) -> list[str]:
    """Validate existence, non-emptiness, and lightweight structure of the 5 artifacts."""
    issues: list[str] = []
    contents: dict[str, str] = {}

    for rel_path in PLANNING_ARTIFACTS:
        full_path = workspace_root / rel_path
        if not full_path.is_file():
            issues.append(f"Missing required planning artifact: {rel_path}")
            continue
        try:
            text = full_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            issues.append(f"Unreadable planning artifact {rel_path}: {exc}")
            continue
        if not text.strip():
            issues.append(f"Empty planning artifact: {rel_path}")
            continue
        contents[rel_path] = text

    design_text = contents.get("docs/design-docs/design.md")
    if design_text is not None:
        if not _MERMAID_BLOCK_RE.search(design_text):
            issues.append(
                "docs/design-docs/design.md is missing a Mermaid diagram block (```mermaid)."
            )
        if not _has_markdown_table(
            design_text, ("contract id", "component", "owning file", "callers")
        ):
            issues.append(
                "docs/design-docs/design.md is missing the unified Components and contracts table "
                "(columns: Contract ID, Component, Owning file / path, Callers (allowed importers), ...)."
            )

    plan_text = contents.get("docs/exec-plans/active/plan.md")
    if plan_text is not None:
        if not _MILESTONES_HEADING_RE.search(plan_text):
            issues.append(
                "docs/exec-plans/active/plan.md is missing a '## Milestones' section."
            )
        if not _PROGRESS_LOG_HEADING_RE.search(plan_text):
            issues.append(
                "docs/exec-plans/active/plan.md is missing a '## Progress log' section."
            )

    verification_text = contents.get("docs/verification.md")
    if verification_text is not None:
        if not _has_markdown_table(
            verification_text,
            ("rule", "positive case", "negative case", "command", "expected result"),
        ):
            issues.append(
                "docs/verification.md is missing the verification table "
                "(columns: Rule / contract, Positive case, Negative case, Command, Expected result)."
            )

    return issues


def _is_absolute_path(path_str: str) -> bool:
    cleaned = normalize_slashes(path_str)
    if not cleaned:
        return False
    if os.name == "nt":
        return bool(_WINDOWS_DRIVE_RE.match(cleaned) or cleaned.startswith("//"))
    return cleaned.startswith("/")


def _norm_resolved_path(path: Path) -> str:
    return os.path.normcase(str(path.resolve()))


def _is_path_under_dir(candidate: Path, parent_dir: Path) -> bool:
    norm_candidate = Path(_norm_resolved_path(candidate))
    norm_parent = Path(_norm_resolved_path(parent_dir))
    return norm_candidate != norm_parent and norm_candidate.is_relative_to(norm_parent)


def _validate_id_list(
    data: dict[str, Any], field_name: str, pattern: re.Pattern[str], label: str
) -> list[str]:
    value = data.get(field_name)
    if not isinstance(value, list) or len(value) == 0:
        return [
            f"`planning-handoff-json.{field_name}` must be a non-empty JSON list of {label} strings."
        ]
    invalid = [
        repr(item)
        for item in value
        if not isinstance(item, str) or not pattern.match(item)
    ]
    if invalid:
        return [
            f"`planning-handoff-json.{field_name}` contains invalid {label} entries: {', '.join(invalid)}."
        ]
    return []


def is_start_repo_existing_artifacts_error(
    activated_skills: set[str],
    turn_events: list[dict[str, Any]],
    workspace_root: Path,
    final_message: str,
) -> bool:
    """Allow start-repo when it stops cleanly with an existing-artifacts error directing to plan-feature."""
    if activated_skills != {"start-repo"}:
        return False
    if not final_message.strip():
        return False
    if turn_modified_files(turn_events):
        return False
    any_existing = any((workspace_root / rel).is_file() for rel in PLANNING_ARTIFACTS)
    if not any_existing:
        return False

    lower_msg = final_message.lower()
    if "plan-feature" not in lower_msg:
        return False

    mentions_existing = bool(
        re.search(
            r"\b(already\s+exist(?:s|ing)?|existing\s+planning|exist(?:s|ing)\s+on\s+disk|cannot\s+overwrite|stop(?:ped|ping)?)\b",
            lower_msg,
        )
    )
    mentions_artifact = any(
        Path(rel).name.lower() in lower_msg or rel.lower() in lower_msg
        for rel in PLANNING_ARTIFACTS
    )
    return mentions_existing or mentions_artifact


def validate_handoff_message(
    final_message: str,
    raw_cwd: str,
    resolved_root: Path,
    activated_skills: set[str],
) -> list[str]:
    """Validate that the final user-facing message is non-silent and ends with a valid planning-handoff-json block."""
    if not final_message.strip():
        return [
            "Silent/empty final assistant response detected. Return a visible user-facing Step 6 handoff "
            "ending with a valid fenced ```planning-handoff-json block."
        ]

    trimmed = final_message.rstrip()
    matches = list(_HANDOFF_JSON_BLOCK_RE.finditer(trimmed))
    if not matches:
        return [
            "Final assistant message must end with a fenced ```planning-handoff-json block."
        ]

    last_match = matches[-1]
    if last_match.end() != len(trimmed):
        return [
            "The fenced ```planning-handoff-json block must be at the very end of the final assistant message "
            "(no trailing text after the closing ```)."
        ]

    raw_json = last_match.group(1).strip()
    try:
        parsed = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        return [
            f"Malformed JSON inside ```planning-handoff-json block: {exc.msg} (line {exc.lineno}, column {exc.colno})."
        ]

    if not isinstance(parsed, dict):
        return ["`planning-handoff-json` root value must be a JSON object."]

    issues: list[str] = []

    skill_val = parsed.get("skill")
    if not isinstance(skill_val, str) or skill_val not in activated_skills:
        expected_skills = ", ".join(sorted(activated_skills))
        issues.append(
            f"`planning-handoff-json.skill` must be one of [{expected_skills}], got {skill_val!r}."
        )

    status_val = parsed.get("status")
    if status_val != "designed_not_enforced":
        issues.append(
            f"`planning-handoff-json.status` must equal 'designed_not_enforced', got {status_val!r}."
        )

    artifacts = parsed.get("artifacts")
    if not isinstance(artifacts, dict):
        issues.append(
            "`planning-handoff-json.artifacts` must be a JSON object containing keys: "
            + ", ".join(ARTIFACT_KEY_MAP.keys())
            + "."
        )
    else:
        raw_root = Path(strip_win_extended_prefix(raw_cwd))
        for key, rel_path in ARTIFACT_KEY_MAP.items():
            raw_val = artifacts.get(key)
            expected_path = (resolved_root / rel_path).resolve()
            if not isinstance(raw_val, str) or not raw_val.strip():
                issues.append(
                    f"`planning-handoff-json.artifacts.{key}` is missing; expected full absolute path '{expected_path}'."
                )
                continue
            if not _is_absolute_path(raw_val):
                issues.append(
                    f"`planning-handoff-json.artifacts.{key}` must be a full absolute path (not relative: {raw_val!r}); expected '{expected_path}'."
                )
                continue
            actual_norm = _norm_resolved_path(Path(normalize_slashes(raw_val)))
            expected_norms = {
                _norm_resolved_path(expected_path),
                _norm_resolved_path(raw_root / rel_path),
            }
            if actual_norm not in expected_norms:
                issues.append(
                    f"`planning-handoff-json.artifacts.{key}` resolved to '{raw_val}', expected '{expected_path}'."
                )

        if "feature_plans" in artifacts and artifacts["feature_plans"] is not None:
            feature_plans = artifacts["feature_plans"]
            if not isinstance(feature_plans, list):
                issues.append(
                    "`planning-handoff-json.artifacts.feature_plans` must be a list of full absolute file paths."
                )
            else:
                active_dir = (resolved_root / "docs" / "exec-plans" / "active").resolve()
                for idx, fp in enumerate(feature_plans):
                    if not isinstance(fp, str) or not fp.strip():
                        issues.append(
                            f"`planning-handoff-json.artifacts.feature_plans[{idx}]` must be a non-empty absolute path string."
                        )
                        continue
                    if not _is_absolute_path(fp):
                        issues.append(
                            f"`planning-handoff-json.artifacts.feature_plans[{idx}]` must be a full absolute path (not relative: {fp!r})."
                        )
                        continue
                    fp_path = Path(normalize_slashes(fp)).resolve()
                    if not _is_path_under_dir(fp_path, active_dir):
                        issues.append(
                            f"`planning-handoff-json.artifacts.feature_plans[{idx}]` ('{fp}') must reside under '{active_dir}'."
                        )
                    elif not fp_path.is_file():
                        issues.append(
                            f"`planning-handoff-json.artifacts.feature_plans[{idx}]` ('{fp}') does not exist on disk."
                        )

    issues.extend(_validate_id_list(parsed, "contracts", _CONTRACT_ID_RE, "C-XX"))
    issues.extend(_validate_id_list(parsed, "invariants", _INVARIANT_ID_RE, "A-XX"))
    issues.extend(_validate_id_list(parsed, "milestones", _MILESTONE_ID_RE, "M-XX"))

    return issues


def evaluate_hook(payload: dict[str, Any]) -> dict[str, Any]:
    """Evaluate an agentStop hook payload and return `{}` or a block decision."""
    transcript_path = payload.get("transcriptPath") or payload.get("transcript_path")
    events = load_transcript_events(transcript_path)
    if not events:
        return {}

    turn_events = slice_current_turn(events)
    if count_recent_agent_stop_blocks(turn_events) >= MAX_CONSECUTIVE_BLOCKS:
        return {}

    activated_skills = detect_activated_skills(turn_events)
    if not activated_skills:
        return {}

    raw_cwd = str(payload.get("cwd") or os.getcwd())
    resolved_root = Path(strip_win_extended_prefix(raw_cwd)).resolve()
    latest_attempt_events = slice_latest_attempt(turn_events)
    final_message = extract_final_assistant_message(latest_attempt_events)

    if is_start_repo_existing_artifacts_error(
        activated_skills, turn_events, resolved_root, final_message
    ):
        return {}

    artifact_issues = validate_planning_artifacts(resolved_root)
    handoff_issues = validate_handoff_message(
        final_message, raw_cwd, resolved_root, activated_skills
    )
    all_issues = artifact_issues + handoff_issues

    if not all_issues:
        return {}

    skills_label = ", ".join(sorted(activated_skills))
    bullet_list = "\n".join(f"- {issue}" for issue in all_issues)
    reason = (
        f"Planning end-hook verification failed for {skills_label}. "
        f"Fix the following before completing the turn:\n{bullet_list}"
    )
    if handoff_issues:
        reason = f"{reason}\n\n{EXPECTED_HANDOFF_SCHEMA_HINT}"
    return {"decision": "block", "reason": reason}


def main() -> int:
    try:
        raw_input = sys.stdin.read()
        payload = json.loads(raw_input) if raw_input.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except Exception:
        sys.stdout.write("{}\n")
        return 0

    try:
        result = evaluate_hook(payload)
    except Exception:
        result = {}

    sys.stdout.write(json.dumps(result) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
