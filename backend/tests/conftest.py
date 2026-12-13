from pathlib import Path
from uuid import uuid4
import os

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def application(tmp_path: Path):
    db_url = os.environ.get("JEBITRADE_TEST_DATABASE_URL")
    settings = Settings(_env_file=None, app_env="test", database_url=db_url or f"sqlite:///{tmp_path / 'test.sqlite3'}",
                        enable_demo=True, frontend_origins="http://localhost:3000", background_monitor=False,
                        demo_secret=uuid4().hex * 2, supabase_url="https://auth.example.test", supabase_publishable_key="test-publishable")
    return create_app(settings)


@pytest.fixture
def client(application):
    with TestClient(application) as connection:
        yield connection


@pytest.fixture
def demo(client):
    response = client.post("/v1/auth/demo")
    assert response.status_code == 201, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}
