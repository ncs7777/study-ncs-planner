import logging

from prometheus_client import Counter
from prometheus_fastapi_instrumentator import Instrumentator

EVENTS_PUBLISHED = Counter("auth_events_published_total",
                           "Події, відправлені в RabbitMQ (result: ok або failed)", ["result"])


class _HideMetricsRequests(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args if isinstance(record.args, tuple) else ()
        return not (len(args) >= 3 and str(args[2]).startswith("/metrics"))


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("pika").setLevel(logging.CRITICAL)
    logging.getLogger("uvicorn.access").addFilter(_HideMetricsRequests())


def setup_metrics(app) -> None:
    Instrumentator(excluded_handlers=["/metrics"]).instrument(app).expose(app, include_in_schema=False)
