"""Tests for user registration, login, logout, session security, and strict per-user privacy."""

from __future__ import annotations

import base64
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend import media_service
from backend.database import create_db_engine, init_db
from tests.conftest import FakeAIProvider

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def test_unauthenticated_requests_require_login(anon_client: TestClient) -> None:
    assert anon_client.get("/api/auth/me").status_code == 401
    assert anon_client.get("/api/chats").status_code == 401
    assert anon_client.post("/api/chat", json={"message": "Hello"}).status_code == 401
    assert (
        anon_client.post(
            "/api/chat/multimodal",
            data={"message": "Hi"},
            files={"file": ("a.png", TINY_PNG, "image/png")},
        ).status_code
        == 401
    )


def test_register_me_logout_and_login_flow(anon_client: TestClient) -> None:
    reg = anon_client.post(
        "/api/auth/register",
        json={"name": "Aarav Patel", "email": "Aarav@Example.com", "password": "password123"},
    )
    assert reg.status_code == 201
    user = reg.json()["user"]
    assert user["name"] == "Aarav Patel"
    assert user["email"] == "aarav@example.com"
    assert "password_hash" not in user

    # Duplicate email returns 409 Conflict
    dup = anon_client.post(
        "/api/auth/register",
        json={"name": "Another", "email": "aarav@example.com", "password": "password123"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "CONFLICT"

    # Current user works via HttpOnly session cookie
    me = anon_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "aarav@example.com"

    # Logout revokes session
    out = anon_client.post("/api/auth/logout")
    assert out.status_code == 200
    assert anon_client.get("/api/auth/me").status_code == 401

    # Wrong password rejected with 401
    bad_login = anon_client.post(
        "/api/auth/login",
        json={"email": "aarav@example.com", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # Valid login restores access
    good_login = anon_client.post(
        "/api/auth/login",
        json={"email": "aarav@example.com", "password": "password123"},
    )
    assert good_login.status_code == 200
    assert anon_client.get("/api/auth/me").status_code == 200


def test_register_rejects_short_password_and_invalid_email(anon_client: TestClient) -> None:
    short_pw = anon_client.post(
        "/api/auth/register",
        json={"name": "Kirtan", "email": "k@example.com", "password": "123"},
    )
    assert short_pw.status_code == 422

    bad_email = anon_client.post(
        "/api/auth/register",
        json={"name": "Kirtan", "email": "not-an-email", "password": "password123"},
    )
    assert bad_email.status_code == 422


def test_strict_per_user_isolation_for_chats_and_uploads(
    anon_client: TestClient,
    fake_ai: FakeAIProvider,
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(media_service, "UPLOADS_DIR", tmp_path / "uploads")

    # Register & chat as User A
    reg_a = anon_client.post(
        "/api/auth/register",
        json={"name": "User One", "email": "one@example.com", "password": "password123"},
    )
    assert reg_a.status_code == 201
    fake_ai.reply_text = "User One private reply"
    upload_resp = anon_client.post(
        "/api/chat/multimodal",
        data={"message": "My private photo", "language": "en"},
        files={"file": ("secret.png", TINY_PNG, "image/png")},
    )
    assert upload_resp.status_code == 200
    conv_a_id = upload_resp.json()["conversation_id"]
    att_a_url = upload_resp.json()["user_message"]["attachments"][0]["url"]

    # Sign out User A, register User B
    anon_client.post("/api/auth/logout")
    reg_b = anon_client.post(
        "/api/auth/register",
        json={"name": "User Two", "email": "two@example.com", "password": "password123"},
    )
    assert reg_b.status_code == 201

    # User B MUST NOT see User A's conversations, messages, or uploaded media
    assert anon_client.get("/api/chats").json() == []
    assert anon_client.get(f"/api/chats/{conv_a_id}").status_code == 404
    assert anon_client.get(f"/api/chats/{conv_a_id}/messages").status_code == 404
    assert anon_client.delete(f"/api/chats/{conv_a_id}").status_code == 404
    assert anon_client.post(
        "/api/chat", json={"conversation_id": conv_a_id, "message": "Hijack attempt"}
    ).status_code == 404
    assert anon_client.get(att_a_url).status_code == 404


def test_bearer_token_authentication_supported(
    db_session,
    test_settings,
    anon_client: TestClient,
) -> None:
    from backend.auth_service import create_session, create_user

    user = create_user(db_session, name="Mobile User", email="mobile@example.com", password="password123")
    raw_token, _ = create_session(db_session, user, test_settings)

    resp = anon_client.get("/api/auth/me", headers={"Authorization": f"Bearer {raw_token}"})
    assert resp.status_code == 200
    assert resp.json()["email"] == "mobile@example.com"


def test_sqlite_schema_upgrade_adds_user_id_to_legacy_conversations(tmp_path: Path) -> None:
    legacy_db = tmp_path / "legacy.db"
    engine = create_db_engine(f"sqlite:///{legacy_db.as_posix()}")
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE conversations ("
                "id VARCHAR(36) PRIMARY KEY, "
                "title VARCHAR(200) NOT NULL, "
                "created_at DATETIME NOT NULL, "
                "updated_at DATETIME NOT NULL)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO conversations (id, title, created_at, updated_at) "
                "VALUES ('legacy-1', 'Old Chat', '2026-01-01', '2026-01-01')"
            )
        )

    # Running init_db must preserve the legacy row and add user_id column safely
    init_db(engine)
    with engine.connect() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(conversations)")).fetchall()}
        assert "user_id" in cols
        row = conn.execute(
            text("SELECT id, title, user_id FROM conversations WHERE id='legacy-1'")
        ).fetchone()
        assert row is not None
        assert row[1] == "Old Chat"
        assert row[2] is None
    engine.dispose()
