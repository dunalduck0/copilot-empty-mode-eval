"""Unit tests for `empty_mode_eval.cli` and `empty_mode_eval.__main__` (`C-06`, `A-05`)."""

from __future__ import annotations

import argparse
import runpy
import subprocess
from pathlib import Path
from typing import Any

import pytest

from empty_mode_eval.cli import DEFAULT_PROMPT, build_parser, main
from empty_mode_eval.config import (
    ENV_AZURE_BASE_URL,
    ENV_AZURE_DEPLOYMENT,
    ENV_CONTEXT_TIER,
    ENV_COPILOT_MODEL,
    ENV_REASONING_EFFORT,
    ENV_TIMEOUT_SECONDS,
    RuntimeConfig,
)
from empty_mode_eval.contracts import (
    ExecutionRequest,
    ExecutionResult,
    ProviderError,
    TokenUsage,
)

SYNTHETIC_URL_MARKER = "https://secret-cli-endpoint.openai.azure.com/openai/v1/"
SYNTHETIC_DEPLOYMENT_MARKER = "secret-cli-deployment-gpt-5.6"
SYNTHETIC_TOKEN_MARKER = "Bearer eyJ-secret-cli-token-marker"


def _set_valid_env(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> dict[str, str]:
    values = {
        ENV_AZURE_BASE_URL: SYNTHETIC_URL_MARKER,
        ENV_AZURE_DEPLOYMENT: SYNTHETIC_DEPLOYMENT_MARKER,
        ENV_COPILOT_MODEL: SYNTHETIC_DEPLOYMENT_MARKER,
        ENV_REASONING_EFFORT: "high",
        ENV_CONTEXT_TIER: "long_context",
        ENV_TIMEOUT_SECONDS: "60.0",
    }
    values.update(overrides)
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    return values


def test_build_parser_exposes_validate_config_compare_and_check_subcommands(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`build_parser()` returns an `ArgumentParser` with `C-06` 3-way subcommands and flags."""
    parser = build_parser()
    assert isinstance(parser, argparse.ArgumentParser)
    assert parser.prog == "empty-mode-eval"
    assert parser.description is not None
    assert "default" in parser.description.lower()
    assert "empty" in parser.description.lower()

    assert DEFAULT_PROMPT.strip()
    assert "pyproject.toml" in DEFAULT_PROMPT
    assert "without modifying" in DEFAULT_PROMPT.lower()

    ns_validate = parser.parse_args(["validate-config"])
    assert ns_validate.command == "validate-config"

    ns_compare_defaults = parser.parse_args(["compare"])
    assert ns_compare_defaults.command == "compare"
    assert ns_compare_defaults.prompt is None
    assert ns_compare_defaults.system_prompt is None
    assert ns_compare_defaults.repetitions == 1
    assert set(vars(ns_compare_defaults)) == {
        "command",
        "prompt",
        "system_prompt",
        "repetitions",
    }

    ns_compare_custom = parser.parse_args(
        [
            "compare",
            "--prompt",
            "Explain recursion in one sentence.",
            "--system-prompt",
            "Be concise.",
            "--repetitions",
            "3",
        ]
    )
    assert ns_compare_custom.command == "compare"
    assert ns_compare_custom.prompt == "Explain recursion in one sentence."
    assert ns_compare_custom.system_prompt == "Be concise."
    assert ns_compare_custom.repetitions == 3

    with pytest.raises(SystemExit) as help_exc:
        parser.parse_args(["compare", "--help"])
    assert help_exc.value.code == 0
    help_output = capsys.readouterr().out
    assert "--prompt" in help_output
    assert "--system-prompt" in help_output
    assert "--repetitions" in help_output
    assert "--live" not in help_output

    ns_check = parser.parse_args(["check"])
    assert ns_check.command == "check"


def test_validate_config_returns_zero_and_redacts_endpoint_and_deployment(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`validate-config` exits `0` on valid config without echoing Azure endpoint or deployment."""
    _set_valid_env(monkeypatch)

    exit_code = main(["validate-config"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "model_parity=verified" in captured.out
    assert "high" in captured.out
    assert "long_context" in captured.out
    assert SYNTHETIC_URL_MARKER not in captured.out
    assert "secret-cli-endpoint" not in captured.out
    assert SYNTHETIC_DEPLOYMENT_MARKER not in captured.out
    assert SYNTHETIC_URL_MARKER not in captured.err
    assert SYNTHETIC_DEPLOYMENT_MARKER not in captured.err


def test_validate_config_returns_nonzero_with_redacted_stderr_on_invalid_config(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`validate-config` returns non-zero and writes redacted error output on invalid config."""
    _set_valid_env(
        monkeypatch,
        **{
            ENV_AZURE_BASE_URL: (
                f"http://user:{SYNTHETIC_TOKEN_MARKER}@secret-cli-endpoint.example.com/"
            ),
        },
    )

    exit_code = main(["validate-config"])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert ENV_AZURE_BASE_URL in captured.err
    assert SYNTHETIC_URL_MARKER not in captured.err
    assert "secret-cli-endpoint" not in captured.err
    assert SYNTHETIC_DEPLOYMENT_MARKER not in captured.err
    assert SYNTHETIC_TOKEN_MARKER not in captured.err
    assert captured.out == ""


@pytest.mark.parametrize(
    ("argv", "expected_flag"),
    [
        (["compare", "--live"], "--live"),
        (["compare", "--live", "--repetitions", "1"], "--live"),
        (["compare", "--unknown-flag"], "--unknown-flag"),
    ],
)
def test_compare_rejects_unrecognized_flags_before_loading_config_or_providers(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    expected_flag: str,
) -> None:
    """`compare` rejects unrecognized flags (including removed `--live`) with exit code `2`."""
    load_called = False
    direct_called = False
    copilot_empty_called = False
    copilot_default_called = False

    def fail_load_config(*args: Any, **kwargs: Any) -> RuntimeConfig:
        nonlocal load_called
        load_called = True
        raise AssertionError("load_config must not be called on unrecognized flags")

    class FailDirectProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            nonlocal direct_called
            direct_called = True

    class FailCopilotEmptyProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            nonlocal copilot_empty_called
            copilot_empty_called = True

    class FailCopilotDefaultProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            nonlocal copilot_default_called
            copilot_default_called = True

    monkeypatch.setattr("empty_mode_eval.cli.load_config", fail_load_config)
    monkeypatch.setattr("empty_mode_eval.cli.DirectResponsesProvider", FailDirectProvider)
    monkeypatch.setattr("empty_mode_eval.cli.CopilotEmptyProvider", FailCopilotEmptyProvider)
    monkeypatch.setattr("empty_mode_eval.cli.CopilotDefaultProvider", FailCopilotDefaultProvider)

    exit_code = main(argv)
    captured = capsys.readouterr()

    assert exit_code == 2
    assert expected_flag in captured.err
    assert not load_called
    assert not direct_called
    assert not copilot_empty_called
    assert not copilot_default_called
    assert captured.out == ""


@pytest.mark.parametrize(
    "argv",
    [
        ["compare", "--repetitions", "0"],
        ["compare", "--repetitions", "-1"],
        ["compare", "--prompt", ""],
        ["compare", "--prompt", "   \t  "],
    ],
)
def test_compare_rejects_non_positive_repetitions_and_blank_prompt_before_invoking_providers(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
) -> None:
    """`compare` rejects `--repetitions < 1` and blank `--prompt` with exit code `2` (`C-06`)."""
    load_called = False
    provider_constructed = False

    def fail_load_config(*args: Any, **kwargs: Any) -> RuntimeConfig:
        nonlocal load_called
        load_called = True
        raise AssertionError("load_config must not be called on invalid compare arguments")

    class FailProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            nonlocal provider_constructed
            provider_constructed = True

    monkeypatch.setattr("empty_mode_eval.cli.load_config", fail_load_config)
    monkeypatch.setattr("empty_mode_eval.cli.DirectResponsesProvider", FailProvider)
    monkeypatch.setattr("empty_mode_eval.cli.CopilotEmptyProvider", FailProvider)
    monkeypatch.setattr("empty_mode_eval.cli.CopilotDefaultProvider", FailProvider)

    exit_code = main(argv)
    captured = capsys.readouterr()

    assert exit_code == 2
    assert captured.err != ""
    assert not load_called
    assert not provider_constructed
    assert captured.out == ""


def test_compare_executes_all_three_providers_and_prints_side_by_side_stdout(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`compare` runs all 3 providers sequentially and prints 3-way stdout (`C-06`)."""
    _set_valid_env(monkeypatch)
    call_order: list[tuple[str, ExecutionRequest]] = []

    class FakeDirectProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            self.config = config

        def execute(self, request: ExecutionRequest) -> ExecutionResult:
            call_order.append(("direct_responses", request))
            return ExecutionResult(
                provider_name="direct_responses",
                model=self.config.azure_deployment,
                response_text="Direct Azure answer for human review.",
                finish_reason="completed",
                usage=TokenUsage(
                    input_tokens=42,
                    output_tokens=18,
                    cached_tokens=None,
                    reasoning_tokens=7,
                ),
                elapsed_ms=123.45,
                tool_calls=(),
            )

    class FakeCopilotEmptyProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            self.config = config

        def execute(self, request: ExecutionRequest) -> ExecutionResult:
            call_order.append(("copilot_empty", request))
            return ExecutionResult(
                provider_name="copilot_empty",
                model=self.config.copilot_model,
                response_text="Copilot empty-mode answer for human review.",
                finish_reason=None,
                usage=TokenUsage(
                    input_tokens=40,
                    output_tokens=16,
                    cached_tokens=12,
                    reasoning_tokens=None,
                ),
                elapsed_ms=98.76,
                tool_calls=(),
            )

    class FakeCopilotDefaultProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            self.config = config

        def execute(self, request: ExecutionRequest) -> ExecutionResult:
            call_order.append(("copilot_default", request))
            return ExecutionResult(
                provider_name="copilot_default",
                model=self.config.copilot_model,
                response_text="Copilot default-mode answer using workspace tools.",
                finish_reason="stop",
                usage=TokenUsage(
                    input_tokens=1850,
                    output_tokens=64,
                    cached_tokens=512,
                    reasoning_tokens=11,
                ),
                elapsed_ms=456.78,
                tool_calls=("view", "grep"),
            )

    monkeypatch.setattr("empty_mode_eval.cli.DirectResponsesProvider", FakeDirectProvider)
    monkeypatch.setattr("empty_mode_eval.cli.CopilotEmptyProvider", FakeCopilotEmptyProvider)
    monkeypatch.setattr("empty_mode_eval.cli.CopilotDefaultProvider", FakeCopilotDefaultProvider)

    exit_code = main(
        [
            "compare",
            "--repetitions",
            "2",
            "--system-prompt",
            "Answer directly.",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert len(call_order) == 6
    assert [provider for provider, _ in call_order] == [
        "direct_responses",
        "copilot_empty",
        "copilot_default",
        "direct_responses",
        "copilot_empty",
        "copilot_default",
    ]
    for _, req in call_order:
        assert req.prompt == DEFAULT_PROMPT
        assert req.system_prompt == "Answer directly."
        assert req.reasoning_effort == "high"
        assert req.context_tier == "long_context"

    stdout = captured.out
    assert "Repetition 1/2" in stdout
    assert "Repetition 2/2" in stdout
    assert "direct_responses" in stdout
    assert "copilot_empty" in stdout
    assert "copilot_default" in stdout
    assert "Direct Azure answer for human review." in stdout
    assert "Copilot empty-mode answer for human review." in stdout
    assert "Copilot default-mode answer using workspace tools." in stdout
    assert "123.45" in stdout
    assert "98.76" in stdout
    assert "456.78" in stdout
    assert "tool_calls" in stdout
    assert "0 (none)" in stdout
    assert "2 (view, grep)" in stdout
    assert "input_tokens" in stdout
    assert "output_tokens" in stdout
    assert "cached_tokens" in stdout
    assert "reasoning_tokens" in stdout
    assert "42" in stdout
    assert "18" in stdout
    assert "7" in stdout
    assert "40" in stdout
    assert "16" in stdout
    assert "12" in stdout
    assert "1850" in stdout
    assert "64" in stdout
    assert "512" in stdout
    assert "11" in stdout
    assert "null" in stdout
    assert SYNTHETIC_URL_MARKER not in stdout
    assert "secret-cli-endpoint" not in stdout
    assert SYNTHETIC_DEPLOYMENT_MARKER not in stdout


def test_compare_preserves_public_urls_in_responses_while_redacting_secrets(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Response bodies keep public URLs/JSON intact while redacting secrets across all 3 arms."""
    _set_valid_env(monkeypatch)
    json_answer = '{"url":"https://docs.python.org/3/","ok":true}'
    mixed_empty_answer = (
        f"Docs: https://example.org/guide?ref=1 "
        f"secret={SYNTHETIC_URL_MARKER} deploy={SYNTHETIC_DEPLOYMENT_MARKER} "
        f"auth={SYNTHETIC_TOKEN_MARKER}"
    )
    mixed_default_answer = (
        f"Repo docs: https://packaging.python.org/en/latest/ "
        f"secret={SYNTHETIC_URL_MARKER} deploy={SYNTHETIC_DEPLOYMENT_MARKER} "
        f"auth={SYNTHETIC_TOKEN_MARKER}"
    )

    class FakeDirectProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            self.config = config

        def execute(self, request: ExecutionRequest) -> ExecutionResult:
            return ExecutionResult(
                provider_name="direct_responses",
                model=self.config.azure_deployment,
                response_text=json_answer,
                finish_reason="completed",
                usage=TokenUsage(input_tokens=10, output_tokens=12),
                elapsed_ms=50.0,
                tool_calls=(),
            )

    class FakeCopilotEmptyProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            self.config = config

        def execute(self, request: ExecutionRequest) -> ExecutionResult:
            return ExecutionResult(
                provider_name="copilot_empty",
                model=self.config.copilot_model,
                response_text=mixed_empty_answer,
                finish_reason="stop",
                usage=TokenUsage(input_tokens=12, output_tokens=14),
                elapsed_ms=45.0,
                tool_calls=(),
            )

    class FakeCopilotDefaultProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            self.config = config

        def execute(self, request: ExecutionRequest) -> ExecutionResult:
            return ExecutionResult(
                provider_name="copilot_default",
                model=self.config.copilot_model,
                response_text=mixed_default_answer,
                finish_reason="stop",
                usage=TokenUsage(input_tokens=200, output_tokens=24),
                elapsed_ms=110.0,
                tool_calls=("view",),
            )

    monkeypatch.setattr("empty_mode_eval.cli.DirectResponsesProvider", FakeDirectProvider)
    monkeypatch.setattr("empty_mode_eval.cli.CopilotEmptyProvider", FakeCopilotEmptyProvider)
    monkeypatch.setattr("empty_mode_eval.cli.CopilotDefaultProvider", FakeCopilotDefaultProvider)

    exit_code = main(["compare", "--prompt", "Return docs URL JSON"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert json_answer in captured.out
    assert "https://example.org/guide?ref=1" in captured.out
    assert "https://packaging.python.org/en/latest/" in captured.out
    assert "1 (view)" in captured.out
    assert SYNTHETIC_URL_MARKER not in captured.out
    assert "secret-cli-endpoint" not in captured.out
    assert SYNTHETIC_DEPLOYMENT_MARKER not in captured.out
    assert SYNTHETIC_TOKEN_MARKER not in captured.out
    assert "eyJ-secret-cli-token-marker" not in captured.out


def test_compare_handles_configuration_error_with_redacted_stderr(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`compare` returns `1` with redacted stderr when configuration parity fails."""
    _set_valid_env(
        monkeypatch,
        **{ENV_COPILOT_MODEL: "mismatched-copilot-model"},
    )
    provider_constructed = False

    class FailProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            nonlocal provider_constructed
            provider_constructed = True

    monkeypatch.setattr("empty_mode_eval.cli.DirectResponsesProvider", FailProvider)
    monkeypatch.setattr("empty_mode_eval.cli.CopilotEmptyProvider", FailProvider)
    monkeypatch.setattr("empty_mode_eval.cli.CopilotDefaultProvider", FailProvider)

    exit_code = main(["compare", "--prompt", "Hello world"])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert not provider_constructed
    assert captured.out == ""
    assert ENV_AZURE_DEPLOYMENT in captured.err
    assert ENV_COPILOT_MODEL in captured.err
    assert SYNTHETIC_URL_MARKER not in captured.err
    assert "secret-cli-endpoint" not in captured.err
    assert SYNTHETIC_DEPLOYMENT_MARKER not in captured.err
    assert "mismatched-copilot-model" not in captured.err


@pytest.mark.parametrize(
    "failing_provider_attr",
    [
        "DirectResponsesProvider",
        "CopilotEmptyProvider",
        "CopilotDefaultProvider",
    ],
)
def test_compare_handles_provider_errors_from_any_arm_with_redacted_stderr(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failing_provider_attr: str,
) -> None:
    """`compare` returns `1` and redacts sensitive markers on `ProviderError` (`A-05`)."""
    _set_valid_env(monkeypatch)

    class OkProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            self.config = config

        def execute(self, request: ExecutionRequest) -> ExecutionResult:
            return ExecutionResult(
                provider_name="ok_provider",
                model=self.config.copilot_model,
                response_text="ok",
                finish_reason="stop",
                usage=TokenUsage(input_tokens=1, output_tokens=1),
                elapsed_ms=10.0,
                tool_calls=(),
            )

    class FailingProvider:
        def __init__(self, config: RuntimeConfig) -> None:
            self.config = config

        def execute(self, request: ExecutionRequest) -> ExecutionResult:
            raise ProviderError(
                f"Simulated failure from {failing_provider_attr} against "
                f"{SYNTHETIC_URL_MARKER} deployment {SYNTHETIC_DEPLOYMENT_MARKER} "
                f"with {SYNTHETIC_TOKEN_MARKER}"
            )

    for attr in ("DirectResponsesProvider", "CopilotEmptyProvider", "CopilotDefaultProvider"):
        provider_cls: type[Any] = FailingProvider if attr == failing_provider_attr else OkProvider
        monkeypatch.setattr(f"empty_mode_eval.cli.{attr}", provider_cls)

    exit_code = main(["compare", "--prompt", "Hello world"])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert captured.out == ""
    assert f"Simulated failure from {failing_provider_attr}" in captured.err
    assert SYNTHETIC_URL_MARKER not in captured.err
    assert "secret-cli-endpoint" not in captured.err
    assert SYNTHETIC_DEPLOYMENT_MARKER not in captured.err
    assert SYNTHETIC_TOKEN_MARKER not in captured.err
    assert "eyJ-secret-cli-token-marker" not in captured.err


def test_check_subcommand_runs_verification_suite_and_propagates_failure_exit_code(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`check` runs all offline verification commands and propagates failure status (`C-06`)."""
    executed_commands: list[list[str]] = []

    def fake_run(cmd: list[str], *args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        executed_commands.append(list(cmd))
        return subprocess.CompletedProcess(args=cmd, returncode=0)

    monkeypatch.setattr("empty_mode_eval.cli.subprocess.run", fake_run)

    exit_code = main(["check"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert len(executed_commands) == 7

    joined_commands = [" ".join(cmd) for cmd in executed_commands]
    assert any("ruff format --check ." in cmd for cmd in joined_commands)
    assert any("ruff check ." in cmd for cmd in joined_commands)
    assert any("pyright" in cmd for cmd in joined_commands)
    assert any("tools/architecture_lint.py" in cmd for cmd in joined_commands)
    assert any("pytest tests/unit -q" in cmd for cmd in joined_commands)
    assert any("pytest tests/architecture -q" in cmd for cmd in joined_commands)
    assert any(cmd.endswith("uv build") or cmd == "uv build" for cmd in joined_commands)

    executed_commands.clear()

    def failing_run(cmd: list[str], *args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        executed_commands.append(list(cmd))
        if len(executed_commands) == 3:
            return subprocess.CompletedProcess(args=cmd, returncode=4)
        return subprocess.CompletedProcess(args=cmd, returncode=0)

    monkeypatch.setattr("empty_mode_eval.cli.subprocess.run", failing_run)

    fail_code = main(["check"])
    fail_captured = capsys.readouterr()
    assert fail_code == 4
    assert len(executed_commands) == 3
    assert fail_captured.err != ""


def test_python_m_empty_mode_eval_entrypoint_delegates_to_cli_main(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`src/empty_mode_eval/__main__.py` invokes `cli.main()` and raises `SystemExit` (`C-06`)."""

    def fake_main(argv: list[str] | None = None) -> int:
        return 0

    monkeypatch.setattr("empty_mode_eval.cli.main", fake_main)
    main_file = Path(__file__).resolve().parents[2] / "src" / "empty_mode_eval" / "__main__.py"

    with pytest.raises(SystemExit) as exc_info:
        runpy.run_path(str(main_file), run_name="__main__")

    assert exc_info.value.code == 0
