from tests.conftest import create_user, login, auth_headers


def _headers(client, email, password):
    r = login(client, email, password)
    assert r.status_code == 200, r.text
    return auth_headers(r.json()["access_token"])


def test_security_headers(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"


def test_idor_cross_user_application(client, db):
    f1 = create_user(db, "F1", "f1@test.com", "Pass123")
    f2 = create_user(db, "F2", "f2@test.com", "Pass123")
    h1 = _headers(client, "f1@test.com", "Pass123")

    r = client.post(
        "/api/v1/applications",
        json={
            "farmer_name": "F1", "village": "V", "district": "D",
            "seed_type": "Paddy", "quantity": 1,
        },
        headers=h1,
    )
    app_id = r.json()["id"]

    h2 = _headers(client, "f2@test.com", "Pass123")
    for method, body in (("get", None), ("put", {"quantity": 999}), ("delete", None)):
        kwargs = {"headers": h2}
        if body is not None:
            kwargs["json"] = body
        r = getattr(client, method)(
            f"/api/v1/applications/{app_id}",
            **kwargs,
        )
        assert r.status_code == 403, f"{method} {r.status_code}"


def test_sql_injection_filter(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    headers = _headers(client, "f@test.com", "Pass123")
    # SQLi attempt in district filter should not break or leak data
    r = client.get(
        "/api/v1/applications?district=' OR '1'='1",
        headers=headers,
    )
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_rate_limiting_register(client, db):
    statuses = []
    for i in range(12):
        r = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": f"User {i}",
                "email": f"ratelimit{i}@test.com",
                "password": "Pass1234",
                "phone_number": f"98765{i:05d}",
            },
        )
        statuses.append(r.status_code)
    # Limit is 10 requests/minute per IP+path
    assert statuses[:10] == [201] * 10
    assert all(s == 429 for s in statuses[10:])


def test_password_complexity_enforced(client, db):
    r = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "NoDigit",
            "email": "nodigit@test.com",
            "password": "onlyletters",
        },
    )
    assert r.status_code == 422, r.text

    r = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "NoLetter",
            "email": "noletter@test.com",
            "password": "12345678",
        },
    )
    assert r.status_code == 422, r.text


def test_refresh_token_must_be_refresh_type(client, db):
    create_user(db, "Farmer", "f@test.com", "Pass123")
    r = login(client, "f@test.com", "Pass123")
    access = r.json()["access_token"]
    # Use access token as refresh token -> should be rejected
    r = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": access}
    )
    assert r.status_code == 401
