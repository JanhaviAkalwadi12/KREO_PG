import re
from typing import Optional

MOBILE_RE = re.compile(r"^[+]?[0-9\s\-]{8,16}$")
BILLING_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def validate_mobile(mobile: str) -> str:
    cleaned = mobile.strip()
    if not MOBILE_RE.match(cleaned):
        raise ValueError("Please enter a valid mobile number (8-16 digits).")
    return cleaned


def validate_password_strength(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not any(c.isupper() for c in password):
        raise ValueError("Password must contain at least one uppercase letter.")
    if not any(c.islower() for c in password):
        raise ValueError("Password must contain at least one lowercase letter.")
    if not any(c.isdigit() for c in password):
        raise ValueError("Password must contain at least one number.")
    return password


def validate_billing_month(month_str: str) -> str:
    if not BILLING_MONTH_RE.match(month_str.strip()):
        raise ValueError("Billing month must be in YYYY-MM format.")
    return month_str.strip()


def sanitize_filename(filename: Optional[str]) -> str:
    if not filename:
        return "document"
    base = filename.replace("\\", "/").split("/")[-1]
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:120] or "document"
