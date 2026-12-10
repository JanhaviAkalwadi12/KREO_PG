from tests.conftest import login_with_csrf
from tests.test_guests import _register_guest


def test_reports_exports_and_accounting_isolation(client):
    g1 = _register_guest(client, "Kavya Rao", "9876543255")

    login_with_csrf(client, "admin", "admin123")
    client.post("/api/auth/change-password", json={"current_password": "admin123", "new_password": "RoyalAdmin@2026"})
    client.headers.update({"X-CSRF-Token": client.cookies.get("csrf_token")})

    # Record security deposit (liability, not operating revenue)
    dep = client.post(
        "/api/payments/deposits",
        json={
            "guest_id": g1["guest_id"],
            "amount_collected": 15000,
            "collected_date": "2026-12-01",
            "payment_mode": "UPI",
            "payment_reference": "DEP-001",
        },
    )
    assert dep.status_code == 201
    dep_id = dep.json()["id"]

    # Record operating expense
    exp = client.post(
        "/api/expenses",
        json={
            "category": "Electricity",
            "title": "December Power Bill",
            "amount": 4500,
            "expense_date": "2026-12-02",
            "payment_mode": "UPI",
        },
    )
    assert exp.status_code == 201

    acc = client.get("/api/expenses/accounting/summary").json()
    assert acc["operating_income"] == 0.0
    assert acc["total_expenses"] == 4500.0
    assert acc["refundable_security_deposits_held"] == 15000.0

    # Export reports in CSV, XLSX, PDF
    for fmt, prefix in [("csv", b"Line Item"), ("xlsx", b"PK"), ("pdf", b"%PDF")]:
        r = client.get(f"/api/reports/export?report_type=profit_and_loss&fmt={fmt}")
        assert r.status_code == 200
        assert r.content.startswith(prefix)

    # Deposit PDF download
    dpdf = client.get(f"/api/payments/deposits/{dep_id}/pdf")
    assert dpdf.status_code == 200
    assert dpdf.content.startswith(b"%PDF")


def test_private_document_upload_and_guest_isolation(client):
    g1 = _register_guest(client, "Doc Guest 1", "9876543261")
    g2 = _register_guest(client, "Doc Guest 2", "9876543262")

    login_with_csrf(client, g1["guest_code"], "GuestPass@123")
    # Upload valid minimal PDF
    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
    up = client.post(
        "/api/documents/upload",
        data={"document_type": "ID Proof"},
        files={"file": ("aadhaar.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()["id"]
    assert client.get(f"/api/documents/{doc_id}/download").status_code == 200
    client.post("/api/auth/logout")

    # Guest 2 must get 403 when trying to download Guest 1's document
    login_with_csrf(client, g2["guest_code"], "GuestPass@123")
    assert client.get(f"/api/documents/{doc_id}/download").status_code == 403
