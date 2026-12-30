"""Tests for conversation creation, retrieval, message ordering, and deletion."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import FakeAIProvider


def test_create_list_get_and_delete_conversation(client: TestClient) -> None:
    create_resp = client.post("/api/chats", json={"title": "Science Notes"})
    assert create_resp.status_code == 201
    created = create_resp.json()
    conv_id = created["id"]
    assert created["title"] == "Science Notes"
    assert created["message_count"] == 0

    list_resp = client.get("/api/chats")
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 1
    assert items[0]["id"] == conv_id

    get_resp = client.get(f"/api/chats/{conv_id}")
    assert get_resp.status_code == 200
    detail = get_resp.json()
    assert detail["id"] == conv_id
    assert detail["messages"] == []

    del_resp = client.delete(f"/api/chats/{conv_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    missing_resp = client.get(f"/api/chats/{conv_id}")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"


def test_delete_conversation_cascades_messages(client: TestClient, fake_ai: FakeAIProvider) -> None:
    fake_ai.reply_text = "Paris is the capital of France."
    chat_resp = client.post("/api/chat", json={"message": "What is the capital of France?"})
    assert chat_resp.status_code == 200
    conv_id = chat_resp.json()["conversation_id"]

    msg_resp = client.get(f"/api/chats/{conv_id}/messages")
    assert msg_resp.status_code == 200
    assert len(msg_resp.json()) == 2

    del_resp = client.delete(f"/api/chats/{conv_id}")
    assert del_resp.status_code == 200

    after_resp = client.get(f"/api/chats/{conv_id}/messages")
    assert after_resp.status_code == 404


def test_get_nonexistent_conversation_returns_404(client: TestClient) -> None:
    resp = client.get("/api/chats/does-not-exist-id")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"
