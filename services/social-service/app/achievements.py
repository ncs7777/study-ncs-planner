from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Achievement
from app.schemas import AchievementOut, AchievementsOut, BadgeOut

FEED_LIMIT = 20

BADGES = [
    ("first_task", "🎯", "Перше завдання", "Виконати перше завдання", lambda t, p: t >= 1),
    ("ten_tasks", "🔟", "10 завдань", "Виконати 10 різних завдань", lambda t, p: t >= 10),
    ("first_plan", "🏆", "План на 100%", "Повністю виконати план", lambda t, p: p >= 1),
    ("three_plans", "🎓", "Три плани", "Повністю виконати 3 плани", lambda t, p: p >= 3),
]


def get_achievements(user_id: int, db: Session) -> AchievementsOut:
    counts = dict(db.execute(
        select(Achievement.kind, func.count())
        .where(Achievement.user_id == user_id)
        .group_by(Achievement.kind)
    ).all())
    tasks_done = counts.get("task_completed", 0)
    plans_done = counts.get("plan_completed", 0)

    feed = db.scalars(
        select(Achievement)
        .where(Achievement.user_id == user_id)
        .order_by(Achievement.occurred_at.desc(), Achievement.id.desc())
        .limit(FEED_LIMIT)
    ).all()

    return AchievementsOut(
        badges=[BadgeOut(code=c, icon=i, title=t, description=d, earned=rule(tasks_done, plans_done))
                for c, i, t, d, rule in BADGES],
        feed=[AchievementOut.model_validate(a) for a in feed],
        tasks_done=tasks_done,
        plans_done=plans_done,
    )
