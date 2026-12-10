from tests.conftest import login_with_csrf
from tests.test_guests import _register_guest


def test_invoice_generation_and_reminder_deduplication(client):
    g1 = _register_guest(client, "Rohan Verma", "9876543219")

    login_with_csrf(client, "admin", "admin123")
    client.post("/api/auth/change-password", json={"current_password": "admin123", "new_password": "RoyalAdmin@2026"})
    client.headers.update({"X-CSRF-Token": client.cookies.get("csrf_token")})

    b = client.post("/api/rooms/buildings", json={"name": "Wing A", "code": "WA", "gender_policy": "Co-Living"}).json()
    fl = client.post("/api/rooms/floors", json={"building_id": b["id"], "floor_number": 1, "label": "1st"}).json()
    client.post(
        "/api/rooms",
        json={
            "building_id": b["id"],
            "floor_id": fl["id"],
            "room_number": "102",
            "room_type": "Double",
            "capacity": 2,
            "base_rent": 9500,
        },
    )
    bed_id = client.get("/api/rooms").json()[0]["beds"][0]["id"]
    client.post("/api/rooms/allocate", json={"guest_id": g1["guest_id"], "bed_id": bed_id, "start_date": "2026-12-01"})

    gen1 = client.post("/api/rent/invoices/generate", json={"billing_month": "2026-12", "utility_charges": 500})
    assert gen1.status_code == 200
    assert gen1.json()["created_count"] == 1

    # Duplicate invoice generation must skip
    gen2 = client.post("/api/rent/invoices/generate", json={"billing_month": "2026-12", "utility_charges": 500})
    assert gen2.status_code == 200
    assert gen2.json()["created_count"] == 0
    assert gen2.json()["skipped_count"] == 1

    # Run reminders twice; second run must not duplicate dispatches
    r1 = client.post("/api/rent/reminders/run").json()
    r2 = client.post("/api/rent/reminders/run").json()
    assert r2["reminders_sent"] == 0
