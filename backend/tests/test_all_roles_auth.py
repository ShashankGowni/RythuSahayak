"""Full email authentication flow for every role.

Registration always creates a FARMER (roles are never self-granted), so the
other roles are created the way the app creates them: by an admin. Every role
must then be able to log in, verify its email and reset its password.
"""

import pytest

from app.core.config import settings
from tests.conftest import create_user, login, auth_headers

ROLES = ["FARMER", "FIELD_OFFICER", "AGRICULTURE_OFFICER", "ADMIN"]


@pytest.mark.parametrize("role", ROLES)
def test_full_email_auth_flow_for_every_role(client, db, monkeypatch, role):
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    email = f"{role.lower()}@test.com"
    create_user(db, role.title(), email, "Pass123", role=role)

    # Login works for the role.
    r = login(client, email, "Pass123")
    assert r.status_code == 200, r.text
    headers = auth_headers(r.json()["access_token"])
    assert client.get("/api/v1/auth/me", headers=headers).json()["role"] == role

    # Email verification.
    r = client.post("/api/v1/auth/resend-verification", headers=headers)
    assert r.status_code == 200, r.text
    token = r.json()["dev_token"]
    assert client.post(
        "/api/v1/auth/verify-email", json={"token": token}
    ).status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).json()["email_verified"]

    # Forgot password -> reset -> old session and old password invalidated.
    r = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert r.status_code == 200, r.text
    reset_token = r.json()["dev_token"]
    assert client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "NewPass123"},
    ).status_code == 200

    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert login(client, email, "Pass123").status_code == 401
    assert login(client, email, "NewPass123").status_code == 200


def test_registration_always_creates_a_farmer(client, db):
    r = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Self Register",
            "email": "self@test.com",
            "password": "Pass1234",
            "role": "ADMIN",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["role"] == "FARMER"
