"""Authentication routes: register, login, logout, and current user profile."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from backend.auth_service import (
    authenticate_user,
    clear_session_cookie,
    create_session,
    create_user,
    extract_session_token,
    get_current_user,
    revoke_session,
    set_session_cookie,
)
from backend.config import Settings, get_settings
from backend.database import get_db
from backend.models import User
from backend.rate_limiter import create_rate_limit_response, get_client_identifier
from backend.schemas import (
    AuthResponse,
    LoginRequest,
    LogoutResponse,
    RegisterRequest,
    UserOut,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new NexusMind user account",
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse | JSONResponse:
    """Create a user account, start an authenticated session, and set HttpOnly cookie."""
    if settings.rate_limit_enabled:
        limiter = request.app.state.rate_limiter
        allowed, retry_after = limiter.check(f"auth:{get_client_identifier(request)}")
        if not allowed:
            return create_rate_limit_response(retry_after)

    user = create_user(
        db,
        name=payload.name,
        email=payload.email,
        password=payload.password,
    )
    raw_token, _session = create_session(db, user, settings)
    set_session_cookie(response, request, raw_token, settings)
    return AuthResponse(
        user=UserOut.model_validate(user),
        message="Account created successfully.",
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Sign in to NexusMind",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse | JSONResponse:
    """Authenticate an existing user and issue an HttpOnly session cookie."""
    if settings.rate_limit_enabled:
        limiter = request.app.state.rate_limiter
        allowed, retry_after = limiter.check(f"auth:{get_client_identifier(request)}")
        if not allowed:
            return create_rate_limit_response(retry_after)

    user = authenticate_user(db, email=payload.email, password=payload.password)
    raw_token, _session = create_session(db, user, settings)
    set_session_cookie(response, request, raw_token, settings)
    return AuthResponse(
        user=UserOut.model_validate(user),
        message="Signed in successfully.",
    )


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Sign out and revoke current session",
)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LogoutResponse:
    """Revoke the active session token in the database and clear the browser cookie."""
    raw_token = extract_session_token(request, settings)
    revoke_session(db, raw_token)
    clear_session_cookie(response, settings)
    return LogoutResponse(logged_out=True, message="Signed out successfully.")


@router.get(
    "/me",
    response_model=UserOut,
    summary="Get the currently signed-in user",
)
def read_current_user(current_user: User = Depends(get_current_user)) -> UserOut:
    """Return profile details for the authenticated user."""
    return UserOut.model_validate(current_user)
