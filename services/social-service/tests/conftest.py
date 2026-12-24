import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["RABBITMQ_URL"] = "amqp://guest:guest@127.0.0.1:1/"
os.environ["PLAN_SERVICE_URL"] = "http://127.0.0.1:1"
os.environ["AUTH_SERVICE_URL"] = "http://127.0.0.1:1"

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import auth_client, events, live, plan_client
from app.database import Base, get_db
from app.main import app
from app.security import JWT_ALGORITHM, JWT_SECRET

SCHEMAS = ["social"]

PROGRESS = {
    "user_id": 1, "plans": 1, "total_tasks": 4, "done_tasks": 1, "percent": 25,
    "next_deadline": None, "by_plan": [{"title": "Сесія", "total": 4, "done": 1, "percent": 25}],
}


def make_test_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def attach_schemas(dbapi_conn, _record):
        for schema in SCHEMAS:
            dbapi_conn.execute(f"ATTACH DATABASE ':memory:' AS {schema}")

    Base.metadata.create_all(engine)
    return engine


def make_token(user_id: int, name: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "email": f"user{user_id}@gmail.com", "name": name,
                       "iat": now, "exp": now + timedelta(minutes=30)}, JWT_SECRET, algorithm=JWT_ALGORITHM)


def headers(user_id: int, name: str) -> dict:
    return {"Authorization": f"Bearer {make_token(user_id, name)}"}


@pytest.fixture()
def session_factory(monkeypatch):
    engine = make_test_engine()
    factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(events, "SessionLocal", factory)
    monkeypatch.setattr(live, "SessionLocal", factory)
    yield factory
    engine.dispose()


@pytest.fixture()
def client(session_factory):
    def test_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = test_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def fake_plan(monkeypatch):
    asked = []

    def get_progress(user_id):
        asked.append(user_id)
        return {**PROGRESS, "user_id": user_id}

    monkeypatch.setattr(plan_client, "get_progress", get_progress)
    return asked


@pytest.fixture()
def published(monkeypatch):
    sent = []
    monkeypatch.setattr(events, "publish", lambda key, data: sent.append((key, data)) or True)
    return sent


@pytest.fixture()
def world(monkeypatch, published):
    plans = {5: {"id": 5, "title": "Сесія", "owner_id": 1, "owner_name": "Нікіта"}}
    users = {"mama@gmail.com": {"id": 2, "email": "mama@gmail.com", "name": "Мама"},
             "friend@gmail.com": {"id": 3, "email": "friend@gmail.com", "name": "Друг"},
             "me@gmail.com": {"id": 1, "email": "me@gmail.com", "name": "Нікіта"}}
    monkeypatch.setattr(plan_client, "get_plan", plans.get)
    monkeypatch.setattr(auth_client, "find_user", users.get)
    return published
