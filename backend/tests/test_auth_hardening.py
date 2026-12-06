from app.core.config import settings
from app.core.rate_limit import rate_limiter
from models.user import User
from tests.conftest import create_user, login, auth_headers


def _headers(client, email, password):
    r = login(client, email, password)
    assert r.status_code == 200, r.text
    return auth_headers(r.json()["access_token"])


def test_email_verification_flow(client, db, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    create_user(db, "Ramu", "ramu@test.com", "Ramu123")
    headers = _headers(client, "ramu@test.com", "Ramu123")

    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["email_verified"] is False

    r = client.post("/api/v1/auth/resend-verification", headers=headers)
    assert r.status_code == 200, r.text
    token = r.json()["dev_token"]
    assert token

    r = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 200, r.text

    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["email_verified"] is True

    # Token cannot be reused
    r = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 400


def test_password_reset_flow_invalidates_old_tokens(client, db, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    create_user(db, "Ramu", "ramu@test.com", "Ramu123")
    old_headers = _headers(client, "ramu@test.com", "Ramu123")

    r = client.post(
        "/api/v1/auth/forgot-password", json={"email": "ramu@test.com"}
    )
    assert r.status_code == 200, r.text
    token = r.json()["dev_token"]
    assert token

    r = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "NewPass123"},
    )
    assert r.status_code == 200, r.text

    # Old access token is revoked by the token-version bump
    r = client.get("/api/v1/auth/me", headers=old_headers)
    assert r.status_code == 401

    assert login(client, "ramu@test.com", "Ramu123").status_code == 401
    assert login(client, "ramu@test.com", "NewPass123").status_code == 200


def test_forgot_password_unknown_email_is_generic(client):
    r = client.post(
        "/api/v1/auth/forgot-password", json={"email": "nobody@test.com"}
    )
    assert r.status_code == 200
    assert r.json()["dev_token"] is None


def test_phone_verification_flow(client, db, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    create_user(db, "Ramu", "ramu@test.com", "Ramu123")
    headers = _headers(client, "ramu@test.com", "Ramu123")

    r = client.put(
        "/api/v1/auth/me/phone",
        json={"phone_number": "+91 98765-43210"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    otp = r.json()["dev_otp"]
    assert otp and len(otp) == 6

    r = client.post(
        "/api/v1/auth/me/phone/verify", json={"otp": otp}, headers=headers
    )
    assert r.status_code == 200, r.text

    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["phone_number"] == "+919876543210"
    assert me["phone_verified"] is True

    # Wrong OTP is rejected
    r = client.put(
        "/api/v1/auth/me/phone",
        json={"phone_number": "+919876543211"},
        headers=headers,
    )
    assert r.status_code == 200
    fresh_otp = r.json()["dev_otp"]
    wrong_otp = "000000" if fresh_otp != "000000" else "111111"
    r = client.post(
        "/api/v1/auth/me/phone/verify", json={"otp": wrong_otp}, headers=headers
    )
    assert r.status_code == 400


def test_verification_works_for_every_role(client, db, monkeypatch):
    """The same email/phone verification flow applies to officers and admins."""
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    for email, role in (
        ("fo@test.com", "FIELD_OFFICER"),
        ("ao@test.com", "AGRICULTURE_OFFICER"),
        ("admin@test.com", "ADMIN"),
    ):
        create_user(db, role.title(), email, "Pass123", role=role)
        headers = _headers(client, email, "Pass123")

        # Email verification
        r = client.post("/api/v1/auth/resend-verification", headers=headers)
        assert r.status_code == 200, r.text
        token = r.json()["dev_token"]
        assert client.post(
            "/api/v1/auth/verify-email", json={"token": token}
        ).status_code == 200

        # Phone verification
        r = client.put(
            "/api/v1/auth/me/phone",
            json={"phone_number": "+919876500000"},
            headers=headers,
        )
        assert r.status_code == 200, r.text
        otp = r.json()["dev_otp"]
        assert client.post(
            "/api/v1/auth/me/phone/verify", json={"otp": otp}, headers=headers
        ).status_code == 200

        me = client.get("/api/v1/auth/me", headers=headers).json()
        assert me["role"] == role
        assert me["email_verified"] is True
        assert me["phone_verified"] is True


def test_login_lockout_after_repeated_failures(client, db):
    create_user(db, "Ramu", "ramu@test.com", "Ramu123")

    for _ in range(settings.MAX_LOGIN_ATTEMPTS):
        r = login(client, "ramu@test.com", "WrongPass123")
        assert r.status_code == 401

    user = db.query(User).filter_by(email="ramu@test.com").first()
    assert user.locked_until is not None

    # Clear the per-minute rate limit to reach the lockout check
    rate_limiter._store.clear()
    r = login(client, "ramu@test.com", "Ramu123")
    assert r.status_code == 423
