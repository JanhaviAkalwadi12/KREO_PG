from tests.conftest import login_with_csrf
from tests.test_guests import _register_guest


def test_payment_verification_and_pdf_receipt_generation(client):
    g1 = _register_guest(client, "Meera Iyer", "9876543222")

    login_with_csrf(client, "admin", "admin123")
    client.post("/api/auth/change-password", json={"current_password": "admin123", "new_password": "RoyalAdmin@2026"})
    client.headers.update({"X-CSRF-Token": client.cookies.get("csrf_token")})

    b = client.post("/api/rooms/buildings", json={"name": "Block B", "code": "BB", "gender_policy": "Women"}).json()
    fl = client.post("/api/rooms/floors", json={"building_id": b["id"], "floor_number": 1, "label": "1st"}).json()
    client.post(
        "/api/rooms",
        json={
            "building_id": b["id"],
            "floor_id": fl["id"],
            "room_number": "201",
            "room_type": "Single",
            "capacity": 1,
            "base_rent": 10000,
        },
    )
    bed_id = client.get("/api/rooms").json()[0]["beds"][0]["id"]
    client.post("/api/rooms/allocate", json={"guest_id": g1["guest_id"], "bed_id": bed_id, "start_date": "2026-12-01"})

    client.post("/api/rent/invoices/generate", json={"billing_month": "2026-12"})
    inv = client.get("/api/rent/invoices").json()[0]

    # Partial payment verified immediately
    pay = client.post(
        "/api/payments",
        json={
            "guest_id": g1["guest_id"],
            "invoice_id": inv["id"],
            "payment_type": "Rent",
            "amount": 6000,
            "payment_mode": "UPI",
            "reference_number": "UPI12345678",
            "payment_date": "2026-12-03",
            "verify_immediately": True,
        },
    )
    assert pay.status_code == 201, pay.text

    updated_inv = client.get("/api/rent/invoices").json()[0]
    assert updated_inv["status"] == "Partial"
    assert updated_inv["balance_due"] == 4000.0

    receipts = client.get("/api/receipts").json()
    assert len(receipts) == 1
    rcp_id = receipts[0]["id"]

    pdf_resp = client.get(f"/api/receipts/{rcp_id}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")
