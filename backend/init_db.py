from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import Base, SessionLocal, engine
from backend.models import (
    AdminProfile,
    GuestIdSequence,
    NotificationPreference,
    SystemSetting,
    User,
)
from backend.security import hash_password
from backend.utils.helpers import log_activity


DEFAULT_SETTINGS = {
    "pg_name": ("Royal Haven Luxury PG", "Display name of the Paying Guest residence"),
    "pg_tagline": ("Refined Paying Guest Living", "Subheading used on portal and receipts"),
    "pg_address": ("42 Residency Road, Indiranagar, Bengaluru - 560038", "Address printed on receipts"),
    "pg_phone": ("+91 98765 43210", "Official PG phone number"),
    "pg_email": ("concierge@royalhavenpg.example", "Official PG email address"),
    "currency_symbol": ("INR", "Currency code"),
    "default_rent_due_day": ("5", "Default day of month when rent is due"),
    "default_late_fee_per_day": ("50.00", "Default daily late fee after grace period"),
    "default_grace_days": ("3", "Default grace period days after due date"),
    "reminder_days_before_csv": ("5,2,0", "Days before due date to send rent reminders"),
    "notice_period_days": ("30", "Standard checkout notice period in days"),
}


def seed_defaults(db: Session) -> None:
    if not db.query(GuestIdSequence).filter(GuestIdSequence.id == 1).first():
        db.add(GuestIdSequence(id=1, last_number=0))

    for key, (val, desc) in DEFAULT_SETTINGS.items():
        if not db.query(SystemSetting).filter(SystemSetting.setting_key == key).first():
            db.add(SystemSetting(setting_key=key, setting_value=val, description=desc))
    db.flush()


def ensure_initial_admin(db: Session, force_create: bool = False) -> bool:
    """Create the initial admin account once if no admin exists."""
    settings = get_settings()
    seed_defaults(db)

    existing_admin = db.query(User).filter(User.role == "ADMIN").first()
    if existing_admin:
        db.commit()
        return False

    if not settings.ADMIN_AUTO_BOOTSTRAP and not force_create:
        db.commit()
        return False

    admin_user = User(
        username=settings.INITIAL_ADMIN_USERNAME,
        role="ADMIN",
        password_hash=hash_password(settings.INITIAL_ADMIN_PASSWORD),
        is_active=True,
        must_change_password=True,
        token_version=1,
    )
    db.add(admin_user)
    db.flush()

    db.add(
        AdminProfile(
            user_id=admin_user.id,
            full_name="PG Owner & Administrator",
            email=settings.PG_EMAIL,
            phone=settings.PG_PHONE,
            designation="Owner & Administrator",
        )
    )
    db.add(NotificationPreference(user_id=admin_user.id))
    log_activity(
        db,
        user_id=admin_user.id,
        role="ADMIN",
        action="INITIAL_ADMIN_BOOTSTRAPPED",
        module="Auth",
        record_id=str(admin_user.id),
        description="Initial administrator account created. Password change required on first login.",
    )
    db.commit()
    return True


def init_database(force_admin: bool = False) -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        created = ensure_initial_admin(db, force_create=force_admin)
        print(f"Database initialized. Initial admin created: {created}")


if __name__ == "__main__":
    init_database(force_admin=True)
