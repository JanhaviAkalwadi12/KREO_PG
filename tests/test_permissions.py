from tests.conftest import login_with_csrf
from tests.test_guests import _register_guest


def test_guest_data_isolation_strictly_enforced(client):
    g1 = _register_guest(client, "Guest One", "9876543210")
    g2 = _register_guest(client, "Guest Two", "9876543211")

    # Admin creates receipt for g1 and complaint check
    login_with_csrf(client, "admin", "admin123")
    client.post("/api/auth/change-password", json={"current_password": "admin123", "new_password": "RoyalAdmin@2026"})
    client.headers.update({"X-CSRF-Token": client.cookies.get("csrf_token")})

    client.post(
        "/api/payments",
        json={
            "guest_id": g1["guest_id"],
            "payment_type": "Advance",
            "amount": 5000,
            "payment_mode": "UPI",
            "reference_number": "REF-G1",
            "payment_date": "2026-12-01",
            "verify_immediately": True,
        },
    )
    g1_receipt_id = client.get("/api/receipts").json()[0]["id"]
    client.post("/api/auth/logout")

    # Guest 1 logs in and creates a complaint
    login_with_csrf(client, g1["guest_code"], "GuestPass@123")
    cmp1 = client.post(
        "/api/complaints",
        json={"title": "Wi-Fi Slow", "description": "Packet loss in evening", "category": "Wi-Fi", "priority": "High"},
    ).json()
    client.post("/api/auth/logout")

    # Guest 2 logs in: MUST NOT access Guest 1's receipt, PDF, or admin APIs
    login_with_csrf(client, g2["guest_code"], "GuestPass@123")
    assert client.get("/api/admin/dashboard").status_code == 403
    assert client.get("/api/guests").status_code == 403
    assert client.get(f"/api/receipts/{g1_receipt_id}").status_code == 403
    assert client.get(f"/api/receipts/{g1_receipt_id}/pdf").status_code == 403

    # Guest 2 sees only 0 receipts and 0 complaints
    assert client.get("/api/receipts").json() == []
    assert client.get("/api/complaints").json() == []

    # Guest 2 cannot comment on Guest 1's complaint
    c_comment = client.post(f"/api/complaints/{cmp1['id']}/comments", json={"comment_text": "Hijack"})
    assert c_comment.status_code == 403
