from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_client_ip, require_admin, require_guest
from backend.models import (
    ActivityLog,
    Announcement,
    Bed,
    Building,
    CheckinRecord,
    CheckoutRecord,
    Complaint,
    GuestDocument,
    GuestFeedback,
    GuestProfile,
    GuestRegistration,
    LeaveRequest,
    Notification,
    NotificationPreference,
    Payment,
    Receipt,
    RentInvoice,
    Room,
    RoomAllocation,
    RoomChangeRequest,
    SecurityDeposit,
    User,
    Visitor,
)
from backend.schemas import (
    AdminCreateGuestRequest,
    CheckoutRequestCreate,
    GuestFeedbackCreate,
    GuestUpdateRequest,
    LeaveRequestCreate,
    RegistrationReviewRequest,
    RoomChangeRequestCreate,
)
from backend.security import hash_password
from backend.services.notification_service import notify_all_admins, notify_user
from backend.utils.helpers import generate_next_guest_code, log_activity

router = APIRouter(prefix="/api/guests", tags=["Guests"])


def _guest_summary(db: Session, g: GuestProfile) -> dict:
    alloc = (
        db.query(RoomAllocation)
        .filter(RoomAllocation.guest_id == g.id, RoomAllocation.is_active.is_(True))
        .first()
    )
    room_num = None
    bed_label = None
    building_name = None
    agreed_rent = g.monthly_rent_override
    if alloc:
        room = db.query(Room).filter(Room.id == alloc.room_id).first()
        bed = db.query(Bed).filter(Bed.id == alloc.bed_id).first()
        if room:
            room_num = room.room_number
            b = db.query(Building).filter(Building.id == room.building_id).first()
            building_name = b.name if b else None
        if bed:
            bed_label = bed.bed_label
        if agreed_rent is None:
            agreed_rent = alloc.agreed_rent

    open_invoices = (
        db.query(RentInvoice)
        .filter(
            RentInvoice.guest_id == g.id,
            RentInvoice.status.in_(["Pending", "Partial", "Overdue"]),
        )
        .all()
    )
    pending_rent = sum((float(i.balance_due) for i in open_invoices), 0.0)
    payment_status = "Overdue" if any(i.status == "Overdue" for i in open_invoices) else (
        "Pending" if pending_rent > 0 else "Paid"
    )

    return {
        "id": g.id,
        "guest_code": g.guest_code,
        "full_name": g.full_name,
        "mobile": g.mobile,
        "email": g.email,
        "gender": g.gender,
        "date_of_birth": g.date_of_birth.isoformat() if g.date_of_birth else None,
        "permanent_address": g.permanent_address,
        "emergency_contact": g.emergency_contact,
        "parent_guardian_contact": g.parent_guardian_contact,
        "organization_name": g.organization_name,
        "preferred_room_type": g.preferred_room_type,
        "expected_joining_date": g.expected_joining_date.isoformat() if g.expected_joining_date else None,
        "actual_joining_date": g.actual_joining_date.isoformat() if g.actual_joining_date else None,
        "status": g.status,
        "room_number": room_num,
        "bed_label": bed_label,
        "building_name": building_name,
        "monthly_rent": float(agreed_rent) if agreed_rent is not None else 0.0,
        "rent_due_day": g.rent_due_day,
        "pending_rent": pending_rent,
        "payment_status": payment_status,
        "created_at": g.created_at.isoformat(),
    }


# ==================== GUEST PORTAL PERSONAL ENDPOINTS ====================

