from tests.conftest import create_user, login, auth_headers


def test_register_farmer(client, db):
    r = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ramu",
            "email": "ramu@test.com",
            "password": "Ramu1234",
            "phone_number": "9876543210",
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["email"] == "ramu@test.com"
    assert data["role"] == "FARMER"
    assert data["is_active"] is True
    assert data["phone_number"] == "9876543210"


def test_register_duplicate_email(client, db):
    create_user(db, "Ramu", "ramu@test.com", "Ramu123")
    r = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ramu2",
            "email": "ramu@test.com",
            "password": "Ramu1234",
            "phone_number": "9876543210",
        },
    )
    assert r.status_code == 400


def test_register_weak_password(client, db):
    r = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ramu",
            "email": "ramu@test.com",
            "password": "weak",
            "phone_number": "9876543210",
        },
    )
    assert r.status_code == 422, r.text


def test_login_success(client, db):
    create_user(db, "Ramu", "ramu@test.com", "Ramu123")
    r = login(client, "ramu@test.com", "Ramu123")
    assert r.status_code == 200, r.text
    data = r.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


def test_login_wrong_password(client, db):
    create_user(db, "Ramu", "ramu@test.com", "Ramu123")
    r = login(client, "ramu@test.com", "WrongPass123")
    assert r.status_code == 401


def test_login_user_not_found(client, db):
    r = login(client, "none@test.com", "Password123")
    assert r.status_code == 401


def test_login_inactive_user(client, db):
    create_user(db, "Inactive", "inactive@test.com", "Pass123", is_active=False)
    r = login(client, "inactive@test.com", "Pass123")
    assert r.status_code == 400


def test_me_endpoint(client, db):
    user = create_user(db, "Ramu", "ramu@test.com", "Ramu123")
    r = login(client, "ramu@test.com", "Ramu123")
    token = r.json()["access_token"]
    r = client.get("/api/v1/auth/me", headers=auth_headers(token))
    assert r.status_code == 200
    assert r.json()["id"] == user.id


def test_me_endpoint_no_token(client):
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401


def test_refresh_token(client, db):
    create_user(db, "Ramu", "ramu@test.com", "Ramu123")
    r = login(client, "ramu@test.com", "Ramu123")
    refresh = r.json()["refresh_token"]
    r = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh}
    )
    assert r.status_code == 200, r.text
    assert "access_token" in r.json()


def test_refresh_token_invalid(client):
    r = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": "not-a-valid-token"}
    )
    assert r.status_code == 401
