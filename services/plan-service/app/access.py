from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Plan, SharedAccess, Task

LEVELS = {"observer": 1, "commenter": 2, "editor": 3, "owner": 4}


def get_level(plan: Plan, user_id: int, db: Session) -> str | None:
    if plan.user_id == user_id:
        return "owner"
    return db.scalar(select(SharedAccess.level).where(
        SharedAccess.plan_id == plan.id, SharedAccess.user_id == user_id))


def require_plan(plan_id: int, user_id: int, need: str, db: Session) -> tuple[Plan, str]:
    plan = db.get(Plan, plan_id)
    level = get_level(plan, user_id, db) if plan else None
    if not level:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "План не знайдено")
    if LEVELS[level] < LEVELS[need]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Недостатньо прав для цієї дії")
    return plan, level


def require_task(task_id: int, user_id: int, db: Session) -> tuple[Task, Plan]:
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запис не знайдено")
    try:
        plan, _ = require_plan(task.plan_id, user_id, "editor", db)
    except HTTPException as e:
        if e.status_code == status.HTTP_404_NOT_FOUND:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Запис не знайдено")
        raise
    return task, plan
