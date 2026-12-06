"""Genuine free cloud LLM advisory assistance at each workflow stage.

Every function builds a stage-appropriate prompt, calls the free-only LLM
service, and returns advisory text. If the LLM is unavailable, a clear
AI-unavailable message is returned and the workflow continues normally.
The human officer always makes the final decision.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from sqlalchemy.orm import Session

from app.services.llm import llm_service, build_prompt
from app.services.llm.base import LLMUnavailable
from models.application import Application
from models.document import Document

logger = logging.getLogger(__name__)


@dataclass
class StageAdvice:
    available: bool
    provider: Optional[str]
    model: Optional[str]
    text: str
    source: str  # llm | unavailable


_UNAVAILABLE = (
    "AI assistance is currently unavailable (no free LLM provider configured or "
    "quota reached). You can continue the workflow normally without AI."
)


def _app_context(application: Application) -> dict:
    return {
        "application_id": application.id,
        "farmer_name": application.farmer_name,
        "village": application.village,
        "district": application.district,
        "seed_type": application.seed_type,
        "quantity": application.quantity,
        "status": application.status,
        "remarks": application.remarks,
    }


def _doc_summaries(db: Session, application_id: int) -> str:
    docs = (
        db.query(Document).filter(Document.application_id == application_id).all()
    )
    if not docs:
        return "No documents uploaded."
    parts = []
    for d in docs:
        ai = f", ai_status={d.ai_status}, ai_confidence={d.ai_confidence}" if d.ai_status else ""
        parts.append(f"{d.document_type} ({d.original_filename}{ai})")
    return "; ".join(parts)


def _run(instruction: str, context: dict) -> StageAdvice:
    prompt = build_prompt(instruction, context)
    try:
        result = llm_service.complete(prompt)
    except LLMUnavailable as exc:
        logger.info("Stage AI unavailable: %s", exc)
        return StageAdvice(available=False, provider=None, model=None, text=_UNAVAILABLE, source="unavailable")
    return StageAdvice(
        available=True, provider=result.provider, model=result.model, text=result.text, source="llm"
    )


def farmer_submission_advice(db: Session, application: Application) -> StageAdvice:
    return _run(
        "You are an advisory assistant helping a farmer submit a subsidized seed "
        "distribution application. Summarise the application, identify missing "
        "information, and flag possible inconsistencies. Be concise.",
        {**_app_context(application), "documents": _doc_summaries(db, application.id)},
    )


def field_officer_verification_advice(db: Session, application: Application) -> StageAdvice:
    return _run(
        "You are an advisory assistant for a Field Officer verifying a seed "
        "distribution application. Summarise the documents, identify missing "
        "evidence, compare extracted information with application details, and "
        "highlight possible discrepancies. Prepare concise verification notes.",
        {**_app_context(application), "documents": _doc_summaries(db, application.id)},
    )


def agriculture_officer_approval_advice(db: Session, application: Application) -> StageAdvice:
    return _run(
        "You are an advisory assistant for an Agriculture Officer reviewing a "
        "verified seed distribution application. Summarise verification findings, "
        "highlight eligibility evidence, and identify unresolved discrepancies. "
        "Present supporting information for review; do not decide.",
        {**_app_context(application), "documents": _doc_summaries(db, application.id)},
    )


def admin_distribution_advice(db: Session, application: Application) -> StageAdvice:
    return _run(
        "You are an advisory assistant for an Admin finalising seed distribution. "
        "Summarise the approved application and highlight any allocation "
        "inconsistencies or records needing attention. Be concise.",
        {**_app_context(application), "documents": _doc_summaries(db, application.id)},
    )