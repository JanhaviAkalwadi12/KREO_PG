from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_client_ip, get_current_user, require_admin, require_guest
from backend.models import Complaint, ComplaintComment, GuestProfile, Room, RoomAllocation, Staff, User
from backend.schemas import ComplaintCommentCreate, ComplaintCreate, ComplaintUpdate
from backend.services.notification_service import notify_all_admins, notify_user
from backend.utils.helpers import generate_code, log_activity
from backend.utils.storage import read_private_file, save_private_file

router = APIRouter(prefix="/api/complaints", tags=["Complaints"])


def _serialize_complaint(db: Session, c: Complaint) -> dict:
    guest = db.query(GuestProfile).filter(GuestProfile.id == c.guest_id).first()
    room = db.query(Room).filter(Room.id == c.room_id).first() if c.room_id else None
    staff = db.query(Staff).filter(Staff.id == c.assigned_staff_id).first() if c.assigned_staff_id else None
    comments = (
        db.query(ComplaintComment)
        .filter(ComplaintComment.complaint_id == c.id)
        .order_by(ComplaintComment.created_at.asc())
        .all()
    )
    return {
        "id": c.id,
        "complaint_code": c.complaint_code,
        "guest_id": c.guest_id,
        "guest_code": guest.guest_code if guest else None,
        "guest_name": guest.full_name if guest else None,
        "room_number": room.room_number if room else None,
        "title": c.title,
        "description": c.description,
        "category": c.category,
        "priority": c.priority,
        "status": c.status,
        "assigned_staff_id": c.assigned_staff_id,
        "assigned_staff_name": staff.full_name if staff else None,
        "has_image": bool(c.image_storage_key),
        "resolved_at": c.resolved_at.isoformat() if c.resolved_at else None,
        "created_at": c.created_at.isoformat(),
        "comments": [
            {
                "id": cm.id,
                "author_role": cm.author_role,
                "comment_text": cm.comment_text,
                "created_at": cm.created_at.isoformat(),
            }
            for cm in comments
        ],
    }


@router.get("")
def list_complaints(
    status_filter: Optional[str] = None,
    category: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Complaint)
    if user.role == "GUEST":
        guest = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
        if not guest:
            return []
        q = q.filter(Complaint.guest_id == guest.id)
    else:
        if user.must_change_password:
            raise HTTPException(status_code=403, detail="Password change required.")
    if status_filter:
        q = q.filter(Complaint.status == status_filter)
    if category:
        q = q.filter(Complaint.category == category)

    rows = q.order_by(Complaint.created_at.desc()).all()
    return [_serialize_complaint(db, c) for c in rows]


@router.post("", status_code=201)
def create_complaint(
    payload: ComplaintCreate,
    request: Request,
    auth=Depends(require_guest),
    db: Session = Depends(get_db),
):
    user, guest = auth
    alloc = db.query(RoomAllocation).filter(RoomAllocation.guest_id == guest.id, RoomAllocation.is_active.is_(True)).first()
    c = Complaint(
        complaint_code=generate_code("CMP"),
        guest_id=guest.id,
        room_id=alloc.room_id if alloc else None,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category.strip(),
        priority=payload.priority,
        status="Submitted",
    )
    db.add(c)
    db.flush()

    notif_title = f"{'EMERGENCY ' if c.priority == 'Emergency' else ''}Complaint: {c.complaint_code}"
    notify_all_admins(
        db,
        title=notif_title,
        message=f"{guest.guest_code} ({guest.full_name}) raised {c.category} complaint: {c.title}",
        category="Complaint",
        link_url="/admin/complaints.html",
    )
    log_activity(
        db,
        user_id=user.id,
        role="GUEST",
        guest_code=guest.guest_code,
        action="COMPLAINT_CREATED",
        module="Complaints",
        record_id=c.complaint_code,
        description=f"Raised complaint {c.complaint_code} ({c.category} / {c.priority}).",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return _serialize_complaint(db, c)


@router.post("/{complaint_id}/image")
async def upload_complaint_image(
    complaint_id: int,
    file: UploadFile = File(...),
    auth=Depends(require_guest),
    db: Session = Depends(get_db),
):
    _, guest = auth
    c = db.query(Complaint).filter(Complaint.id == complaint_id, Complaint.guest_id == guest.id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    data = await file.read()
    try:
        backend_name, key = save_private_file(f"complaints/{guest.guest_code}", file.filename or "issue.jpg", file.content_type or "", data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    c.image_storage_key = f"{backend_name}:{key}"
    db.commit()
    return {"message": "Image attached"}


@router.get("/{complaint_id}/image")
def get_complaint_image(
    complaint_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not c or not c.image_storage_key:
        raise HTTPException(status_code=404, detail="Image not found.")
    if user.role == "GUEST":
        guest = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
        if not guest or c.guest_id != guest.id:
            raise HTTPException(status_code=403, detail="Access denied.")
    backend_name, key = c.image_storage_key.split(":", 1)
    content = read_private_file(backend_name, key)
    return Response(content=content, media_type="image/jpeg")


@router.put("/{complaint_id}")
def update_complaint(
    complaint_id: int,
    payload: ComplaintUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    c = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    if payload.status is not None:
        c.status = payload.status
        if payload.status in ("Resolved", "Closed") and not c.resolved_at:
            c.resolved_at = datetime.now(timezone.utc)
    if payload.priority is not None:
        c.priority = payload.priority
    if payload.assigned_staff_id is not None:
        c.assigned_staff_id = payload.assigned_staff_id

    guest = db.query(GuestProfile).filter(GuestProfile.id == c.guest_id).first()
    if guest:
        notify_user(
            db,
            user_id=guest.user_id,
            title=f"Complaint {c.complaint_code}: {c.status}",
            message=f"Your complaint '{c.title}' status was updated to {c.status}.",
            category="Complaint",
            link_url="/guest/complaints.html",
        )
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        guest_code=guest.guest_code if guest else None,
        action="COMPLAINT_UPDATED",
        module="Complaints",
        record_id=c.complaint_code,
        description=f"Updated complaint {c.complaint_code} to status {c.status}.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return _serialize_complaint(db, c)


@router.post("/{complaint_id}/comments", status_code=201)
def add_comment(
    complaint_id: int,
    payload: ComplaintCommentCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    if user.role == "GUEST":
        guest = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
        if not guest or c.guest_id != guest.id:
            raise HTTPException(status_code=403, detail="Access denied.")
    elif user.must_change_password:
        raise HTTPException(status_code=403, detail="Password change required.")

    cm = ComplaintComment(
        complaint_id=c.id,
        author_user_id=user.id,
        author_role=user.role,
        comment_text=payload.comment_text.strip(),
    )
    db.add(cm)
    db.commit()
    return {"id": cm.id, "author_role": cm.author_role, "comment_text": cm.comment_text, "created_at": cm.created_at.isoformat()}
