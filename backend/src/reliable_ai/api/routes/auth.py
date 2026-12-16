"""Demo login and token-protected current-user endpoints."""

import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from reliable_ai.auth.config import AuthSettings
from reliable_ai.auth.passwords import verify_password
from reliable_ai.auth.schemas import AccessTokenResponse, AuthenticatedUser, DemoLoginRequest
from reliable_ai.auth.tokens import InvalidAccessToken, create_access_token, decode_access_token
from reliable_ai.database.connection import DatabaseError, DemoDatabase

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedUser:
    """Verify the bearer token and resolve its identity from the configured store."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()

    settings: AuthSettings | None = getattr(request.app.state, "auth_settings", None)
    database: DemoDatabase | None = getattr(request.app.state, "demo_database", None)
    if settings is None or database is None:
        raise HTTPException(status_code=503, detail="Authentication service is unavailable")

    try:
        username, customer_id = decode_access_token(credentials.credentials, settings)
    except InvalidAccessToken:
        raise _unauthorized() from None

    try:
        if getattr(request.app.state, "public_demo", False):
            with database.transaction() as connection:
                user = connection.execute(
                    """SELECT u.username, u.customer_id FROM demo_users u
                       JOIN public_demo_sessions s ON s.username = u.username
                       WHERE u.username = ? AND s.expires_at > ?""",
                    (username, int(time.time())),
                ).fetchone()
        else:
            user = database.get_auth_user(username)
    except DatabaseError:
        raise HTTPException(status_code=503, detail="Authentication service is unavailable") from None
    if user is None or user["customer_id"] != customer_id:
        raise _unauthorized()
    return AuthenticatedUser(username=user["username"], customer_id=user["customer_id"])


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.post("/demo-login", response_model=AccessTokenResponse)
def demo_login(body: DemoLoginRequest, request: Request) -> AccessTokenResponse:
    """Validate a locally seeded demo user and issue a signed short-lived token."""
    if getattr(request.app.state, "public_demo", False):
        raise HTTPException(status_code=404, detail="Use a public demo session")
    settings: AuthSettings | None = getattr(request.app.state, "auth_settings", None)
    database: DemoDatabase | None = getattr(request.app.state, "demo_database", None)
    if settings is None or database is None:
        raise HTTPException(status_code=503, detail="Authentication service is unavailable")
    try:
        user = database.get_auth_user(body.username)
    except DatabaseError:
        raise HTTPException(status_code=503, detail="Authentication service is unavailable") from None
    if user is None or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token, expires_in = create_access_token(
        username=user["username"], customer_id=user["customer_id"], settings=settings
    )
    return AccessTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=AuthenticatedUser(username=user["username"], customer_id=user["customer_id"]),
    )


@router.get("/me", response_model=AuthenticatedUser)
def current_user(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    """Return the profile associated with the verified bearer token."""
    return user
