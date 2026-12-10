"""Environment configuration loader, parity validator, and redaction controls (`C-02`)."""

from __future__ import annotations

import math
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final
from urllib.parse import urlsplit

from empty_mode_eval.contracts import (
    CONTEXT_TIER_VALUES,
    REASONING_EFFORT_VALUES,
    ContextTier,
    ReasoningEffort,
)

ENV_AZURE_BASE_URL: Final[str] = "EMPTY_MODE_EVAL_AZURE_BASE_URL"
ENV_AZURE_DEPLOYMENT: Final[str] = "EMPTY_MODE_EVAL_AZURE_DEPLOYMENT"
ENV_COPILOT_MODEL: Final[str] = "EMPTY_MODE_EVAL_COPILOT_MODEL"
ENV_REASONING_EFFORT: Final[str] = "EMPTY_MODE_EVAL_REASONING_EFFORT"
ENV_CONTEXT_TIER: Final[str] = "EMPTY_MODE_EVAL_CONTEXT_TIER"
ENV_TIMEOUT_SECONDS: Final[str] = "EMPTY_MODE_EVAL_TIMEOUT_SECONDS"

DEFAULT_TIMEOUT_SECONDS: Final[float] = 120.0


class ConfigurationError(ValueError):
    """Redacted configuration error naming only variable names and constraints (`C-02`)."""


def _require_non_blank(env: Mapping[str, str], var_name: str) -> str:
    raw = env.get(var_name)
    if raw is None or not raw.strip():
        raise ConfigurationError(f"Required environment variable {var_name} must be non-blank.")
    return raw.strip()


def _validate_azure_base_url(url: str) -> str:
    cleaned = url.strip()
    if not cleaned:
        raise ConfigurationError(
            f"Required environment variable {ENV_AZURE_BASE_URL} must be non-blank."
        )
    if any(ch.isspace() for ch in cleaned):
        raise ConfigurationError(
            f"{ENV_AZURE_BASE_URL} must be a valid HTTPS URL without whitespace."
        )

    parsed = None
    try:
        candidate = urlsplit(cleaned)
        _ = candidate.port
        parsed = candidate
    except ValueError:
        parsed = None

    if parsed is None:
        raise ConfigurationError(
            f"{ENV_AZURE_BASE_URL} must be a valid HTTPS URL with a hostname and valid port."
        )

    if parsed.scheme != "https" or not parsed.netloc or not parsed.hostname:
        raise ConfigurationError(
            f"{ENV_AZURE_BASE_URL} must use the https scheme and include a hostname."
        )
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise ConfigurationError(
            f"{ENV_AZURE_BASE_URL} must not contain embedded user credentials."
        )
    if parsed.query or "?" in cleaned:
        raise ConfigurationError(f"{ENV_AZURE_BASE_URL} must not contain a query string.")
    if parsed.fragment or "#" in cleaned:
        raise ConfigurationError(f"{ENV_AZURE_BASE_URL} must not contain a URL fragment.")

    return cleaned


def _validate_reasoning_effort(raw_effort: str) -> ReasoningEffort:
    if raw_effort not in REASONING_EFFORT_VALUES:
        allowed = ", ".join(REASONING_EFFORT_VALUES)
        raise ConfigurationError(f"{ENV_REASONING_EFFORT} must be one of: {allowed}.")
    return raw_effort


def _validate_context_tier(raw_tier: str) -> ContextTier:
    if raw_tier not in CONTEXT_TIER_VALUES:
        allowed = ", ".join(CONTEXT_TIER_VALUES)
        raise ConfigurationError(f"{ENV_CONTEXT_TIER} must be one of: {allowed}.")
    return raw_tier


def _validate_timeout_value(timeout_seconds: float) -> float:
    if (
        isinstance(timeout_seconds, bool)
        or not math.isfinite(timeout_seconds)
        or timeout_seconds <= 0.0
    ):
        raise ConfigurationError(
            f"{ENV_TIMEOUT_SECONDS} must be a positive finite number of seconds."
        )
    return float(timeout_seconds)


