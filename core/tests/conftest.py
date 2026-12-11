from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from jarvis_core.api import create_app
from jarvis_core.auth import create_device
from jarvis_core.config import Settings
from jarvis_core.db import Database
from jarvis_core.providers import LLMProvider
from jarvis_core.providers.mock import MockProvider


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        data_dir=tmp_path,
        provider="mock",
        web_dist=tmp_path / "sem-web",
        allowed_dirs=[tmp_path / "notas"],
    )


@pytest.fixture
def db(settings: Settings) -> Database:
    d = Database(f"sqlite:///{settings.db_path}")
    d.migrate()
    return d


@pytest.fixture
def provider() -> LLMProvider:
    return MockProvider()


@pytest.fixture
def client(settings: Settings, db: Database, provider: LLMProvider) -> Iterator[TestClient]:
    app = create_app(settings, db, provider)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def token(db: Database) -> str:
    with db.sessionmaker() as s:
        _, tok = create_device(s, "teste")
    return tok


@pytest.fixture
def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
