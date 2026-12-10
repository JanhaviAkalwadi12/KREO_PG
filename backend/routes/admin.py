from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.dependencies import get_client_ip, get_current_user, require_admin
from backend.models import (
    ActivityLog,
    AdmissionEnquiry,
    Agreement,
    Announcement,
    Bed,
    Complaint,
    Expense,
    GuestFeedback,
    GuestProfile,
    GuestRegistration,
    LeaveRequest,
    NotificationPreference,
    Payment,
    Receipt,
    RentInvoice,
    Room,
    RoomAllocation,
    RoomChangeRequest,
    SecurityDeposit,
    Staff,
    SystemSetting,
    User,
)
from backend.schemas import AnnouncementCreate, EnquiryCreate, SettingsUpdate
from backend.security import hash_password
from backend.services.notification_service import notify_user
from backend.services.rent_service import generate_monthly_invoices, run_rent_reminders_job
from backend.utils.helpers import generate_next_guest_code, get_system_setting, log_activity, set_system_setting

router = APIRouter(tags=["Admin & Core Operations"])


@router.get("/api/public/branding")
def get_public_branding(db: Session = Depends(get_db)):
    settings = get_settings()
    return {
        "pg_name": get_system_setting(db, "pg_name", settings.PG_NAME),
        "pg_tagline": get_system_setting(db, "pg_tagline", settings.PG_TAGLINE),
        "pg_address": get_system_setting(db, "pg_address", settings.PG_ADDRESS),
        "pg_phone": get_system_setting(db, "pg_phone", settings.PG_PHONE),
        "pg_email": get_system_setting(db, "pg_email", settings.PG_EMAIL),
    }