def _parse_timeout_seconds(env: Mapping[str, str]) -> float:
    if ENV_TIMEOUT_SECONDS not in env:
        return DEFAULT_TIMEOUT_SECONDS

    raw_timeout = env[ENV_TIMEOUT_SECONDS].strip()
    if not raw_timeout:
        raise ConfigurationError(
            f"{ENV_TIMEOUT_SECONDS} must be a positive finite number of seconds."
        )

    parsed: float | None = None
    try:
        parsed = float(raw_timeout)
    except ValueError:
        parsed = None

    if parsed is None:
        raise ConfigurationError(
            f"{ENV_TIMEOUT_SECONDS} must be a positive finite number of seconds."
        )

    return _validate_timeout_value(parsed)


@dataclass(frozen=True)
class RuntimeConfig:
    """Validated runtime config with endpoint, deployment, and model hidden from `repr` (`C-02`)."""

    azure_base_url: str = field(repr=False)
    azure_deployment: str = field(repr=False)
    copilot_model: str = field(repr=False)
    reasoning_effort: ReasoningEffort
    context_tier: ContextTier
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS

    def __post_init__(self) -> None:
        cleaned_url = _validate_azure_base_url(self.azure_base_url)
        if not self.azure_deployment.strip():
            raise ConfigurationError(
                f"Required environment variable {ENV_AZURE_DEPLOYMENT} must be non-blank."
            )
        if not self.copilot_model.strip():
            raise ConfigurationError(
                f"Required environment variable {ENV_COPILOT_MODEL} must be non-blank."
            )
        cleaned_deployment = self.azure_deployment.strip()
        cleaned_model = self.copilot_model.strip()
        if cleaned_deployment != cleaned_model:
            raise ConfigurationError(
                f"Model parity requires {ENV_AZURE_DEPLOYMENT} to equal {ENV_COPILOT_MODEL}."
            )
        validated_effort = _validate_reasoning_effort(self.reasoning_effort)
        validated_tier = _validate_context_tier(self.context_tier)
        validated_timeout = _validate_timeout_value(self.timeout_seconds)

        object.__setattr__(self, "azure_base_url", cleaned_url)
        object.__setattr__(self, "azure_deployment", cleaned_deployment)
        object.__setattr__(self, "copilot_model", cleaned_model)
        object.__setattr__(self, "reasoning_effort", validated_effort)
        object.__setattr__(self, "context_tier", validated_tier)
        object.__setattr__(self, "timeout_seconds", validated_timeout)


def load_config(env: Mapping[str, str] | None = None) -> RuntimeConfig:
    """Parse and validate environment variables into an immutable `RuntimeConfig` (`C-02`)."""
    source_env: Mapping[str, str] = os.environ if env is None else env

    azure_base_url = _validate_azure_base_url(_require_non_blank(source_env, ENV_AZURE_BASE_URL))
    azure_deployment = _require_non_blank(source_env, ENV_AZURE_DEPLOYMENT)
    copilot_model = _require_non_blank(source_env, ENV_COPILOT_MODEL)
    if azure_deployment != copilot_model:
        raise ConfigurationError(
            f"Model parity requires {ENV_AZURE_DEPLOYMENT} to equal {ENV_COPILOT_MODEL}."
        )
    reasoning_effort = _validate_reasoning_effort(
        _require_non_blank(source_env, ENV_REASONING_EFFORT)
    )
    context_tier = _validate_context_tier(_require_non_blank(source_env, ENV_CONTEXT_TIER))
    timeout_seconds = _parse_timeout_seconds(source_env)

    return RuntimeConfig(
        azure_base_url=azure_base_url,
        azure_deployment=azure_deployment,
        copilot_model=copilot_model,
        reasoning_effort=reasoning_effort,
        context_tier=context_tier,
        timeout_seconds=timeout_seconds,
    )


__all__ = [
    "DEFAULT_TIMEOUT_SECONDS",
    "ENV_AZURE_BASE_URL",
    "ENV_AZURE_DEPLOYMENT",
    "ENV_CONTEXT_TIER",
    "ENV_COPILOT_MODEL",
    "ENV_REASONING_EFFORT",
    "ENV_TIMEOUT_SECONDS",
    "ConfigurationError",
    "RuntimeConfig",
    "load_config",
]
