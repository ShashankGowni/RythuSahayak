"""Genuine document text extraction and OCR (free, open-source, local).

- Digital PDFs: text extracted with PyMuPDF (fitz), falling back to pypdf.
- Scanned PDFs / images: OCR via Tesseract (pytesseract) when the Tesseract
  binary is installed; otherwise OCR is reported unavailable gracefully.

This module does NOT use any local LLM or model weights. It only extracts text.
Sensitive values are redacted by the LLM service before any external API call.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ExtractionResult:
    text: str = ""
    method: str = "none"          # pymupdf | pypdf | tesseract | none
    ocr_used: bool = False
    ocr_available: bool = True
    pages: int = 0
    notes: List[str] = field(default_factory=list)


def _ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
        from PIL import Image  # noqa: F401
        # pytesseract exposes the binary path check via get_tesseract_version
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def _ocr_image(image) -> Optional[str]:
    try:
        import pytesseract
        return pytesseract.image_to_string(image)
    except Exception as exc:
        logger.warning("OCR failed: %s", exc)
        return None


def extract_from_pdf(path: Path) -> ExtractionResult:
    result = ExtractionResult()
    # 1) Try PyMuPDF digital text extraction
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(str(path))
        result.pages = doc.page_count
        texts = []
        for page in doc:
            texts.append(page.get_text() or "")
        result.text = "\n".join(texts).strip()
        if result.text:
            result.method = "pymupdf"
            doc.close()
            return result
        # No digital text -> may be scanned; try OCR if available
        doc.close()
    except Exception as exc:
        result.notes.append(f"PyMuPDF extraction failed: {exc}")

    # 2) Fallback to pypdf
    if not result.text:
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            result.pages = result.pages or len(reader.pages)
            texts = []
            for page in reader.pages:
                try:
                    texts.append(page.extract_text() or "")
                except Exception:
                    texts.append("")
            result.text = "\n".join(texts).strip()
            if result.text:
                result.method = "pypdf"
                return result
        except Exception as exc:
            result.notes.append(f"pypdf extraction failed: {exc}")

    # 3) OCR fallback for scanned PDFs (rasterize pages)
    if _ocr_available():
        result.ocr_available = True
        try:
            import fitz
            import pytesseract
            from PIL import Image
            import io
            doc = fitz.open(str(path))
            ocr_texts = []
            for page in doc:
                pix = page.get_pixmap(dpi=200)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                txt = _ocr_image(img)
                if txt:
                    ocr_texts.append(txt)
            doc.close()
            result.text = "\n".join(ocr_texts).strip()
            if result.text:
                result.method = "tesseract"
                result.ocr_used = True
                return result
        except Exception as exc:
            result.notes.append(f"PDF OCR failed: {exc}")
    else:
        result.ocr_available = False
        result.notes.append(
            "Tesseract OCR binary not installed; scanned PDF text could not be extracted."
        )

    if not result.text:
        result.method = "none"
        result.notes.append("No extractable text found (document may be scanned/empty).")
    return result


def extract_from_image(path: Path) -> ExtractionResult:
    result = ExtractionResult()
    if not _ocr_available():
        result.ocr_available = False
        result.method = "none"
        result.notes.append(
            "Tesseract OCR binary not installed; image text could not be extracted."
        )
        return result
    try:
        from PIL import Image
        with Image.open(path) as img:
            result.notes.append(f"Image: {img.format} {img.width}x{img.height}, mode={img.mode}")
            txt = _ocr_image(img)
        if txt and txt.strip():
            result.text = txt.strip()
            result.method = "tesseract"
            result.ocr_used = True
        else:
            result.method = "none"
            result.notes.append("OCR produced no text from image.")
    except Exception as exc:
        result.method = "none"
        result.notes.append(f"Image OCR failed: {exc}")
    return result


def extract_text(path: Path, file_type: str) -> ExtractionResult:
    ext = (file_type or "").lower()
    if ext == ".pdf":
        return extract_from_pdf(path)
    if ext in {".jpg", ".jpeg", ".png"}:
        return extract_from_image(path)
    return ExtractionResult(method="none", notes=["Unsupported file type for extraction."])