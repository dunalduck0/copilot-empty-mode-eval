"""Unit tests for `empty_mode_eval.config` (`C-02`, `A-03`, `A-05`)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from empty_mode_eval.config import (
    DEFAULT_TIMEOUT_SECONDS,
    ENV_AZURE_BASE_URL,
    ENV_AZURE_DEPLOYMENT,
    ENV_CONTEXT_TIER,
    ENV_COPILOT_MODEL,
    ENV_REASONING_EFFORT,
    ENV_TIMEOUT_SECONDS,
    ConfigurationError,
    RuntimeConfig,
    load_config,
)
from empty_mode_eval.contracts import CONTEXT_TIER_VALUES, REASONING_EFFORT_VALUES

SYNTHETIC_URL_MARKER = "https://secret-endpoint-marker.openai.azure.com/openai/v1/"
SYNTHETIC_DEPLOYMENT_MARKER = "secret-deployment-marker-gpt-5.6"


def _valid_env(**overrides: str) -> dict[str, str]:
    base = {
        ENV_AZURE_BASE_URL: SYNTHETIC_URL_MARKER,
        ENV_AZURE_DEPLOYMENT: "gpt-5.6-luna",
        ENV_COPILOT_MODEL: "gpt-5.6-luna",
        ENV_REASONING_EFFORT: "high",
        ENV_CONTEXT_TIER: "long_context",
        ENV_TIMEOUT_SECONDS: "45.5",
    }
    base.update(overrides)
    return base


def test_load_config_valid_environment_parses_and_freezes_runtime_config() -> None:
    """Complete valid environment map parses into frozen `RuntimeConfig` (`C-02`, `A-03`)."""
    env = _valid_env()
    config = load_config(env)

    assert isinstance(config, RuntimeConfig)
    assert config.azure_base_url == SYNTHETIC_URL_MARKER
    assert config.azure_deployment == "gpt-5.6-luna"
    assert config.copilot_model == "gpt-5.6-luna"
    assert config.reasoning_effort == "high"
    assert config.context_tier == "long_context"
    assert config.timeout_seconds == 45.5

    with pytest.raises(FrozenInstanceError):
        config.timeout_seconds = 10.0  # type: ignore[misc]


def test_load_config_uses_default_timeout_when_omitted() -> None:
    """`EMPTY_MODE_EVAL_TIMEOUT_SECONDS` defaults to `120.0` when omitted (`C-02`)."""
    env = _valid_env()
    del env[ENV_TIMEOUT_SECONDS]

    config = load_config(env)
    assert config.timeout_seconds == DEFAULT_TIMEOUT_SECONDS == 120.0


def test_runtime_config_repr_and_str_redact_azure_endpoint_and_deployment() -> None:
    """`repr(RuntimeConfig)` omits endpoint, deployment, and `copilot_model` (`C-02`, `A-05`)."""
    env = _valid_env(
        **{
            ENV_AZURE_DEPLOYMENT: SYNTHETIC_DEPLOYMENT_MARKER,
            ENV_COPILOT_MODEL: SYNTHETIC_DEPLOYMENT_MARKER,
        }
    )
    config = load_config(env)

    rendered_repr = repr(config)
    rendered_str = str(config)

    for rendered in (rendered_repr, rendered_str):
        assert SYNTHETIC_URL_MARKER not in rendered
        assert "secret-endpoint-marker" not in rendered
        assert SYNTHETIC_DEPLOYMENT_MARKER not in rendered
        assert "azure_base_url" not in rendered
        assert "azure_deployment" not in rendered
        assert "copilot_model" not in rendered


@pytest.mark.parametrize(
    "missing_var",
    [
        ENV_AZURE_BASE_URL,
        ENV_AZURE_DEPLOYMENT,
        ENV_COPILOT_MODEL,
        ENV_REASONING_EFFORT,
        ENV_CONTEXT_TIER,
    ],
)
def test_load_config_missing_or_blank_required_variable_raises_redacted_error(
    missing_var: str,
) -> None:
    """Missing/blank required vars raise `ConfigurationError` naming only the var (`C-02`)."""
    env_missing = _valid_env()
    del env_missing[missing_var]

    with pytest.raises(ConfigurationError) as exc_info_missing:
        load_config(env_missing)
    msg_missing = str(exc_info_missing.value)
    assert missing_var in msg_missing
    assert SYNTHETIC_URL_MARKER not in msg_missing

    env_blank = _valid_env(**{missing_var: "   "})
    with pytest.raises(ConfigurationError) as exc_info_blank:
        load_config(env_blank)
    msg_blank = str(exc_info_blank.value)
    assert missing_var in msg_blank
    assert SYNTHETIC_URL_MARKER not in msg_blank


@pytest.mark.parametrize(
    "invalid_url",
    [
        "http://secret-endpoint-marker.openai.azure.com/openai/v1/",
        "ftp://secret-endpoint-marker.openai.azure.com/",
        "https:///path-without-host",
        "https://user:super-secret-pass@secret-endpoint-marker.openai.azure.com/",
        "https://token-marker@secret-endpoint-marker.openai.azure.com/",
        "https://secret-endpoint-marker.openai.azure.com/openai?api-key=secret-query-marker",
        "https://secret-endpoint-marker.openai.azure.com/openai#secret-fragment-marker",
        "not-a-url-secret-marker",
        "https://secret-endpoint-marker.openai.azure.com:notaport/",
        "https://secret-endpoint-marker.openai.azure.com/path with spaces",
    ],
)
def test_load_config_rejects_invalid_azure_base_url_without_echoing_value(
    invalid_url: str,
) -> None:
    """Non-HTTPS or credential/query/fragment URLs fail without leaking the URL (`C-02`, `A-05`)."""
    env = _valid_env(**{ENV_AZURE_BASE_URL: invalid_url})
    with pytest.raises(ConfigurationError) as exc_info:
        load_config(env)

    error_text = str(exc_info.value)
    assert ENV_AZURE_BASE_URL in error_text
    assert invalid_url not in error_text
    assert "secret-endpoint-marker" not in error_text
    assert "super-secret-pass" not in error_text
    assert "token-marker" not in error_text
    assert "secret-query-marker" not in error_text
    assert "secret-fragment-marker" not in error_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


def test_load_config_rejects_mismatched_azure_deployment_and_copilot_model() -> None:
    """`azure_deployment != copilot_model` fails parity without leaking values (`A-03`, `A-05`)."""
    env = _valid_env(
        **{
            ENV_AZURE_DEPLOYMENT: SYNTHETIC_DEPLOYMENT_MARKER,
            ENV_COPILOT_MODEL: "other-copilot-model-marker",
        }
    )
    with pytest.raises(ConfigurationError) as exc_info:
        load_config(env)

    error_text = str(exc_info.value)
    assert ENV_AZURE_DEPLOYMENT in error_text
    assert ENV_COPILOT_MODEL in error_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in error_text
    assert "other-copilot-model-marker" not in error_text


@pytest.mark.parametrize(
    "bad_effort", ["", "minimal-plus", "ultra", "HIGH", "secret-effort-marker"]
)
def test_load_config_rejects_invalid_reasoning_effort_without_echoing_value(
    bad_effort: str,
) -> None:
    """Invalid `EMPTY_MODE_EVAL_REASONING_EFFORT` raises `ConfigurationError` (`C-02`, `A-03`)."""
    env = _valid_env(**{ENV_REASONING_EFFORT: bad_effort})
    with pytest.raises(ConfigurationError) as exc_info:
        load_config(env)

    error_text = str(exc_info.value)
    assert ENV_REASONING_EFFORT in error_text
    assert "secret-effort-marker" not in error_text


@pytest.mark.parametrize(
    "bad_tier", ["", "short_context", "extended", "DEFAULT", "secret-tier-marker"]
)
def test_load_config_rejects_invalid_context_tier_without_echoing_value(
    bad_tier: str,
) -> None:
    """Invalid `EMPTY_MODE_EVAL_CONTEXT_TIER` raises `ConfigurationError` (`C-02`, `A-03`)."""
    env = _valid_env(**{ENV_CONTEXT_TIER: bad_tier})
    with pytest.raises(ConfigurationError) as exc_info:
        load_config(env)

    error_text = str(exc_info.value)
    assert ENV_CONTEXT_TIER in error_text
    assert "secret-tier-marker" not in error_text


@pytest.mark.parametrize(
    "bad_timeout",
    ["0", "-1", "-0.5", "nan", "inf", "-inf", "not-a-float-secret-marker", ""],
)
def test_load_config_rejects_non_positive_or_non_finite_timeout_without_echoing_value(
    bad_timeout: str,
) -> None:
    """Non-positive or non-finite timeout raises `ConfigurationError` (`C-02`, `A-05`)."""
    env = _valid_env(**{ENV_TIMEOUT_SECONDS: bad_timeout})
    with pytest.raises(ConfigurationError) as exc_info:
        load_config(env)

    error_text = str(exc_info.value)
    assert ENV_TIMEOUT_SECONDS in error_text
    assert "not-a-float-secret-marker" not in error_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


def test_load_config_reads_os_environ_when_env_argument_is_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`load_config()` reads `os.environ` when `env` is omitted (`C-02`)."""
    for key, value in _valid_env().items():
        monkeypatch.setenv(key, value)

    config = load_config()
    assert config.copilot_model == "gpt-5.6-luna"
    assert config.reasoning_effort == "high"
    assert config.context_tier == "long_context"


