from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from npc_brain.app import create_app
from npc_brain.config import DEFAULT_PERSONA_PATH, Settings


CALLER_KEY = "a" * 64


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        db_path=tmp_path / "brain.sqlite3",
        llm_provider="placeholder",
        gemini_api_key=None,
        internal_token=None,
        persona_path=DEFAULT_PERSONA_PATH,
    )


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client
