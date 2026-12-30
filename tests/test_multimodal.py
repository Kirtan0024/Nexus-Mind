"""Tests for photo/video upload validation, storage, multimodal chat, and provider encoding."""

from __future__ import annotations

import base64
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import media_service
from backend.ai_service import ChatTurn, GeminiProvider, MediaAttachment, OpenAICompatibleProvider
from backend.config import Settings
from backend.exceptions import AIServiceUnavailableError
from tests.conftest import FakeAIProvider

# Tiny valid 1x1 PNG image bytes
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def test_multimodal_photo_upload_saves_and_serves_attachment(
    client: TestClient,
    fake_ai: FakeAIProvider,
    tmp_path: Path,
    monkeypatch,
) -> None:
    uploads_dir = tmp_path / "uploads"
    monkeypatch.setattr(media_service, "UPLOADS_DIR", uploads_dir)

    fake_ai.reply_text = "This photo shows a single light pink pixel."
    resp = client.post(
        "/api/chat/multimodal",
        data={"message": "What is in this photo?", "language": "en"},
        files={"file": ("pixel.png", TINY_PNG, "image/png")},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert len(data["user_message"]["attachments"]) == 1
    att = data["user_message"]["attachments"][0]
    assert att["media_type"] == "image"
    assert att["mime_type"] == "image/png"
    assert att["original_filename"] == "pixel.png"

    # Attachment is served safely at its URL
    get_att = client.get(att["url"])
    assert get_att.status_code == 200
    assert get_att.content == TINY_PNG
    assert get_att.headers["content-type"] == "image/png"

    # Reopening conversation includes the attachment metadata
    detail = client.get(f"/api/chats/{data['conversation_id']}").json()
    assert len(detail["messages"][0]["attachments"]) == 1

    # Deleting conversation removes stored file from disk
    saved_files = list(uploads_dir.iterdir())
    assert len(saved_files) == 1
    del_resp = client.delete(f"/api/chats/{data['conversation_id']}")
    assert del_resp.status_code == 200
    assert list(uploads_dir.iterdir()) == []


def test_multimodal_photo_without_typed_message_uses_default_prompt(
    client: TestClient,
    fake_ai: FakeAIProvider,
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(media_service, "UPLOADS_DIR", tmp_path / "uploads")
    fake_ai.reply_text = "આ એક નાનો ફોટો છે."

    resp = client.post(
        "/api/chat/multimodal",
        data={"message": "", "language": "gu"},
        files={"file": ("sample.png", TINY_PNG, "image/png")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["conversation_title"] == "Photo: sample.png"
    assert data["language_used"] == "gu"

    # Verify default Gujarati prompt and attachment reached the AI provider
    ai_turn = fake_ai.calls[0]["messages"][0]
    assert "ફોટો" in ai_turn.content
    assert len(ai_turn.attachments) == 1
    assert ai_turn.attachments[0].media_type == "image"


def test_multimodal_video_upload_accepted(
    client: TestClient,
    fake_ai: FakeAIProvider,
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(media_service, "UPLOADS_DIR", tmp_path / "uploads")
    fake_ai.reply_text = "I analyzed the video clip."

    resp = client.post(
        "/api/chat/multimodal",
        data={"message": "Explain this video", "language": "en"},
        files={"file": ("clip.mp4", b"fake-mp4-bytes", "video/mp4")},
    )
    assert resp.status_code == 200
    att = resp.json()["user_message"]["attachments"][0]
    assert att["media_type"] == "video"
    assert att["mime_type"] == "video/mp4"


def test_multimodal_rejects_unsupported_file_type(client: TestClient) -> None:
    resp = client.post(
        "/api/chat/multimodal",
        data={"message": "Read this"},
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_multimodal_failed_ai_does_not_store_orphan_file_or_chat(
    client: TestClient,
    fake_ai: FakeAIProvider,
    tmp_path: Path,
    monkeypatch,
) -> None:
    uploads_dir = tmp_path / "uploads"
    monkeypatch.setattr(media_service, "UPLOADS_DIR", uploads_dir)
    fake_ai.error_to_raise = AIServiceUnavailableError("AI unavailable")

    resp = client.post(
        "/api/chat/multimodal",
        data={"message": "Describe"},
        files={"file": ("pic.png", TINY_PNG, "image/png")},
    )
    assert resp.status_code == 502
    assert client.get("/api/chats").json() == []
    assert not uploads_dir.exists() or list(uploads_dir.iterdir()) == []


def test_media_path_blocks_traversal(tmp_path: Path) -> None:
    assert media_service.get_media_path("../secret.env", uploads_dir=tmp_path) is None
    assert media_service.get_media_path("..\\secret.env", uploads_dir=tmp_path) is None


@pytest.mark.asyncio
async def test_gemini_provider_sends_inline_image_data(monkeypatch) -> None:
    captured: dict = {}

    class _MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, headers=None):
            captured["json"] = json
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "A pink square."}]}}]},
            )

    monkeypatch.setattr(httpx, "AsyncClient", lambda timeout: _MockClient())
    provider = GeminiProvider(Settings(ai_provider="gemini", ai_api_key="test-key", ai_model="gemini-3.5-flash-lite"))
    result = await provider.generate_reply(
        system_prompt="Be concise.",
        messages=[
            ChatTurn(
                role="user",
                content="Describe",
                attachments=(MediaAttachment(data=TINY_PNG, mime_type="image/png", media_type="image", filename="a.png"),),
            )
        ],
    )
    assert result.content == "A pink square."
    parts = captured["json"]["contents"][0]["parts"]
    assert parts[0]["text"] == "Describe"
    assert parts[1]["inlineData"]["mimeType"] == "image/png"


@pytest.mark.asyncio
async def test_openai_provider_rejects_video_with_clear_message() -> None:
    provider = OpenAICompatibleProvider(Settings(ai_provider="openai", ai_api_key="sk-test", ai_model="gpt-4o-mini"))
    with pytest.raises(AIServiceUnavailableError):
        await provider.generate_reply(
            system_prompt="Be helpful.",
            messages=[
                ChatTurn(
                    role="user",
                    content="Watch",
                    attachments=(MediaAttachment(data=b"mp4", mime_type="video/mp4", media_type="video", filename="v.mp4"),),
                )
            ],
        )
