"""Authentication and server-side session management for NexusMind v1.2.0.

Uses Python's standard-library scrypt password hashing (memory-hard, salted)
and SHA-256 hashed opaque session tokens stored in the database so logout
revokes sessions immediately and leaked DB backups never expose live tokens.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.config import Settings, get_settings
from backend.database import get_db
from backend.exceptions import AuthenticationError, ConflictError
from backend.models import User, UserSession, utc_now

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SALT_BYTES = 16
_HASH_BYTES = 32


def hash_password(password: str) -> str:
    """Hash a plaintext password using salted scrypt."""
    salt = secrets.token_bytes(_SALT_BYTES)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_HASH_BYTES,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    hash_b64 = base64.b64encode(derived).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${hash_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password in constant time."""
    try:
        scheme, n_str, r_str, p_str, salt_b64, expected_b64 = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64.encode("ascii"))
        expected = base64.b64decode(expected_b64.encode("ascii"))
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_str),
            r=int(r_str),
            p=int(p_str),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    """Hash an opaque session token with SHA-256 before DB storage/lookup."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def create_user(db: Session, *, name: str, email: str, password: str) -> User:
    """Register a new user account, enforcing unique normalized emails."""
    normalized_email = email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise ConflictError("An account with this email already exists. Please sign in instead.")

    user = User(
        name=name.strip(),
        email=normalized_email,
        password_hash=hash_password(password),
        is_admin=False,
        last_login_at=utc_now(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, *, email: str, password: str) -> User:
    """Validate login credentials and update last_login_at."""
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(password, user.password_hash):
        raise AuthenticationError("Invalid email or password.")

    user.last_login_at = utc_now()
    db.commit()
    db.refresh(user)
    return user


def create_session(db: Session, user: User, settings: Settings) -> tuple[str, UserSession]:
    """Create a fresh opaque session token for the given user."""
    raw_token = secrets.token_urlsafe(32)
    expires_at = utc_now() + timedelta(days=settings.session_expire_days)
    session_row = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=expires_at,
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)
    return raw_token, session_row


def get_user_by_token(db: Session, raw_token: str) -> User | None:
    """Return the active user matching a raw session token, or None if invalid/expired."""
    if not raw_token:
        return None
    digest = hash_token(raw_token)
    session_row = db.scalar(select(UserSession).where(UserSession.token_hash == digest))
    if session_row is None:
        return None

    if _as_utc(session_row.expires_at) <= utc_now():
        db.delete(session_row)
        db.commit()
        return None

    return db.get(User, session_row.user_id)


def revoke_session(db: Session, raw_token: str | None) -> None:
    """Delete a session row from the database upon logout."""
    if not raw_token:
        return
    digest = hash_token(raw_token)
    db.execute(delete(UserSession).where(UserSession.token_hash == digest))
    db.commit()


def extract_session_token(request: Request, settings: Settings) -> str | None:
    """Extract session token from HttpOnly cookie or Authorization: Bearer header."""
    cookie_token = request.cookies.get(settings.session_cookie_name)
    if cookie_token:
        return cookie_token.strip()

    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip() or None

    return None


def set_session_cookie(
    response: Response,
    request: Request,
    raw_token: str,
    settings: Settings,
) -> None:
    """Attach the secure HttpOnly session cookie to an auth response."""
    is_https = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").lower() == "https"
    )
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_expire_days * 86400,
        httponly=True,
        samesite="lax",
        secure=(settings.environment == "production" or is_https),
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    """Remove the session cookie from the browser."""
    response.delete_cookie(key=settings.session_cookie_name, path="/", samesite="lax")


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """FastAPI dependency requiring an authenticated user."""
    raw_token = extract_session_token(request, settings)
    user = get_user_by_token(db, raw_token or "")
    if user is None:
        raise AuthenticationError("Please sign in to access NexusMind.")
    return user
