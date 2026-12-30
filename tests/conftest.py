"""Pytest fixtures using an isolated SQLite test database and mocked AI provider."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from backend.ai_service import AIResult, BaseAIProvider, ChatTurn, get_ai_service
from backend.config import Settings, get_settings
from backend.database import Base, create_db_engine, get_db
from backend.main import create_app


class FakeAIProvider(BaseAIProvider):
    """Deterministic mock AI provider for fast, free unit tests."""

    provider_name = "mock"

    def __init__(self, settings: Settings, reply_text: str = "Mock AI reply.") -> None:
        super().__init__(settings)
        self.reply_text = reply_text
        self.calls: list[dict[str, object]] = []
        self.error_to_raise: Exception | None = None

    async def generate_reply(
        self,
        *,
        system_prompt: str,
        messages: list[ChatTurn],
    ) -> AIResult:
        self.calls.append({"system_prompt": system_prompt, "messages": list(messages)})
        if self.error_to_raise is not None:
            raise self.error_to_raise
        return AIResult(content=self.reply_text, provider=self.provider_name, model="mock-model-1")


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_nexusmind.db"
    return Settings(
        environment="testing",
        database_url=f"sqlite:///{db_file.as_posix()}",
        ai_provider="gemini",
        ai_api_key="test-key-not-real",
        ai_model="gemini-2.5-flash",
        rate_limit_enabled=True,
        rate_limit_requests=30,
        rate_limit_window_seconds=60,
    )


@pytest.fixture()
def db_session(test_settings: Settings) -> Generator[Session, None, None]:
    test_engine = create_db_engine(test_settings.database_url)
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


@pytest.fixture()
def fake_ai(test_settings: Settings) -> FakeAIProvider:
    return FakeAIProvider(settings=test_settings)


@pytest.fixture()
def client(
    db_session: Session,
    fake_ai: FakeAIProvider,
    test_settings: Settings,
) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def override_get_ai_service() -> BaseAIProvider:
        return fake_ai

    def override_get_settings() -> Settings:
        return test_settings

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_ai_service] = override_get_ai_service
    app.dependency_overrides[get_settings] = override_get_settings

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
