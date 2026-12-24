import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://planner:change_me@localhost:5432/planner")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def db_is_alive() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def create_tables(attempts: int = 30, delay: float = 2.0) -> None:
    import logging
    import time

    log = logging.getLogger(__name__)
    for attempt in range(1, attempts + 1):
        try:
            Base.metadata.create_all(bind=engine)
            return
        except Exception as e:
            if attempt == attempts:
                raise
            log.warning("База не готова (%s), спроба %s/%s, повтор через %s с",
                        type(e).__name__, attempt, attempts, delay)
            time.sleep(delay)
