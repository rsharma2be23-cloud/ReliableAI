"""Signed access-token creation and verification using PyJWT."""

from datetime import datetime, timedelta, timezone

import jwt
from jwt import InvalidTokenError

from reliable_ai.auth.config import AuthSettings

ALGORITHM = "HS256"


class InvalidAccessToken(ValueError):
    """Raised when a token is malformed, expired, or has invalid claims."""


def create_access_token(
    *, username: str, customer_id: str, settings: AuthSettings
) -> tuple[str, int]:
    """Create an expiring signed token whose identity claims come from the DB."""
    expires_in = settings.token_expire_minutes * 60
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": username,
            "customer_id": customer_id,
            "iat": now,
            "exp": now + timedelta(seconds=expires_in),
        },
        settings.signing_secret,
        algorithm=ALGORITHM,
    )
    return token, expires_in


def decode_access_token(token: str, settings: AuthSettings) -> tuple[str, str]:
    """Verify signature, fixed algorithm, expiry, and required identity claims."""
    if len(token) > 2048:
        raise InvalidAccessToken("Invalid token")
    try:
        claims = jwt.decode(
            token,
            settings.signing_secret,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "customer_id", "iat", "exp"]},
        )
        username = claims.get("sub")
        customer_id = claims.get("customer_id")
        if (not isinstance(username, str) or not isinstance(customer_id, str)
                or type(claims["iat"]) is not int or type(claims["exp"]) is not int
                or not 0 < claims["exp"] - claims["iat"] <= settings.token_expire_minutes * 60):
            raise InvalidAccessToken("Invalid token")
        return username, customer_id
    except (InvalidTokenError, TypeError, ValueError, OverflowError, RecursionError) as error:
        raise InvalidAccessToken("Invalid token") from error
