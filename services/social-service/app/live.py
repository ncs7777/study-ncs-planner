import asyncio
import json
import time

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import PlanMessage, PlanShare
from app.schemas import MessageOut

HISTORY = 100
POLL_SECONDS = 1.0
PING_SECONDS = 15
MAX_SECONDS = 600


def message_out(m: PlanMessage, user_id: int, is_owner: bool) -> MessageOut:
    return MessageOut(id=m.id, author_name=m.author_name, kind=m.kind, text=m.text, created_at=m.created_at,
                      can_delete=m.kind == "text" and (is_owner or m.author_id == user_id))


def last_messages(plan_id: int, db: Session) -> list[PlanMessage]:
    rows = db.scalars(select(PlanMessage).where(PlanMessage.plan_id == plan_id)
                      .order_by(PlanMessage.id.desc()).limit(HISTORY)).all()
    return list(reversed(rows))


def poll(plan_id: int, user_id: int, is_owner: bool, sent: set[int]) -> dict | None:
    with SessionLocal() as db:
        level = "owner" if is_owner else db.scalar(select(PlanShare.level).where(
            PlanShare.plan_id == plan_id, PlanShare.user_id == user_id))
        if not level:
            return None
        rows = last_messages(plan_id, db)
        current = {m.id for m in rows}
        new = [message_out(m, user_id, is_owner).model_dump(mode="json") for m in rows if m.id not in sent]
        oldest = min(current, default=0)
        deleted = [i for i in sent if i not in current and i >= oldest]
        sent.clear()
        sent.update(current)
        return {"level": level, "messages": new, "deleted": deleted}


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def event_stream(plan_id: int, user_id: int, is_owner: bool):
    sent: set[int] = set()
    level = None
    started = last_sent = time.monotonic()
    while time.monotonic() - started < MAX_SECONDS:
        update = await run_in_threadpool(poll, plan_id, user_id, is_owner, sent)
        if update is None:
            yield sse("revoked", {})
            return
        if update["messages"] or update["deleted"] or update["level"] != level:
            level = update["level"]
            last_sent = time.monotonic()
            yield sse("update", update)
        elif time.monotonic() - last_sent > PING_SECONDS:
            last_sent = time.monotonic()
            yield ": ping\n\n"
        await asyncio.sleep(POLL_SECONDS)
