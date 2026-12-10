from tests.conftest import login_with_csrf


def test_initial_admin_forced_password_change(client):
    data = login_with_csrf(client, "admin", "admin123")
    assert data["must_change_password"] is True
    assert data["role"] == "ADMIN"

    # Admin APIs must be blocked until default password is changed
    dash = client.get("/api/admin/dashboard")
    assert dash.status_code == 403
    assert dash.json()["detail"]["code"] == "PASSWORD_CHANGE_REQUIRED"

    # Change password
    chg = client.post(
        "/api/auth/change-password",
        json={"current_password": "admin123", "new_password": "RoyalAdmin@2026"},
    )
    assert chg.status_code == 200, chg.text
    client.headers.update({"X-CSRF-Token": client.cookies.get("csrf_token")})

    # Now admin dashboard is accessible
    dash_ok = client.get("/api/admin/dashboard")
    assert dash_ok.status_code == 200
    assert "kpis" in dash_ok.json()


def test_login_lockout_after_repeated_failures(client):
    for _ in range(5):
        r = client.post("/api/auth/login", json={"identifier": "admin", "password": "wrong"})
        assert r.status_code == 401

    locked = client.post("/api/auth/login", json={"identifier": "admin", "password": "admin123"})
    assert locked.status_code == 429


def test_csrf_protection_enforced_on_mutations(client):
    login_with_csrf(client, "admin", "admin123")
    # Remove CSRF header while keeping cookie
    client.headers.pop("X-CSRF-Token", None)
    resp = client.post(
        "/api/auth/change-password",
        json={"current_password": "admin123", "new_password": "RoyalAdmin@2026"},
    )
    assert resp.status_code == 403
