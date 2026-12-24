from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import events
from app.access import LEVELS, require_plan, require_task
from app.database import get_db
from app.models import EVENT_KINDS, SESSION_KINDS, Plan, SharedAccess, Task, TypeSetting
from app.monitoring import TASKS_COMPLETED
from app.schemas import (InternalPlan, PlanCreate, PlanOut, PlanProgress, PlanUpdate, ProgressOut,
                         ScheduleItem, TaskCreate, TaskOut, TaskSaved, TaskUpdate, TypeSettingItem)
from app.security import CurrentUser, get_current_user
from app.timing import find_conflicts, get_settings

router = APIRouter(prefix="/api/plans", tags=["plans"])

internal_router = APIRouter(prefix="/internal", tags=["internal"])

MAX_SCHEDULE_DAYS = 62


def percent_of(done: int, total: int) -> int:
    return round(done * 100 / total) if total else 0


def task_fields(task: Task, level: str) -> dict:
    fields = TaskOut.model_validate(task).model_dump()
    if LEVELS[level] < LEVELS["editor"]:
        fields["notes"] = None
    return fields


def editor_name(user: CurrentUser, plan: Plan) -> str | None:
    return None if user.id == plan.user_id else user.name


def plan_out(plan: Plan, level: str) -> PlanOut:
    done = sum(t.is_done for t in plan.tasks)
    return PlanOut(
        id=plan.id, title=plan.title, description=plan.description, owner_name=plan.owner_name,
        access=level, created_at=plan.created_at,
        tasks=[TaskOut(**task_fields(t, level)) for t in plan.tasks],
        total=len(plan.tasks), done=done, percent=percent_of(done, len(plan.tasks)),
    )


def shared_levels(user_id: int, db: Session) -> dict[int, str]:
    rows = db.execute(select(SharedAccess.plan_id, SharedAccess.level).where(
        SharedAccess.user_id == user_id, SharedAccess.level.is_not(None))).all()
    return {plan_id: level for plan_id, level in rows}


def announce(background: BackgroundTasks, plan: Plan, user: CurrentUser, text: str) -> None:
    background.add_task(events.publish, "plan.changed", {
        "plan_id": plan.id, "plan_title": plan.title,
        "user_id": user.id, "user_name": user.name, "text": text,
    })


def calc_progress(user_id: int, db: Session) -> ProgressOut:
    plans = db.scalars(select(Plan).where(Plan.user_id == user_id).order_by(Plan.created_at)).all()
    by_plan = []
    total = done = 0
    upcoming = []
    today = date.today()
    for plan in plans:
        p_total = len(plan.tasks)
        p_done = sum(t.is_done for t in plan.tasks)
        by_plan.append(PlanProgress(title=plan.title, total=p_total, done=p_done,
                                    percent=percent_of(p_done, p_total)))
        total += p_total
        done += p_done
        upcoming += [t.starts_at.date() for t in plan.tasks
                     if t.kind in EVENT_KINDS and not t.is_done and t.starts_at.date() >= today]
    return ProgressOut(
        user_id=user_id, plans=len(plans), total_tasks=total, done_tasks=done,
        percent=percent_of(done, total), next_deadline=min(upcoming, default=None), by_plan=by_plan,
    )


