import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["RABBITMQ_URL"] = "amqp://guest:guest@127.0.0.1:1/"

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import events
from app.database import Base, get_db
from app.main import app
from app.security import JWT_ALGORITHM, JWT_SECRET

SCHEMAS = ["plan"]


def make_test_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def attach_schemas(dbapi_conn, _record):
        for schema in SCHEMAS:
            dbapi_conn.execute(f"ATTACH DATABASE ':memory:' AS {schema}")

    Base.metadata.create_all(engine)
    return engine


def make_token(user_id: int, name: str = "Нікіта") -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "email": f"user{user_id}@gmail.com", "name": name,
                       "iat": now, "exp": now + timedelta(minutes=30)}, JWT_SECRET, algorithm=JWT_ALGORITHM)


def headers(user_id: int = 1, name: str = "Нікіта") -> dict:
    return {"Authorization": f"Bearer {make_token(user_id, name)}"}


@pytest.fixture()
def client(monkeypatch):
    engine = make_test_engine()
    factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(events, "SessionLocal", factory)

    def test_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = test_db
    yield TestClient(app)
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture()
def published(monkeypatch):
    sent = []
    monkeypatch.setattr(events, "publish", lambda key, data: sent.append((key, data)) or True)
    return sent
