"""Environment-backed configuration for bounded agent requests."""

from __future__ import annotations

import os
from urllib.parse import urlsplit
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class AgentSettings:
    provider: str = "fake"
    model: str = "gpt-4o-mini"
    base_url: str = "https://api.openai.com/v1"
    max_steps: int = 4
    max_tool_calls: int = 2
    request_timeout_seconds: float = 10.0
    provider_timeout_seconds: float = 4.0
    max_retries: int = 2
    missing_credentials: bool = False
    # Direct construction keeps the historical evaluation loop reproducible.
    # Application composition explicitly chooses a governed route.
    routing: Literal["provider", "constrained", "policy"] = "provider"

    def __post_init__(self) -> None:
        if self.routing not in ("provider", "constrained", "policy"):
            raise ValueError("Unsupported routing mode")
        if not 0.1 <= self.provider_timeout_seconds <= 60 or not 0 <= self.max_retries <= 4:
            raise ValueError("Provider timeout must be 0.1–60 seconds and retries 0–4")
        if self.provider not in {"fake", "openai"}:
            raise ValueError("RELIABLEAI_LLM_PROVIDER must be 'fake' or 'openai'")
        if not self.model.strip():
            raise ValueError("RELIABLEAI_LLM_MODEL cannot be empty")
        if self.provider == "openai":
            target = urlsplit(self.base_url)
            if (target.scheme != "https" or not target.hostname or target.username is not None
                    or target.query or target.fragment):
                raise ValueError("Use a trusted HTTPS provider URL without credentials or query")
        if not 1 <= self.max_steps <= 12:
            raise ValueError("RELIABLEAI_AGENT_MAX_STEPS must be between 1 and 12")
        if not 0 <= self.max_tool_calls <= 8:
            raise ValueError("RELIABLEAI_AGENT_MAX_TOOL_CALLS must be between 0 and 8")
        if not 0.1 <= self.request_timeout_seconds <= 60:
            raise ValueError("RELIABLEAI_AGENT_TIMEOUT_SECONDS must be between 0.1 and 60")

    @classmethod
    def from_environment(cls) -> "AgentSettings":
        requested_provider = os.getenv("RELIABLEAI_LLM_PROVIDER", "").strip().lower()
        if requested_provider and requested_provider not in {"fake", "openai"}:
            raise ValueError("RELIABLEAI_LLM_PROVIDER must be 'fake' or 'openai'")
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        return cls(
            routing="constrained" if requested_provider == "openai" and api_key else "policy",
            provider="openai" if requested_provider == "openai" and api_key else "fake",
            missing_credentials=requested_provider == "openai" and not api_key,
            provider_timeout_seconds=float(os.getenv("RELIABLEAI_PROVIDER_TIMEOUT_SECONDS", "4")),
            max_retries=int(os.getenv("RELIABLEAI_PROVIDER_MAX_RETRIES", "2")),
            model=os.getenv("RELIABLEAI_LLM_MODEL", "gpt-4o-mini").strip(),
            base_url=os.getenv("RELIABLEAI_LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            max_steps=int(os.getenv("RELIABLEAI_AGENT_MAX_STEPS", "4")),
            max_tool_calls=int(os.getenv("RELIABLEAI_AGENT_MAX_TOOL_CALLS", "2")),
            request_timeout_seconds=float(os.getenv("RELIABLEAI_AGENT_TIMEOUT_SECONDS", "10")),
        )
