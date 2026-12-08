import math
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

AZURE_BASE_URL_ENV = "EMPTY_MODE_EVAL_AZURE_BASE_URL"
AZURE_DEPLOYMENT_ENV = "EMPTY_MODE_EVAL_AZURE_DEPLOYMENT"
MODEL_LABEL_ENV = "EMPTY_MODE_EVAL_MODEL_LABEL"
TIMEOUT_SECONDS_ENV = "EMPTY_MODE_EVAL_TIMEOUT_SECONDS"


class ConfigurationError(ValueError):
    """Raised when required runtime configuration is missing or invalid."""


@dataclass(frozen=True)
class RuntimeConfig:
    azure_base_url: str = field(repr=False)
    azure_deployment: str = field(repr=False)
    model_label: str
    timeout_seconds: float


def load_config(env: Mapping[str, str] | None = None) -> RuntimeConfig:
    values = os.environ if env is None else env
    base_url = values.get(AZURE_BASE_URL_ENV, "").strip()
    deployment = values.get(AZURE_DEPLOYMENT_ENV, "").strip()
    missing = [
        name
        for name, value in (
            (AZURE_BASE_URL_ENV, base_url),
            (AZURE_DEPLOYMENT_ENV, deployment),
        )
        if not value
    ]
    if missing:
        raise ConfigurationError(
            "Missing required configuration: " + ", ".join(missing)
        )

    try:
        parsed_url = urlsplit(base_url)
        port = parsed_url.port
        valid_url = (
            parsed_url.scheme == "https"
            and bool(parsed_url.hostname)
            and parsed_url.username is None
            and parsed_url.password is None
            and (port is None or port > 0)
            and not parsed_url.query
            and not parsed_url.fragment
        )
    except ValueError:
        valid_url = False
    if not valid_url:
        raise ConfigurationError(
            f"{AZURE_BASE_URL_ENV} must be an absolute HTTPS URL"
        )

    raw_timeout = values.get(TIMEOUT_SECONDS_ENV, "120")
    try:
        timeout_seconds = float(raw_timeout)
    except ValueError:
        raise ConfigurationError(
            f"{TIMEOUT_SECONDS_ENV} must be a positive number"
        ) from None
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ConfigurationError(
            f"{TIMEOUT_SECONDS_ENV} must be a positive number"
        )

    model_label = values.get(MODEL_LABEL_ENV, "azure-foundry-target").strip()
    if not model_label:
        raise ConfigurationError(f"{MODEL_LABEL_ENV} must not be blank")

    return RuntimeConfig(
        azure_base_url=base_url,
        azure_deployment=deployment,
        model_label=model_label,
        timeout_seconds=timeout_seconds,
    )
