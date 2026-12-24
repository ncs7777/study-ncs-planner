from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints


class LinkOut(BaseModel):
    id: int
    token: str
    url: str
    created_at: datetime
    comments_count: int


class PlanProgress(BaseModel):
    title: str
    total: int
    done: int
    percent: int


class PublicProgress(BaseModel):
    plans: int
    total_tasks: int
    done_tasks: int
    percent: int
    next_deadline: date | None
    by_plan: list[PlanProgress] = []


class CommentCreate(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class CommentOut(BaseModel):
    id: int
    author_name: str
    text: str
    created_at: datetime
    can_delete: bool = False


class AchievementOut(BaseModel):
    kind: str
    title: str
    plan_title: str | None
    occurred_at: datetime

    model_config = {"from_attributes": True}


class BadgeOut(BaseModel):
    code: str
    icon: str
    title: str
    description: str
    earned: bool


class AchievementsOut(BaseModel):
    badges: list[BadgeOut]
    feed: list[AchievementOut]
    tasks_done: int
    plans_done: int


class SharedPageOut(BaseModel):
    owner_name: str
    created_at: datetime
    progress: PublicProgress | None
    progress_error: str | None = None
    achievements: AchievementsOut
    comments: list[CommentOut]
    can_comment: bool
    is_owner: bool


class ShareCreate(BaseModel):
    email: EmailStr
    level: Literal["observer", "commenter", "editor"]


class ShareOut(BaseModel):
    id: int
    user_name: str
    user_email: str
    level: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SharedWithMeOut(BaseModel):
    id: int
    plan_id: int
    plan_title: str
    owner_name: str
    level: str

    model_config = {"from_attributes": True}


class MessageCreate(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class MessageOut(BaseModel):
    id: int
    author_name: str
    kind: str
    text: str
    created_at: datetime
    can_delete: bool
