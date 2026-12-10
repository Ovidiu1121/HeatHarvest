"""Assistant settings, read from the environment. The provider key never leaves the backend."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

StatusReason = Literal["disabled", "not_configured"]


def _flag(value: str | None, default: bool) -> bool:
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _number(value: str | None, default: float, low: float, high: float) -> float:
    try:
        number = float(value) if value is not None and value.strip() else default
    except ValueError:
        return default
    return min(max(number, low), high)


@dataclass(frozen=True)
class AssistantSettings:
    enabled: bool
    provider: str
    model: str | None
    api_key: str | None
    timeout_s: float
    max_output_tokens: int
    per_client_per_minute: int
    per_client_per_day: int
    daily_request_cap: int
    # Used when the provider refuses the main model for quota or rate limits (HTTP 429).
    fallback_model: str | None = None

    @property
    def unavailable_reason(self) -> StatusReason | None:
        if not self.enabled:
            return "disabled"
        if self.provider == "fake":
            return None
        if self.provider not in {"openai", "gemini"} or not self.api_key or not self.model:
            return "not_configured"
        return None

    def __repr__(self) -> str:  # Keep the key out of logs and tracebacks.
        return f"AssistantSettings(enabled={self.enabled}, provider={self.provider!r}, configured={self.unavailable_reason is None})"


def load_settings(env: Mapping[str, str] | None = None) -> AssistantSettings:
    env = os.environ if env is None else env
    provider = (env.get("ASSISTANT_PROVIDER") or "openai").strip().lower()
    key_name = "GEMINI_API_KEY" if provider == "gemini" else "OPENAI_API_KEY"
    key = (env.get(key_name) or "").strip() or None
    model = (env.get("ASSISTANT_MODEL") or "").strip() or None
    return AssistantSettings(
        enabled=_flag(env.get("ASSISTANT_ENABLED"), False),
        provider=provider,
        model=model,
        api_key=key,
        timeout_s=_number(env.get("ASSISTANT_TIMEOUT_S"), 40, 2, 90),
        max_output_tokens=int(_number(env.get("ASSISTANT_MAX_OUTPUT_TOKENS"), 600, 100, 2000)),
        per_client_per_minute=int(_number(env.get("ASSISTANT_PER_CLIENT_PER_MINUTE"), 10, 1, 120)),
        per_client_per_day=int(_number(env.get("ASSISTANT_PER_CLIENT_PER_DAY"), 100, 1, 10_000)),
        daily_request_cap=int(_number(env.get("ASSISTANT_DAILY_REQUEST_CAP"), 300, 1, 100_000)),
        fallback_model=(env.get("ASSISTANT_FALLBACK_MODEL") or "").strip() or None,
    )
