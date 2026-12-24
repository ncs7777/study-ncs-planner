import socket
from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.database import create_tables, db_is_alive
from app import models
from app.events import rabbitmq_is_alive
from app.monitoring import setup_logging, setup_metrics
from app.routes import internal_router, router

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
    yield


app = FastAPI(
    title="Auth Service",
    description="Study Necessary Planner: реєстрація, вхід, JWT, профіль",
    version="2.0.0",
    docs_url="/api/auth/docs",
    openapi_url="/api/auth/openapi.json",
    lifespan=lifespan,
)

setup_metrics(app)
app.include_router(router)
app.include_router(internal_router)


@app.get("/api/auth/health")
def health():
    return {
        "service": "auth-service",
        "status": "ok",
        "pod": socket.gethostname(),
        "database": "ok" if db_is_alive() else "down",
        "rabbitmq": "ok" if rabbitmq_is_alive() else "down",
    }
