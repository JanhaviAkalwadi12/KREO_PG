from tests.conftest import login_with_csrf


def _register_guest(client, name="Aarav Sharma", mobile="+91 9876543210"):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "mobile": mobile,
            "email": "aarav@example.com",
            "password": "GuestPass@123",
            "confirm_password": "GuestPass@123",
            "gender": "Male",
            "permanent_address": "12 MG Road, Pune",
            "emergency_contact": "9876500001",
            "parent_guardian_contact": "9876500002",
            "organization_name": "TechCorp",
            "preferred_room_type": "Double Sharing",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_guest_registration_unique_id_and_approval(client):
    g1 = _register_guest(client, "Aarav Sharma", "9876543210")
    g2 = _register_guest(client, "Diya Nair", "9876543211")
    assert g1["guest_code"] == "PG0001"
    assert g2["guest_code"] == "PG0002"
    assert g1["status"] == "Registration Pending"

    # Admin login & change password
    login_with_csrf(client, "admin", "admin123")
    client.post("/api/auth/change-password", json={"current_password": "admin123", "new_password": "RoyalAdmin@2026"})
    client.headers.update({"X-CSRF-Token": client.cookies.get("csrf_token")})

    # Approve registration
    rev = client.post(
        f"/api/guests/{g1['guest_id']}/review-registration",
        json={"status": "Approved", "remarks": "ID verified"},
    )
    assert rev.status_code == 200
    assert rev.json()["guest"]["status"] == "Approved"

    # Full 9-tab profile
    prof = client.get(f"/api/guests/{g1['guest_id']}/full-profile")
    assert prof.status_code == 200
    assert prof.json()["personal"]["guest_code"] == "PG0001"


def test_room_capacity_and_double_booking_prevented(client):
    g1 = _register_guest(client, "Guest One", "9876543210")
    g2 = _register_guest(client, "Guest Two", "9876543211")

    login_with_csrf(client, "admin", "admin123")
    client.post("/api/auth/change-password", json={"current_password": "admin123", "new_password": "RoyalAdmin@2026"})
    client.headers.update({"X-CSRF-Token": client.cookies.get("csrf_token")})

    b = client.post("/api/rooms/buildings", json={"name": "Royal Tower", "code": "RT", "gender_policy": "Co-Living"}).json()
    fl = client.post("/api/rooms/floors", json={"building_id": b["id"], "floor_number": 1, "label": "First Floor"}).json()
    rm = client.post(
        "/api/rooms",
        json={
            "building_id": b["id"],
            "floor_id": fl["id"],
            "room_number": "101",
            "room_type": "Single",
            "capacity": 1,
            "is_ac": True,
            "bathroom_type": "Attached",
            "base_rent": 12000,
            "auto_create_beds": True,
        },
    ).json()

    rooms = client.get("/api/rooms").json()
    bed_id = rooms[0]["beds"][0]["id"]

    # First allocation succeeds
    a1 = client.post("/api/rooms/allocate", json={"guest_id": g1["guest_id"], "bed_id": bed_id, "start_date": "2026-12-01"})
    assert a1.status_code == 200

    # Double-booking same bed fails with 409
    a2 = client.post("/api/rooms/allocate", json={"guest_id": g2["guest_id"], "bed_id": bed_id, "start_date": "2026-12-01"})
    assert a2.status_code == 409

    # Adding another bed beyond capacity 1 fails
    b2 = client.post("/api/rooms/beds", json={"room_id": rm["id"], "bed_label": "B", "monthly_rent": 12000})
    assert b2.status_code == 400
