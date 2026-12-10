from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_client_ip, get_current_user, require_admin, require_guest
from backend.models import (
    Expense,
    GuestProfile,
    Inventory,
    LaundryRequest,
    Payment,
    RentInvoice,
    SecurityDeposit,
    User,
    UtilityBill,
    Vendor,
)
from backend.schemas import (
    ExpenseCreate,
    InventoryCreate,
    LaundryCreate,
    UtilityBillCreate,
    VendorCreate,
)
from backend.services.notification_service import notify_all_admins
from backend.utils.helpers import generate_code, log_activity
from backend.utils.storage import read_private_file, save_private_file

router = APIRouter(prefix="/api/expenses", tags=["Expenses, Inventory & Utilities"])


@router.get("")
def list_expenses(
    category: Optional[str] = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Expense)
    if category:
        q = q.filter(Expense.category == category)
    rows = q.order_by(Expense.expense_date.desc(), Expense.id.desc()).all()
    return [
        {
            "id": e.id,
            "expense_code": e.expense_code,
            "category": e.category,
            "title": e.title,
            "vendor_id": e.vendor_id,
            "vendor_name": e.vendor_name,
            "amount": float(e.amount),
            "expense_date": e.expense_date.isoformat(),
            "payment_mode": e.payment_mode,
            "has_bill": bool(e.bill_storage_key),
            "notes": e.notes,
        }
        for e in rows
    ]


@router.post("", status_code=201)
def create_expense(
    payload: ExpenseCreate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    vendor_name = payload.vendor_name
    if payload.vendor_id and not vendor_name:
        v = db.query(Vendor).filter(Vendor.id == payload.vendor_id).first()
        if v:
            vendor_name = v.name

    exp = Expense(
        expense_code=generate_code("EXP"),
        category=payload.category,
        title=payload.title.strip(),
        vendor_id=payload.vendor_id,
        vendor_name=vendor_name,
        amount=payload.amount,
        expense_date=payload.expense_date,
        payment_mode=payload.payment_mode,
        notes=payload.notes,
        recorded_by=admin.id,
    )
    db.add(exp)
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        action="EXPENSE_RECORDED",
        module="Expenses",
        record_id=exp.expense_code,
        description=f"Recorded {exp.category} expense '{exp.title}' for INR {exp.amount:.2f}.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": exp.id, "expense_code": exp.expense_code}


