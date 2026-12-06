import io
from datetime import datetime, timedelta, timezone

from models.application import Application
from tests.conftest import create_user, login, auth_headers


def _headers(client, email, password):
    r = login(client, email, password)
    assert r.status_code == 200, r.text
    return auth_headers(r.json()["access_token"])


def _make_app(client, headers):
    r = client.post(
        "/api/v1/applications",
        json={
            "farmer_name": "Farmer",
            "village": "V",
            "district": "D",
            "seed_type": "Paddy",
            "quantity": 1,
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_return_requires_reason_and_resubmit_keeps_history(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    fo = create_user(db, "FO", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    fh = _headers(client, "f@test.com", "Pass123")
    foh = _headers(client, "fo@test.com", "Pass123")
    app_id = _make_app(client, fh)

    # Return without a reason is rejected
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "RETURNED"},
        headers=foh,
    )
    assert r.status_code == 400

    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "RETURNED", "return_reason": "Land record unreadable"},
        headers=foh,
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "RETURNED"
    assert r.json()["return_reason"] == "Land record unreadable"

    # Farmer resubmits
    r = client.post(f"/api/v1/applications/{app_id}/resubmit", headers=fh)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "SUBMITTED"

    # History keeps both events and shows actor names
    r = client.get(f"/api/v1/applications/{app_id}/history", headers=fh)
    assert r.status_code == 200
    history = r.json()
    actions = [h["action"] for h in history]
    assert "STATUS_CHANGE" in actions
    assert "RESUBMIT" in actions
    assert all(h["user_name"] for h in history)


def test_document_upload_appears_in_application_history(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    headers = _headers(client, "f@test.com", "Pass123")
    app_id = _make_app(client, headers)

    r = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(app_id), "document_type": "Land Record"},
        files={"file": ("doc.pdf", io.BytesIO(b"%PDF-1.4 fake pdf content"), "application/pdf")},
        headers=headers,
    )
    assert r.status_code == 201, r.text

    r = client.get(f"/api/v1/applications/{app_id}/history", headers=headers)
    assert r.status_code == 200
    actions = [h["action"] for h in r.json()]
    assert "DOCUMENT_UPLOAD" in actions


def test_dashboard_prioritises_action_for_each_role(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    create_user(db, "FO", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    create_user(db, "AO", "ao@test.com", "Pass123", role="AGRICULTURE_OFFICER")
    create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")

    now = datetime.now(timezone.utc)
    statuses = ["SUBMITTED", "VERIFIED", "APPROVED", "RETURNED"]
    for i, status in enumerate(statuses):
        db.add(
            Application(
                farmer_id=farmer.id,
                farmer_name="Farmer",
                village="V",
                district="D",
                seed_type="Paddy",
                quantity=1,
                status=status,
                created_at=now - timedelta(days=i),
                updated_at=now - timedelta(days=i),
            )
        )
    db.commit()

    expected_first = {
        "f@test.com": ("Pass123", "RETURNED"),
        "fo@test.com": ("Pass123", "SUBMITTED"),
        "ao@test.com": ("Pass123", "VERIFIED"),
        "admin@test.com": ("Admin123", "APPROVED"),
    }
    for email, (password, expected) in expected_first.items():
        headers = _headers(client, email, password)
        r = client.get("/api/v1/dashboard", headers=headers)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["priority_applications"][0]["status"] == expected, email
        assert data["priority_applications"][0]["needs_my_action"] is True


def test_admin_cannot_lock_themselves_out(client, db):
    admin = create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    headers = _headers(client, "admin@test.com", "Admin123")

    r = client.patch(f"/api/v1/users/{admin.id}/deactivate", headers=headers)
    assert r.status_code == 400

    r = client.patch(
        f"/api/v1/users/{admin.id}", json={"role": "FARMER"}, headers=headers
    )
    assert r.status_code == 400


def test_admin_password_change_is_hashed_and_usable(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    headers = _headers(client, "admin@test.com", "Admin123")

    r = client.patch(
        f"/api/v1/users/{farmer.id}",
        json={"password": "NewPass123"},
        headers=headers,
    )
    assert r.status_code == 200, r.text

    r = login(client, "f@test.com", "NewPass123")
    assert r.status_code == 200, r.text
