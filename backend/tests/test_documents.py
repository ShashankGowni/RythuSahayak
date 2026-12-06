import io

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
    assert r.status_code == 201
    return r.json()["id"]


def _make_pdf_file(name="doc.pdf"):
    return (name, io.BytesIO(b"%PDF-1.4 fake pdf content"), "application/pdf")


def test_upload_valid_pdf(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    headers = _headers(client, "f@test.com", "Pass123")
    app_id = _make_app(client, headers)

    r = client.post(
        "/api/v1/documents/upload",
        data={
            "application_id": str(app_id),
            "document_type": "Land Record",
            "description": "Proof of land",
        },
        files={"file": _make_pdf_file()},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["document_type"] == "Land Record"
    assert data["original_filename"] == "doc.pdf"
    assert data["ai_status"] is not None


def test_upload_invalid_extension(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    headers = _headers(client, "f@test.com", "Pass123")
    app_id = _make_app(client, headers)

    r = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(app_id), "document_type": "ID"},
        files={"file": ("malware.exe", io.BytesIO(b"MZ fake exe"), "application/octet-stream")},
        headers=headers,
    )
    assert r.status_code == 400


def test_upload_renamed_exe_with_pdf_extension(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    headers = _headers(client, "f@test.com", "Pass123")
    app_id = _make_app(client, headers)

    r = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(app_id), "document_type": "ID"},
        files={"file": ("doc.pdf", io.BytesIO(b"MZ fake executable"), "application/pdf")},
        headers=headers,
    )
    assert r.status_code == 400, r.text


def test_upload_oversized(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    headers = _headers(client, "f@test.com", "Pass123")
    app_id = _make_app(client, headers)

    big = b"%PDF-1.4 " + b"\x00" * (11 * 1024 * 1024)
    r = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(app_id), "document_type": "ID"},
        files={"file": ("big.pdf", io.BytesIO(big), "application/pdf")},
        headers=headers,
    )
    assert r.status_code == 413


def test_cross_user_cannot_upload(client, db):
    farmer1 = create_user(db, "F1", "f1@test.com", "Pass123")
    farmer2 = create_user(db, "F2", "f2@test.com", "Pass123")
    h1 = _headers(client, "f1@test.com", "Pass123")
    h2 = _headers(client, "f2@test.com", "Pass123")

    app_id = _make_app(client, h1)

    r = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(app_id), "document_type": "ID"},
        files={"file": _make_pdf_file()},
        headers=h2,
    )
    assert r.status_code == 403


def test_download_document(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    headers = _headers(client, "f@test.com", "Pass123")
    app_id = _make_app(client, headers)

    r = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(app_id), "document_type": "ID"},
        files={"file": _make_pdf_file()},
        headers=headers,
    )
    doc_id = r.json()["id"]

    r = client.get(f"/api/v1/documents/{doc_id}/download", headers=headers)
    assert r.status_code == 200, r.text
    assert r.content.startswith(b"%PDF")


def test_cross_user_cannot_download(client, db):
    farmer1 = create_user(db, "F1", "f1@test.com", "Pass123")
    farmer2 = create_user(db, "F2", "f2@test.com", "Pass123")
    h1 = _headers(client, "f1@test.com", "Pass123")
    h2 = _headers(client, "f2@test.com", "Pass123")

    app_id = _make_app(client, h1)
    r = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(app_id), "document_type": "ID"},
        files={"file": _make_pdf_file()},
        headers=h1,
    )
    doc_id = r.json()["id"]

    r = client.get(f"/api/v1/documents/{doc_id}/download", headers=h2)
    assert r.status_code == 403


def test_ai_process_endpoint(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    fo = create_user(db, "FO", "fo@test.com", "Pass123", role="FIELD_OFFICER")
    headers = _headers(client, "f@test.com", "Pass123")
    foh = _headers(client, "fo@test.com", "Pass123")

    app_id = _make_app(client, headers)
    r = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(app_id), "document_type": "ID"},
        files={"file": _make_pdf_file()},
        headers=headers,
    )
    doc_id = r.json()["id"]

    # Officer triggers AI processing
    r = client.post(f"/api/v1/documents/{doc_id}/ai-process", headers=foh)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ai_status"] in ("PROCESSED", "REVIEW_NEEDED", "ERROR")
    assert "note" in data
    assert "advisory" in data["note"].lower()


def test_farmer_cannot_trigger_ai_process(client, db):
    farmer = create_user(db, "Farmer", "f@test.com", "Pass123")
    headers = _headers(client, "f@test.com", "Pass123")
    app_id = _make_app(client, headers)
    r = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(app_id), "document_type": "ID"},
        files={"file": _make_pdf_file()},
        headers=headers,
    )
    doc_id = r.json()["id"]

    r = client.post(f"/api/v1/documents/{doc_id}/ai-process", headers=headers)
    assert r.status_code == 403
