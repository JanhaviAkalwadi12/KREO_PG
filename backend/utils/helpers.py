from datetime import datetime, timezone
import json
import secrets
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from backend.models import ActivityLog, GuestIdSequence, SystemSetting


def generate_next_guest_code(db: Session) -> str:
    """Atomically increment and return permanent unique Guest ID like PG0001."""
    seq = db.query(GuestIdSequence).filter(GuestIdSequence.id == 1).with_for_update().first()
    if not seq:
        seq = GuestIdSequence(id=1, last_number=0)
        db.add(seq)
        db.flush()
    seq.last_number += 1
    db.flush()
    return f"PG{seq.last_number:04d}"


def generate_code(prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    rand = secrets.token_hex(3).upper()
    return f"{prefix}-{stamp}-{rand}"


def log_activity(
    db: Session,
    *,
    user_id: Optional[int],
    role: str,
    action: str,
    module: str,
    description: str,
    guest_code: Optional[str] = None,
    record_id: Optional[str] = None,
    status: str = "Success",
    ip_address: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> ActivityLog:
    safe_meta = None
    if metadata:
        redacted = {
            k: v
            for k, v in metadata.items()
            if not any(s in k.lower() for s in ("password", "token", "secret", "otp"))
        }
        safe_meta = json.dumps(redacted, default=str)[:2000]

    entry = ActivityLog(
        user_id=user_id,
        role=role,
        guest_code=guest_code,
        action=action,
        module=module,
        record_id=str(record_id) if record_id is not None else None,
        description=description[:500],
        status=status,
        ip_address=ip_address,
        metadata_json=safe_meta,
    )
    db.add(entry)
    return entry


def get_system_setting(db: Session, key: str, default: str = "") -> str:
    row = db.query(SystemSetting).filter(SystemSetting.setting_key == key).first()
    return row.setting_value if row else default


def set_system_setting(db: Session, key: str, value: str, description: Optional[str] = None) -> None:
    row = db.query(SystemSetting).filter(SystemSetting.setting_key == key).first()
    if row:
        row.setting_value = value
        if description is not None:
            row.description = description
    else:
        db.add(SystemSetting(setting_key=key, setting_value=value, description=description))