@router.get("/api/search")
def global_search(
    q: str = Query(..., min_length=1, max_length=80),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    term = f"%{q.strip()}%"
    if user.role == "ADMIN":
        if user.must_change_password:
            raise HTTPException(status_code=403, detail="Password change required.")
        guests = (
            db.query(GuestProfile)
            .filter(or_(GuestProfile.guest_code.ilike(term), GuestProfile.full_name.ilike(term), GuestProfile.mobile.ilike(term)))
            .limit(8)
            .all()
        )
        rooms = db.query(Room).filter(Room.room_number.ilike(term)).limit(8).all()
        receipts = (
            db.query(Receipt)
            .filter(or_(Receipt.receipt_number.ilike(term), Receipt.guest_code.ilike(term), Receipt.guest_name.ilike(term)))
            .limit(8)
            .all()
        )
        complaints = (
            db.query(Complaint)
            .filter(or_(Complaint.complaint_code.ilike(term), Complaint.title.ilike(term)))
            .limit(8)
            .all()
        )
        return {
            "guests": [{"id": g.id, "label": f"{g.guest_code} - {g.full_name}", "url": f"/admin/guests.html?guest_id={g.id}"} for g in guests],
            "rooms": [{"id": r.id, "label": f"Room {r.room_number} ({r.room_type})", "url": "/admin/rooms.html"} for r in rooms],
            "receipts": [{"id": rc.id, "label": f"{rc.receipt_number} ({rc.guest_code})", "url": "/admin/receipts.html"} for rc in receipts],
            "complaints": [{"id": c.id, "label": f"{c.complaint_code} - {c.title}", "url": "/admin/complaints.html"} for c in complaints],
        }

    # Strict Guest isolation for global search
    guest = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
    if not guest:
        return {"guests": [], "rooms": [], "receipts": [], "complaints": []}

    receipts = (
        db.query(Receipt)
        .filter(Receipt.guest_id == guest.id, Receipt.receipt_number.ilike(term))
        .limit(8)
        .all()
    )
    complaints = (
        db.query(Complaint)
        .filter(Complaint.guest_id == guest.id, or_(Complaint.complaint_code.ilike(term), Complaint.title.ilike(term)))
        .limit(8)
        .all()
    )
    return {
        "guests": [],
        "rooms": [],
        "receipts": [{"id": rc.id, "label": f"{rc.receipt_number} (INR {rc.amount_paid:.2f})", "url": "/guest/receipts.html"} for rc in receipts],
        "complaints": [{"id": c.id, "label": f"{c.complaint_code} - {c.title}", "url": "/guest/complaints.html"} for c in complaints],
    }


@router.get("/api/admin/dashboard")
def admin_dashboard(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    today = date.today()
    month_start = today.replace(day=1)
    current_month = today.strftime("%Y-%m")

    guests = db.query(GuestProfile).all()
    total_guests = len(guests)
    active_tenants = sum(1 for g in guests if g.status in ("Active Tenant", "Notice Period"))
    pending_registrations = sum(1 for g in guests if g.status in ("Registration Pending", "Under Verification"))

    rooms = db.query(Room).all()
    beds = db.query(Bed).all()
    total_rooms = len(rooms)
    total_beds = len(beds)
    occupied_beds = sum(1 for b in beds if b.status == "Occupied")
    vacant_beds = sum(1 for b in beds if b.status == "Available")

    verified_month_payments = (
        db.query(Payment)
        .filter(
            Payment.status == "Verified",
            Payment.payment_type.in_(["Rent", "Laundry", "Advance"]),
            Payment.payment_date >= month_start,
        )
        .all()
    )
    monthly_rent_collected = sum(float(p.amount) for p in verified_month_payments)

    open_invoices = db.query(RentInvoice).filter(RentInvoice.status.in_(["Pending", "Partial", "Overdue"])).all()
    pending_rent = sum(float(i.balance_due) for i in open_invoices if i.status in ("Pending", "Partial"))
    overdue_rent = sum(float(i.balance_due) for i in open_invoices if i.status == "Overdue")

    deposits = db.query(SecurityDeposit).all()
    total_security_deposits = sum(
        float(d.amount_collected - d.deductions_amount - d.damage_charges - d.outstanding_dues_adjusted - d.refunded_amount)
        for d in deposits
    )

    month_expenses = db.query(Expense).filter(Expense.expense_date >= month_start).all()
    monthly_expenses = sum(float(e.amount) for e in month_expenses)
    estimated_monthly_profit = monthly_rent_collected - monthly_expenses

    complaints = db.query(Complaint).all()
    open_complaints = sum(1 for c in complaints if c.status not in ("Resolved", "Closed"))
    resolved_complaints = sum(1 for c in complaints if c.status in ("Resolved", "Closed"))

    staff_count = db.query(Staff).filter(Staff.is_active.is_(True)).count()
    soon_cutoff = today + timedelta(days=30)
    upcoming_agreement_expiries = (
        db.query(Agreement)
        .filter(Agreement.status == "Active", Agreement.expiry_date <= soon_cutoff)
        .count()
    )

    # Charts (Last 6 months real data)
    months_labels = []
    y, m = today.year, today.month
    for _ in range(6):
        months_labels.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months_labels.reverse()

    income_by_month = defaultdict(float)
    for p in db.query(Payment).filter(Payment.status == "Verified", Payment.payment_type.in_(["Rent", "Laundry", "Advance"])).all():
        ym = p.payment_date.strftime("%Y-%m")
        if ym in months_labels:
            income_by_month[ym] += float(p.amount)

    expense_by_month = defaultdict(float)
    for e in db.query(Expense).all():
        ym = e.expense_date.strftime("%Y-%m")
        if ym in months_labels:
            expense_by_month[ym] += float(e.amount)

    admissions_by_month = defaultdict(int)
    for g in guests:
        ym = g.created_at.strftime("%Y-%m")
        if ym in months_labels:
            admissions_by_month[ym] += 1

    all_invoices = db.query(RentInvoice).all()
    pay_status_counts = {
        "Paid": sum(1 for i in all_invoices if i.status == "Paid"),
        "Pending": sum(1 for i in all_invoices if i.status == "Pending"),
        "Partial": sum(1 for i in all_invoices if i.status == "Partial"),
        "Overdue": sum(1 for i in all_invoices if i.status == "Overdue"),
    }

    complaint_status_counts = {
        "Submitted": sum(1 for c in complaints if c.status == "Submitted"),
        "In Progress": sum(1 for c in complaints if c.status in ("Acknowledged", "In Progress", "Waiting for Parts")),
        "Resolved": sum(1 for c in complaints if c.status in ("Resolved", "Closed")),
    }

    recent_activities = (
        db.query(ActivityLog)
        .order_by(ActivityLog.created_at.desc())
        .limit(15)
        .all()
    )

    occupancy_pct = round((occupied_beds / total_beds) * 100, 1) if total_beds > 0 else 0.0

    return {
        "kpis": {
            "total_registered_guests": total_guests,
            "total_active_tenants": active_tenants,
            "total_pending_registrations": pending_registrations,
            "total_rooms": total_rooms,
            "total_beds": total_beds,
            "occupied_beds": occupied_beds,
            "vacant_beds": vacant_beds,
            "occupancy_percentage": occupancy_pct,
            "monthly_rent_collected": round(monthly_rent_collected, 2),
            "pending_rent": round(pending_rent, 2),
            "overdue_rent": round(overdue_rent, 2),
            "total_security_deposits": round(max(total_security_deposits, 0.0), 2),
            "monthly_expenses": round(monthly_expenses, 2),
            "estimated_monthly_profit": round(estimated_monthly_profit, 2),
            "open_complaints": open_complaints,
            "resolved_complaints": resolved_complaints,
            "staff_count": staff_count,
            "upcoming_agreement_expiries": upcoming_agreement_expiries,
            "current_month": current_month,
        },
        "charts": {
            "months": months_labels,
            "rent_collection": [round(income_by_month[k], 2) for k in months_labels],
            "expenses": [round(expense_by_month[k], 2) for k in months_labels],
            "admissions": [admissions_by_month[k] for k in months_labels],
            "occupancy": {
                "occupied": occupied_beds,
                "vacant": vacant_beds,
                "other": max(total_beds - occupied_beds - vacant_beds, 0),
            },
            "payment_status": pay_status_counts,
            "complaint_status": complaint_status_counts,
        },
        "recent_activities": [
            {
                "id": a.id,
                "guest_code": a.guest_code,
                "role": a.role,
                "action": a.action,
                "module": a.module,
                "description": a.description,
                "status": a.status,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_activities
        ],
    }


@router.get("/api/admin/activities")
def list_activities(
    module: Optional[str] = None,
    guest_code: Optional[str] = None,
    action: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    limit: int = Query(default=100, ge=1, le=500),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(ActivityLog)
    if module:
        q = q.filter(ActivityLog.module == module)
    if guest_code:
        q = q.filter(ActivityLog.guest_code == guest_code.strip().upper())
    if action:
        q = q.filter(ActivityLog.action.ilike(f"%{action.strip()}%"))
    if date_from:
        q = q.filter(ActivityLog.created_at >= datetime.combine(date_from, datetime.min.time(), tzinfo=timezone.utc))
    if date_to:
        q = q.filter(ActivityLog.created_at <= datetime.combine(date_to, datetime.max.time(), tzinfo=timezone.utc))

    rows = q.order_by(ActivityLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": a.id,
            "user_id": a.user_id,
            "role": a.role,
            "guest_code": a.guest_code,
            "action": a.action,
            "module": a.module,
            "record_id": a.record_id,
            "description": a.description,
            "status": a.status,
            "ip_address": a.ip_address,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


# ==================== ENQUIRIES CRM ====================

@router.get("/api/admin/enquiries")
def list_enquiries(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(AdmissionEnquiry).order_by(AdmissionEnquiry.created_at.desc()).all()
    return [
        {
            "id": e.id,
            "full_name": e.full_name,
            "mobile": e.mobile,
            "email": e.email,
            "preferred_room_type": e.preferred_room_type,
            "expected_joining_date": e.expected_joining_date.isoformat() if e.expected_joining_date else None,
            "budget": float(e.budget) if e.budget is not None else None,
            "follow_up_date": e.follow_up_date.isoformat() if e.follow_up_date else None,
            "status": e.status,
            "booking_advance": float(e.booking_advance),
            "is_waitlisted": e.is_waitlisted,
            "converted_guest_id": e.converted_guest_id,
            "notes": e.notes,
        }
        for e in rows
    ]


@router.post("/api/admin/enquiries", status_code=201)
def create_enquiry(payload: EnquiryCreate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    e = AdmissionEnquiry(**payload.model_dump())
    db.add(e)
    db.commit()
    return {"id": e.id}


@router.put("/api/admin/enquiries/{enquiry_id}/status")
def update_enquiry_status(
    enquiry_id: int,
    status_val: str,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    valid = {"New", "Contacted", "Interested", "Visit Scheduled", "Booking Pending", "Confirmed", "Not Interested"}
    if status_val not in valid:
        raise HTTPException(status_code=400, detail="Invalid enquiry status.")
    e = db.query(AdmissionEnquiry).filter(AdmissionEnquiry.id == enquiry_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Enquiry not found.")
    e.status = status_val
    db.commit()
    return {"message": "Enquiry status updated"}


@router.post("/api/admin/enquiries/{enquiry_id}/convert")
def convert_enquiry_to_guest(
    enquiry_id: int,
    temp_password: str = Query(..., min_length=8),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    e = db.query(AdmissionEnquiry).filter(AdmissionEnquiry.id == enquiry_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Enquiry not found.")
    if e.converted_guest_id:
        raise HTTPException(status_code=400, detail="Enquiry already converted.")

    code = generate_next_guest_code(db)
    user = User(username=code, role="GUEST", password_hash=hash_password(temp_password), is_active=True, must_change_password=True)
    db.add(user)
    db.flush()

    g = GuestProfile(
        user_id=user.id,
        guest_code=code,
        full_name=e.full_name,
        mobile=e.mobile,
        email=e.email,
        gender="Other",
        permanent_address="To be updated during check-in",
        emergency_contact=e.mobile,
        parent_guardian_contact=e.mobile,
        preferred_room_type=e.preferred_room_type,
        expected_joining_date=e.expected_joining_date,
        status="Approved",
    )
    db.add(g)
    db.flush()
    db.add(GuestRegistration(guest_id=g.id, status="Approved", preferred_room_type=e.preferred_room_type, reviewed_by=admin.id))
    db.add(NotificationPreference(user_id=user.id))
    e.converted_guest_id = g.id
    e.status = "Confirmed"
    db.commit()
    return {"guest_id": g.id, "guest_code": code}


# ==================== ANNOUNCEMENTS & REQUESTS ====================

@router.get("/api/admin/announcements")
def list_announcements(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(Announcement).order_by(Announcement.created_at.desc()).all()
    return [
        {
            "id": a.id,
            "title": a.title,
            "message": a.message,
            "category": a.category,
            "target_scope": a.target_scope,
            "is_published": a.is_published,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.post("/api/admin/announcements", status_code=201)
def create_announcement(
    payload: AnnouncementCreate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    ids_csv = ",".join(str(x) for x in (payload.target_guest_ids or [])) if payload.target_guest_ids else None
    ann = Announcement(
        title=payload.title.strip(),
        message=payload.message.strip(),
        category=payload.category,
        target_scope=payload.target_scope,
        target_building_id=payload.target_building_id,
        target_room_id=payload.target_room_id,
        target_guest_ids_csv=ids_csv,
        scheduled_for=payload.scheduled_for,
        is_published=True,
        created_by=admin.id,
    )
    db.add(ann)
    db.flush()

    # Fan out in-app notifications to matching guests
    target_guests = []
    if payload.target_scope == "all_active":
        target_guests = db.query(GuestProfile).filter(GuestProfile.status.in_(["Active Tenant", "Notice Period", "Approved"])).all()
    elif payload.target_scope == "selected_guests" and payload.target_guest_ids:
        target_guests = db.query(GuestProfile).filter(GuestProfile.id.in_(payload.target_guest_ids)).all()
    elif payload.target_scope == "room" and payload.target_room_id:
        allocs = db.query(RoomAllocation).filter(RoomAllocation.room_id == payload.target_room_id, RoomAllocation.is_active.is_(True)).all()
        gids = [al.guest_id for al in allocs]
        if gids:
            target_guests = db.query(GuestProfile).filter(GuestProfile.id.in_(gids)).all()
    elif payload.target_scope == "building" and payload.target_building_id:
        rids = [r.id for r in db.query(Room).filter(Room.building_id == payload.target_building_id).all()]
        if rids:
            allocs = db.query(RoomAllocation).filter(RoomAllocation.room_id.in_(rids), RoomAllocation.is_active.is_(True)).all()
            gids = [al.guest_id for al in allocs]
            if gids:
                target_guests = db.query(GuestProfile).filter(GuestProfile.id.in_(gids)).all()

    for g in target_guests:
        notify_user(
            db,
            user_id=g.user_id,
            title=f"Announcement: {ann.title}",
            message=ann.message[:240],
            category=ann.category,
            link_url="/guest/announcements.html",
        )

    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        action="ANNOUNCEMENT_PUBLISHED",
        module="Announcements",
        record_id=str(ann.id),
        description=f"Published '{ann.title}' to scope '{ann.target_scope}' ({len(target_guests)} guests).",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": ann.id, "notified_count": len(target_guests)}


@router.get("/api/admin/leave-requests")
def admin_list_leaves(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(LeaveRequest, GuestProfile).join(GuestProfile, GuestProfile.id == LeaveRequest.guest_id).order_by(LeaveRequest.created_at.desc()).all()
    return [
        {"id": l.id, "guest_code": g.guest_code, "guest_name": g.full_name, "from_date": l.from_date.isoformat(), "to_date": l.to_date.isoformat(), "reason": l.reason, "status": l.status}
        for l, g in rows
    ]


@router.post("/api/admin/leave-requests/{req_id}/{decision}")
def admin_decide_leave(req_id: int, decision: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if decision not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Invalid decision")
    l = db.query(LeaveRequest).filter(LeaveRequest.id == req_id).first()
    if not l:
        raise HTTPException(status_code=404, detail="Leave request not found")
    l.status = "Approved" if decision == "approve" else "Rejected"
    l.reviewed_by = admin.id
    db.commit()
    return {"status": l.status}


@router.get("/api/admin/room-change-requests")
def admin_list_room_changes(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(RoomChangeRequest, GuestProfile).join(GuestProfile, GuestProfile.id == RoomChangeRequest.guest_id).order_by(RoomChangeRequest.created_at.desc()).all()
    return [
        {"id": r.id, "guest_code": g.guest_code, "guest_name": g.full_name, "preferred_room_type": r.preferred_room_type, "reason": r.reason, "status": r.status}
        for r, g in rows
    ]


@router.post("/api/admin/room-change-requests/{req_id}/{decision}")
def admin_decide_room_change(req_id: int, decision: str, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if decision not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Invalid decision")
    r = db.query(RoomChangeRequest).filter(RoomChangeRequest.id == req_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Request not found")
    r.status = "Approved" if decision == "approve" else "Rejected"
    db.commit()
    return {"status": r.status}


@router.get("/api/admin/feedback")
def admin_list_feedback(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(GuestFeedback, GuestProfile).join(GuestProfile, GuestProfile.id == GuestFeedback.guest_id).order_by(GuestFeedback.created_at.desc()).all()
    return [
        {"id": f.id, "guest_code": g.guest_code, "guest_name": g.full_name, "category": f.category, "rating": f.rating, "comments": f.comments, "created_at": f.created_at.isoformat()}
        for f, g in rows
    ]


@router.get("/api/admin/settings")
def get_settings_map(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(SystemSetting).order_by(SystemSetting.setting_key).all()
    return {r.setting_key: {"value": r.setting_value, "description": r.description} for r in rows}


@router.put("/api/admin/settings")
def update_settings_map(
    payload: SettingsUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    for k, v in payload.settings.items():
        set_system_setting(db, k, str(v))
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        action="SETTINGS_UPDATED",
        module="Settings",
        description=f"Updated {len(payload.settings)} system setting(s).",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "System settings updated"}


# ==================== VERCEL CRON ENDPOINT ====================

@router.get("/api/cron/rent-reminders")
@router.post("/api/cron/rent-reminders")
def cron_rent_reminders(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    if settings.CRON_SECRET:
        auth_header = request.headers.get("Authorization", "")
        if auth_header != f"Bearer {settings.CRON_SECRET}":
            raise HTTPException(status_code=401, detail="Unauthorized cron invocation.")

    today = date.today()
    inv_res = None
    if today.day == 1:
        inv_res = generate_monthly_invoices(db, billing_month=today.strftime("%Y-%m"), actor_user_id=None)
    rem_res = run_rent_reminders_job(db, as_of_date=today, actor_user_id=None)
    db.commit()
    return {"invoices": inv_res, "reminders": rem_res}
