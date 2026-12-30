"""Tests for chat endpoint validation, context persistence, language behavior, and error handling."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.exceptions import (
    AIServiceNotConfiguredError,
    AIServiceTimeoutError,
    AIServiceUnavailableError,
)
from tests.conftest import FakeAIProvider


def test_chat_creates_conversation_and_stores_turn(
    client: TestClient, fake_ai: FakeAIProvider
) -> None:
    fake_ai.reply_text = "Photosynthesis is how plants make food using sunlight."
    response = client.post(
        "/api/chat",
        json={"message": "Explain photosynthesis simply", "language": "en"},
    )
    assert response.status_code == 200
    data = response.json()

    assert data["conversation_id"]
    assert data["conversation_title"] == "Explain photosynthesis simply"
    assert data["user_message"]["role"] == "user"
    assert data["assistant_message"]["role"] == "assistant"
    assert data["assistant_message"]["content"] == fake_ai.reply_text
    assert data["language_used"] == "en"

    # Messages remain stored when reopening the conversation
    messages_resp = client.get(f"/api/chats/{data['conversation_id']}/messages")
    assert messages_resp.status_code == 200
    stored = messages_resp.json()
    assert len(stored) == 2
    assert stored[0]["role"] == "user"
    assert stored[1]["role"] == "assistant"


def test_chat_preserves_context_across_language_switch(
    client: TestClient, fake_ai: FakeAIProvider
) -> None:
    fake_ai.reply_text = "Python is a beginner-friendly programming language."
    first = client.post("/api/chat", json={"message": "What is Python?", "language": "auto"})
    assert first.status_code == 200
    conv_id = first.json()["conversation_id"]

    # Switch to Gujarati in the same conversation
    fake_ai.reply_text = "પાયથોન શીખવા માટે પહેલા બેઝિક સિન્ટેક્સથી શરૂઆત કરો."
    second = client.post(
        "/api/chat",
        json={
            "conversation_id": conv_id,
            "message": "હું તે કેવી રીતે શીખું?",
            "language": "auto",
        },
    )
    assert second.status_code == 200
    data = second.json()
    assert data["conversation_id"] == conv_id
    assert data["language_used"] == "gu"

    # Verify full conversation history was passed to the AI provider
    second_call = fake_ai.calls[1]
    turns = second_call["messages"]
    assert len(turns) == 3
    assert turns[0].content == "What is Python?"
    assert turns[1].role == "assistant"
    assert turns[2].content == "હું તે કેવી રીતે શીખું?"


def test_chat_rejects_empty_or_whitespace_message(client: TestClient) -> None:
    empty_resp = client.post("/api/chat", json={"message": ""})
    assert empty_resp.status_code == 422
    assert empty_resp.json()["error"]["code"] == "VALIDATION_ERROR"

    ws_resp = client.post("/api/chat", json={"message": "    "})
    assert ws_resp.status_code == 422
    assert ws_resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_chat_rejects_invalid_language_code(client: TestClient) -> None:
    resp = client.post("/api/chat", json={"message": "Hello", "language": "fr"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_chat_failed_ai_call_does_not_persist_orphan_messages(
    client: TestClient, fake_ai: FakeAIProvider
) -> None:
    fake_ai.error_to_raise = AIServiceUnavailableError("Service temporarily down.")
    resp = client.post("/api/chat", json={"message": "Will this be saved?"})
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "AI_UNAVAILABLE"

    # No orphan conversation should have been created
    assert client.get("/api/chats").json() == []


def test_chat_handles_not_configured_and_timeout_errors(
    client: TestClient, fake_ai: FakeAIProvider
) -> None:
    fake_ai.error_to_raise = AIServiceNotConfiguredError("Missing API key.")
    r1 = client.post("/api/chat", json={"message": "Hi"})
    assert r1.status_code == 503
    assert r1.json()["error"]["code"] == "AI_NOT_CONFIGURED"

    fake_ai.error_to_raise = AIServiceTimeoutError("Timed out.")
    r2 = client.post("/api/chat", json={"message": "Hi"})
    assert r2.status_code == 504
    assert r2.json()["error"]["code"] == "AI_TIMEOUT"


def test_chat_rate_limiting_returns_429(client: TestClient) -> None:
    client.app.state.rate_limiter.max_requests = 2
    client.app.state.rate_limiter.reset()

    assert client.post("/api/chat", json={"message": "One"}).status_code == 200
    assert client.post("/api/chat", json={"message": "Two"}).status_code == 200
    limited = client.post("/api/chat", json={"message": "Three"})
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert "Retry-After" in limited.headers
