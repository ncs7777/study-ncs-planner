import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import plan_client
from app.achievements import get_achievements
from app.database import get_db
from app.models import Comment, ShareLink
from app.monitoring import SHARE_VIEWS
from app.schemas import (AchievementsOut, CommentCreate, CommentOut, LinkOut, PublicProgress,
                         SharedPageOut)
from app.security import CurrentUser, get_current_user, get_optional_user

router = APIRouter(prefix="/api/social", tags=["social"])

MAX_ACTIVE_LINKS = 20


def link_url(token: str) -> str:
    return f"share.html?t={token}"


def get_active_link(token: str, db: Session) -> ShareLink:
    link = db.scalar(select(ShareLink).where(ShareLink.token == token, ShareLink.revoked_at.is_(None)))
    if not link:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Посилання не знайдено або його відкликали")
    return link


def comment_out(c: Comment, link: ShareLink, viewer: CurrentUser | None) -> CommentOut:
    can_delete = viewer is not None and viewer.id in (c.author_id, link.user_id)
    return CommentOut(id=c.id, author_name=c.author_name, text=c.text,
                      created_at=c.created_at, can_delete=can_delete)


@router.get("/links", response_model=list[LinkOut])
def my_links(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(ShareLink, func.count(Comment.id))
        .outerjoin(Comment, Comment.link_id == ShareLink.id)
        .where(ShareLink.user_id == user.id, ShareLink.revoked_at.is_(None))
        .group_by(ShareLink.id)
        .order_by(ShareLink.created_at.desc())
    ).all()
    return [LinkOut(id=l.id, token=l.token, url=link_url(l.token), created_at=l.created_at, comments_count=n)
            for l, n in rows]


@router.post("/links", response_model=LinkOut, status_code=status.HTTP_201_CREATED)
def create_link(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    active = db.scalar(select(func.count()).select_from(ShareLink)
                       .where(ShareLink.user_id == user.id, ShareLink.revoked_at.is_(None)))
    if active >= MAX_ACTIVE_LINKS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"Максимум {MAX_ACTIVE_LINKS} активних посилань. Відкличте старі.")
    link = ShareLink(user_id=user.id, owner_name=user.name, token=secrets.token_urlsafe(16))
    db.add(link)
    db.commit()
    db.refresh(link)
    return LinkOut(id=link.id, token=link.token, url=link_url(link.token),
                   created_at=link.created_at, comments_count=0)


@router.delete("/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_link(link_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    link = db.scalar(select(ShareLink).where(
        ShareLink.id == link_id, ShareLink.user_id == user.id, ShareLink.revoked_at.is_(None)))
    if not link:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Посилання не знайдено")
    link.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/achievements", response_model=AchievementsOut)
def my_achievements(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_achievements(user.id, db)


@router.get("/shared/{token}", response_model=SharedPageOut)
def shared_page(token: str, viewer: CurrentUser | None = Depends(get_optional_user),
                db: Session = Depends(get_db)):
    link = get_active_link(token, db)
    SHARE_VIEWS.inc()

    progress, error = None, None
    try:
        progress = PublicProgress(**plan_client.get_progress(link.user_id))
    except plan_client.PlanServiceError:
        error = "Прогрес тимчасово недоступний, спробуйте пізніше"

    return SharedPageOut(
        owner_name=link.owner_name,
        created_at=link.created_at,
        progress=progress,
        progress_error=error,
        achievements=get_achievements(link.user_id, db),
        comments=[comment_out(c, link, viewer) for c in link.comments],
        can_comment=viewer is not None,
        is_owner=viewer is not None and viewer.id == link.user_id,
    )


@router.post("/shared/{token}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(token: str, data: CommentCreate,
                user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    link = get_active_link(token, db)
    text = data.text.strip()
    if not text:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Коментар порожній")
    comment = Comment(link_id=link.id, author_id=user.id, author_name=user.name, text=text)
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment_out(comment, link, user)


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(comment_id: int, user: CurrentUser = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    comment = db.get(Comment, comment_id)
    if not comment or user.id not in (comment.author_id, comment.link.user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Коментар не знайдено")
    db.delete(comment)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
