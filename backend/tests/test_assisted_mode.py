from tests.conftest import create_user, login, auth_headers


def _headers(client, email, password):
    r = login(client, email, password)
    assert r.status_code == 200, r.text
    return auth_headers(r.json()["access_token"])


def _payload(**overrides):
    data = {
        "farmer_name": "Farmer",
        "village": "V",
        "district": "D",
        "seed_type": "Paddy",
        "quantity": 5,
    }
    data.update(overrides)
    return data


def test_officer_creates_application_for_farmer(client, db):
    farmer = create_user(db, "Ravi Kumar", "farmer@test.com", "Pass123")
    create_user(db, "FO", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    foh = _headers(client, "fo@test.com", "Pass123")

    r = client.post(
        "/api/v1/applications",
        json=_payload(farmer_name="Ravi Kumar", farmer_id=farmer.id),
        headers=foh,
    )
    assert r.status_code == 201, r.text
    app_data = r.json()
    assert app_data["farmer_id"] == farmer.id
    assert app_data["status"] == "SUBMITTED"

    # The farmer sees it in their own list.
    fh = _headers(client, "farmer@test.com", "Pass123")
    r = client.get("/api/v1/applications", headers=fh)
    assert [a["id"] for a in r.json()] == [app_data["id"]]


def test_officer_creates_farmer_account_without_a_picker(client, db):
    from models.user import User

    create_user(db, "FO", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    foh = _headers(client, "fo@test.com", "Pass123")

    r = client.post(
        "/api/v1/applications",
        json=_payload(farmer_name="Ravi Kumar", farmer_phone="+91 98765-43210"),
        headers=foh,
    )
    assert r.status_code == 201, r.text
    farmer_id = r.json()["farmer_id"]

    farmer = db.query(User).filter(User.id == farmer_id).first()
    assert farmer.role == "FARMER"
    assert farmer.full_name == "Ravi Kumar"
    assert farmer.phone_number == "+919876543210"

    # A second application with the same phone reuses the same farmer account.
    r = client.post(
        "/api/v1/applications",
        json=_payload(farmer_name="Ravi Kumar", farmer_phone="+919876543210"),
        headers=foh,
    )
    assert r.status_code == 201, r.text
    assert r.json()["farmer_id"] == farmer_id
    assert db.query(User).filter(User.phone_number == "+919876543210").count() == 1


def test_only_field_officer_creates_on_behalf(client, db):
    create_user(db, "AO", "ao@test.com", "Pass123", role="AGRICULTURE_OFFICER")
    create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")

    for email, password in (("ao@test.com", "Pass123"), ("admin@test.com", "Admin123")):
        headers = _headers(client, email, password)
        r = client.post(
            "/api/v1/applications",
            json=_payload(farmer_name="Walk-in Farmer", farmer_phone="9000000009"),
            headers=headers,
        )
        assert r.status_code == 403, (email, r.text)
        assert "field officer" in r.json()["detail"].lower()


def test_officer_cannot_create_for_non_farmer(client, db):
    other = create_user(db, "AO", "ao@test.com", "Pass123", role="AGRICULTURE_OFFICER")
    create_user(db, "FO", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    foh = _headers(client, "fo@test.com", "Pass123")
    r = client.post(
        "/api/v1/applications", json=_payload(farmer_id=other.id), headers=foh
    )
    assert r.status_code == 400


def test_farmer_cannot_create_for_another_farmer(client, db):
    create_user(db, "F1", "f1@test.com", "Pass123")
    other = create_user(db, "F2", "f2@test.com", "Pass123")
    h1 = _headers(client, "f1@test.com", "Pass123")
    r = client.post(
        "/api/v1/applications", json=_payload(farmer_id=other.id), headers=h1
    )
    assert r.status_code == 201, r.text
    assert r.json()["farmer_id"] != other.id


def test_officer_edits_farmer_application(client, db):
    farmer = create_user(db, "Farmer", "farmer@test.com", "Pass123")
    create_user(db, "FO", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    fh = _headers(client, "farmer@test.com", "Pass123")
    foh = _headers(client, "fo@test.com", "Pass123")

    r = client.post("/api/v1/applications", json=_payload(), headers=fh)
    app_id = r.json()["id"]

    r = client.put(
        f"/api/v1/applications/{app_id}",
        json={"village": "Corrected Village"},
        headers=foh,
    )
    assert r.status_code == 200, r.text
    assert r.json()["village"] == "Corrected Village"

    # The change is attributed to the officer in the history.
    r = client.get(f"/api/v1/applications/{app_id}/history", headers=fh)
    updates = [h for h in r.json() if h["action"] == "UPDATE"]
    assert updates and updates[-1]["user_name"] == "FO"


def test_officers_can_list_farmers_but_farmers_cannot(client, db):
    create_user(db, "Farmer", "farmer@test.com", "Pass123")
    create_user(db, "FO", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    foh = _headers(client, "fo@test.com", "Pass123")
    fh = _headers(client, "farmer@test.com", "Pass123")

    r = client.get("/api/v1/applications/farmers", headers=foh)
    assert r.status_code == 200, r.text
    assert any(u["email"] == "farmer@test.com" for u in r.json())

    r = client.get("/api/v1/applications/farmers", headers=fh)
    assert r.status_code == 403