@router.get("/me/dashboard")
def get_my_dashboard(
    auth=Depends(require_guest),
    db: Session = Depends(get_db),
):
    user, guest = auth
    summary = _guest_summary(db, guest)

    next_inv = (
        db.query(RentInvoice)
        .filter(RentInvoice.guest_id == guest.id, RentInvoice.status.in_(["Pending", "Partial", "Overdue"]))
        .order_by(RentInvoice.due_date.asc())
        .first()
    )
    last_payment = (
        db.query(Payment)
        .filter(Payment.guest_id == guest.id, Payment.status == "Verified")
        .order_by(Payment.payment_date.desc(), Payment.id.desc())
        .first()
    )
    deposits = db.query(SecurityDeposit).filter(SecurityDeposit.guest_id == guest.id).all()
    deposit_balance = sum(
        float(d.amount_collected - d.deductions_amount - d.damage_charges - d.outstanding_dues_adjusted - d.refunded_amount)
        for d in deposits
    )
    recent_notifs = (
        db.query(Notification)
        .filter(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(5)
        .all()
    )
    complaints = (
        db.query(Complaint)
        .filter(Complaint.guest_id == guest.id)
        .order_by(Complaint.created_at.desc())
        .limit(5)
        .all()
    )

    return {
        "guest": summary,
        "next_due_date": next_inv.due_date.isoformat() if next_inv else None,
        "next_invoice_number": next_inv.invoice_number if next_inv else None,
        "security_deposit_balance": max(deposit_balance, 0.0),
        "last_payment": {
            "payment_code": last_payment.payment_code,
            "amount": float(last_payment.amount),
            "payment_date": last_payment.payment_date.isoformat(),
            "payment_mode": last_payment.payment_mode,
        }
        if last_payment
        else None,
        "recent_notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in recent_notifs
        ],
        "recent_complaints": [
            {
                "id": c.id,
                "complaint_code": c.complaint_code,
                "title": c.title,
                "category": c.category,
                "status": c.status,
                "priority": c.priority,
                "created_at": c.created_at.isoformat(),
            }
            for c in complaints
        ],
    }


@router.get("/me/profile")
def get_my_profile(auth=Depends(require_guest), db: Session = Depends(get_db)):
    _, guest = auth
    return _guest_summary(db, guest)


