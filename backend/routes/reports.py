from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import require_admin
from backend.models import User
from backend.services.report_service import (
    build_report_data,
    export_csv_bytes,
    export_excel_bytes,
    export_pdf_bytes,
)

router = APIRouter(prefix="/api/reports", tags=["Reports & Analytics"])


@router.get("/preview")
def preview_report(
    report_type: str,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    guest_code: Optional[str] = None,
    room_number: Optional[str] = None,
    payment_status: Optional[str] = None,
    expense_category: Optional[str] = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        title, headers, rows = build_report_data(
            db,
            report_type=report_type,
            date_from=date_from,
            date_to=date_to,
            guest_code=guest_code,
            room_number=room_number,
            payment_status=payment_status,
            expense_category=expense_category,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {"title": title, "headers": headers, "rows": rows, "count": len(rows)}


@router.get("/export")
def export_report(
    report_type: str,
    fmt: str = "csv",
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    guest_code: Optional[str] = None,
    room_number: Optional[str] = None,
    payment_status: Optional[str] = None,
    expense_category: Optional[str] = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        title, headers, rows = build_report_data(
            db,
            report_type=report_type,
            date_from=date_from,
            date_to=date_to,
            guest_code=guest_code,
            room_number=room_number,
            payment_status=payment_status,
            expense_category=expense_category,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    fmt_l = fmt.lower().strip()
    filename_base = f"pgms_{report_type.lower()}_{date.today().isoformat()}"
    if fmt_l == "csv":
        data = export_csv_bytes(headers, rows)
        return Response(
            content=data,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.csv"'},
        )
    if fmt_l in ("xlsx", "excel"):
        data = export_excel_bytes(title, headers, rows)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.xlsx"'},
        )
    if fmt_l == "pdf":
        data = export_pdf_bytes(title, headers, rows)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.pdf"'},
        )
    raise HTTPException(status_code=400, detail="Unsupported format. Use csv, xlsx, or pdf.")
