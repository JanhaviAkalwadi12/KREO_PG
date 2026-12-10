from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.dependencies import get_client_ip, get_current_user
from backend.models import (
    AdminProfile,
    GuestProfile,
    GuestRegistration,
    NotificationPreference,
    PasswordResetToken,
    User,
)
from backend.schemas import (
    ChangePasswordRequest,
    GuestRegistrationRequest,
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
)
from backend.security import (
    create_access_token,
    generate_csrf_token,
    generate_otp_or_token,
    hash_password,
    hash_token_sha256,
    password_needs_rehash,
    verify_password,
)
from backend.services.email_service import send_email
from backend.services.notification_service import notify_all_admins
from backend.services.sms_service import send_sms_message
from backend.utils.helpers import generate_next_guest_code, log_activity

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _set_auth_cookies(response: Response, token: str, csrf_token: str) -> None:
    settings = get_settings()
    max_age = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite=settings.COOKIE_SAMESITE,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key="csrf_token",
        value=csrf_token,
        httponly=False,
        secure=settings.effective_cookie_secure,
        samesite=settings.COOKIE_SAMESITE,
        max_age=max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("csrf_token", path="/")


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    ip = get_client_ip(request)
    identifier = payload.identifier.strip()
    now = datetime.now(timezone.utc)

    # Match username case-insensitively for Guest IDs (e.g. pg0001 -> PG0001) or exact 'admin'
    user = db.query(User).filter(User.username == identifier).first()
    if not user:
        user = db.query(User).filter(User.username == identifier.upper()).first()

    if not user:
        log_activity(
            db,
            user_id=None,
            role="ANONYMOUS",
            action="LOGIN_FAILED",
            module="Auth",
            description=f"Failed login attempt for unknown identifier '{identifier[:30]}'.",
            status="Failed",
            ip_address=ip,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    if user.locked_until:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            mins = max(1, int((locked_until - now).total_seconds() // 60) + 1)
            log_activity(
                db,
                user_id=user.id,
                role=user.role,
                action="LOGIN_BLOCKED_LOCKED",
                module="Auth",
                description=f"Login blocked due to temporary account lockout ({mins}m left).",
                status="Blocked",
                ip_address=ip,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Account temporarily locked due to repeated failed attempts. Try again in {mins} minute(s).",
            )
        user.locked_until = None
        user.failed_login_attempts = 0

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Please contact PG administration.",
        )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=settings.LOCKOUT_MINUTES)
            log_activity(
                db,
                user_id=user.id,
                role=user.role,
                action="ACCOUNT_LOCKED",
                module="Auth",
                description=f"Account locked for {settings.LOCKOUT_MINUTES} minutes after {user.failed_login_attempts} failed logins.",
                status="Locked",
                ip_address=ip,
            )
        else:
            log_activity(
                db,
                user_id=user.id,
                role=user.role,
                action="LOGIN_FAILED",
                module="Auth",
                description=f"Invalid password attempt ({user.failed_login_attempts}/{settings.MAX_FAILED_LOGIN_ATTEMPTS}).",
                status="Failed",
                ip_address=ip,
            )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now

    guest_code: Optional[str] = None
    display_name = user.username
    guest_status: Optional[str] = None
    if user.role == "ADMIN":
        prof = db.query(AdminProfile).filter(AdminProfile.user_id == user.id).first()
        if prof:
            display_name = prof.full_name
    elif user.role == "GUEST":
        gp = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
        if gp:
            guest_code = gp.guest_code
            display_name = gp.full_name
            guest_status = gp.status

    token = create_access_token(
        subject=str(user.id),
        role=user.role,
        token_version=user.token_version,
    )
    csrf_token = generate_csrf_token()
    _set_auth_cookies(response, token, csrf_token)

    log_activity(
        db,
        user_id=user.id,
        role=user.role,
        guest_code=guest_code,
        action="LOGIN_SUCCESS",
        module="Auth",
        description=f"{user.role} logged in successfully.",
        ip_address=ip,
    )
    db.commit()

    redirect_url = "/admin/dashboard.html" if user.role == "ADMIN" else "/guest/dashboard.html"
    return {
        "message": "Login successful",
        "role": user.role,
        "username": user.username,
        "display_name": display_name,
        "guest_code": guest_code,
        "guest_status": guest_status,
        "must_change_password": user.must_change_password,
        "redirect_url": redirect_url,
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_guest(
    payload: GuestRegistrationRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password and confirmation password do not match.",
        )

    ip = get_client_ip(request)
    guest_code = generate_next_guest_code(db)

    user = User(
        username=guest_code,
        role="GUEST",
        password_hash=hash_password(payload.password),
        is_active=True,
        must_change_password=False,
        token_version=1,
    )
    db.add(user)
    db.flush()

    guest = GuestProfile(
        user_id=user.id,
        guest_code=guest_code,
        full_name=payload.full_name.strip(),
        mobile=payload.mobile,
        email=payload.email.strip() if payload.email else None,
        gender=payload.gender,
        date_of_birth=payload.date_of_birth,
        permanent_address=payload.permanent_address.strip(),
        emergency_contact=payload.emergency_contact.strip(),
        parent_guardian_contact=payload.parent_guardian_contact.strip(),
        organization_name=payload.organization_name.strip() if payload.organization_name else None,
        preferred_room_type=payload.preferred_room_type,
        expected_joining_date=payload.expected_joining_date,
        status="Registration Pending",
    )
    db.add(guest)
    db.flush()

    db.add(
        GuestRegistration(
            guest_id=guest.id,
            status="Registration Pending",
            preferred_room_type=payload.preferred_room_type,
            expected_joining_date=payload.expected_joining_date,
        )
    )
    db.add(NotificationPreference(user_id=user.id))

    notify_all_admins(
        db,
        title=f"New Guest Registration: {guest_code}",
        message=f"{guest.full_name} ({guest.mobile}) registered with ID {guest_code}. Verification & approval required.",
        category="Registration",
        link_url="/admin/registrations.html",
    )
    log_activity(
        db,
        user_id=user.id,
        role="GUEST",
        guest_code=guest_code,
        action="GUEST_REGISTERED",
        module="Registration",
        record_id=guest_code,
        description=f"New guest registered with permanent ID {guest_code}. Status: Registration Pending.",
        ip_address=ip,
    )
    db.commit()

    return {
        "message": "Registration submitted successfully. Please save your permanent Guest ID to log in.",
        "guest_code": guest_code,
        "guest_id": guest.id,
        "status": guest.status,
    }


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ip = get_client_ip(request)
    user.token_version += 1
    guest_code = None
    if user.role == "GUEST":
        gp = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
        guest_code = gp.guest_code if gp else None

    log_activity(
        db,
        user_id=user.id,
        role=user.role,
        guest_code=guest_code,
        action="LOGOUT",
        module="Auth",
        description="User logged out and session invalidated.",
        ip_address=ip,
    )
    db.commit()
    _clear_auth_cookies(response)
    return {"message": "Logged out successfully"}


@router.get("/me")
def get_me(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Ensure csrf_token cookie is always present for authenticated browser sessions
    if not request.cookies.get("csrf_token"):
        settings = get_settings()
        response.set_cookie(
            key="csrf_token",
            value=generate_csrf_token(),
            httponly=False,
            secure=settings.effective_cookie_secure,
            samesite=settings.COOKIE_SAMESITE,
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            path="/",
        )

    data = {
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
        "must_change_password": user.must_change_password,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }
    if user.role == "ADMIN":
        prof = db.query(AdminProfile).filter(AdminProfile.user_id == user.id).first()
        data["display_name"] = prof.full_name if prof else "Administrator"
        data["email"] = prof.email if prof else None
        data["designation"] = prof.designation if prof else "Administrator"
    else:
        gp = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
        if gp:
            data["guest_id"] = gp.id
            data["guest_code"] = gp.guest_code
            data["display_name"] = gp.full_name
            data["email"] = gp.email
            data["mobile"] = gp.mobile
            data["status"] = gp.status
    return data


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must differ from current password.",
        )

    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.token_version += 1
    db.flush()

    new_token = create_access_token(
        subject=str(user.id),
        role=user.role,
        token_version=user.token_version,
    )
    _set_auth_cookies(response, new_token, generate_csrf_token())

    log_activity(
        db,
        user_id=user.id,
        role=user.role,
        guest_code=user.username if user.role == "GUEST" else None,
        action="PASSWORD_CHANGED",
        module="Auth",
        description="Password changed securely.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Password updated successfully."}


@router.post("/password-reset/request")
def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    code = payload.guest_code.strip().upper()
    guest = db.query(GuestProfile).filter(GuestProfile.guest_code == code).first()
    if not guest:
        return {"message": "If the Guest ID matches an active account, a verification OTP will be dispatched."}

    otp = generate_otp_or_token()
    expires = datetime.now(timezone.utc) + timedelta(minutes=15)
    db.add(
        PasswordResetToken(
            user_id=guest.user_id,
            token_hash=hash_token_sha256(otp),
            channel=payload.channel,
            expires_at=expires,
        )
    )

    msg = f"Your PGMS password reset OTP for {guest.guest_code} is {otp}. Valid for 15 minutes."
    if payload.channel == "email":
        delivery = send_email(guest.email, "PGMS Password Reset OTP", msg)
    else:
        delivery = send_sms_message(guest.mobile, msg)

    log_activity(
        db,
        user_id=guest.user_id,
        role="GUEST",
        guest_code=guest.guest_code,
        action="PASSWORD_RESET_REQUESTED",
        module="Auth",
        description=f"Password reset requested via {payload.channel}. Delivery status: {delivery['status']}.",
        ip_address=get_client_ip(request),
    )
    db.commit()

    return {
        "message": "Password reset OTP processed.",
        "delivery_status": delivery["status"],
        "delivery_detail": delivery["detail"],
    }


@router.post("/password-reset/confirm")
def confirm_password_reset(
    payload: PasswordResetConfirm,
    request: Request,
    db: Session = Depends(get_db),
):
    code = payload.guest_code.strip().upper()
    guest = db.query(GuestProfile).filter(GuestProfile.guest_code == code).first()
    if not guest:
        raise HTTPException(status_code=400, detail="Invalid Guest ID or OTP.")

    now = datetime.now(timezone.utc)
    token_row = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.user_id == guest.user_id,
            PasswordResetToken.token_hash == hash_token_sha256(payload.otp.strip()),
            PasswordResetToken.used_at.is_(None),
        )
        .order_by(PasswordResetToken.id.desc())
        .first()
    )
    if not token_row:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP.")
    exp = token_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=400, detail="OTP has expired.")

    user = db.query(User).filter(User.id == guest.user_id).first()
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    user.failed_login_attempts = 0
    user.locked_until = None
    token_row.used_at = now

    log_activity(
        db,
        user_id=user.id,
        role="GUEST",
        guest_code=guest.guest_code,
        action="PASSWORD_RESET_COMPLETED",
        module="Auth",
        description="Guest password reset completed via OTP.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Password has been reset successfully. You can now log in."}
