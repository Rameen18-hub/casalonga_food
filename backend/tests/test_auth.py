"""
Tests for per-user authentication (login, user creation, token validation).

Audit finding addressed: "Single shared API key today, not per-user
accounts."
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ["API_KEY"] = "test-key-123"
os.environ["DATABASE_URL"] = "sqlite:///./test_auth.db"
os.environ["SESSION_SECRET"] = "test-session-secret"

from app.main import app
from app.database import Base, SessionLocal, engine, get_db


def override_get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def _fresh_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def _create_user(client, username="alice", password="supersecret123", role="reviewer", auth_headers=None):
    headers = auth_headers or {"X-API-Key": "test-key-123"}
    return client.post(
        "/api/auth/users",
        json={"username": username, "password": password, "role": role},
        headers=headers,
    )


def test_create_user_and_login(client):
    resp = _create_user(client)
    assert resp.status_code == 200
    assert resp.json()["username"] == "alice"

    login_resp = client.post("/api/auth/login", json={"username": "alice", "password": "supersecret123"})
    assert login_resp.status_code == 200
    data = login_resp.json()
    assert "access_token" in data
    assert data["username"] == "alice"


def test_login_wrong_password_rejected(client):
    _create_user(client)
    resp = client.post("/api/auth/login", json={"username": "alice", "password": "wrong-password"})
    assert resp.status_code == 401


def test_login_unknown_user_rejected(client):
    resp = client.post("/api/auth/login", json={"username": "ghost", "password": "whatever123"})
    assert resp.status_code == 401


def test_bearer_token_grants_access_to_protected_route(client):
    _create_user(client)
    login_resp = client.post("/api/auth/login", json={"username": "alice", "password": "supersecret123"})
    token = login_resp.json()["access_token"]

    me_resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["username"] == "alice"


def test_invalid_bearer_token_rejected(client):
    resp = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert resp.status_code == 401


def test_legacy_api_key_still_works_for_invoices_list(client):
    """Backwards compatibility: existing X-API-Key integrations keep working."""
    resp = client.get("/api/invoices", headers={"X-API-Key": "test-key-123"})
    assert resp.status_code == 200


def test_duplicate_username_rejected(client):
    _create_user(client, username="bob")
    resp = _create_user(client, username="bob")
    assert resp.status_code == 409


def test_short_password_rejected(client):
    resp = _create_user(client, username="shortpw", password="short")
    assert resp.status_code == 400
