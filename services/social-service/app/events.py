import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timezone

import pika
from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.models import Achievement, Comment, PlanMessage, PlanShare, ShareLink
from app.monitoring import EVENTS_PROCESSED, EVENTS_PUBLISHED

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
EXCHANGE = "planner.events"
QUEUE = "social.events"
ROUTING_KEYS = ["task.completed", "plan.completed", "plan.changed", "plan.deleted",
                "user.updated", "user.deleted"]
RECONNECT_DELAY = 5

log = logging.getLogger("social-service.events")

KINDS = {"task.completed": "task_completed", "plan.completed": "plan_completed"}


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


def save_event(event: dict) -> bool:
    kind = KINDS[event["event"]]
    ref_id = int(event["task_id"] if kind == "task_completed" else event["plan_id"])
    user_id = int(event["user_id"])
    title = event["task_title"] if kind == "task_completed" else event["plan_title"]
    plan_title = event.get("plan_title") if kind == "task_completed" else None
    occurred = datetime.fromisoformat(event["occurred_at"]) if event.get("occurred_at") \
        else datetime.now(timezone.utc)

    with SessionLocal() as db:
        exists = db.scalar(select(Achievement.id).where(
            Achievement.user_id == user_id, Achievement.kind == kind, Achievement.ref_id == ref_id))
        if exists:
            return False
        db.add(Achievement(user_id=user_id, user_name=event.get("user_name") or f"#{user_id}",
                           kind=kind, ref_id=ref_id, title=title[:200],
                           plan_title=plan_title[:150] if plan_title else None, occurred_at=occurred))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return False
    return True


def save_change(event: dict) -> bool:
    plan_id = int(event["plan_id"])
    with SessionLocal() as db:
        if not db.scalar(select(PlanShare.id).where(PlanShare.plan_id == plan_id).limit(1)):
            return False
        if db.scalar(select(PlanMessage.id).where(PlanMessage.event_id == event["id"])):
            return False
        db.execute(update(PlanShare).where(PlanShare.plan_id == plan_id).values(plan_title=event["plan_title"]))
        db.add(PlanMessage(plan_id=plan_id, author_id=int(event["user_id"]), author_name=event["user_name"],
                           kind="change", text=event["text"][:500], event_id=event["id"]))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return False
    return True


def delete_plan(event: dict) -> bool:
    plan_id = int(event["plan_id"])
    with SessionLocal() as db:
        db.execute(delete(PlanShare).where(PlanShare.plan_id == plan_id))
        db.execute(delete(PlanMessage).where(PlanMessage.plan_id == plan_id))
        db.commit()
    return True


def rename_user(event: dict) -> bool:
    user_id, name = int(event["user_id"]), event["name"]
    with SessionLocal() as db:
        db.execute(update(PlanShare).where(PlanShare.owner_id == user_id).values(owner_name=name))
        db.execute(update(PlanShare).where(PlanShare.user_id == user_id).values(user_name=name))
        db.execute(update(PlanMessage).where(PlanMessage.author_id == user_id).values(author_name=name))
        db.execute(update(ShareLink).where(ShareLink.user_id == user_id).values(owner_name=name))
        db.execute(update(Comment).where(Comment.author_id == user_id).values(author_name=name))
        db.commit()
    return True


def delete_user(event: dict) -> bool:
    user_id = int(event["user_id"])
    with SessionLocal() as db:
        for link in db.scalars(select(ShareLink).where(ShareLink.user_id == user_id)).all():
            db.delete(link)
        db.flush()
        db.execute(delete(Comment).where(Comment.author_id == user_id))
        db.execute(delete(Achievement).where(Achievement.user_id == user_id))
        db.execute(delete(PlanMessage).where(PlanMessage.author_id == user_id))
        db.execute(delete(PlanShare).where(or_(PlanShare.owner_id == user_id, PlanShare.user_id == user_id)))
        db.commit()
    return True


HANDLERS = {"task.completed": save_event, "plan.completed": save_event,
            "plan.changed": save_change, "plan.deleted": delete_plan,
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
            log.info("Подія %s: %s", event.get("event"), "оброблено" if added else "пропущено")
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
