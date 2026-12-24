import socket
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import create_tables, db_is_alive
from app import models
from app.events import consumer
from app.monitoring import setup_logging, setup_metrics
from app.plan_client import plan_service_is_alive
from app.plan_routes import router as plan_router
from app.routes import router

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
    consumer.start()
    yield
    consumer.stop()


app = FastAPI(
    title="Social Service",
    description="Study Necessary Planner: доступ до планів за ролями, обговорення наживо, посилання на прогрес, досягнення",
    version="2.0.0",
    docs_url="/api/social/docs",
    openapi_url="/api/social/openapi.json",
    lifespan=lifespan,
)

setup_metrics(app)


@app.get("/api/social/health")
def health():
    return {
        "service": "social-service",
        "status": "ok",
        "pod": socket.gethostname(),
        "database": "ok" if db_is_alive() else "down",
        "plan_service": "ok" if plan_service_is_alive() else "down",
        "rabbitmq": "ok" if consumer.connected else "down",
    }


app.include_router(router)
app.include_router(plan_router)
