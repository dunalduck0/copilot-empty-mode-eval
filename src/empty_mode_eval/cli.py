"""CLI composition root, side-by-side comparison printer, and verification runner (`C-05`)."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Sequence
from typing import Final
from urllib.parse import urlsplit

from empty_mode_eval.config import ConfigurationError, RuntimeConfig, load_config
from empty_mode_eval.contracts import (
    ExecutionRequest,
    ExecutionResult,
    ProviderError,
)
from empty_mode_eval.providers.copilot_empty import CopilotEmptyProvider
from empty_mode_eval.providers.direct_responses import DirectResponsesProvider

DEFAULT_PROMPT: Final[str] = (
    "Explain in two sentences why deterministic single-round evaluations "
    "simplify model parity testing."
)

_URL_PATTERN: Final[re.Pattern[str]] = re.compile(r"https?://\S+", re.IGNORECASE)
_BEARER_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"Bearer\s+[A-Za-z0-9._\-+/=]+",
    re.IGNORECASE,
)


def _format_optional_value(value: int | str | None) -> str:
    if value is None:
        return "null"
    return str(value)


def _redact_configured_secrets(text: str, config: RuntimeConfig | None = None) -> str:
    redacted = text
    if config is not None:
        if config.azure_base_url:
            redacted = redacted.replace(config.azure_base_url, "[REDACTED_AZURE_BASE_URL]")
            try:
                host = urlsplit(config.azure_base_url).hostname
            except ValueError:
                host = None
            if host:
                redacted = redacted.replace(host, "[REDACTED_AZURE_HOST]")
        if config.azure_deployment:
            redacted = redacted.replace(config.azure_deployment, "[REDACTED_AZURE_DEPLOYMENT]")
        if config.copilot_model:
            redacted = redacted.replace(config.copilot_model, "[REDACTED_MODEL]")

    redacted = _BEARER_PATTERN.sub("Bearer [REDACTED_TOKEN]", redacted)
    return redacted


def _redact_response_text(text: str, config: RuntimeConfig) -> str:
    """Redact configured endpoint/deployment/token secrets while preserving public URLs."""
    return _redact_configured_secrets(text, config)


def _redact_sensitive_text(text: str, config: RuntimeConfig | None = None) -> str:
    """Redact configured secrets and arbitrary URLs from diagnostic and error messages."""
    redacted = _redact_configured_secrets(text, config)
    return _URL_PATTERN.sub("[REDACTED_URL]", redacted)


def _render_repetition_report(
    repetition_index: int,
    total_repetitions: int,
    config: RuntimeConfig,
    direct_result: ExecutionResult,
    copilot_result: ExecutionResult,
) -> str:
    rows: tuple[tuple[str, str, str], ...] = (
        ("provider_name", direct_result.provider_name, copilot_result.provider_name),
        ("elapsed_ms", f"{direct_result.elapsed_ms:.2f}", f"{copilot_result.elapsed_ms:.2f}"),
        (
            "finish_reason",
            _format_optional_value(direct_result.finish_reason),
            _format_optional_value(copilot_result.finish_reason),
        ),
        (
            "input_tokens",
            _format_optional_value(direct_result.usage.input_tokens),
            _format_optional_value(copilot_result.usage.input_tokens),
        ),
        (
            "output_tokens",
            _format_optional_value(direct_result.usage.output_tokens),
            _format_optional_value(copilot_result.usage.output_tokens),
        ),
        (
            "cached_tokens",
            _format_optional_value(direct_result.usage.cached_tokens),
            _format_optional_value(copilot_result.usage.cached_tokens),
        ),
        (
            "reasoning_tokens",
            _format_optional_value(direct_result.usage.reasoning_tokens),
            _format_optional_value(copilot_result.usage.reasoning_tokens),
        ),
    )

    col0_width = max(len("field"), *(len(row[0]) for row in rows))
    col1_width = max(len(direct_result.provider_name), *(len(row[1]) for row in rows))
    col2_width = max(len(copilot_result.provider_name), *(len(row[2]) for row in rows))

    header_line = (
        f"=== Repetition {repetition_index}/{total_repetitions} "
        f"(reasoning_effort={config.reasoning_effort}, "
        f"context_tier={config.context_tier}, "
        f"model_parity=verified) ==="
    )
    table_header = (
        f"{'field':<{col0_width}} | "
        f"{direct_result.provider_name:<{col1_width}} | "
        f"{copilot_result.provider_name:<{col2_width}}"
    )
    divider = f"{'-' * col0_width}-+-{'-' * col1_width}-+-{'-' * col2_width}"
    formatted_rows = [
        f"{metric:<{col0_width}} | {left:<{col1_width}} | {right:<{col2_width}}"
        for metric, left, right in rows
    ]

    direct_text = _redact_response_text(direct_result.response_text, config)
    copilot_text = _redact_response_text(copilot_result.response_text, config)

    lines = [
        header_line,
        table_header,
        divider,
        *formatted_rows,
        "",
        f"[{direct_result.provider_name} response_text]",
        direct_text,
        "",
        f"[{copilot_result.provider_name} response_text]",
        copilot_text,
    ]
    return "\n".join(lines)


def _verification_commands() -> tuple[list[str], ...]:
    python_exe = sys.executable
    return (
        [python_exe, "-m", "ruff", "format", "--check", "."],
        [python_exe, "-m", "ruff", "check", "."],
        [python_exe, "-m", "pyright"],
        [python_exe, "tools/architecture_lint.py"],
        [python_exe, "-m", "pytest", "tests/unit", "-q"],
        [python_exe, "-m", "pytest", "tests/architecture", "-q"],
        ["uv", "build"],
    )


def _run_validate_config() -> int:
    try:
        config = load_config()
    except ConfigurationError as exc:
        print(f"Configuration error: {_redact_sensitive_text(str(exc))}", file=sys.stderr)
        return 1

    print(
        "Configuration valid "
        f"(model_parity=verified, reasoning_effort={config.reasoning_effort}, "
        f"context_tier={config.context_tier}, timeout_seconds={config.timeout_seconds})."
    )
    return 0


def _run_compare(args: argparse.Namespace) -> int:
    if not bool(args.live):
        print(
            "Error: 'empty-mode-eval compare' requires '--live' before invoking live providers.",
            file=sys.stderr,
        )
        return 2

    repetitions: int = int(args.repetitions)
    if repetitions < 1:
        print("Error: '--repetitions' must be an integer >= 1.", file=sys.stderr)
        return 2

    raw_prompt: str | None = args.prompt
    if raw_prompt is not None and not raw_prompt.strip():
        print("Error: '--prompt' must be a non-blank string.", file=sys.stderr)
        return 2

    resolved_prompt = raw_prompt if raw_prompt is not None else DEFAULT_PROMPT
    system_prompt: str | None = args.system_prompt

    config: RuntimeConfig | None = None
    try:
        config = load_config()
        request = ExecutionRequest(
            prompt=resolved_prompt,
            system_prompt=system_prompt,
            reasoning_effort=config.reasoning_effort,
            context_tier=config.context_tier,
        )
        direct_provider = DirectResponsesProvider(config)
        copilot_provider = CopilotEmptyProvider(config)

        reports: list[str] = []
        for repetition_index in range(1, repetitions + 1):
            direct_result = direct_provider.execute(request)
            copilot_result = copilot_provider.execute(request)
            reports.append(
                _render_repetition_report(
                    repetition_index=repetition_index,
                    total_repetitions=repetitions,
                    config=config,
                    direct_result=direct_result,
                    copilot_result=copilot_result,
                )
            )
    except (ConfigurationError, ProviderError, ValueError) as exc:
        print(f"Error: {_redact_sensitive_text(str(exc), config)}", file=sys.stderr)
        return 1

    print("\n\n".join(reports))
    return 0


def _run_check() -> int:
    for command in _verification_commands():
        completed = subprocess.run(command, check=False)
        if completed.returncode != 0:
            joined = " ".join(command)
            print(
                f"Check failed (exit code {completed.returncode}): {joined}",
                file=sys.stderr,
            )
            return int(completed.returncode)

    print("All repository verification checks passed.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the `empty-mode-eval` CLI argument parser (`C-05`)."""
    parser = argparse.ArgumentParser(
        prog="empty-mode-eval",
        description=(
            "Compare 1-round Direct Azure OpenAI Responses API calls against "
            "Microsoft Copilot SDK mode='empty' on Copilot's built-in endpoint."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser(
        "validate-config",
        help="Validate environment variables and parity constraints without network calls.",
    )

    compare_parser = subparsers.add_parser(
        "compare",
        help="Run 1-round comparison across Direct Azure Responses and Copilot empty mode.",
    )
    compare_parser.add_argument(
        "--prompt",
        type=str,
        default=None,
        help="1-round user prompt text (defaults to deterministic built-in prompt).",
    )
    compare_parser.add_argument(
        "--system-prompt",
        dest="system_prompt",
        type=str,
        default=None,
        help="Optional system prompt passed to both providers.",
    )
    compare_parser.add_argument(
        "--repetitions",
        type=int,
        default=1,
        help="Number of sequential 1-round repetitions to execute (>= 1).",
    )
    compare_parser.add_argument(
        "--live",
        action="store_true",
        default=False,
        help="Explicitly authorize live Azure and Copilot SDK requests.",
    )

    subparsers.add_parser(
        "check",
        help="Run offline repository verification checks.",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the `empty-mode-eval` CLI and return an exit status code (`C-05`)."""
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        if exc.code is None or exc.code == 0:
            return 0
        return int(exc.code) if isinstance(exc.code, int) else 2

    if args.command == "validate-config":
        return _run_validate_config()
    if args.command == "compare":
        return _run_compare(args)
    if args.command == "check":
        return _run_check()

    print(f"Error: Unknown command '{args.command}'.", file=sys.stderr)
    return 2


__all__ = [
    "DEFAULT_PROMPT",
    "build_parser",
    "main",
]
