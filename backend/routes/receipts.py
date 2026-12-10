from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_client_ip, get_current_user, require_admin
from backend.models import GuestProfile, Receipt, User
from backend.schemas import ReceiptCancelRequest
from backend.services.email_service import send_email
from backend.services.receipt_service import cancel_receipt, render_receipt_pdf_bytes

router = APIRouter(prefix="/api/receipts", tags=["Receipts"])


def _serialize_receipt(r: Receipt) -> dict:
    return {
        "id": r.id,
        "receipt_number": r.receipt_number,
        "payment_id": r.payment_id,
        "guest_id": r.guest_id,
        "guest_code": r.guest_code,
        "guest_name": r.guest_name,
        "room_number": r.room_number,
        "payment_period": r.payment_period,
        "rent_amount": float(r.rent_amount),
        "previous_balance": float(r.previous_balance),
        "amount_paid": float(r.amount_paid),
        "remaining_balance": float(r.remaining_balance),
        "payment_mode": r.payment_mode,
        "transaction_reference": r.transaction_reference,
        "status": r.status,
        "cancellation_reason": r.cancellation_reason,
        "issued_at": r.issued_at.isoformat(),
    }


@router.get("")
def list_receipts(
    guest_code: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Receipt)
    if user.role == "GUEST":
        guest = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
        if not guest:
            return []
        q = q.filter(Receipt.guest_id == guest.id)
    else:
        if user.must_change_password:
            raise HTTPException(status_code=403, detail="Password change required.")
        if guest_code:
            q = q.filter(Receipt.guest_code == guest_code.strip().upper())

    rows = q.order_by(Receipt.issued_at.desc(), Receipt.id.desc()).all()
    return [_serialize_receipt(r) for r in rows]


@router.get("/{receipt_id}")
def get_receipt_detail(
    receipt_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    r = db.query(Receipt).filter(Receipt.id == receipt_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Receipt not found.")
    if user.role == "GUEST":
        guest = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
        if not guest or r.guest_id != guest.id:
            raise HTTPException(status_code=403, detail="Access denied to another guest's receipt.")
    return _serialize_receipt(r)


@router.get("/{receipt_id}/pdf")
def download_receipt_pdf(
    receipt_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    r = db.query(Receipt).filter(Receipt.id == receipt_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Receipt not found.")
    if user.role == "GUEST":
        guest = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
        if not guest or r.guest_id != guest.id:
            raise HTTPException(status_code=403, detail="Access denied to another guest's receipt.")

    pdf_bytes = render_receipt_pdf_bytes(db, r)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{r.receipt_number}.pdf"'},
    )


@router.post("/{receipt_id}/email")
def email_receipt(
    receipt_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    r = db.query(Receipt).filter(Receipt.id == receipt_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Receipt not found.")
    guest = db.query(GuestProfile).filter(GuestProfile.id == r.guest_id).first()
    if user.role == "GUEST" and (not guest or guest.user_id != user.id):
        raise HTTPException(status_code=403, detail="Access denied.")

    pdf_bytes = render_receipt_pdf_bytes(db, r)
    res = send_email(
        guest.email if guest else None,
        f"Rent Receipt {r.receipt_number} ({r.payment_period})",
        f"Dear {r.guest_name},\n\nPlease find attached your official receipt {r.receipt_number} for INR {r.amount_paid:,.2f}.\n",
        attachment_bytes=pdf_bytes,
        attachment_name=f"{r.receipt_number}.pdf",
    )
    return res


@router.post("/{receipt_id}/cancel")
def cancel_issued_receipt(
    receipt_id: int,
    payload: ReceiptCancelRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    r = db.query(Receipt).filter(Receipt.id == receipt_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Receipt not found.")
    try:
        cancel_receipt(
            db,
            receipt=r,
            admin_user_id=admin.id,
            reason=payload.reason,
            ip_address=get_client_ip(request),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    db.commit()
    return {"message": f"Receipt {r.receipt_number} cancelled with audit trail."}
