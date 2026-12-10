import csv
from datetime import date
from io import BytesIO, StringIO
from typing import Any, Dict, List, Optional, Tuple

from openpyxl import Workbook
from sqlalchemy.orm import Session

from backend.models import (
    Bed,
    CheckoutRecord,
    Complaint,
    Expense,
    GuestProfile,
    Inventory,
    Payment,
    RentInvoice,
    Room,
    SecurityDeposit,
    Staff,
    StaffAttendance,
)
from backend.utils.pdf_generator import generate_report_pdf


def build_report_data(
    db: Session,
    *,
    report_type: str,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    guest_code: Optional[str] = None,
    room_number: Optional[str] = None,
    payment_status: Optional[str] = None,
    expense_category: Optional[str] = None,
) -> Tuple[str, List[str], List[List[Any]]]:
    rt = report_type.lower().strip()

    if rt in ("monthly_rent_collection", "pending_rent", "overdue_rent"):
        q = db.query(RentInvoice, GuestProfile).join(GuestProfile, GuestProfile.id == RentInvoice.guest_id)
        if guest_code:
            q = q.filter(GuestProfile.guest_code == guest_code)
        if rt == "pending_rent":
            q = q.filter(RentInvoice.status.in_(["Pending", "Partial"]))
        elif rt == "overdue_rent":
            q = q.filter(RentInvoice.status == "Overdue")
        if date_from:
            q = q.filter(RentInvoice.due_date >= date_from)
        if date_to:
            q = q.filter(RentInvoice.due_date <= date_to)
        rows = [
            [
                inv.invoice_number,
                g.guest_code,
                g.full_name,
                inv.billing_month,
                inv.due_date.isoformat(),
                f"{inv.total_amount:.2f}",
                f"{inv.paid_amount:.2f}",
                f"{inv.balance_due:.2f}",
                inv.status,
            ]
            for inv, g in q.order_by(RentInvoice.due_date.desc()).all()
        ]
        return (
            f"Report: {rt.replace('_', ' ').title()}",
            ["Invoice #", "Guest ID", "Guest Name", "Month", "Due Date", "Total", "Paid", "Balance", "Status"],
            rows,
        )

    if rt in ("guest_registration", "active_inactive_tenants"):
        q = db.query(GuestProfile)
        if guest_code:
            q = q.filter(GuestProfile.guest_code == guest_code)
        rows = [
            [
                g.guest_code,
                g.full_name,
                g.mobile,
                g.gender,
                g.preferred_room_type or "-",
                g.actual_joining_date.isoformat() if g.actual_joining_date else "-",
                g.status,
            ]
            for g in q.order_by(GuestProfile.id.desc()).all()
        ]
        return (
            f"Report: {rt.replace('_', ' ').title()}",
            ["Guest ID", "Full Name", "Mobile", "Gender", "Room Pref", "Joining Date", "Status"],
            rows,
        )

    if rt in ("room_occupancy", "vacant_beds"):
        q = db.query(Bed, Room).join(Room, Room.id == Bed.room_id)
        if room_number:
            q = q.filter(Room.room_number == room_number)
        if rt == "vacant_beds":
            q = q.filter(Bed.status == "Available")
        rows = [
            [r.room_number, r.room_type, "AC" if r.is_ac else "Non-AC", b.bed_label, f"{b.monthly_rent:.2f}", b.status]
            for b, r in q.order_by(Room.room_number, Bed.bed_label).all()
        ]
        return (
            f"Report: {rt.replace('_', ' ').title()}",
            ["Room #", "Type", "Cooling", "Bed", "Monthly Rent", "Status"],
            rows,
        )

    if rt in ("income", "payment_history"):
        q = db.query(Payment, GuestProfile).join(GuestProfile, GuestProfile.id == Payment.guest_id)
        if guest_code:
            q = q.filter(GuestProfile.guest_code == guest_code)
        if payment_status:
            q = q.filter(Payment.status == payment_status)
        elif rt == "income":
            q = q.filter(Payment.status == "Verified", Payment.payment_type.in_(["Rent", "Laundry", "Advance"]))
        if date_from:
            q = q.filter(Payment.payment_date >= date_from)
        if date_to:
            q = q.filter(Payment.payment_date <= date_to)
        rows = [
            [
                p.payment_code,
                g.guest_code,
                g.full_name,
                p.payment_type,
                p.payment_mode,
                p.payment_date.isoformat(),
                f"{p.amount:.2f}",
                p.status,
            ]
            for p, g in q.order_by(Payment.payment_date.desc()).all()
        ]
        return (
            f"Report: {rt.replace('_', ' ').title()}",
            ["Payment Code", "Guest ID", "Guest Name", "Type", "Mode", "Date", "Amount", "Status"],
            rows,
        )

    if rt == "expenses":
        q = db.query(Expense)
        if expense_category:
            q = q.filter(Expense.category == expense_category)
        if date_from:
            q = q.filter(Expense.expense_date >= date_from)
        if date_to:
            q = q.filter(Expense.expense_date <= date_to)
        rows = [
            [e.expense_code, e.category, e.title, e.vendor_name or "-", e.expense_date.isoformat(), e.payment_mode, f"{e.amount:.2f}"]
            for e in q.order_by(Expense.expense_date.desc()).all()
        ]
        return (
            "Report: Operating Expenses",
            ["Code", "Category", "Title", "Vendor", "Date", "Mode", "Amount"],
            rows,
        )

    if rt == "profit_and_loss":
        pq = db.query(Payment).filter(Payment.status == "Verified", Payment.payment_type.in_(["Rent", "Laundry"]))
        eq = db.query(Expense)
        if date_from:
            pq = pq.filter(Payment.payment_date >= date_from)
            eq = eq.filter(Expense.expense_date >= date_from)
        if date_to:
            pq = pq.filter(Payment.payment_date <= date_to)
            eq = eq.filter(Expense.expense_date <= date_to)
        income_total = sum(float(p.amount) for p in pq.all())
        expense_total = sum(float(e.amount) for e in eq.all())
        deposits_held = sum(float(d.amount_collected - d.refunded_amount) for d in db.query(SecurityDeposit).all())
        rows = [
            ["Operating Income (Verified Rent & Services)", f"{income_total:.2f}"],
            ["Operating Expenses", f"{expense_total:.2f}"],
            ["Net Operating Profit / (Loss)", f"{(income_total - expense_total):.2f}"],
            ["Liability: Refundable Security Deposits Held (Not Revenue)", f"{deposits_held:.2f}"],
        ]
        return ("Report: Profit & Loss Statement", ["Line Item", "Amount (INR)"], rows)

    if rt == "security_deposits":
        q = db.query(SecurityDeposit, GuestProfile).join(GuestProfile, GuestProfile.id == SecurityDeposit.guest_id)
        if guest_code:
            q = q.filter(GuestProfile.guest_code == guest_code)
        rows = [
            [
                d.deposit_code,
                g.guest_code,
                g.full_name,
                d.collected_date.isoformat(),
                f"{d.amount_collected:.2f}",
                f"{(d.deductions_amount + d.damage_charges + d.outstanding_dues_adjusted):.2f}",
                f"{d.refunded_amount:.2f}",
                d.status,
            ]
            for d, g in q.all()
        ]
        return (
            "Report: Security Deposits",
            ["Deposit Code", "Guest ID", "Guest Name", "Collected", "Amount", "Adjustments", "Refunded", "Status"],
            rows,
        )

    if rt == "complaint_history":
        q = db.query(Complaint, GuestProfile).join(GuestProfile, GuestProfile.id == Complaint.guest_id)
        if guest_code:
            q = q.filter(GuestProfile.guest_code == guest_code)
        rows = [
            [c.complaint_code, g.guest_code, c.category, c.priority, c.title, c.status, c.created_at.date().isoformat()]
            for c, g in q.order_by(Complaint.created_at.desc()).all()
        ]
        return (
            "Report: Complaint History",
            ["Code", "Guest ID", "Category", "Priority", "Title", "Status", "Created"],
            rows,
        )

    if rt == "staff_attendance":
        q = db.query(StaffAttendance, Staff).join(Staff, Staff.id == StaffAttendance.staff_id)
        if date_from:
            q = q.filter(StaffAttendance.attendance_date >= date_from)
        if date_to:
            q = q.filter(StaffAttendance.attendance_date <= date_to)
        rows = [
            [s.staff_code, s.full_name, s.designation, a.attendance_date.isoformat(), a.status, a.check_in_time or "-", a.check_out_time or "-"]
            for a, s in q.order_by(StaffAttendance.attendance_date.desc()).all()
        ]
        return (
            "Report: Staff Attendance",
            ["Staff Code", "Name", "Designation", "Date", "Status", "Check In", "Check Out"],
            rows,
        )

    if rt == "inventory":
        rows = [
            [i.item_name, i.category, i.quantity, i.min_threshold, i.location, i.condition, i.maintenance_status]
            for i in db.query(Inventory).order_by(Inventory.item_name).all()
        ]
        return (
            "Report: Inventory & Assets",
            ["Item", "Category", "Qty", "Min Threshold", "Location", "Condition", "Status"],
            rows,
        )

    if rt == "checkout_settlements":
        q = db.query(CheckoutRecord, GuestProfile).join(GuestProfile, GuestProfile.id == CheckoutRecord.guest_id)
        rows = [
            [
                g.guest_code,
                g.full_name,
                c.planned_checkout_date.isoformat(),
                f"{c.outstanding_rent:.2f}",
                f"{c.deductions:.2f}",
                f"{c.deposit_refund_amount:.2f}",
                c.status,
            ]
            for c, g in q.order_by(CheckoutRecord.created_at.desc()).all()
        ]
        return (
            "Report: Checkout Settlements",
            ["Guest ID", "Guest Name", "Checkout Date", "Outstanding Rent", "Deductions", "Deposit Refund", "Status"],
            rows,
        )

    raise ValueError(f"Unsupported report type: {report_type}")


def export_csv_bytes(headers: List[str], rows: List[List[Any]]) -> bytes:
    sio = StringIO()
    writer = csv.writer(sio)
    writer.writerow(headers)
    writer.writerows(rows)
    return sio.getvalue().encode("utf-8")


def export_excel_bytes(title: str, headers: List[str], rows: List[List[Any]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws.append([title])
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_pdf_bytes(title: str, headers: List[str], rows: List[List[Any]]) -> bytes:
    return generate_report_pdf(title, f"Generated on {date.today().isoformat()}", headers, rows)
