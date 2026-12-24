from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt

from app.security import JWT_ALGORITHM, JWT_SECRET, decode_access_token

USER = {"email": "Nikita@Gmail.com", "name": "Нікіта", "password": "secret123"}


def register(client, **overrides):
    return client.post("/api/auth/register", json={**USER, **overrides})


def login(client, email=USER["email"], password=USER["password"]):
    return client.post("/api/auth/login", data={"username": email, "password": password})


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def test_health(client):
    r = client.get("/api/auth/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["pod"]


def test_create_tables_retries_until_db_ready(monkeypatch):
    from app import database
    calls = []

    def flaky_create_all(bind):
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionError("database is starting")

    monkeypatch.setattr(database, "Base", SimpleNamespace(metadata=SimpleNamespace(create_all=flaky_create_all)))
    database.create_tables(attempts=5, delay=0)
    assert len(calls) == 3


def test_create_tables_gives_up(monkeypatch):
    from app import database

    def always_fail(bind):
        raise ConnectionError("database is down")

    monkeypatch.setattr(database, "Base", SimpleNamespace(metadata=SimpleNamespace(create_all=always_fail)))
    try:
        database.create_tables(attempts=2, delay=0)
    except ConnectionError:
        pass
    else:
        raise AssertionError("должна быть ошибка, если база так и не поднялась")


def test_metrics_endpoint(client):
    client.get("/api/auth/health")
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "http_requests_total" in r.text


def test_register_creates_user(client):
    r = register(client)
    assert r.status_code == 201
    data = r.json()
    assert data["email"] == "nikita@gmail.com"
    assert data["name"] == "Нікіта"
    assert "password" not in data and "password_hash" not in data


def test_register_duplicate_email(client):
    assert register(client).status_code == 201
    r = register(client, email="NIKITA@gmail.com")
    assert r.status_code == 409


def test_register_validation(client):
    assert register(client, password="123").status_code == 422
    assert register(client, email="not-an-email").status_code == 422
    assert register(client, name="").status_code == 422
    assert register(client, name="   ").status_code == 422


def test_login_returns_jwt_with_user_data(client):
    user_id = register(client).json()["id"]
    r = login(client, email="nikita@gmail.com")
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    payload = decode_access_token(body["access_token"])
    assert payload["sub"] == str(user_id)
    assert payload["email"] == "nikita@gmail.com"
    assert payload["name"] == "Нікіта"
    assert payload["exp"] > payload["iat"]


def test_login_wrong_password(client):
    register(client)
    r = login(client, password="wrong-password")
    assert r.status_code == 401
    assert r.json()["detail"] == "Невірний email або пароль"


def test_login_unknown_user(client):
    assert login(client, email="nobody@gmail.com").status_code == 401


def test_password_is_hashed(client, session_factory):
    from app.models import User
    register(client)
    with session_factory() as db:
        user = db.query(User).one()
        assert user.password_hash != USER["password"]
        assert user.password_hash.startswith("$2")


def test_me_with_token(client):
    register(client)
    token = login(client).json()["access_token"]
    r = client.get("/api/auth/me", headers=auth_header(token))
    assert r.status_code == 200
    assert r.json()["email"] == "nikita@gmail.com"


def test_me_without_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_with_fake_token(client):
    register(client)
    fake = jwt.encode({"sub": "1"}, "чужий-секрет", algorithm=JWT_ALGORITHM)
    assert client.get("/api/auth/me", headers=auth_header(fake)).status_code == 401
    assert client.get("/api/auth/me", headers=auth_header("abc.def.ghi")).status_code == 401


def test_me_with_expired_token(client):
    user_id = register(client).json()["id"]
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    expired = jwt.encode({"sub": str(user_id), "iat": past, "exp": past + timedelta(minutes=5)},
                         JWT_SECRET, algorithm=JWT_ALGORITHM)
    assert client.get("/api/auth/me", headers=auth_header(expired)).status_code == 401


def signed_in(client):
    register(client)
    return auth_header(login(client).json()["access_token"])


def test_update_profile_returns_new_token(client, published):
    h = signed_in(client)
    r = client.patch("/api/auth/me", json={"name": "Микита", "about": "4 курс, ШІ"}, headers=h)
    assert r.status_code == 200
    data = r.json()
    assert data["user"]["name"] == "Микита" and data["user"]["about"] == "4 курс, ШІ"
    assert decode_access_token(data["access_token"])["name"] == "Микита"
    assert published == [("user.updated", {"user_id": data["user"]["id"], "name": "Микита"})]


def test_update_about_only(client, published):
    h = signed_in(client)
    client.patch("/api/auth/me", json={"about": "текст"}, headers=h)
    data = client.patch("/api/auth/me", json={"about": ""}, headers=h).json()
    assert data["user"]["name"] == "Нікіта" and data["user"]["about"] is None
    assert published == []


def test_update_profile_validation(client):
    h = signed_in(client)
    assert client.patch("/api/auth/me", json={"name": "  "}, headers=h).status_code == 422
    assert client.patch("/api/auth/me", json={"about": "x" * 301}, headers=h).status_code == 422
    assert client.patch("/api/auth/me", json={"name": "Хтось"}).status_code == 401


def test_change_password(client):
    h = signed_in(client)
    url = "/api/auth/me/password"
    wrong = {"current_password": "не той", "new_password": "newsecret"}
    assert client.post(url, json=wrong, headers=h).status_code == 400
    ok = {"current_password": USER["password"], "new_password": "newsecret"}
    assert client.post(url, json=ok, headers=h).status_code == 204
    assert login(client).status_code == 401
    assert login(client, password="newsecret").status_code == 200


def test_delete_account(client, published):
    h = signed_in(client)
    user_id = client.get("/api/auth/me", headers=h).json()["id"]
    assert client.post("/api/auth/me/delete", json={"password": "не той"}, headers=h).status_code == 400
    assert published == []
    assert client.post("/api/auth/me/delete", json={"password": USER["password"]}, headers=h).status_code == 204
    assert published == [("user.deleted", {"user_id": user_id})]
    assert login(client).status_code == 401
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_account_is_kept_if_rabbitmq_down(client):
    h = signed_in(client)
    assert client.post("/api/auth/me/delete", json={"password": USER["password"]}, headers=h).status_code == 503
    assert login(client).status_code == 200


def test_find_user_by_email_for_social(client):
    register(client)
    data = client.get("/internal/users/by-email", params={"email": "NIKITA@gmail.com"}).json()
    assert data["name"] == "Нікіта" and "password_hash" not in data
    assert client.get("/internal/users/by-email", params={"email": "no@gmail.com"}).status_code == 404