@router.get("/", response_model=list[PlanOut])
def list_plans(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    plans = db.scalars(select(Plan).where(Plan.user_id == user.id).order_by(Plan.created_at)).all()
    return [plan_out(p, "owner") for p in plans]


@router.post("/", response_model=PlanOut, status_code=status.HTTP_201_CREATED)
def create_plan(data: PlanCreate, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    plan = Plan(user_id=user.id, owner_name=user.name, title=data.title, description=data.description)
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan_out(plan, "owner")


@router.get("/shared", response_model=list[PlanOut])
def shared_plans(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    levels = shared_levels(user.id, db)
    plans = db.scalars(select(Plan).where(Plan.id.in_(list(levels))).order_by(Plan.created_at)).all()
    return [plan_out(p, levels[p.id]) for p in plans]


@router.get("/progress", response_model=ProgressOut)
def my_progress(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return calc_progress(user.id, db)


@router.get("/schedule", response_model=list[ScheduleItem])
def schedule(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"), shared: bool = False,
             user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if not 0 <= (date_to - date_from).days <= MAX_SCHEDULE_DAYS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Період має бути від 0 до {MAX_SCHEDULE_DAYS} днів")
    levels = {plan_id: "owner" for plan_id in db.scalars(select(Plan.id).where(Plan.user_id == user.id)).all()}
    if shared:
        levels.update(shared_levels(user.id, db))
    tasks = db.scalars(
        select(Task).where(
            Task.plan_id.in_(list(levels)),
            Task.starts_at >= datetime.combine(date_from, time.min),
            Task.starts_at < datetime.combine(date_to + timedelta(days=1), time.min),
        ).order_by(Task.starts_at)
    ).all()
    return [ScheduleItem(**task_fields(t, levels[t.plan_id]), plan_title=t.plan.title, access=levels[t.plan_id])
            for t in tasks]


def settings_out(user_id: int, db: Session) -> list[TypeSettingItem]:
    current = get_settings(user_id, db)
    return [TypeSettingItem(kind=k, duration_min=current[k][0], break_min=current[k][1]) for k in SESSION_KINDS]


@router.get("/settings", response_model=list[TypeSettingItem])
def read_settings(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return settings_out(user.id, db)


@router.put("/settings", response_model=list[TypeSettingItem])
def save_settings(data: list[TypeSettingItem], user: CurrentUser = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    rows = {r.kind: r for r in db.scalars(select(TypeSetting).where(TypeSetting.user_id == user.id)).all()}
    for item in data:
        row = rows.get(item.kind)
        if row:
            row.duration_min, row.break_min = item.duration_min, item.break_min
        else:
            rows[item.kind] = TypeSetting(user_id=user.id, kind=item.kind,
                                          duration_min=item.duration_min, break_min=item.break_min)
            db.add(rows[item.kind])
    db.commit()
    return settings_out(user.id, db)


@router.get("/{plan_id}", response_model=PlanOut)
def get_plan(plan_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    plan, level = require_plan(plan_id, user.id, "observer", db)
    return plan_out(plan, level)


@router.patch("/{plan_id}", response_model=PlanOut)
def update_plan(plan_id: int, data: PlanUpdate, background: BackgroundTasks,
                user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    plan, level = require_plan(plan_id, user.id, "owner", db)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("title"):
        plan.title = changes["title"]
    if "description" in changes:
        plan.description = (changes["description"] or "").strip() or None
    db.commit()
    db.refresh(plan)
    announce(background, plan, user, "змінено назву або опис плану")
    return plan_out(plan, level)


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_plan(plan_id: int, background: BackgroundTasks,
                user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    plan, _ = require_plan(plan_id, user.id, "owner", db)
    db.execute(delete(SharedAccess).where(SharedAccess.plan_id == plan_id))
    db.delete(plan)
    db.commit()
    background.add_task(events.publish, "plan.deleted", {"plan_id": plan_id})
    return Response(status_code=status.HTTP_204_NO_CONTENT, background=background)


def saved(task: Task, plan: Plan, settings: dict) -> TaskSaved:
    return TaskSaved(**TaskOut.model_validate(task).model_dump(), conflicts=find_conflicts(plan, task, settings))


@router.post("/{plan_id}/tasks", response_model=TaskSaved, status_code=status.HTTP_201_CREATED)
def add_task(plan_id: int, data: TaskCreate, background: BackgroundTasks,
             user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    plan, _ = require_plan(plan_id, user.id, "editor", db)
    settings = get_settings(plan.user_id, db)
    duration = (data.duration_min or settings[data.kind][0]) if data.kind in SESSION_KINDS else None
    task = Task(plan_id=plan.id, title=data.title, kind=data.kind, starts_at=data.starts_at,
                duration_min=duration, notes=data.notes, updated_by=editor_name(user, plan))
    db.add(task)
    db.commit()
    db.refresh(task)
    db.refresh(plan)
    announce(background, plan, user, f"додано «{task.title}»")
    return saved(task, plan, settings)


@router.patch("/tasks/{task_id}", response_model=TaskSaved)
def update_task(task_id: int, data: TaskUpdate, background: BackgroundTasks,
                user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    task, plan = require_task(task_id, user.id, db)
    was_done = task.is_done
    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if value is None and field != "notes":
            continue
        setattr(task, field, value)
    settings = get_settings(plan.user_id, db)
    if task.kind not in SESSION_KINDS:
        task.duration_min = None
    elif not task.duration_min:
        task.duration_min = settings[task.kind][0]
    task.updated_by = editor_name(user, plan)
    db.commit()
    db.refresh(task)
    db.refresh(plan)

    if task.is_done and not was_done:
        TASKS_COMPLETED.inc()
        who = {"user_id": plan.user_id, "user_name": plan.owner_name}
        background.add_task(events.publish, "task.completed", {
            **who, "task_id": task.id, "task_title": task.title,
            "plan_id": plan.id, "plan_title": plan.title,
        })
        if all(t.is_done for t in plan.tasks):
            background.add_task(events.publish, "plan.completed", {
                **who, "plan_id": plan.id, "plan_title": plan.title, "tasks": len(plan.tasks),
            })
    if task.is_done != was_done:
        announce(background, plan, user, f"{'виконано' if task.is_done else 'знято позначку з'} «{task.title}»")
    elif changes:
        announce(background, plan, user, f"змінено «{task.title}»")
    return saved(task, plan, settings)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, background: BackgroundTasks,
                user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    task, plan = require_task(task_id, user.id, db)
    announce(background, plan, user, f"видалено «{task.title}»")
    db.delete(task)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT, background=background)


@internal_router.get("/progress/{user_id}", response_model=ProgressOut)
def progress_for_service(user_id: int, db: Session = Depends(get_db)):
    return calc_progress(user_id, db)


@internal_router.get("/plans/{plan_id}", response_model=InternalPlan)
def plan_for_service(plan_id: int, db: Session = Depends(get_db)):
    plan = db.get(Plan, plan_id)
    if not plan:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "План не знайдено")
    return InternalPlan(id=plan.id, title=plan.title, owner_id=plan.user_id, owner_name=plan.owner_name)
