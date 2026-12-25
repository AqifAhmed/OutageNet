import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.cli import create_account
from app.main import app
from app.services.auth import sessions


def test_health(client):
    response = client.get("health")
    assert response.json() == {"api": "ok", "database": "ok", "redis": "ok"}
    assert response.headers["X-Request-ID"]


def test_migrations_match_the_models():
    command.check(Config("alembic.ini"))


def test_residents_cannot_be_created_by_the_administrator_command(db):
    with pytest.raises(ValueError):
        create_account(db, "owner", "Sara Khan", "sara@example.com", "a-good-password")


def test_an_unexpected_error_is_reported_without_details(monkeypatch):
    def broken(*_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(sessions, "login", broken)
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post("/api/v1/auth/login", json={"email": "sara@example.com", "password": "x"})
    assert response.status_code == 500
    assert response.json() == {"code": "server_error", "message": "Something went wrong on the server"}
