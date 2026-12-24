from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth_client, events, live, plan_client
from app.database import get_db
from app.models import PlanMessage, PlanShare
from app.schemas import MessageCreate, MessageOut, SharedWithMeOut, ShareCreate, ShareOut
from app.security import CurrentUser, get_current_user

router = APIRouter(prefix="/api/social", tags=["plans"])

MAX_SHARES = 50
LEVELS = {"observer": 1, "commenter": 2, "editor": 3, "owner": 4}


def fetch_plan(plan_id: int) -> dict | None:
    try:
        return plan_client.get_plan(plan_id)
    except plan_client.PlanServiceError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Сервіс планів тимчасово недоступний")


def require_owner(plan_id: int, user: CurrentUser) -> dict:
    plan = fetch_plan(plan_id)
    if not plan or plan["owner_id"] != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "План не знайдено")
    return plan


def require_level(plan_id: int, user: CurrentUser, need: str, db: Session) -> str:
    level = db.scalar(select(PlanShare.level).where(
        PlanShare.plan_id == plan_id, PlanShare.user_id == user.id))
    if not level:
        require_owner(plan_id, user)
        level = "owner"
    if LEVELS[level] < LEVELS[need]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Спостерігач може лише переглядати")
    return level


def announce(event: str, share: PlanShare, db: Session) -> None:
    ok = events.publish(event, {"plan_id": share.plan_id, "user_id": share.user_id, "level": share.level})
    if not ok:
        db.rollback()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Не вдалося змінити доступ, спробуйте пізніше")


@router.get("/plans/{plan_id}/access", response_model=list[ShareOut])
def list_access(plan_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    require_owner(plan_id, user)
    return db.scalars(select(PlanShare).where(PlanShare.plan_id == plan_id).order_by(PlanShare.id)).all()


@router.post("/plans/{plan_id}/access", response_model=ShareOut)
def grant_access(plan_id: int, data: ShareCreate,
                 user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    plan = require_owner(plan_id, user)
    try:
        target = auth_client.find_user(data.email)
    except auth_client.AuthServiceError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Сервіс користувачів тимчасово недоступний")
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Користувача з таким email немає. Нехай спочатку зареєструється")
    if target["id"] == user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Це ваш власний план")

    share = db.scalar(select(PlanShare).where(PlanShare.plan_id == plan_id, PlanShare.user_id == target["id"]))
    if share:
        share.level = data.level
    else:
        count = db.scalar(select(func.count()).select_from(PlanShare).where(PlanShare.plan_id == plan_id))
        if count >= MAX_SHARES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Максимум {MAX_SHARES} учасників")
        share = PlanShare(plan_id=plan_id, plan_title=plan["title"], owner_id=user.id, owner_name=user.name,
                          user_id=target["id"], user_name=target["name"], user_email=target["email"],
                          level=data.level)
        db.add(share)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Доступ уже надано, оновіть сторінку")
    announce("access.granted", share, db)
    db.commit()
    db.refresh(share)
    return share


@router.delete("/access/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_access(share_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    share = db.get(PlanShare, share_id)
    if not share or user.id not in (share.owner_id, share.user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Доступ не знайдено")
    announce("access.revoked", share, db)
    db.delete(share)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/shared-with-me", response_model=list[SharedWithMeOut])
def shared_with_me(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(PlanShare).where(PlanShare.user_id == user.id).order_by(PlanShare.id.desc())).all()


@router.get("/plans/{plan_id}/messages", response_model=list[MessageOut])
def list_messages(plan_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    level = require_level(plan_id, user, "observer", db)
    return [live.message_out(m, user.id, level == "owner") for m in live.last_messages(plan_id, db)]


@router.post("/plans/{plan_id}/messages", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
def add_message(plan_id: int, data: MessageCreate,
                user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    level = require_level(plan_id, user, "commenter", db)
    message = PlanMessage(plan_id=plan_id, author_id=user.id, author_name=user.name, kind="text", text=data.text)
    db.add(message)
    db.commit()
    db.refresh(message)
    return live.message_out(message, user.id, level == "owner")


@router.delete("/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_message(message_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    message = db.get(PlanMessage, message_id)
    if not message or message.kind != "text":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Повідомлення не знайдено")
    level = require_level(message.plan_id, user, "observer", db)
    if level != "owner" and message.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Можна видаляти лише свої повідомлення")
    db.delete(message)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/plans/{plan_id}/stream")
def stream(plan_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    level = require_level(plan_id, user, "observer", db)
    return StreamingResponse(
        live.event_stream(plan_id, user.id, level == "owner"),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
