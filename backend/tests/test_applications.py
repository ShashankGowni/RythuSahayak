from tests.conftest import create_user, login, auth_headers


def _headers(client, email, password):
    r = login(client, email, password)
    assert r.status_code == 200, r.text
    return auth_headers(r.json()["access_token"])


def _create_app(client, headers, **overrides):
    payload = {
        "farmer_name": "Farmer",
        "village": "Village",
        "district": "District",
        "seed_type": "Paddy",
        "quantity": 5,
    }
    payload.update(overrides)
    r = client.post("/api/v1/applications", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_workflow_full_transitions(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    fo = create_user(db, "Field Officer", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    ao = create_user(db, "Agri Officer", "ao@test.com", "Pass123", role="AGRICULTURE_OFFICER")
    admin = create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")

    fh = _headers(client, "f@test.com", "Pass123")
    app = _create_app(client, fh)
    assert app["status"] == "SUBMITTED"
    app_id = app["id"]

    # Farmer cannot change status
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "VERIFIED"},
        headers=fh,
    )
    assert r.status_code == 403

    # Field Officer verifies SUBMITTED -> VERIFIED
    foh = _headers(client, "fo@test.com", "Pass123")
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "VERIFIED", "remarks": "Docs verified"},
        headers=foh,
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "VERIFIED"

    # Field Officer cannot approve (only VERIFIED->APPROVED is Agriculture Officer)
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "APPROVED"},
        headers=foh,
    )
    assert r.status_code == 403

    # Agriculture Officer approves VERIFIED -> APPROVED
    aoh = _headers(client, "ao@test.com", "Pass123")
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "APPROVED", "remarks": "Approved"},
        headers=aoh,
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "APPROVED"

    # Agriculture Officer cannot complete (Admin only)
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "COMPLETED"},
        headers=aoh,
    )
    assert r.status_code == 403

    # Admin completes APPROVED -> COMPLETED
    adh = _headers(client, "admin@test.com", "Admin123")
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "COMPLETED", "remarks": "Seeds distributed"},
        headers=adh,
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "COMPLETED"

    # Terminal: COMPLETED cannot transition further
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "VERIFIED"},
        headers=adh,
    )
    assert r.status_code == 400


def test_workflow_rejection_at_any_stage(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    fo = create_user(db, "Field Officer", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    fh = _headers(client, "f@test.com", "Pass123")
    foh = _headers(client, "fo@test.com", "Pass123")

    app = _create_app(client, fh)
    app_id = app["id"]

    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "REJECTED", "remarks": "Ineligible"},
        headers=foh,
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "REJECTED"

    # Rejected is terminal
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "VERIFIED"},
        headers=foh,
    )
    assert r.status_code == 400


def test_admin_can_reopen_rejected_application(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    fo = create_user(db, "Field Officer", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    admin = create_user(db, "Admin", "admin@test.com", "Admin123", role="ADMIN")
    fh = _headers(client, "f@test.com", "Pass123")
    foh = _headers(client, "fo@test.com", "Pass123")
    adh = _headers(client, "admin@test.com", "Admin123")

    app_id = _create_app(client, fh)["id"]
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "REJECTED", "remarks": "Ineligible"},
        headers=foh,
    )
    assert r.status_code == 200, r.text

    # Reopen requires a reason
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "SUBMITTED"},
        headers=adh,
    )
    assert r.status_code == 400

    # A field officer cannot reopen (only admin can act on REJECTED)
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "SUBMITTED", "remarks": "Trying to reopen"},
        headers=foh,
    )
    assert r.status_code == 403

    # Admin reopens with a reason
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "SUBMITTED", "remarks": "Appeal accepted; land record re-verified"},
        headers=adh,
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "SUBMITTED"

    # Everything is preserved in the history
    r = client.get(f"/api/v1/applications/{app_id}/history", headers=fh)
    statuses = [
        h["new_values"] for h in r.json() if h["action"] == "STATUS_CHANGE"
    ]
    assert any("REJECTED" in s for s in statuses)
    assert any("SUBMITTED" in s and "Appeal accepted" in s for s in statuses)


def test_invalid_transition(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    ao = create_user(db, "Agri Officer", "ao@test.com", "Pass123", role="AGRICULTURE_OFFICER")
    fh = _headers(client, "f@test.com", "Pass123")
    aoh = _headers(client, "ao@test.com", "Pass123")

    app = _create_app(client, fh)
    app_id = app["id"]

    # Agriculture Officer cannot jump SUBMITTED -> APPROVED
    r = client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "APPROVED"},
        headers=aoh,
    )
    assert r.status_code == 400


def test_application_list_pagination_and_filter(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    fh = _headers(client, "f@test.com", "Pass123")

    for i in range(3):
        _create_app(
            client,
            fh,
            district="North" if i < 2 else "South",
        )

    r = client.get("/api/v1/applications?skip=0&limit=2", headers=fh)
    assert r.status_code == 200
    assert len(r.json()) == 2

    r = client.get("/api/v1/applications?district=North", headers=fh)
    assert r.status_code == 200
    assert all(a["district"] == "North" for a in r.json())

    r = client.get("/api/v1/applications?status=SUBMITTED", headers=fh)
    assert r.status_code == 200
    assert all(a["status"] == "SUBMITTED" for a in r.json())


def test_update_application_only_submitted(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    fh = _headers(client, "f@test.com", "Pass123")

    app = _create_app(client, fh)
    app_id = app["id"]

    r = client.put(
        f"/api/v1/applications/{app_id}",
        json={"quantity": 10},
        headers=fh,
    )
    assert r.status_code == 200
    assert r.json()["quantity"] == 10

    # Move to VERIFIED then try update - should fail
    fo = create_user(db, "FO", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    foh = _headers(client, "fo@test.com", "Pass123")
    client.patch(
        f"/api/v1/applications/{app_id}/status",
        json={"status": "VERIFIED"},
        headers=foh,
    )
    r = client.put(
        f"/api/v1/applications/{app_id}",
        json={"quantity": 20},
        headers=fh,
    )
    assert r.status_code == 400
