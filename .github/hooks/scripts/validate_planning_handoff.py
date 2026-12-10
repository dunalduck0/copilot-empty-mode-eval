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

PLANNING_ARTIFACTS: tuple[str, ...] = (
    "AGENTS.md",
    "ARCHITECTURE.md",
    "docs/design-docs/design.md",
    "docs/exec-plans/active/plan.md",
    "docs/verification.md",
)

SKILL_FILE_MAP: dict[str, str] = {
    ".github/skills/start-repo/skill.md": "start-repo",
    ".github/skills/plan-feature/skill.md": "plan-feature",
}

READ_TOOL_NAMES: frozenset[str] = frozenset(
    {"view", "read", "read_file", "get_file_contents"}
)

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
_DESIGNED_NOT_ENFORCED_RE = re.compile(
    r"designed[\s,*_—–:\-\(]+not(?:\s+yet)?\s+enforced", re.IGNORECASE
)
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:/")
_SLASH_SKILL_RE = re.compile(r"^/(start-repo|plan-feature)(?:\s|$)")
_SKILL_CONTEXT_RE = re.compile(
    r"<skill-context[^>]*\b(?:name|skill)=[\"'](start-repo|plan-feature)[\"']"
    r"|<skill-context[^>]*>[\s\S]{0,300}\.github/skills/(start-repo|plan-feature)/SKILL\.md",
    re.IGNORECASE,
)
_ARTIFACT_BASENAME_RE = re.compile(
    r"\b(?:AGENTS|ARCHITECTURE|design|plan|verification)\.md\b",
    re.IGNORECASE,
)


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
    if lower_tool in READ_TOOL_NAMES:
        for key in ("path", "file_path", "filePath", "target"):
            matched = _skill_from_path(args.get(key))
            if matched is not None:
                return matched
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


