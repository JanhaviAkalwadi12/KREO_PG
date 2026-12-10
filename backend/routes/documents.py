from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_client_ip, get_current_user, require_admin
from backend.models import Agreement, GuestDocument, GuestProfile, User
from backend.schemas import AgreementCreate
from backend.utils.helpers import generate_code, log_activity
from backend.utils.storage import read_private_file, save_private_file

router = APIRouter(prefix="/api/documents", tags=["Documents & Agreements"])


@router.get("")
def list_documents(
    guest_id: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(GuestDocument, GuestProfile).join(GuestProfile, GuestProfile.id == GuestDocument.guest_id)
    if user.role == "GUEST":
        q = q.filter(GuestProfile.user_id == user.id)
    else:
        if user.must_change_password:
            raise HTTPException(status_code=403, detail="Password change required.")
        if guest_id:
            q = q.filter(GuestDocument.guest_id == guest_id)

    rows = q.order_by(GuestDocument.uploaded_at.desc()).all()
    return [
        {
            "id": d.id,
            "guest_id": g.id,
            "guest_code": g.guest_code,
            "guest_name": g.full_name,
            "document_type": d.document_type,
            "original_filename": d.original_filename,
            "mime_type": d.mime_type,
            "file_size_bytes": d.file_size_bytes,
            "verification_status": d.verification_status,
            "remarks": d.remarks,
            "uploaded_at": d.uploaded_at.isoformat(),
        }
        for d, g in rows
    ]


@router.post("/upload", status_code=201)
async def upload_document(
    request: Request,
    document_type: str = Form(...),
    guest_id: Optional[int] = Form(default=None),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "GUEST":
        guest = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
    else:
        if user.must_change_password:
            raise HTTPException(status_code=403, detail="Password change required.")
        if not guest_id:
            raise HTTPException(status_code=400, detail="guest_id is required for admin upload.")
        guest = db.query(GuestProfile).filter(GuestProfile.id == guest_id).first()

    if not guest:
        raise HTTPException(status_code=404, detail="Guest not found.")

    data = await file.read()
    try:
        storage_backend, key = save_private_file(
            f"guests/{guest.guest_code}",
            file.filename or "document",
            file.content_type or "",
            data,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    doc = GuestDocument(
        guest_id=guest.id,
        document_type=document_type,
        original_filename=file.filename or "document",
        mime_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(data),
        storage_backend=storage_backend,
        storage_key=key,
        verification_status="Verified" if user.role == "ADMIN" else "Pending",
        verified_by=user.id if user.role == "ADMIN" else None,
        verified_at=datetime.now(timezone.utc) if user.role == "ADMIN" else None,
    )
    db.add(doc)
    db.flush()

    if document_type == "Profile Photo":
        guest.profile_photo_key = str(doc.id)

    log_activity(
        db,
        user_id=user.id,
        role=user.role,
        guest_code=guest.guest_code,
        action="DOCUMENT_UPLOADED",
        module="Documents",
        record_id=str(doc.id),
        description=f"Uploaded {document_type}: {doc.original_filename}.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": doc.id, "document_type": doc.document_type, "verification_status": doc.verification_status}


@router.get("/{doc_id}/download")
def download_private_document(
    doc_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(GuestDocument).filter(GuestDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    guest = db.query(GuestProfile).filter(GuestProfile.id == doc.guest_id).first()
    if user.role == "GUEST" and (not guest or guest.user_id != user.id):
        raise HTTPException(status_code=403, detail="Access denied to another guest's document.")

    try:
        content = read_private_file(doc.storage_backend, doc.storage_key)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Document file unavailable.")

    return Response(
        content=content,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{doc.original_filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/{doc_id}/verify")
def verify_document(
    doc_id: int,
    status_val: str,
    remarks: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if status_val not in ("Verified", "Rejected"):
        raise HTTPException(status_code=400, detail="Status must be Verified or Rejected.")
    doc = db.query(GuestDocument).filter(GuestDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    doc.verification_status = status_val
    doc.verified_by = admin.id
    doc.verified_at = datetime.now(timezone.utc)
    doc.remarks = remarks
    db.commit()
    return {"message": f"Document marked {status_val}"}


# ==================== AGREEMENTS ====================

@router.get("/agreements")
def list_agreements(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Agreement, GuestProfile).join(GuestProfile, GuestProfile.id == Agreement.guest_id)
    if user.role == "GUEST":
        q = q.filter(GuestProfile.user_id == user.id)
    elif user.must_change_password:
        raise HTTPException(status_code=403, detail="Password change required.")

    rows = q.order_by(Agreement.expiry_date.asc()).all()
    soon_cutoff = date.today() + timedelta(days=30)
    return [
        {
            "id": a.id,
            "agreement_number": a.agreement_number,
            "guest_id": g.id,
            "guest_code": g.guest_code,
            "guest_name": g.full_name,
            "start_date": a.start_date.isoformat(),
            "expiry_date": a.expiry_date.isoformat(),
            "expiring_soon": a.expiry_date <= soon_cutoff and a.status == "Active",
            "monthly_rent": float(a.monthly_rent),
            "security_deposit": float(a.security_deposit),
            "notice_period_days": a.notice_period_days,
            "document_id": a.document_id,
            "status": a.status,
        }
        for a, g in rows
    ]


@router.post("/agreements", status_code=201)
def create_agreement(
    payload: AgreementCreate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if payload.expiry_date <= payload.start_date:
        raise HTTPException(status_code=400, detail="Expiry date must be after start date.")
    ag = Agreement(agreement_number=generate_code("AGR"), **payload.model_dump())
    db.add(ag)
    db.commit()
    return {"id": ag.id, "agreement_number": ag.agreement_number}
