"""Unit tests for the modular AI service providers (mocked HTTP transport)."""

from __future__ import annotations

import httpx
import pytest

from backend.ai_service import (
    ChatTurn,
    GeminiProvider,
    OpenAICompatibleProvider,
    create_ai_provider,
)
from backend.config import Settings
from backend.exceptions import (
    AIServiceAuthError,
    AIServiceNotConfiguredError,
    AIServiceTimeoutError,
)


class _DummyAsyncClient:
    """Minimal async context manager replacing httpx.AsyncClient in unit tests."""

    def __init__(self, response: httpx.Response | None = None, exc: Exception | None = None):
        self._response = response
        self._exc = exc
        self.last_url: str | None = None
        self.last_headers: dict[str, str] | None = None
        self.last_json: dict | None = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, json=None, headers=None):
        self.last_url = url
        self.last_json = json
        self.last_headers = headers
        if self._exc is not None:
            raise self._exc
        return self._response


@pytest.mark.asyncio
async def test_gemini_provider_raises_when_key_missing() -> None:
    settings = Settings(ai_provider="gemini", ai_api_key="")
    provider = GeminiProvider(settings)
    with pytest.raises(AIServiceNotConfiguredError):
        await provider.generate_reply(
            system_prompt="Be helpful.",
            messages=[ChatTurn(role="user", content="Hello")],
        )


@pytest.mark.asyncio
async def test_gemini_provider_parses_success_and_uses_header_key(monkeypatch) -> None:
    settings = Settings(ai_provider="gemini", ai_api_key="secret-gemini-key", ai_model="gemini-2.5-flash")
    fake_response = httpx.Response(
        200,
        json={"candidates": [{"content": {"parts": [{"text": "नमस्ते! मैं मदद कर सकता हूँ।"}]}}]},
    )
    dummy = _DummyAsyncClient(response=fake_response)
    monkeypatch.setattr(httpx, "AsyncClient", lambda timeout: dummy)

    provider = create_ai_provider(settings)
    result = await provider.generate_reply(
        system_prompt="Reply in Hindi.",
        messages=[ChatTurn(role="user", content="नमस्ते")],
    )
    assert result.content == "नमस्ते! मैं मदद कर सकता हूँ।"
    assert result.provider == "gemini"
    assert dummy.last_headers["x-goog-api-key"] == "secret-gemini-key"
    assert "secret-gemini-key" not in (dummy.last_url or "")


@pytest.mark.asyncio
async def test_openai_provider_handles_auth_error(monkeypatch) -> None:
    settings = Settings(ai_provider="openai", ai_api_key="bad-key", ai_model="gpt-4o-mini")
    fake_response = httpx.Response(401, json={"error": {"message": "Invalid API key"}})
    dummy = _DummyAsyncClient(response=fake_response)
    monkeypatch.setattr(httpx, "AsyncClient", lambda timeout: dummy)

    provider = OpenAICompatibleProvider(settings)
    with pytest.raises(AIServiceAuthError):
        await provider.generate_reply(
            system_prompt="Be helpful.",
            messages=[ChatTurn(role="user", content="Hello")],
        )


@pytest.mark.asyncio
async def test_gemini_provider_maps_http_400_invalid_key_to_auth_error(monkeypatch) -> None:
    settings = Settings(ai_provider="gemini", ai_api_key="wrong-key", ai_model="gemini-2.5-flash")
    fake_response = httpx.Response(
        400,
        json={"error": {"status": "INVALID_ARGUMENT", "message": "API key not valid. Please pass a valid API key."}},
    )
    dummy = _DummyAsyncClient(response=fake_response)
    monkeypatch.setattr(httpx, "AsyncClient", lambda timeout: dummy)

    provider = GeminiProvider(settings)
    with pytest.raises(AIServiceAuthError):
        await provider.generate_reply(
            system_prompt="Be helpful.",
            messages=[ChatTurn(role="user", content="Hello")],
        )


@pytest.mark.asyncio
async def test_openai_provider_handles_timeout(monkeypatch) -> None:
    settings = Settings(ai_provider="openai", ai_api_key="some-key", ai_model="gpt-4o-mini")
    dummy = _DummyAsyncClient(exc=httpx.ReadTimeout("timeout"))
    monkeypatch.setattr(httpx, "AsyncClient", lambda timeout: dummy)

    provider = OpenAICompatibleProvider(settings)
    with pytest.raises(AIServiceTimeoutError):
        await provider.generate_reply(
            system_prompt="Be helpful.",
            messages=[ChatTurn(role="user", content="Hello")],
        )
