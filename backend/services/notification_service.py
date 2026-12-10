from typing import Dict, Optional
from sqlalchemy.orm import Session

from backend.models import Notification, NotificationPreference, User


def notify_user(
    db: Session,
    *,
    user_id: int,
    title: str,
    message: str,
    category: str,
    link_url: Optional[str] = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        title=title[:180],
        message=message,
        category=category[:40],
        is_read=False,
        link_url=link_url,
    )
    db.add(notif)
    return notif


def notify_all_admins(
    db: Session,
    *,
    title: str,
    message: str,
    category: str,
    link_url: Optional[str] = None,
) -> None:
    admins = db.query(User).filter(User.role == "ADMIN", User.is_active.is_(True)).all()
    for admin in admins:
        notify_user(
            db,
            user_id=admin.id,
            title=title,
            message=message,
            category=category,
            link_url=link_url,
        )


def get_or_create_preferences(db: Session, user_id: int) -> NotificationPreference:
    pref = db.query(NotificationPreference).filter(NotificationPreference.user_id == user_id).first()
    if not pref:
        pref = NotificationPreference(user_id=user_id)
        db.add(pref)
        db.flush()
    return pref
