import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timezone

import pika
from sqlalchemy import delete, select, update

from app.database import SessionLocal
from app.models import Plan, SharedAccess, TypeSetting
from app.monitoring import EVENTS_PROCESSED, EVENTS_PUBLISHED

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
EXCHANGE = "planner.events"

QUEUE = "plan.events"
ROUTING_KEYS = ["access.granted", "access.revoked", "user.updated", "user.deleted"]
RECONNECT_DELAY = 5

log = logging.getLogger("plan-service.events")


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


def save_access(event: dict) -> bool:
    plan_id, user_id = int(event["plan_id"]), int(event["user_id"])
    level = event["level"] if event["event"] == "access.granted" else None
    ts = datetime.fromisoformat(event["occurred_at"]).timestamp()
    with SessionLocal() as db:
        row = db.scalar(select(SharedAccess).where(
            SharedAccess.plan_id == plan_id, SharedAccess.user_id == user_id))
        if row and row.event_ts >= ts:
            return False
        if row:
            row.level, row.event_ts = level, ts
        else:
            db.add(SharedAccess(plan_id=plan_id, user_id=user_id, level=level, event_ts=ts))
        db.commit()
    return True


def rename_user(event: dict) -> bool:
    with SessionLocal() as db:
        db.execute(update(Plan).where(Plan.user_id == int(event["user_id"])).values(owner_name=event["name"]))
        db.commit()
    return True


def delete_user(event: dict) -> bool:
    user_id = int(event["user_id"])
    with SessionLocal() as db:
        plans = db.scalars(select(Plan).where(Plan.user_id == user_id)).all()
        plan_ids = [p.id for p in plans]
        for plan in plans:
            db.delete(plan)
        db.execute(delete(SharedAccess).where(SharedAccess.plan_id.in_(plan_ids)))
        db.execute(delete(SharedAccess).where(SharedAccess.user_id == user_id))
        db.execute(delete(TypeSetting).where(TypeSetting.user_id == user_id))
        db.commit()
    for plan_id in plan_ids:
        publish("plan.deleted", {"plan_id": plan_id})
    return True


HANDLERS = {"access.granted": save_access, "access.revoked": save_access,
            "user.updated": rename_user, "user.deleted": delete_user}


def handle(event: dict) -> bool:
    return HANDLERS[event["event"]](event)


class EventConsumer(threading.Thread):
    def __init__(self):
        super().__init__(name="rabbitmq-consumer", daemon=True)
        self.connected = False
        self._stopping = False
        self._connection = None

    def run(self):
        while not self._stopping:
            try:
                self._consume()
            except Exception as e:
                if not self._stopping:
                    log.warning("RabbitMQ недоступний (%s), повтор через %s с", e, RECONNECT_DELAY)
            self.connected = False
            if not self._stopping:
                time.sleep(RECONNECT_DELAY)

    def _consume(self):
        params = pika.URLParameters(RABBITMQ_URL)
        params.heartbeat = 30
        self._connection = pika.BlockingConnection(params)
        channel = self._connection.channel()
        channel.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
        channel.queue_declare(QUEUE, durable=True)
        for key in ROUTING_KEYS:
            channel.queue_bind(QUEUE, EXCHANGE, routing_key=key)
        channel.basic_qos(prefetch_count=10)
        channel.basic_consume(QUEUE, self._on_message)
        self.connected = True
        log.info("Підключено до RabbitMQ, слухаю чергу %s", QUEUE)
        channel.start_consuming()

    def _on_message(self, channel, method, properties, body):
        try:
            event = json.loads(body)
            added = handle(event)
            log.info("Подія %s: %s", event.get("event"), "оброблено" if added else "дубль, пропущено")
            EVENTS_PROCESSED.labels(result="added" if added else "duplicate").inc()
            channel.basic_ack(method.delivery_tag)
        except (ValueError, KeyError, TypeError) as e:
            log.error("Некоректна подія, відкинуто: %s (%s)", body[:200], e)
            channel.basic_nack(method.delivery_tag, requeue=False)
            EVENTS_PROCESSED.labels(result="rejected").inc()
        except Exception as e:
            log.error("Не вдалося зберегти подію, повертаю в чергу: %s", e)
            channel.basic_nack(method.delivery_tag, requeue=True)
            EVENTS_PROCESSED.labels(result="retry").inc()
            time.sleep(2)

    def stop(self):
        self._stopping = True
        conn = self._connection
        if conn and conn.is_open:
            try:
                conn.add_callback_threadsafe(conn.close)
            except Exception:
                pass


consumer = EventConsumer()
