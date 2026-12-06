from tests.conftest import create_user, login, auth_headers


def _headers(client, email, password, role="ADMIN"):
    r = login(client, email, password)
    assert r.status_code == 200, r.text
    return auth_headers(r.json()["access_token"])


def test_admin_list_users(client, db):
    admin = create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    create_user(db, "Farmer", "f@test.com", "Pass123", role="FARMER")
    headers = _headers(client, "admin@test.com", "Admin123")

    r = client.get("/api/v1/users", headers=headers)
    assert r.status_code == 200, r.text
    assert len(r.json()) >= 2


def test_admin_change_role(client, db):
    admin = create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    user = create_user(db, "Farmer", "f@test.com", "Pass123", role="FARMER")
    headers = _headers(client, "admin@test.com", "Admin123")

    r = client.patch(
        f"/api/v1/users/{user.id}",
        json={"role": "FIELD_OFFICER"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "FIELD_OFFICER"


def test_admin_deactivate_user(client, db):
    admin = create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    user = create_user(db, "Farmer", "f@test.com", "Pass123", role="FARMER")
    headers = _headers(client, "admin@test.com", "Admin123")

    r = client.patch(f"/api/v1/users/{user.id}/deactivate", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["is_active"] is False


def test_admin_reactivates_user(client, db):
    admin = create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    user = create_user(db, "Farmer", "f@test.com", "Pass123", role="FARMER")
    headers = _headers(client, "admin@test.com", "Admin123")

    r = client.patch(f"/api/v1/users/{user.id}/deactivate", headers=headers)
    assert r.status_code == 200
    assert login(client, "f@test.com", "Pass123").status_code == 400

    r = client.patch(
        f"/api/v1/users/{user.id}", json={"is_active": True}, headers=headers
    )
    assert r.status_code == 200, r.text
    assert r.json()["is_active"] is True
    assert login(client, "f@test.com", "Pass123").status_code == 200


def test_non_admin_cannot_manage_users(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123", role="FARMER")
    headers = _headers(client, "f@test.com", "Pass123")

    r = client.get("/api/v1/users", headers=headers)
    assert r.status_code == 403, r.text


def test_admin_list_all_applications(client, db):
    admin = create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    headers = _headers(client, "admin@test.com", "Admin123")

    r = client.get("/api/v1/admin/applications", headers=headers)
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), list)


def test_admin_audit_logs(client, db):
    admin = create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    headers = _headers(client, "admin@test.com", "Admin123")

    r = client.get("/api/v1/admin/audit-logs", headers=headers)
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), list)
