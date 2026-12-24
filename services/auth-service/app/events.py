import json
import logging
import os
import uuid
from datetime import datetime, timezone

import pika

from app.monitoring import EVENTS_PUBLISHED

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
EXCHANGE = "planner.events"

log = logging.getLogger("auth-service.events")


def _params() -> pika.URLParameters:
    params = pika.URLParameters(RABBITMQ_URL)
    params.connection_attempts = 1
    params.socket_timeout = 3
    params.blocked_connection_timeout = 3
    return params


def publish(routing_key: str, data: dict) -> bool:
    body = {"id": str(uuid.uuid4()), "event": routing_key, "occurred_at": datetime.now(timezone.utc).isoformat(), **data}
    try:
        connection = pika.BlockingConnection(_params())
        try:
            channel = connection.channel()
            channel.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
            channel.basic_publish(
                exchange=EXCHANGE,
                routing_key=routing_key,
                body=json.dumps(body, ensure_ascii=False).encode(),
                properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
            )
        finally:
            connection.close()
        log.info("Подію %s відправлено: %s", routing_key, data)
        EVENTS_PUBLISHED.labels(result="ok").inc()
        return True
    except Exception as e:
        log.warning("RabbitMQ недоступний, подію %s не відправлено: %s", routing_key, e)
        EVENTS_PUBLISHED.labels(result="failed").inc()
        return False


def rabbitmq_is_alive() -> bool:
    try:
        pika.BlockingConnection(_params()).close()
        return True
    except Exception:
        return False
