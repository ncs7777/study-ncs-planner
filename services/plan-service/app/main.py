import socket
from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.database import create_tables, db_is_alive
from app import models
from app.events import consumer, rabbitmq_is_alive
from app.monitoring import setup_logging, setup_metrics
from app.routes import router, internal_router

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
    consumer.start()
    yield
    consumer.stop()


app = FastAPI(
    title="Study Plan Service",
    description="Study Necessary Planner: плани, розклад, дедлайни, іспити, контрольні, прогрес",
    version="2.0.0",
    docs_url="/api/plans/docs",
    openapi_url="/api/plans/openapi.json",
    lifespan=lifespan,
)

setup_metrics(app)


@app.get("/api/plans/health")
def health():
    return {
        "service": "plan-service",
        "status": "ok",
        "pod": socket.gethostname(),
        "database": "ok" if db_is_alive() else "down",
        "rabbitmq": "ok" if rabbitmq_is_alive() else "down",
    }


app.include_router(router)
app.include_router(internal_router)
