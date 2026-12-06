import os
import uuid
import shutil
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session

from app.api.deps import (
    get_db,
    get_current_active_user,
    require_officer,
    require_admin,
)
from app.core.config import settings
from app.services.document_processing import document_processing_service
from app.schemas.document import DocumentOut, DocumentCreate, DocumentVerification
from app.schemas.audit import AuditLogOut
from models.user import User
from models.application import Application
from models.document import Document
from models.audit import AuditLog
import json

router = APIRouter()
ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}

# File magic-byte signatures (first bytes) for content verification
MAGIC_SIGNATURES = {
    ".pdf": [b"%PDF"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".png": [b"\x89PNG\r\n\x1a\n"],
}

MAX_FILE_SIZE = settings.MAX_FILE_SIZE_MB * 1024 * 1024


def get_upload_dir() -> Path:
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def validate_upload_file(file: UploadFile) -> None:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type {ext} not allowed. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    # Verify file content signature (magic bytes) to prevent renamed executables
    header = file.file.read(16)
    file.file.seek(0)
    signatures = MAGIC_SIGNATURES.get(ext, [])
    if signatures and not any(header.startswith(sig) for sig in signatures):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File content does not match declared type {ext}",
        )


@router.post(
    "/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED
)
def upload_document(
    application_id: int = Form(...),
    document_type: str = Form(...),
    description: Optional[str] = Form(None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Farmers upload for their own applications; officers can upload on the
    farmer's behalf when they bring documents to the office."""
    application = (
        db.query(Application).filter(Application.id == application_id).first()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )

    if current_user.role == "FARMER":
        if application.farmer_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to upload documents for this application",
            )
    elif current_user.role != "FIELD_OFFICER":
        # The field officer is the one who meets the farmer; other officers
        # can review documents but not upload on the farmer's behalf.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the field officer can upload documents on a farmer's behalf",
        )

    validate_upload_file(file)

    contents = file.file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size exceeds {settings.MAX_FILE_SIZE_MB}MB limit",
        )

    upload_dir = get_upload_dir()
    stored_filename = f"{uuid.uuid4()}{Path(file.filename or '').suffix.lower()}"
    file_path = upload_dir / stored_filename

    with open(file_path, "wb") as f:
        f.write(contents)

    new_document = Document(
        application_id=application_id,
        original_filename=file.filename or "unknown",
        stored_filename=stored_filename,
        file_path=str(file_path),
        file_type=Path(file.filename or "").suffix.lower(),
        file_size=len(contents),
        document_type=document_type,
        description=description,
        uploaded_by=current_user.id,
    )
    db.add(new_document)
    db.commit()
    db.refresh(new_document)

    # Record the upload in the application history (single audit trail per app).
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="DOCUMENT_UPLOAD",
            entity_type="Application",
            entity_id=application_id,
            new_values=json.dumps(
                {
                    "document_id": new_document.id,
                    "filename": new_document.original_filename,
                    "document_type": new_document.document_type,
                    "uploaded_by_role": current_user.role,
                    "on_behalf_of_farmer": current_user.role != "FARMER",
                }
            ),
        )
    )
    db.commit()

    # Run AI-assisted document processing (advisory only)
    try:
        document_processing_service.process(db, new_document)
        db.refresh(new_document)
    except Exception:
        # AI processing must not block document upload
        pass

    return new_document


@router.get("/application/{application_id}", response_model=List[DocumentOut])
def get_documents_for_application(
    application_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    application = (
        db.query(Application).filter(Application.id == application_id).first()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )

    if current_user.role == "FARMER" and application.farmer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view documents for this application",
        )

    return (
        db.query(Document)
        .filter(Document.application_id == application_id)
        .all()
    )


@router.get("/{document_id}/download")
def download_document(
    document_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )

    application = (
        db.query(Application)
        .filter(Application.id == document.application_id)
        .first()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )
    if current_user.role == "FARMER" and application.farmer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to download this document",
        )

    file_path = Path(document.file_path)
    if not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="File not found on disk"
        )

    from fastapi.responses import FileResponse

    media_types = {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
    }
    return FileResponse(
        path=str(file_path),
        filename=document.original_filename,
        media_type=media_types.get(document.file_type, "application/octet-stream"),
    )


@router.post("/verify")
def verify_document(
    verification: DocumentVerification,
    current_user: User = Depends(require_officer),
    db: Session = Depends(get_db),
):
    document = db.query(Document).filter(Document.id == verification.document_id).first()
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )

    # AI verification result is advisory only; officer makes final decision
    # Store verification result as audit log
    import json

    log_entry = AuditLog(
        user_id=current_user.id,
        action="DOCUMENT_VERIFY",
        entity_type="Document",
        entity_id=document.id,
        new_values=json.dumps({
            "is_valid": verification.is_valid,
            "ai_confidence": verification.ai_confidence,
            "ai_remarks": verification.ai_remarks,
            "officer_remarks": verification.officer_remarks,
        }),
    )
    db.add(log_entry)
    db.commit()
    return {"message": "Document verification recorded", "document_id": document.id}


@router.post("/{document_id}/ai-process")
def ai_process_document(
    document_id: int,
    current_user: User = Depends(require_officer),
    db: Session = Depends(get_db),
):
    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )

    result = document_processing_service.process(db, document)
    return {
        "message": "AI document processing completed (advisory only)",
        "document_id": result.document_id,
        "ai_status": result.ai_status,
        "ai_confidence": result.ai_confidence,
        "ai_remarks": result.ai_remarks,
        "ai_source": result.ai_source,
        "ai_provider": result.ai_provider,
        "ai_model": result.ai_model,
        "processed": result.processed,
        "note": "AI result is advisory; the officer makes the final verification decision.",
    }
