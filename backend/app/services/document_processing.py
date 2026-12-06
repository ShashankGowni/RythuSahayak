"""Advisory document processing pipeline.

Combines genuine local text extraction / OCR (no local LLM) with an optional
free cloud LLM call for advisory findings. The human officer always makes the
final verification decision.

Flow:
1. Validate file presence + magic bytes.
2. Extract text (PyMuPDF/pypdf for PDFs, Tesseract OCR for images/scanned PDFs).
3. Ask the free cloud LLM for advisory findings (redacted, minimal data).
4. If the LLM is unavailable (no key / quota / failure), fall back to a local
   explainable comparison and clearly mark AI as unavailable — never block.
5. Persist advisory result + audit log.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.document_extract import extract_text
from app.services.llm import llm_service, build_prompt
from app.services.llm.base import LLMUnavailable
from models.document import Document
from models.audit import AuditLog

logger = logging.getLogger(__name__)


class DocumentProcessingResult:
    def __init__(
        self,
        document_id: int,
        ai_status: str,
        ai_confidence: Optional[int],
        ai_remarks: Optional[str],
        processed: bool,
        findings: Optional[list] = None,
        extracted_text: Optional[str] = None,
        ai_provider: Optional[str] = None,
        ai_model: Optional[str] = None,
        ai_source: str = "none",  # llm | local | none
    ):
        self.document_id = document_id
        self.ai_status = ai_status
        self.ai_confidence = ai_confidence
        self.ai_remarks = ai_remarks
        self.processed = processed
        self.findings = findings or []
        self.extracted_text = extracted_text
        self.ai_provider = ai_provider
        self.ai_model = ai_model
        self.ai_source = ai_source


class DocumentProcessingService:
    """Free, local extraction + free cloud LLM advisory processing."""

    MAX_CONFIDENCE = 90
    MIN_CONFIDENCE = 30

    def process(self, db: Session, document: Document) -> DocumentProcessingResult:
        file_path = Path(document.file_path)
        findings: list[str] = []
        extracted_text: Optional[str] = None
        confidence = self.MAX_CONFIDENCE
        ai_provider = None
        ai_model = None
        ai_source = "none"

        if not file_path.exists():
            return DocumentProcessingResult(
                document_id=document.id,
                ai_status="ERROR",
                ai_confidence=None,
                ai_remarks="Stored file not found on disk.",
                processed=False,
                findings=["File not found on disk."],
            )

        file_size = document.file_size or 0
        ext = (document.file_type or "").lower()

        # --- Size checks ---
        if file_size == 0:
            confidence = self.MIN_CONFIDENCE
            findings.append("File is empty.")
        elif file_size < 1024:
            confidence -= 40
            findings.append("File is unusually small for a scanned document.")
        elif file_size > settings.MAX_FILE_SIZE_MB * 1024 * 1024 * 0.9:
            confidence -= 10
            findings.append("File is near the maximum allowed size.")

        # --- Magic-byte verification ---
        try:
            with open(file_path, "rb") as f:
                header = f.read(16)
        except OSError:
            return DocumentProcessingResult(
                document_id=document.id,
                ai_status="ERROR",
                ai_confidence=None,
                ai_remarks="Unable to read stored file.",
                processed=False,
                findings=["Unable to read stored file."],
            )

        signatures = {
            ".pdf": [b"%PDF"],
            ".jpg": [b"\xff\xd8\xff"],
            ".jpeg": [b"\xff\xd8\xff"],
            ".png": [b"\x89PNG\r\n\x1a\n"],
        }.get(ext, [])
        if signatures and not any(header.startswith(sig) for sig in signatures):
            confidence -= 50
            findings.append("File content signature does not match declared type.")

        # --- Genuine text extraction / OCR ---
        extraction = extract_text(file_path, ext)
        extracted_text = extraction.text or None
        findings.extend(extraction.notes)
        if extraction.ocr_used:
            findings.append("Text obtained via Tesseract OCR.")
        if extracted_text:
            findings.append(
                f"Extracted {len(extracted_text)} characters via {extraction.method}."
            )
        else:
            confidence -= 30

        # --- Free cloud LLM advisory analysis (genuine API call) ---
        llm_note = self._try_llm(db, document, extracted_text)
        if llm_note:
            findings.append(llm_note["finding"])
            ai_provider = llm_note["provider"]
            ai_model = llm_note["model"]
            ai_source = "llm"
            confidence = llm_note["confidence"]
        else:
            # Local explainable comparison fallback (AI unavailable)
            local = self._compare_with_application(document, extracted_text)
            findings.extend(local["findings"])
            confidence += local["confidence_delta"]
            ai_source = "local"

        confidence = max(self.MIN_CONFIDENCE, min(self.MAX_CONFIDENCE, confidence))

        if confidence >= 75:
            ai_status = "PROCESSED"
            summary = "Document processed successfully; recommended for officer review."
        elif confidence >= 50:
            ai_status = "REVIEW_NEEDED"
            summary = "Document processed with flags; officer review recommended."
        else:
            ai_status = "REVIEW_NEEDED"
            summary = "Document raised quality flags; officer review required before acceptance."

        if ai_source == "none":
            summary = "AI unavailable; " + summary

        # Readable multi-paragraph text (rendered as Markdown in the UI).
        remarks = summary
        if findings:
            remarks += "\n\n" + "\n\n".join(findings)

        document.ai_status = ai_status
        document.ai_confidence = confidence
        document.ai_remarks = remarks
        document.ai_processed_at = datetime.now(timezone.utc)
        db.add(document)
        db.commit()

        audit = AuditLog(
            user_id=None,
            action="AI_DOCUMENT_PROCESS",
            entity_type="Document",
            entity_id=document.id,
            new_values=json.dumps(
                {
                    "ai_status": ai_status,
                    "ai_confidence": confidence,
                    "ai_remarks": remarks,
                    "ai_source": ai_source,
                    "ai_provider": ai_provider,
                    "ai_model": ai_model,
                    "findings": findings,
                    "extracted_text_preview": (
                        extracted_text[:200] if extracted_text else None
                    ),
                    "note": "Advisory result; human officer makes the final decision.",
                }
            ),
        )
        db.add(audit)
        db.commit()

        return DocumentProcessingResult(
            document_id=document.id,
            ai_status=ai_status,
            ai_confidence=confidence,
            ai_remarks=remarks,
            processed=True,
            findings=findings,
            extracted_text=extracted_text,
            ai_provider=ai_provider,
            ai_model=ai_model,
            ai_source=ai_source,
        )

    def _try_llm(
        self, db: Session, document: Document, extracted_text: Optional[str]
    ) -> Optional[dict]:
        """Attempt a genuine free cloud LLM call. Returns None if unavailable."""
        application = document.application
        context = {
            "document_type": document.document_type,
            "farmer_name": application.farmer_name if application else None,
            "village": application.village if application else None,
            "district": application.district if application else None,
            "seed_type": application.seed_type if application else None,
            "quantity": application.quantity if application else None,
            "extracted_document_text": (extracted_text or "")[:2000],
        }
        prompt = build_prompt(
            "You are an advisory assistant for a government seed-distribution "
            "verification officer. Compare the extracted document text with the "
            "application details. Identify missing information, inconsistencies, "
            "and whether the document supports the application. List concise points.",
            context,
        )
        try:
            result = llm_service.complete(prompt)
        except LLMUnavailable as exc:
            logger.info("LLM unavailable for document %s: %s", document.id, exc)
            return None
        return {
            "finding": (
                f"**Cloud LLM advisory** ({result.provider} / {result.model}):\n\n"
                f"{result.text[:1500]}"
            ),
            "provider": result.provider,
            "model": result.model,
            "confidence": self.MAX_CONFIDENCE,
        }

    def _compare_with_application(
        self, document: Document, extracted_text: Optional[str]
    ) -> dict:
        findings: list[str] = []
        delta = 0

        application = document.application
        if application is None:
            findings.append("No linked application found for comparison.")
            return {"findings": findings, "confidence_delta": -10}

        if not extracted_text:
            findings.append(
                "No text extracted; cannot verify document contents against application details."
            )
            return {"findings": findings, "confidence_delta": -15}

        text_lower = extracted_text.lower()

        for label, value, w in (
            ("Farmer name", application.farmer_name, 10),
            ("Village", application.village, 5),
            ("District", application.district, 5),
            ("Seed type", application.seed_type, 5),
        ):
            value = (value or "").strip()
            if value and value.lower() in text_lower:
                findings.append(f"{label} '{value}' found in document text.")
                delta += w
            elif value:
                findings.append(f"{label} '{value}' NOT found in document text.")
                delta -= 5

        return {"findings": findings, "confidence_delta": delta}


document_processing_service = DocumentProcessingService()