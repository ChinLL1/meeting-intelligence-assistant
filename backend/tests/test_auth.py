"""Registration, login, token refresh and logout."""

from datetime import timedelta

from sqlalchemy import update

from src import models
from src.db import SessionLocal
from src.security import hash_password, now, verify_password

from .conftest import register

COOKIE = "refresh_token"


def test_register_signs_in_and_returns_the_user(client):
    response = client.post("/api/auth/register", json={
        "email": "  Alice@Example.com ", "password": "correct horse", "name": "Alice"})
    assert response.status_code == 422  # surrounding spaces are not a valid address

    response = client.post("/api/auth/register", json={
        "email": "Alice@Example.com", "password": "correct horse", "name": "Alice"})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["tokenType"] == "bearer"
    assert body["expiresIn"] == 15 * 60
    assert body["user"] == {"id": body["user"]["id"], "email": "alice@example.com", "name": "Alice"}
    assert "password" not in response.text

    set_cookie = response.headers["set-cookie"]
    assert COOKIE in set_cookie and "HttpOnly" in set_cookie and "Path=/api/auth" in set_cookie

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['accessToken']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_register_rejects_duplicates_and_weak_input(client):
    register(client)
    payload = {"email": "ALICE@example.com", "password": "another password", "name": "Alice 2"}
    assert client.post("/api/auth/register", json=payload).status_code == 409

    for bad in [{"email": "not-an-email"}, {"password": "short"}, {"name": ""}]:
        body = {"email": "bob@example.com", "password": "long enough", "name": "Bob", **bad}
        assert client.post("/api/auth/register", json=body).status_code == 422, bad


def test_login_gives_the_same_error_for_wrong_password_and_unknown_email(client):
    register(client)
    client.cookies.clear()

    ok = client.post("/api/auth/login", json={"email": "Alice@example.com", "password": "correct horse"})
    assert ok.status_code == 200
    assert ok.json()["user"]["name"] == "Alice"

    wrong = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "nope"})
    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_protected_routes_need_a_valid_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/meetings").status_code == 401
    assert client.get("/api/meetings", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_refresh_rotates_the_token(client):
    register(client)
    first = client.cookies[COOKIE]

    response = client.post("/api/auth/refresh")
    assert response.status_code == 200
    second = client.cookies[COOKIE]
    assert second != first
    headers = {"Authorization": f"Bearer {response.json()['accessToken']}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 200

    # the old refresh token was used up by the rotation
    client.cookies.set(COOKIE, first)
    assert client.post("/api/auth/refresh").status_code == 401
    client.cookies.clear()
    assert client.post("/api/auth/refresh").status_code == 401


def test_refresh_rejects_an_expired_session(client):
    register(client)
    with SessionLocal() as session:
        session.execute(update(models.Session).values(expires_at=now() - timedelta(seconds=1)))
        session.commit()
    assert client.post("/api/auth/refresh").status_code == 401


def test_logout_revokes_the_session_and_its_access_token(client):
    headers = register(client)
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    refresh_token = client.cookies[COOKIE]

    assert client.post("/api/auth/logout").status_code == 204
    assert COOKIE not in client.cookies
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    client.cookies.set(COOKIE, refresh_token)
    assert client.post("/api/auth/refresh").status_code == 401
    # logging out twice is harmless
    assert client.post("/api/auth/logout").status_code == 204


def test_password_hashes_are_salted_and_verifiable():
    first, second = hash_password("correct horse"), hash_password("correct horse")
    assert first != second
    assert verify_password("correct horse", first)
    assert not verify_password("wrong", first)
    assert not verify_password("correct horse", "not-a-hash")