@router.post("/{expense_id}/bill")
async def upload_expense_bill(
    expense_id: int,
    file: UploadFile = File(...),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    exp = db.query(Expense).filter(Expense.id == expense_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Expense not found.")
    data = await file.read()
    try:
        backend_name, key = save_private_file("expense_bills", file.filename or "bill.pdf", file.content_type or "", data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    exp.bill_storage_key = f"{backend_name}:{key}"
    db.commit()
    return {"message": "Expense bill uploaded"}


@router.get("/{expense_id}/bill")
def download_expense_bill(
    expense_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    exp = db.query(Expense).filter(Expense.id == expense_id).first()
    if not exp or not exp.bill_storage_key:
        raise HTTPException(status_code=404, detail="Bill not found.")
    backend_name, key = exp.bill_storage_key.split(":", 1)
    content = read_private_file(backend_name, key)
    media = "application/pdf" if key.lower().endswith(".pdf") else "image/jpeg"
    return Response(content=content, media_type=media)


@router.get("/accounting/summary")
def accounting_summary(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Clearly distinguish operating revenue, pending rent, refunds, and refundable security deposit liabilities."""
    verified_operating = (
        db.query(Payment)
        .filter(Payment.status == "Verified", Payment.payment_type.in_(["Rent", "Laundry", "Advance"]))
        .all()
    )
    refunds = db.query(Payment).filter(Payment.status == "Refunded").all()
    open_invoices = db.query(RentInvoice).filter(RentInvoice.status.in_(["Pending", "Partial", "Overdue"])).all()
    deposits = db.query(SecurityDeposit).all()
    expenses = db.query(Expense).all()

    operating_income = sum(float(p.amount) for p in verified_operating)
    total_refunds = sum(float(p.amount) for p in refunds)
    pending_rent = sum(float(i.balance_due) for i in open_invoices)
    deposit_liabilities_held = sum(
        float(d.amount_collected - d.deductions_amount - d.damage_charges - d.outstanding_dues_adjusted - d.refunded_amount)
        for d in deposits
    )
    total_expenses = sum(float(e.amount) for e in expenses)

    return {
        "operating_income": round(operating_income, 2),
        "total_expenses": round(total_expenses, 2),
        "net_operating_profit": round(operating_income - total_expenses, 2),
        "pending_rent_receivable": round(pending_rent, 2),
        "refunds_issued": round(total_refunds, 2),
        "refundable_security_deposits_held": round(max(deposit_liabilities_held, 0.0), 2),
    }


# ==================== VENDORS ====================

@router.get("/vendors")
def list_vendors(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(Vendor).order_by(Vendor.name.asc()).all()
    return [
        {"id": v.id, "name": v.name, "category": v.category, "contact_person": v.contact_person, "phone": v.phone, "email": v.email}
        for v in rows
    ]


@router.post("/vendors", status_code=201)
def create_vendor(payload: VendorCreate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    v = Vendor(**payload.model_dump())
    db.add(v)
    db.commit()
    return {"id": v.id, "name": v.name}


# ==================== INVENTORY ====================

@router.get("/inventory")
def list_inventory(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(Inventory).order_by(Inventory.item_name.asc()).all()
    return [
        {
            "id": i.id,
            "item_name": i.item_name,
            "category": i.category,
            "quantity": i.quantity,
            "min_threshold": i.min_threshold,
            "is_low_stock": i.quantity <= i.min_threshold,
            "purchase_date": i.purchase_date.isoformat() if i.purchase_date else None,
            "purchase_cost": float(i.purchase_cost),
            "location": i.location,
            "condition": i.condition,
            "maintenance_status": i.maintenance_status,
        }
        for i in rows
    ]


@router.post("/inventory", status_code=201)
def create_inventory_item(payload: InventoryCreate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    item = Inventory(**payload.model_dump())
    db.add(item)
    if item.quantity <= item.min_threshold:
        notify_all_admins(
            db,
            title=f"Low Inventory: {item.item_name}",
            message=f"{item.item_name} at {item.location} has quantity {item.quantity} (threshold {item.min_threshold}).",
            category="Inventory",
            link_url="/admin/inventory.html",
        )
    db.commit()
    return {"id": item.id, "item_name": item.item_name}


@router.put("/inventory/{item_id}")
def update_inventory_item(item_id: int, payload: InventoryCreate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    item = db.query(Inventory).filter(Inventory.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found.")
    for k, v in payload.model_dump().items():
        setattr(item, k, v)
    if item.quantity <= item.min_threshold:
        notify_all_admins(
            db,
            title=f"Low Inventory: {item.item_name}",
            message=f"{item.item_name} quantity is {item.quantity} (threshold {item.min_threshold}).",
            category="Inventory",
            link_url="/admin/inventory.html",
        )
    db.commit()
    return {"message": "Inventory updated"}


# ==================== LAUNDRY & UTILITIES ====================

@router.get("/laundry")
def list_laundry(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(LaundryRequest, GuestProfile).join(GuestProfile, GuestProfile.id == LaundryRequest.guest_id)
    if user.role == "GUEST":
        q = q.filter(GuestProfile.user_id == user.id)
    rows = q.order_by(LaundryRequest.received_date.desc()).all()
    return [
        {
            "id": l.id,
            "guest_code": g.guest_code,
            "guest_name": g.full_name,
            "clothes_count": l.clothes_count,
            "received_date": l.received_date.isoformat(),
            "delivered_date": l.delivered_date.isoformat() if l.delivered_date else None,
            "status": l.status,
            "charge_amount": float(l.charge_amount),
            "notes": l.notes,
        }
        for l, g in rows
    ]


@router.post("/laundry", status_code=201)
def create_laundry(payload: LaundryCreate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    l = LaundryRequest(**payload.model_dump(), status="Received")
    db.add(l)
    db.commit()
    return {"id": l.id}


@router.put("/laundry/{laundry_id}/deliver")
def mark_laundry_delivered(laundry_id: int, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    l = db.query(LaundryRequest).filter(LaundryRequest.id == laundry_id).first()
    if not l:
        raise HTTPException(status_code=404, detail="Laundry request not found.")
    l.status = "Delivered"
    l.delivered_date = date.today()
    db.commit()
    return {"message": "Marked delivered"}


@router.get("/utilities")
def list_utilities(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(UtilityBill).order_by(UtilityBill.billing_month.desc(), UtilityBill.id.desc()).all()
    return [
        {
            "id": u.id,
            "utility_type": u.utility_type,
            "building_id": u.building_id,
            "room_id": u.room_id,
            "billing_month": u.billing_month,
            "previous_reading": float(u.previous_reading) if u.previous_reading is not None else None,
            "current_reading": float(u.current_reading) if u.current_reading is not None else None,
            "units_consumed": float(u.units_consumed) if u.units_consumed is not None else None,
            "amount": float(u.amount),
            "due_date": u.due_date.isoformat() if u.due_date else None,
            "status": u.status,
            "notes": u.notes,
        }
        for u in rows
    ]


@router.post("/utilities", status_code=201)
def create_utility_bill(payload: UtilityBillCreate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    units = None
    if payload.previous_reading is not None and payload.current_reading is not None:
        units = max(payload.current_reading - payload.previous_reading, Decimal("0.00"))
    u = UtilityBill(**payload.model_dump(), units_consumed=units)
    db.add(u)
    db.commit()
    return {"id": u.id}


@router.put("/utilities/{bill_id}/pay")
def mark_utility_paid(bill_id: int, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.query(UtilityBill).filter(UtilityBill.id == bill_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Utility bill not found.")
    u.status = "Paid"
    u.paid_date = date.today()
    db.commit()
    return {"message": "Utility bill marked paid"}
