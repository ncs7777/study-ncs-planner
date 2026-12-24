from datetime import datetime, timedelta, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

SESSION_KINDS = ("lecture", "practice", "reading", "exam_prep", "self_study")
EVENT_KINDS = ("deadline", "exam", "test")


def utc_now():
    return datetime.now(timezone.utc)


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = {"schema": "plan"}

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    owner_name: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    tasks: Mapped[list["Task"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", order_by="Task.starts_at"
    )


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = {"schema": "plan"}

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plan.plans.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))
    starts_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    plan: Mapped[Plan] = relationship(back_populates="tasks")

    @property
    def ends_at(self) -> datetime | None:
        return self.starts_at + timedelta(minutes=self.duration_min) if self.duration_min else None


class TypeSetting(Base):
    __tablename__ = "type_settings"
    __table_args__ = (UniqueConstraint("user_id", "kind", name="uq_setting_once"), {"schema": "plan"})

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(String(20))
    duration_min: Mapped[int] = mapped_column(Integer)
    break_min: Mapped[int] = mapped_column(Integer)


class SharedAccess(Base):
    __tablename__ = "shared_access"
    __table_args__ = (UniqueConstraint("plan_id", "user_id", name="uq_access_once"), {"schema": "plan"})

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    event_ts: Mapped[float] = mapped_column(Float)
