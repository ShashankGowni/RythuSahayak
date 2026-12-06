import io

from app.core.config import settings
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


def _pdf(name="doc.pdf"):
    return (name, io.BytesIO(b"%PDF-1.4 fake pdf content"), "application/pdf")


def test_registration_with_phone_and_public_otp(client, db, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    r = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ramu",
            "email": "ramu@test.com",
            "password": "Ramu1234",
            "phone_number": "+91 98765-43210",
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["email"] == "ramu@test.com"
    assert data["role"] == "FARMER"
    assert data["phone_number"] == "+919876543210"
    assert data["phone_verified"] is False
    otp = data["dev_otp"]
    assert otp and len(otp) == 6

    r = client.post(
        "/api/v1/auth/verify-phone", json={"email": "ramu@test.com", "otp": otp}
    )
    assert r.status_code == 200, r.text

    headers = _headers(client, "ramu@test.com", "Ramu1234")
    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["phone_verified"] is True


def test_registration_without_phone_is_rejected(client, db):
    r = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Ramu", "email": "ramu2@test.com", "password": "Ramu1234"},
    )
    assert r.status_code == 422, r.text


def test_invalid_phone_rejected_on_registration(client, db):
    r = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ramu",
            "email": "ramu3@test.com",
            "password": "Ramu1234",
            "phone_number": "123",
        },
    )
    assert r.status_code == 422


def test_field_officer_can_upload_on_behalf_of_farmer(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    create_user(db, "FO", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    fh = _headers(client, "f@test.com", "Pass123")
    foh = _headers(client, "fo@test.com", "Pass123")
    app_id = _make_app(client, fh)

    r = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(app_id), "document_type": "Land Record"},
        files={"file": _pdf()},
        headers=foh,
    )
    assert r.status_code == 201, r.text

    # The upload is visible in the application history, attributed to the officer.
    r = client.get(f"/api/v1/applications/{app_id}/history", headers=fh)
    entries = [h for h in r.json() if h["action"] == "DOCUMENT_UPLOAD"]
    assert entries
    assert entries[-1]["user_name"] == "FO"


def test_only_field_officer_can_upload_on_behalf(client, db):
    create_user(db, "Farmer", "f@test.com", "Pass123")
    create_user(db, "AO", "ao@test.com", "Pass123", role="AGRICULTURE_OFFICER")
    create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    fh = _headers(client, "f@test.com", "Pass123")
    app_id = _make_app(client, fh)

    for email, password in (("ao@test.com", "Pass123"), ("admin@test.com", "Admin123")):
        headers = _headers(client, email, password)
        r = client.post(
            "/api/v1/documents/upload",
            data={"application_id": str(app_id), "document_type": "ID"},
            files={"file": _pdf()},
            headers=headers,
        )
        assert r.status_code == 403, (email, r.text)
        assert "field officer" in r.json()["detail"].lower()


def test_farmer_still_cannot_upload_for_another_farmer(client, db):
    create_user(db, "F1", "f1@test.com", "Pass123")
    create_user(db, "F2", "f2@test.com", "Pass123")
    h1 = _headers(client, "f1@test.com", "Pass123")
    h2 = _headers(client, "f2@test.com", "Pass123")
    app_id = _make_app(client, h1)

    r = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(app_id), "document_type": "ID"},
        files={"file": _pdf()},
        headers=h2,
    )
    assert r.status_code == 403
