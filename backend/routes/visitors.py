from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import require_admin, require_guest
from backend.models import GuestProfile, User, Visitor, VisitorRequest
from backend.schemas import VisitorCreate, VisitorRequestCreate
from backend.services.notification_service import notify_all_admins, notify_user

router = APIRouter(prefix="/api/visitors", tags=["Visitors"])


@router.get("")
def list_visitors(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(Visitor, GuestProfile)
        .join(GuestProfile, GuestProfile.id == Visitor.guest_id)
        .order_by(Visitor.entry_time.desc())
        .all()
    )
    return [
        {
            "id": v.id,
            "guest_id": g.id,
            "guest_code": g.guest_code,
            "guest_name": g.full_name,
            "visitor_name": v.visitor_name,
            "visitor_mobile": v.visitor_mobile,
            "purpose": v.purpose,
            "entry_time": v.entry_time.isoformat(),
            "exit_time": v.exit_time.isoformat() if v.exit_time else None,
            "approval_status": v.approval_status,
            "notes": v.notes,
        }
        for v, g in rows
    ]


@router.post("", status_code=201)
def record_visitor_entry(
    payload: VisitorCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    guest = db.query(GuestProfile).filter(GuestProfile.id == payload.guest_id).first()
    if not guest:
        raise HTTPException(status_code=404, detail="Guest not found.")
    v = Visitor(
        guest_id=guest.id,
        visitor_name=payload.visitor_name.strip(),
        visitor_mobile=payload.visitor_mobile.strip(),
        purpose=payload.purpose.strip(),
        recorded_by=admin.id,
        notes=payload.notes,
    )
    db.add(v)
    notify_user(
        db,
        user_id=guest.user_id,
        title="Visitor Checked In",
        message=f"Visitor {v.visitor_name} ({v.purpose}) checked in to meet you.",
        category="Visitor",
        link_url="/guest/visitors.html",
    )
    db.commit()
    return {"id": v.id, "message": "Visitor entry recorded"}


@router.post("/{visitor_id}/exit")
def mark_visitor_exit(
    visitor_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    v = db.query(Visitor).filter(Visitor.id == visitor_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Visitor record not found.")
    v.exit_time = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Visitor exit recorded"}


@router.get("/my")
def get_my_visitors(auth=Depends(require_guest), db: Session = Depends(get_db)):
    _, guest = auth
    visits = db.query(Visitor).filter(Visitor.guest_id == guest.id).order_by(Visitor.entry_time.desc()).all()
    reqs = db.query(VisitorRequest).filter(VisitorRequest.guest_id == guest.id).order_by(VisitorRequest.created_at.desc()).all()
    return {
        "history": [
            {
                "id": v.id,
                "visitor_name": v.visitor_name,
                "visitor_mobile": v.visitor_mobile,
                "purpose": v.purpose,
                "entry_time": v.entry_time.isoformat(),
                "exit_time": v.exit_time.isoformat() if v.exit_time else None,
            }
            for v in visits
        ],
        "requests": [
            {
                "id": r.id,
                "visitor_name": r.visitor_name,
                "visitor_mobile": r.visitor_mobile,
                "purpose": r.purpose,
                "expected_date": r.expected_date.isoformat(),
                "expected_time": r.expected_time,
                "status": r.status,
            }
            for r in reqs
        ],
    }


@router.post("/requests", status_code=201)
def create_visitor_request(
    payload: VisitorRequestCreate,
    auth=Depends(require_guest),
    db: Session = Depends(get_db),
):
    _, guest = auth
    req = VisitorRequest(guest_id=guest.id, **payload.model_dump())
    db.add(req)
    notify_all_admins(
        db,
        title=f"Visitor Request: {guest.guest_code}",
        message=f"{guest.full_name} requested approval for visitor {payload.visitor_name} on {payload.expected_date}.",
        category="Visitor",
        link_url="/admin/visitors.html",
    )
    db.commit()
    return {"id": req.id, "status": req.status}


@router.get("/requests")
def list_visitor_requests(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(VisitorRequest, GuestProfile)
        .join(GuestProfile, GuestProfile.id == VisitorRequest.guest_id)
        .order_by(VisitorRequest.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "guest_code": g.guest_code,
            "guest_name": g.full_name,
            "visitor_name": r.visitor_name,
            "visitor_mobile": r.visitor_mobile,
            "purpose": r.purpose,
            "expected_date": r.expected_date.isoformat(),
            "expected_time": r.expected_time,
            "status": r.status,
        }
        for r, g in rows
    ]


@router.post("/requests/{req_id}/{decision}")
def decide_visitor_request(
    req_id: int,
    decision: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if decision not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Decision must be approve or reject.")
    r = db.query(VisitorRequest).filter(VisitorRequest.id == req_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Visitor request not found.")
    r.status = "Approved" if decision == "approve" else "Rejected"
    r.reviewed_by = admin.id
    guest = db.query(GuestProfile).filter(GuestProfile.id == r.guest_id).first()
    if guest:
        notify_user(
            db,
            user_id=guest.user_id,
            title=f"Visitor Request {r.status}",
            message=f"Visitor request for {r.visitor_name} on {r.expected_date} was {r.status}.",
            category="Visitor",
            link_url="/guest/visitors.html",
        )
    db.commit()
    return {"message": f"Visitor request {r.status}"}