@router.put("/me/profile")
def update_my_profile(
    payload: GuestUpdateRequest,
    request: Request,
    auth=Depends(require_guest),
    db: Session = Depends(get_db),
):
    user, guest = auth
    if payload.email is not None:
        guest.email = payload.email.strip() or None
    if payload.mobile is not None:
        guest.mobile = payload.mobile.strip()
    if payload.emergency_contact is not None:
        guest.emergency_contact = payload.emergency_contact.strip()
    if payload.parent_guardian_contact is not None:
        guest.parent_guardian_contact = payload.parent_guardian_contact.strip()
    if payload.permanent_address is not None:
        guest.permanent_address = payload.permanent_address.strip()
    if payload.organization_name is not None:
        guest.organization_name = payload.organization_name.strip()

    log_activity(
        db,
        user_id=user.id,
        role="GUEST",
        guest_code=guest.guest_code,
        action="GUEST_PROFILE_UPDATED",
        module="Guests",
        record_id=guest.guest_code,
        description="Guest updated personal contact/organization details.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return _guest_summary(db, guest)


@router.get("/me/room")
def get_my_room(auth=Depends(require_guest), db: Session = Depends(get_db)):
    _, guest = auth
    alloc = (
        db.query(RoomAllocation)
        .filter(RoomAllocation.guest_id == guest.id, RoomAllocation.is_active.is_(True))
        .first()
    )
    if not alloc:
        return {"allocated": False, "message": "No room/bed currently allocated."}
    room = db.query(Room).filter(Room.id == alloc.room_id).first()
    bed = db.query(Bed).filter(Bed.id == alloc.bed_id).first()
    building = db.query(Building).filter(Building.id == room.building_id).first() if room else None
    return {
        "allocated": True,
        "building_name": building.name if building else None,
        "room_number": room.room_number if room else None,
        "room_type": room.room_type if room else None,
        "is_ac": room.is_ac if room else False,
        "bathroom_type": room.bathroom_type if room else None,
        "amenities": room.amenities if room else None,
        "bed_label": bed.bed_label if bed else None,
        "agreed_rent": float(alloc.agreed_rent),
        "start_date": alloc.start_date.isoformat(),
    }


@router.get("/me/announcements")
def get_my_announcements(auth=Depends(require_guest), db: Session = Depends(get_db)):
    _, guest = auth
    alloc = (
        db.query(RoomAllocation)
        .filter(RoomAllocation.guest_id == guest.id, RoomAllocation.is_active.is_(True))
        .first()
    )
    my_room = db.query(Room).filter(Room.id == alloc.room_id).first() if alloc else None
    all_items = (
        db.query(Announcement)
        .filter(Announcement.is_published.is_(True))
        .order_by(Announcement.created_at.desc())
        .all()
    )
    visible = []
    for a in all_items:
        if a.target_scope == "all_active":
            visible.append(a)
        elif a.target_scope == "building" and my_room and a.target_building_id == my_room.building_id:
            visible.append(a)
        elif a.target_scope == "room" and my_room and a.target_room_id == my_room.id:
            visible.append(a)
        elif a.target_scope == "selected_guests" and a.target_guest_ids_csv:
            ids = {int(x) for x in a.target_guest_ids_csv.split(",") if x.strip().isdigit()}
            if guest.id in ids:
                visible.append(a)
    return [
        {
            "id": a.id,
            "title": a.title,
            "message": a.message,
            "category": a.category,
            "created_at": a.created_at.isoformat(),
        }
        for a in visible
    ]


@router.get("/me/leave-requests")
def get_my_leaves(auth=Depends(require_guest), db: Session = Depends(get_db)):
    _, guest = auth
    rows = db.query(LeaveRequest).filter(LeaveRequest.guest_id == guest.id).order_by(LeaveRequest.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "from_date": r.from_date.isoformat(),
            "to_date": r.to_date.isoformat(),
            "reason": r.reason,
            "emergency_contact": r.emergency_contact,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/me/leave-requests", status_code=201)
def create_leave_request(payload: LeaveRequestCreate, auth=Depends(require_guest), db: Session = Depends(get_db)):
    user, guest = auth
    if payload.to_date < payload.from_date:
        raise HTTPException(status_code=400, detail="Return date cannot be earlier than departure date.")
    row = LeaveRequest(
        guest_id=guest.id,
        from_date=payload.from_date,
        to_date=payload.to_date,
        reason=payload.reason,
        emergency_contact=payload.emergency_contact,
    )
    db.add(row)
    notify_all_admins(
        db,
        title=f"Leave Request: {guest.guest_code}",
        message=f"{guest.full_name} requested leave from {payload.from_date} to {payload.to_date}.",
        category="Leave",
        link_url="/admin/guests.html",
    )
    db.commit()
    return {"id": row.id, "status": row.status}


@router.get("/me/room-change-requests")
def get_my_room_changes(auth=Depends(require_guest), db: Session = Depends(get_db)):
    _, guest = auth
    rows = db.query(RoomChangeRequest).filter(RoomChangeRequest.guest_id == guest.id).order_by(RoomChangeRequest.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "preferred_room_type": r.preferred_room_type,
            "reason": r.reason,
            "status": r.status,
            "admin_remarks": r.admin_remarks,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/me/room-change-requests", status_code=201)
def create_room_change(payload: RoomChangeRequestCreate, auth=Depends(require_guest), db: Session = Depends(get_db)):
    _, guest = auth
    alloc = db.query(RoomAllocation).filter(RoomAllocation.guest_id == guest.id, RoomAllocation.is_active.is_(True)).first()
    row = RoomChangeRequest(
        guest_id=guest.id,
        current_room_id=alloc.room_id if alloc else None,
        preferred_room_type=payload.preferred_room_type,
        reason=payload.reason,
    )
    db.add(row)
    notify_all_admins(
        db,
        title=f"Room Change Request: {guest.guest_code}",
        message=f"{guest.full_name} requested change to {payload.preferred_room_type}.",
        category="Room",
        link_url="/admin/rooms.html",
    )
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/me/checkout-request", status_code=201)
def request_my_checkout(
    payload: CheckoutRequestCreate,
    request: Request,
    auth=Depends(require_guest),
    db: Session = Depends(get_db),
):
    user, guest = auth
    existing = (
        db.query(CheckoutRecord)
        .filter(CheckoutRecord.guest_id == guest.id, CheckoutRecord.status.in_(["Requested", "Under Review", "Approved"]))
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="An active checkout request already exists.")

    alloc = db.query(RoomAllocation).filter(RoomAllocation.guest_id == guest.id, RoomAllocation.is_active.is_(True)).first()
    rec = CheckoutRecord(
        guest_id=guest.id,
        allocation_id=alloc.id if alloc else None,
        requested_date=date.today(),
        planned_checkout_date=payload.planned_checkout_date,
        settlement_notes=payload.settlement_notes,
        status="Requested",
    )
    db.add(rec)
    guest.status = "Notice Period"
    notify_all_admins(
        db,
        title=f"Checkout Request: {guest.guest_code}",
        message=f"{guest.full_name} ({guest.guest_code}) requested checkout for {payload.planned_checkout_date}.",
        category="Checkout",
        link_url="/admin/rooms.html",
    )
    log_activity(
        db,
        user_id=user.id,
        role="GUEST",
        guest_code=guest.guest_code,
        action="CHECKOUT_REQUESTED",
        module="Checkout",
        description=f"Guest submitted checkout request for {payload.planned_checkout_date}.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": rec.id, "status": rec.status}


@router.post("/me/feedback", status_code=201)
def submit_feedback(payload: GuestFeedbackCreate, auth=Depends(require_guest), db: Session = Depends(get_db)):
    _, guest = auth
    fb = GuestFeedback(
        guest_id=guest.id,
        category=payload.category,
        rating=payload.rating,
        comments=payload.comments,
    )
    db.add(fb)
    db.commit()
    return {"id": fb.id, "message": "Thank you for your feedback."}


# ==================== ADMIN GUEST MANAGEMENT ENDPOINTS ====================

@router.get("")
def list_guests(
    search: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    room_number: Optional[str] = None,
    payment_status: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(GuestProfile)
    if search:
        s = f"%{search.strip()}%"
        q = q.filter(
            or_(
                GuestProfile.guest_code.ilike(s),
                GuestProfile.full_name.ilike(s),
                GuestProfile.mobile.ilike(s),
            )
        )
    if status_filter:
        q = q.filter(GuestProfile.status == status_filter)

    guests = q.order_by(GuestProfile.id.desc()).all()
    summaries = [_guest_summary(db, g) for g in guests]

    if room_number:
        summaries = [x for x in summaries if (x["room_number"] or "").lower() == room_number.strip().lower()]
    if payment_status:
        summaries = [x for x in summaries if x["payment_status"].lower() == payment_status.strip().lower()]

    total = len(summaries)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": summaries[start : start + page_size],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def admin_create_guest(
    payload: AdminCreateGuestRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    guest_code = generate_next_guest_code(db)
    user = User(
        username=guest_code,
        role="GUEST",
        password_hash=hash_password(payload.password),
        is_active=True,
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
        status=payload.status,
        monthly_rent_override=payload.monthly_rent_override,
        rent_due_day=payload.rent_due_day,
    )
    db.add(guest)
    db.flush()

    db.add(
        GuestRegistration(
            guest_id=guest.id,
            status=payload.status,
            preferred_room_type=payload.preferred_room_type,
            expected_joining_date=payload.expected_joining_date,
            reviewed_by=admin.id,
            reviewed_at=datetime.now(timezone.utc),
            review_remarks="Added manually by administrator",
        )
    )
    db.add(NotificationPreference(user_id=user.id))
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        guest_code=guest_code,
        action="GUEST_CREATED_BY_ADMIN",
        module="Guests",
        record_id=guest_code,
        description=f"Admin created guest {guest.full_name} ({guest_code}).",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return _guest_summary(db, guest)


@router.get("/registrations/pending")
def list_registrations(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(GuestRegistration, GuestProfile).join(GuestProfile, GuestProfile.id == GuestRegistration.guest_id)
    if status_filter:
        q = q.filter(GuestRegistration.status == status_filter)
    rows = q.order_by(GuestRegistration.submitted_at.desc()).all()
    return [
        {
            "registration_id": reg.id,
            "guest_id": g.id,
            "guest_code": g.guest_code,
            "full_name": g.full_name,
            "mobile": g.mobile,
            "email": g.email,
            "gender": g.gender,
            "organization_name": g.organization_name,
            "preferred_room_type": reg.preferred_room_type,
            "expected_joining_date": reg.expected_joining_date.isoformat() if reg.expected_joining_date else None,
            "status": reg.status,
            "submitted_at": reg.submitted_at.isoformat(),
            "review_remarks": reg.review_remarks,
        }
        for reg, g in rows
    ]


@router.post("/{guest_id}/review-registration")
def review_guest_registration(
    guest_id: int,
    payload: RegistrationReviewRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    guest = db.query(GuestProfile).filter(GuestProfile.id == guest_id).first()
    if not guest:
        raise HTTPException(status_code=404, detail="Guest not found")

    guest.status = payload.status
    reg = (
        db.query(GuestRegistration)
        .filter(GuestRegistration.guest_id == guest.id)
        .order_by(GuestRegistration.id.desc())
        .first()
    )
    if reg:
        reg.status = payload.status
        reg.reviewed_by = admin.id
        reg.reviewed_at = datetime.now(timezone.utc)
        reg.review_remarks = payload.remarks

    notify_user(
        db,
        user_id=guest.user_id,
        title=f"Registration Status: {payload.status}",
        message=f"Your registration ({guest.guest_code}) status is now '{payload.status}'. {payload.remarks or ''}".strip(),
        category="Registration",
        link_url="/guest/dashboard.html",
    )
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        guest_code=guest.guest_code,
        action="REGISTRATION_REVIEWED",
        module="Registration",
        record_id=guest.guest_code,
        description=f"Registration for {guest.guest_code} updated to {payload.status}.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": f"Guest status updated to {payload.status}", "guest": _guest_summary(db, guest)}


@router.get("/{guest_id}/full-profile")
def get_guest_full_profile(
    guest_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return all 9 profile tabs for a guest."""
    guest = db.query(GuestProfile).filter(GuestProfile.id == guest_id).first()
    if not guest:
        raise HTTPException(status_code=404, detail="Guest not found")

    allocs = db.query(RoomAllocation).filter(RoomAllocation.guest_id == guest.id).order_by(RoomAllocation.id.desc()).all()
    room_history = []
    for a in allocs:
        rm = db.query(Room).filter(Room.id == a.room_id).first()
        bd = db.query(Bed).filter(Bed.id == a.bed_id).first()
        room_history.append({
            "allocation_id": a.id,
            "room_number": rm.room_number if rm else None,
            "bed_label": bd.bed_label if bd else None,
            "agreed_rent": float(a.agreed_rent),
            "start_date": a.start_date.isoformat(),
            "end_date": a.end_date.isoformat() if a.end_date else None,
            "is_active": a.is_active,
        })

    invoices = db.query(RentInvoice).filter(RentInvoice.guest_id == guest.id).order_by(RentInvoice.billing_month.desc()).all()
    payments = db.query(Payment).filter(Payment.guest_id == guest.id).order_by(Payment.payment_date.desc()).all()
    deposits = db.query(SecurityDeposit).filter(SecurityDeposit.guest_id == guest.id).all()
    docs = db.query(GuestDocument).filter(GuestDocument.guest_id == guest.id).order_by(GuestDocument.uploaded_at.desc()).all()
    complaints = db.query(Complaint).filter(Complaint.guest_id == guest.id).order_by(Complaint.created_at.desc()).all()
    visitors = db.query(Visitor).filter(Visitor.guest_id == guest.id).order_by(Visitor.entry_time.desc()).all()
    notifs = db.query(Notification).filter(Notification.user_id == guest.user_id).order_by(Notification.created_at.desc()).limit(30).all()
    activities = db.query(ActivityLog).filter(ActivityLog.guest_code == guest.guest_code).order_by(ActivityLog.created_at.desc()).limit(50).all()
    checkins = db.query(CheckinRecord).filter(CheckinRecord.guest_id == guest.id).all()
    checkouts = db.query(CheckoutRecord).filter(CheckoutRecord.guest_id == guest.id).all()

    return {
        "personal": _guest_summary(db, guest),
        "room_allocations": room_history,
        "checkins": [{"date": c.checkin_date.isoformat(), "agreed_rent": float(c.agreed_rent), "deposit": float(c.deposit_collected)} for c in checkins],
        "checkouts": [{"planned": c.planned_checkout_date.isoformat(), "status": c.status, "refund": float(c.deposit_refund_amount)} for c in checkouts],
        "invoices": [
            {
                "id": i.id,
                "invoice_number": i.invoice_number,
                "billing_month": i.billing_month,
                "due_date": i.due_date.isoformat(),
                "total_amount": float(i.total_amount),
                "paid_amount": float(i.paid_amount),
                "balance_due": float(i.balance_due),
                "status": i.status,
            }
            for i in invoices
        ],
        "payments": [
            {
                "id": p.id,
                "payment_code": p.payment_code,
                "amount": float(p.amount),
                "payment_mode": p.payment_mode,
                "payment_date": p.payment_date.isoformat(),
                "status": p.status,
            }
            for p in payments
        ],
        "deposits": [
            {
                "id": d.id,
                "deposit_code": d.deposit_code,
                "amount_collected": float(d.amount_collected),
                "deductions": float(d.deductions_amount + d.damage_charges + d.outstanding_dues_adjusted),
                "refunded_amount": float(d.refunded_amount),
                "status": d.status,
            }
            for d in deposits
        ],
        "documents": [
            {
                "id": doc.id,
                "document_type": doc.document_type,
                "original_filename": doc.original_filename,
                "verification_status": doc.verification_status,
                "uploaded_at": doc.uploaded_at.isoformat(),
            }
            for doc in docs
        ],
        "complaints": [
            {
                "id": c.id,
                "complaint_code": c.complaint_code,
                "title": c.title,
                "category": c.category,
                "priority": c.priority,
                "status": c.status,
                "created_at": c.created_at.isoformat(),
            }
            for c in complaints
        ],
        "visitors": [
            {
                "id": v.id,
                "visitor_name": v.visitor_name,
                "visitor_mobile": v.visitor_mobile,
                "purpose": v.purpose,
                "entry_time": v.entry_time.isoformat(),
                "exit_time": v.exit_time.isoformat() if v.exit_time else None,
            }
            for v in visitors
        ],
        "notifications": [
            {"id": n.id, "title": n.title, "message": n.message, "is_read": n.is_read, "created_at": n.created_at.isoformat()}
            for n in notifs
        ],
        "activities": [
            {"action": a.action, "module": a.module, "description": a.description, "status": a.status, "created_at": a.created_at.isoformat()}
            for a in activities
        ],
    }


@router.put("/{guest_id}")
def admin_update_guest(
    guest_id: int,
    payload: GuestUpdateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    guest = db.query(GuestProfile).filter(GuestProfile.id == guest_id).first()
    if not guest:
        raise HTTPException(status_code=404, detail="Guest not found")

    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(guest, field, val)

    user = db.query(User).filter(User.id == guest.user_id).first()
    if user and payload.status is not None:
        user.is_active = payload.status not in ("Inactive", "Rejected")

    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        guest_code=guest.guest_code,
        action="GUEST_UPDATED",
        module="Guests",
        record_id=guest.guest_code,
        description=f"Admin updated profile for {guest.guest_code}.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return _guest_summary(db, guest)