def test_runtime_config_direct_construction_enforces_parity_and_redaction() -> None:
    """Direct `RuntimeConfig` construction validates fields and subclasses `ValueError` (`C-02`)."""
    assert issubclass(ConfigurationError, ValueError)

    with pytest.raises(ConfigurationError) as exc_info:
        RuntimeConfig(
            azure_base_url=SYNTHETIC_URL_MARKER,
            azure_deployment=SYNTHETIC_DEPLOYMENT_MARKER,
            copilot_model="mismatched-model-marker",
            reasoning_effort="medium",
            context_tier="default",
            timeout_seconds=30.0,
        )
    assert SYNTHETIC_DEPLOYMENT_MARKER not in str(exc_info.value)
    assert "mismatched-model-marker" not in str(exc_info.value)

    with pytest.raises(ConfigurationError) as bool_timeout_exc:
        RuntimeConfig(
            azure_base_url=SYNTHETIC_URL_MARKER,
            azure_deployment="gpt-5.6-luna",
            copilot_model="gpt-5.6-luna",
            reasoning_effort="medium",
            context_tier="default",
            timeout_seconds=True,  # type: ignore[arg-type]
        )
    assert ENV_TIMEOUT_SECONDS in str(bool_timeout_exc.value)


@pytest.mark.parametrize("reasoning_effort", REASONING_EFFORT_VALUES)
@pytest.mark.parametrize("context_tier", CONTEXT_TIER_VALUES)
def test_load_config_validates_all_three_way_parity_combinations(
    reasoning_effort: str,
    context_tier: str,
) -> None:
    """All valid reasoning effort and context tier combinations satisfy 3-way parity (`A-03`)."""
    env = _valid_env(
        **{
            ENV_REASONING_EFFORT: reasoning_effort,
            ENV_CONTEXT_TIER: context_tier,
        }
    )
    config = load_config(env)

    assert config.azure_deployment == config.copilot_model == "gpt-5.6-luna"
    assert config.reasoning_effort == reasoning_effort
    assert config.context_tier == context_tier


def test_load_config_trims_whitespace_before_enforcing_three_way_model_parity() -> None:
    """Whitespace is trimmed before verifying `azure_deployment == copilot_model` (`A-03`)."""
    env = _valid_env(
        **{
            ENV_AZURE_DEPLOYMENT: "  gpt-5.6-luna  ",
            ENV_COPILOT_MODEL: "gpt-5.6-luna\t",
        }
    )
    config = load_config(env)

    assert config.azure_deployment == "gpt-5.6-luna"
    assert config.copilot_model == "gpt-5.6-luna"
