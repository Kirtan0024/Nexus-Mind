"""Optional live AI API integration test.

Skipped by default so automated tests never spend API credits.
Run manually on Windows PowerShell:
    $env:RUN_LIVE_AI_TESTS="1"
    pytest tests/test_integration_live.py -v
"""

from __future__ import annotations

import os

import pytest

from backend.ai_service import ChatTurn, create_ai_provider
from backend.config import get_settings


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.getenv("RUN_LIVE_AI_TESTS") != "1",
    reason="Set RUN_LIVE_AI_TESTS=1 with a valid AI_API_KEY to run live API tests.",
)
async def test_live_ai_provider_response() -> None:
    settings = get_settings()
    assert settings.is_ai_configured, "AI_API_KEY must be set in .env for live integration tests."
    provider = create_ai_provider(settings)
    result = await provider.generate_reply(
        system_prompt="Reply briefly in one sentence.",
        messages=[ChatTurn(role="user", content="Say hello from NexusMind.")],
    )
    assert result.content.strip() != ""
