"""Environment-backed settings for local demo authentication."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class AuthSettings:
    signing_secret: str
    token_expire_minutes: int = 30

    def __post_init__(self) -> None:
        if len(self.signing_secret.strip().encode("utf-8")) < 32:
            raise ValueError("RELIABLEAI_AUTH_SECRET must contain at least 32 bytes")
        if not 1 <= self.token_expire_minutes <= 1440:
            raise ValueError("RELIABLEAI_AUTH_TOKEN_EXPIRE_MINUTES must be between 1 and 1440")

    @classmethod
    def from_environment(cls) -> "AuthSettings":
        secret = os.getenv("RELIABLEAI_AUTH_SECRET", "")
        raw_minutes = os.getenv("RELIABLEAI_AUTH_TOKEN_EXPIRE_MINUTES", "30")
        try:
            minutes = int(raw_minutes)
        except ValueError as error:
            raise ValueError("RELIABLEAI_AUTH_TOKEN_EXPIRE_MINUTES must be an integer") from error
        return cls(signing_secret=secret, token_expire_minutes=minutes)
