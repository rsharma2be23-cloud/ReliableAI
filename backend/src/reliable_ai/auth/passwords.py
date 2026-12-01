"""Password hashing and verification using pwdlib's Argon2 recommendation."""

from pwdlib import PasswordHash

_password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Return a one-way password hash; callers must never store the input."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a supplied password without exposing hashing-library errors."""
    try:
        return _password_hasher.verify(password, password_hash)
    except (ValueError, TypeError):
        return False