def slice_current_turn(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return events from the latest user message through the end of the transcript."""
    last_user_idx = -1
    for idx, event in enumerate(events):
        if _is_user_message_event(event):
            last_user_idx = idx
    if last_user_idx == -1:
        return list(events)
    return events[last_user_idx:]


def count_recent_agent_stop_blocks(events: list[dict[str, Any]]) -> int:
    """Count trailing consecutive agentStop block decisions as a fallback loop guard."""
    blocks = 0
    for event in reversed(events):
        if event.get("type") != "hook.end":
            continue
        data = event.get("data")
        if not isinstance(data, dict):
            continue
        hook_type = str(data.get("hookType") or data.get("hook_type") or "")
        if hook_type.lower() not in {"agentstop", "stop"}:
            continue
        output = data.get("output")
        if isinstance(output, str):
            try:
                output = json.loads(output)
            except json.JSONDecodeError:
                output = None
        if isinstance(output, dict) and output.get("decision") == "block":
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
            for key in ("path", "skillPath"):
                matched = _skill_from_path(data.get(key) or event.get(key))
                if matched is not None:
                    activated.add(matched)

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
                    skill_name = (ctx_match.group(1) or ctx_match.group(2) or "").lower()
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


def _candidate_root_strings(raw_cwd: str, resolved_root: Path) -> list[str]:
    roots: list[str] = []
    for candidate in (normalize_slashes(raw_cwd).rstrip("/"), normalize_slashes(str(resolved_root)).rstrip("/")):
        if candidate and candidate not in roots:
            roots.append(candidate)
    return roots


def _normalize_text_for_path_search(text: str) -> str:
    # Convert escaped double backslashes and single backslashes to forward slashes.
    return re.sub(r"\\+", "/", text)


def _path_present_in_text(normalized_text: str, full_posix_path: str) -> bool:
    escaped = re.escape(full_posix_path)
    if _WINDOWS_DRIVE_RE.match(full_posix_path):
        pattern = rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_/-]|\.[A-Za-z0-9_-])"
        flags = re.IGNORECASE
    else:
        pattern = rf"(?:(?<=file://)|(?<![A-Za-z0-9_./-])){escaped}(?![A-Za-z0-9_/-]|\.[A-Za-z0-9_-])"
        flags = 0
    return re.search(pattern, normalized_text, flags) is not None


def _strip_artifact_paths(text: str, root_candidates: list[str]) -> str:
    """Remove artifact file paths so filenames alone do not satisfy section checks."""
    cleaned = _normalize_text_for_path_search(text)
    for rel_path in PLANNING_ARTIFACTS:
        for root in root_candidates:
            full_path = f"{root}/{rel_path}"
            flags = re.IGNORECASE if _WINDOWS_DRIVE_RE.match(full_path) else 0
            cleaned = re.sub(re.escape(full_path), " ", cleaned, flags=flags)
        cleaned = re.sub(re.escape(rel_path), " ", cleaned, flags=re.IGNORECASE)
    cleaned = _ARTIFACT_BASENAME_RE.sub(" ", cleaned)
    return cleaned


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
    final_message: str, raw_cwd: str, resolved_root: Path
) -> list[str]:
    """Validate that the final user-facing message is non-silent and includes all Step 6 items."""
    if not final_message.strip():
        expected_paths = ", ".join(str(resolved_root / rel) for rel in PLANNING_ARTIFACTS)
        return [
            "Silent/empty final assistant response detected. Return a visible user-facing Step 6 handoff "
            f"listing the full absolute paths to all 5 planning artifacts ({expected_paths}), "
            "architecture/contract summary, ordered milestones/dependencies, planned verification commands, "
            "and an explicit 'designed, not enforced' status."
        ]

    issues: list[str] = []
    root_candidates = _candidate_root_strings(raw_cwd, resolved_root)
    normalized_text = _normalize_text_for_path_search(final_message)

    missing_full_paths: list[str] = []
    for rel_path in PLANNING_ARTIFACTS:
        found = any(
            _path_present_in_text(normalized_text, f"{root}/{rel_path}")
            for root in root_candidates
        )
        if not found:
            missing_full_paths.append(str(resolved_root / rel_path))

    if missing_full_paths:
        issues.append(
            "Final handoff must list the full absolute file paths on disk (not relative paths only) "
            f"for all 5 planning artifacts; missing: {', '.join(missing_full_paths)}."
        )

    narrative = _strip_artifact_paths(final_message, root_candidates)

    has_arch_summary = bool(
        re.search(r"\b[AC]-\d{2}\b", narrative)
        or (
            re.search(r"\b(architecture|components?)\b", narrative, re.IGNORECASE)
            and re.search(r"\b(contracts?|invariants?|boundaries)\b", narrative, re.IGNORECASE)
        )
    )
    if not has_arch_summary:
        issues.append(
            "Final handoff is missing an architecture and component contract/invariant summary (e.g., C-XX / A-XX)."
        )

    milestone_ids = set(re.findall(r"\bM-\d{2}\b", narrative))
    has_milestones_word = bool(re.search(r"\bmilestones?\b", narrative, re.IGNORECASE))
    has_ordering_signal = bool(
        len(milestone_ids) >= 2
        or re.search(
            r"\b(depend(?:s|enc(?:y|ies))?|order(?:ed|ing)?|serial(?:ly)?|first|before|after)\b|->|→",
            narrative,
            re.IGNORECASE,
        )
    )
    if not ((milestone_ids or has_milestones_word) and has_ordering_signal):
        issues.append(
            "Final handoff is missing ordered milestones (M-0X) and their dependencies."
        )

    has_verification_word = bool(re.search(r"\bverif(?:y|ication)\b", narrative, re.IGNORECASE))
    has_command_signal = bool(
        re.search(
            r"\b(commands?|negative\s+cases?|pytest|ruff|pyright|lint(?:er)?|uv\s+run|npm|cargo|go\s+test|unittest)\b|`[^`\n]+`",
            narrative,
            re.IGNORECASE,
        )
    )
    if not (has_verification_word and has_command_signal):
        issues.append(
            "Final handoff is missing planned verification commands / negative cases."
        )

    if not _DESIGNED_NOT_ENFORCED_RE.search(narrative):
        issues.append(
            "Final handoff must state plainly that the architecture/rules are 'designed, not enforced' "
            "until the planned lint/structural tests are implemented, run, and included in the repository gate."
        )

    return issues


def evaluate_hook(payload: dict[str, Any]) -> dict[str, Any]:
    """Evaluate an agentStop hook payload and return `{}` or a block decision."""
    if payload.get("stop_hook_active") is True or payload.get("stopHookActive") is True:
        return {}

    transcript_path = payload.get("transcriptPath") or payload.get("transcript_path")
    events = load_transcript_events(transcript_path)
    if not events:
        return {}

    if count_recent_agent_stop_blocks(events) >= MAX_CONSECUTIVE_BLOCKS:
        return {}

    turn_events = slice_current_turn(events)
    activated_skills = detect_activated_skills(turn_events)
    if not activated_skills:
        return {}

    raw_cwd = str(payload.get("cwd") or os.getcwd())
    resolved_root = Path(strip_win_extended_prefix(raw_cwd)).resolve()
    final_message = extract_final_assistant_message(turn_events)

    if is_start_repo_existing_artifacts_error(
        activated_skills, turn_events, resolved_root, final_message
    ):
        return {}

    artifact_issues = validate_planning_artifacts(resolved_root)
    handoff_issues = validate_handoff_message(final_message, raw_cwd, resolved_root)
    all_issues = artifact_issues + handoff_issues

    if not all_issues:
        return {}

    skills_label = ", ".join(sorted(activated_skills))
    bullet_list = "\n".join(f"- {issue}" for issue in all_issues)
    reason = (
        f"Planning end-hook verification failed for {skills_label}. "
        f"Fix the following before completing the turn:\n{bullet_list}"
    )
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
