import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import main as app_main
from app.auth.identity import Identity, current_identity
from app.main import create_app
from app.store.requests import InMemoryRequestStore

# Contract checks that need no database: health, and the docs switch. The subnet and VPC routes are project-scoped
# and are tested against PostgreSQL in tests/db/test_subnet_api.py (B.2, C9-1).
_app = create_app(store=InMemoryRequestStore())
_app.dependency_overrides[current_identity] = lambda: Identity(user_id=uuid.UUID(int=1), login="contract-test")
client = TestClient(_app)


def test_docs_are_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    # Production settings: persistent store with a database URL. The startup checks need a live database (I02) and
    # are stubbed here, because this test asserts only the docs switch. The docs routes never touch the database.
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("SBE_STORE", "postgres")
    monkeypatch.setattr(app_main, "run_startup_checks", lambda settings, engine: None)
    engine = create_engine("postgresql+psycopg://unused:unused@127.0.0.1:1/unused")
    client_without_docs = TestClient(create_app(engine=engine))
    assert client_without_docs.get("/docs").status_code == 404
    assert client_without_docs.get("/openapi.json").status_code == 404


def test_docs_are_on_only_for_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")
    client_local = TestClient(create_app())
    assert client_local.get("/docs").status_code == 200


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
