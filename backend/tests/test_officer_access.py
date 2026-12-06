from app.core.config import settings
from models.user import User
from tests.conftest import create_user, login, auth_headers


def _headers(client, email, password="Ramu123"):
    r = login(client, email, password)
    assert r.status_code == 200, r.text
    return auth_headers(r.json()["access_token"])


def _verified(db, email, password="Ramu123", name="Ramu"):
    user = create_user(db, name, email, password)
    user.email_verified = True
    db.commit()
    db.refresh(user)
    return user


def _request(client, headers, role="FIELD_OFFICER"):
    return client.post(
        "/api/v1/auth/officer-access-request",
        json={
            "requested_role": role,
            "employee_id": "EMP-1234",
            "department": "Agriculture",
        },
        headers=headers,
    )


def test_normal_email_is_treated_as_farmer(client, db):
    """A normal (non-government) email cannot request officer access."""
    _verified(db, "ramu@gmail.com")
    headers = _headers(client, "ramu@gmail.com")
    r = _request(client, headers)
    assert r.status_code == 400
    assert "government email" in r.json()["detail"]

    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["role"] == "FARMER"
    assert me["officer_request_status"] == "NONE"


def test_gov_email_must_be_verified_first(client, db):
    create_user(db, "Ramu", "ramu@ap.gov.in", "Ramu123")
    headers = _headers(client, "ramu@ap.gov.in")
    r = _request(client, headers)
    assert r.status_code == 400
    assert "Verify your email" in r.json()["detail"]


def test_gov_email_request_goes_to_admin_for_approval(client, db):
    user = _verified(db, "ramu@ap.gov.in")
    headers = _headers(client, "ramu@ap.gov.in")

    r = _request(client, headers)
    assert r.status_code == 200, r.text

    # Role is NOT granted immediately.
    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["role"] == "FARMER"
    assert me["officer_request_status"] == "PENDING"

    admin = create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    ah = _headers(client, "admin@test.com", "Admin123")

    r = client.get("/api/v1/admin/role-requests", headers=ah)
    assert r.status_code == 200, r.text
    pending = r.json()
    assert len(pending) == 1
    assert pending[0]["user_id"] == user.id
    assert pending[0]["requested_role"] == "FIELD_OFFICER"

    r = client.post(
        f"/api/v1/admin/role-requests/{user.id}/approve", json={}, headers=ah
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "APPROVED"

    # The user must log in again; the new token carries the officer role.
    r = login(client, "ramu@ap.gov.in", "Ramu123")
    assert r.status_code == 200, r.text
    new_headers = auth_headers(r.json()["access_token"])
    me = client.get("/api/v1/auth/me", headers=new_headers).json()
    assert me["role"] == "FIELD_OFFICER"


def test_admin_can_reject_with_reason(client, db):
    user = _verified(db, "ramu@nic.in")
    headers = _headers(client, "ramu@nic.in")
    assert _request(client, headers).status_code == 200

    create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    ah = _headers(client, "admin@test.com", "Admin123")

    r = client.post(
        f"/api/v1/admin/role-requests/{user.id}/reject",
        json={"reason": "Employee ID not found in the roster"},
        headers=ah,
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "REJECTED"

    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["role"] == "FARMER"
    assert me["officer_request_status"] == "REJECTED"
    assert me["officer_request_note"] == "Employee ID not found in the roster"


def test_cannot_request_admin_role_and_non_admin_cannot_review(client, db):
    _verified(db, "ramu@gov.in")
    headers = _headers(client, "ramu@gov.in")

    r = _request(client, headers, role="ADMIN")
    assert r.status_code == 422

    r = client.get("/api/v1/admin/role-requests", headers=headers)
    assert r.status_code == 403
