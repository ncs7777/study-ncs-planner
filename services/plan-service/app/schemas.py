from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, NaiveDatetime, StringConstraints

SessionKind = Literal["lecture", "practice", "reading", "exam_prep", "self_study"]
TaskKind = Literal["lecture", "practice", "reading", "exam_prep", "self_study", "deadline", "exam", "test"]

PlanTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
TaskTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Duration = Annotated[int, Field(ge=5, le=480)]


class PlanCreate(BaseModel):
    title: PlanTitle
    description: str | None = Field(default=None, max_length=500)


class PlanUpdate(BaseModel):
    title: PlanTitle | None = None
    description: str | None = Field(default=None, max_length=500)


class TaskCreate(BaseModel):
    title: TaskTitle
    kind: TaskKind
    starts_at: NaiveDatetime
    duration_min: Duration | None = None
    notes: str | None = Field(default=None, max_length=500)


class TaskUpdate(BaseModel):
    title: TaskTitle | None = None
    kind: TaskKind | None = None
    starts_at: NaiveDatetime | None = None
    duration_min: Duration | None = None
    notes: str | None = Field(default=None, max_length=500)
    is_done: bool | None = None


class TaskOut(BaseModel):
    id: int
    plan_id: int
    title: str
    kind: str
    starts_at: datetime
    ends_at: datetime | None
    duration_min: int | None
    notes: str | None
    is_done: bool
    updated_by: str | None

    model_config = {"from_attributes": True}


class TaskSaved(TaskOut):
    conflicts: list[str] = []


class ScheduleItem(TaskOut):
    plan_title: str
    access: str


class PlanOut(BaseModel):
    id: int
    title: str
    description: str | None
    owner_name: str
    access: str
    created_at: datetime
    tasks: list[TaskOut]
    total: int
    done: int
    percent: int


class TypeSettingItem(BaseModel):
    kind: SessionKind
    duration_min: Duration
    break_min: int = Field(ge=0, le=120)


class PlanProgress(BaseModel):
    title: str
    total: int
    done: int
    percent: int


class ProgressOut(BaseModel):
    user_id: int
    plans: int
    total_tasks: int
    done_tasks: int
    percent: int
    next_deadline: date | None
    by_plan: list[PlanProgress] = []


class InternalPlan(BaseModel):
    id: int
    title: str
    owner_id: int
    owner_name: str
