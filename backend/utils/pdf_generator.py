from io import BytesIO
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROYAL_NAVY = colors.HexColor("#14243A")
ROYAL_BLUE = colors.HexColor("#243F65")
GOLD = colors.HexColor("#C6A66B")
IVORY = colors.HexColor("#F7F5F0")
SLATE = colors.HexColor("#667085")
RED = colors.HexColor("#C84D4D")


def _fmt_inr(value: Any) -> str:
    return f"INR {float(value):,.2f}"


def generate_receipt_pdf(data: Dict[str, Any]) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "RoyalTitle",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.white,
        spaceAfter=2,
    )
    sub_style = ParagraphStyle(
        "RoyalSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#E5E7EB"),
    )
    label_style = ParagraphStyle(
        "Label",
        parent=styles["Normal"],
        fontSize=9,
        textColor=SLATE,
    )
    val_style = ParagraphStyle(
        "Val",
        parent=styles["Normal"],
        fontSize=10,
        textColor=ROYAL_NAVY,
    )

    elements: List[Any] = []

    # Header Banner
    header_data = [
        [
            Paragraph(f"<b>{data['pg_name']}</b>", title_style),
            Paragraph(
                f"<b>OFFICIAL RENT RECEIPT</b><br/>Receipt #: {data['receipt_number']}<br/>Status: {data['status']}",
                ParagraphStyle("RHead", parent=styles["Normal"], fontSize=9.5, textColor=GOLD, alignment=2),
            ),
        ],
        [
            Paragraph(f"{data['pg_address']}<br/>Phone: {data['pg_phone']} | Email: {data['pg_email']}", sub_style),
            "",
        ],
    ]
    header_table = Table(header_data, colWidths=[110 * mm, 64 * mm])
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), ROYAL_NAVY),
                ("SPAN", (0, 1), (-1, 1)),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("LINEBELOW", (0, 1), (-1, 1), 2.5, GOLD),
            ]
        )
    )
    elements.append(header_table)
    elements.append(Spacer(1, 8 * mm))

    if data.get("status") == "Cancelled":
        elements.append(
            Paragraph(
                f"<b>CANCELLED RECEIPT</b> - Reason: {data.get('cancellation_reason') or 'Administrative cancellation'}",
                ParagraphStyle("Cancelled", parent=styles["Normal"], fontSize=11, textColor=RED),
            )
        )
        elements.append(Spacer(1, 4 * mm))

    # Guest & Payment Metadata
    meta_rows = [
        [
            Paragraph("<b>Guest ID</b>", label_style),
            Paragraph(str(data["guest_code"]), val_style),
            Paragraph("<b>Payment Date</b>", label_style),
            Paragraph(str(data["payment_date"]), val_style),
        ],
        [
            Paragraph("<b>Guest Name</b>", label_style),
            Paragraph(str(data["guest_name"]), val_style),
            Paragraph("<b>Payment Period</b>", label_style),
            Paragraph(str(data["payment_period"]), val_style),
        ],
        [
            Paragraph("<b>Room Number</b>", label_style),
            Paragraph(str(data.get("room_number") or "Not Assigned"), val_style),
            Paragraph("<b>Payment Mode</b>", label_style),
            Paragraph(str(data["payment_mode"]), val_style),
        ],
        [
            Paragraph("<b>Issued Timestamp</b>", label_style),
            Paragraph(str(data["issued_at"]), val_style),
            Paragraph("<b>Txn Reference</b>", label_style),
            Paragraph(str(data.get("transaction_reference") or "-"), val_style),
        ],
    ]
    meta_table = Table(meta_rows, colWidths=[34 * mm, 53 * mm, 36 * mm, 51 * mm])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), IVORY),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#D0D5DD")),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    elements.append(meta_table)
    elements.append(Spacer(1, 8 * mm))

    # Financial Breakdown Table
    fin_rows = [
        ["Description", "Amount"],
        ["Monthly Rent / Charge", _fmt_inr(data["rent_amount"])],
        ["Previous Balance Carried Forward", _fmt_inr(data["previous_balance"])],
        ["Amount Paid in This Transaction", _fmt_inr(data["amount_paid"])],
        ["Remaining Balance Due", _fmt_inr(data["remaining_balance"])],
    ]
    fin_table = Table(fin_rows, colWidths=[124 * mm, 50 * mm])
    fin_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), ROYAL_BLUE),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("BOX", (0, 0), (-1, -1), 0.75, ROYAL_NAVY),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D0D5DD")),
                ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor("#ECFDF3")),
                ("FONTNAME", (0, 3), (-1, 4), "Helvetica-Bold"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    elements.append(fin_table)
    elements.append(Spacer(1, 14 * mm))

    sig_rows = [
        [
            Paragraph("This is a system-generated verified receipt.", label_style),
            Paragraph("<b>Authorized Signatory</b><br/><br/>___________________________<br/>PG Management", val_style),
        ]
    ]
    sig_table = Table(sig_rows, colWidths=[104 * mm, 70 * mm])
    sig_table.setStyle(TableStyle([("ALIGN", (1, 0), (1, 0), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    elements.append(sig_table)

    doc.build(elements)
    return buf.getvalue()


def generate_deposit_settlement_pdf(data: Dict[str, Any]) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    styles = getSampleStyleSheet()
    elements: List[Any] = [
        Paragraph(f"<b>{data['pg_name']}</b> - Security Deposit Statement", styles["Heading2"]),
        Paragraph(f"Deposit Code: {data['deposit_code']} | Guest: {data['guest_name']} ({data['guest_code']})", styles["Normal"]),
        Spacer(1, 6 * mm),
    ]
    rows = [
        ["Particulars", "Amount"],
        ["Deposit Collected (" + str(data["collected_date"]) + ")", _fmt_inr(data["amount_collected"])],
        ["Less: Damage Charges", _fmt_inr(data["damage_charges"])],
        ["Less: Other Deductions", _fmt_inr(data["deductions_amount"])],
        ["Less: Outstanding Rent / Dues Adjusted", _fmt_inr(data["outstanding_dues_adjusted"])],
        ["Net Refunded / Payable", _fmt_inr(data["net_refund"])],
        ["Status", str(data["status"])],
    ]
    tbl = Table(rows, colWidths=[120 * mm, 54 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), ROYAL_NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("BOX", (0, 0), (-1, -1), 0.75, ROYAL_NAVY),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    elements.append(tbl)
    if data.get("settlement_notes"):
        elements.append(Spacer(1, 6 * mm))
        elements.append(Paragraph(f"Notes: {data['settlement_notes']}", styles["Normal"]))
    doc.build(elements)
    return buf.getvalue()


def generate_report_pdf(title: str, subtitle: str, headers: List[str], rows: List[List[Any]]) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=12 * mm, leftMargin=12 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    elements: List[Any] = [
        Paragraph(f"<b>{title}</b>", styles["Heading2"]),
        Paragraph(subtitle, styles["Normal"]),
        Spacer(1, 5 * mm),
    ]
    table_data = [headers] + [[str(c) if c is not None else "" for c in r] for r in rows]
    col_width = (186 * mm) / max(len(headers), 1)
    tbl = Table(table_data, colWidths=[col_width] * len(headers), repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), ROYAL_NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("BOX", (0, 0), (-1, -1), 0.6, ROYAL_NAVY),
                ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, IVORY]),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(tbl)
    doc.build(elements)
    return buf.getvalue()
