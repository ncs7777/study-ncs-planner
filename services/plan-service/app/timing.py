from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SESSION_KINDS, Plan, Task, TypeSetting

DEFAULTS = {
    "lecture": (90, 10),
    "practice": (90, 10),
    "reading": (45, 10),
    "exam_prep": (120, 15),
    "self_study": (60, 10),
}


def get_settings(user_id: int, db: Session) -> dict[str, tuple[int, int]]:
    rows = db.scalars(select(TypeSetting).where(TypeSetting.user_id == user_id)).all()
    return {**DEFAULTS, **{r.kind: (r.duration_min, r.break_min) for r in rows}}


def find_conflicts(plan: Plan, task: Task, settings: dict) -> list[str]:
    if task.kind not in SESSION_KINDS:
        return []

    def busy_until(t: Task):
        return t.ends_at + timedelta(minutes=settings[t.kind][1])

    return [
        f"«{other.title}» ({other.starts_at:%d.%m %H:%M}–{other.ends_at:%H:%M})"
        for other in plan.tasks
        if other.id != task.id and other.kind in SESSION_KINDS
        and task.starts_at < busy_until(other) and other.starts_at < busy_until(task)
    ]
