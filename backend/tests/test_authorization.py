from tests.conftest import create_user, login, auth_headers


def _app_headers(client, email, password, role="FARMER"):
    r = login(client, email, password)
    assert r.status_code == 200, r.text
    return auth_headers(r.json()["access_token"])


def test_farmer_cannot_access_other_farmer_application(client, db):
    farmer1 = create_user(db, "Farmer One", "f1@test.com", "Pass123")
    farmer2 = create_user(db, "Farmer Two", "f2@test.com", "Pass123")

    headers1 = _app_headers(client, "f1@test.com", "Pass123")

    r = client.post(
        "/api/v1/applications",
        json={
            "farmer_name": "Farmer One",
            "village": "Village A",
            "district": "District X",
            "seed_type": "Paddy",
            "quantity": 5,
        },
        headers=headers1,
    )
    assert r.status_code == 201
    app_id = r.json()["id"]

    headers2 = _app_headers(client, "f2@test.com", "Pass123")
    r = client.get(f"/api/v1/applications/{app_id}", headers=headers2)
    assert r.status_code == 403, r.text


def test_farmer_can_access_own_application(client, db):
    farmer = create_user(db, "Farmer One", "f1@test.com", "Pass123")
    headers = _app_headers(client, "f1@test.com", "Pass123")

    r = client.post(
        "/api/v1/applications",
        json={
            "farmer_name": "Farmer One",
            "village": "Village A",
            "district": "District X",
            "seed_type": "Paddy",
            "quantity": 5,
        },
        headers=headers,
    )
    app_id = r.json()["id"]
    r = client.get(f"/api/v1/applications/{app_id}", headers=headers)
    assert r.status_code == 200
    assert r.json()["id"] == app_id


def test_unauthenticated_access_blocked(client):
    r = client.get("/api/v1/applications")
    assert r.status_code == 401

    r = client.post(
        "/api/v1/applications",
        json={
            "farmer_name": "X",
            "village": "V",
            "district": "D",
            "seed_type": "Paddy",
            "quantity": 1,
        },
    )
    assert r.status_code == 401


def test_field_officer_can_verify_submitted(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    officer = create_user(
        db, "Officer", "officer@test.com", "Pass123", role="FIELD_OFFICER"
    )
    headers = _app_headers(client, "officer@test.com", "Pass123")

    r = client.post(
        "/api/v1/applications",
        json={
            "farmer_name": "Farmer",
            "village": "V",
            "district": "D",
            "seed_type": "Paddy",
            "quantity": 1,
        },
        headers=_app_headers(client, "f@test.com", "Pass123"),
    )
    app_id = r.json()["id"]

    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "VERIFIED", "remarks": "Looks good"},
        headers=headers,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "VERIFIED"


def test_agriculture_officer_cannot_verify(client, db):
    agri = create_user(db, "Agri", "agri@test.com", "Pass123", role="AGRICULTURE_OFFICER")
    headers = _app_headers(client, "agri@test.com", "Pass123")

    r = client.post(
        "/api/v1/applications",
        json={
            "farmer_name": "F",
            "village": "V",
            "district": "D",
            "seed_type": "Paddy",
            "quantity": 1,
        },
        headers=_app_headers(client, "f@test.com", "Pass123") if False else headers,
    )

    # Create app as farmer via direct db to avoid farmer auth complexity
    from models.application import Application
    app = Application(
        farmer_id=1, farmer_name="F", village="V", district="D",
        seed_type="Paddy", quantity=1, status="SUBMITTED",
    )
    db.add(app)
    db.commit()
    db.refresh(app)

    r = client.patch(
        f"/api/v1/applications/{app.id}/status",
        json={"status": "VERIFIED", "remarks": "x"},
        headers=headers,
    )
    assert r.status_code == 403, r.text


def test_admin_can_access_any_application(client, db):
    admin = create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")

    from models.application import Application
    app = Application(
        farmer_id=farmer.id, farmer_name="Farmer", village="V", district="D",
        seed_type="Paddy", quantity=1, status="SUBMITTED",
    )
    db.add(app)
    db.commit()
    db.refresh(app)

    headers = _app_headers(client, "admin@test.com", "Admin123")
    r = client.get(f"/api/v1/applications/{app.id}", headers=headers)
    assert r.status_code == 200


def test_role_escalation_register_ignored(client, db):
    r = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Evil",
            "email": "evil@test.com",
            "password": "Evil1234",
            "phone_number": "9876543210",
            "role": "ADMIN",
        },
    )
    assert r.status_code == 201
    assert r.json()["role"] == "FARMER"
