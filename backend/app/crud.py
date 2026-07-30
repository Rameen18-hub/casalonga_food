"""
Database CRUD operations for invoices, kept separate from route handlers
so the API layer stays thin and this logic is independently testable.
"""
import logging
from datetime import date
from typing import List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app import models, schemas
from app.config import settings
from app.ocr.parser import normalize_date
from app.ocr.pipeline import ExtractionResult

logger = logging.getLogger("casalonga.crud")


def _to_date(iso_string: Optional[str]) -> Optional[date]:
    if not iso_string:
        return None
    try:
        return date.fromisoformat(iso_string)
    except ValueError:
        return None


def _check_duplicate(db: Session, vendor_name: Optional[str], invoice_number: Optional[str]) -> bool:
    """
    Audit finding addressed: 'No duplicate-invoice detection exists.'
    A duplicate is defined as an existing CONFIRMED invoice with the same
    vendor_name + invoice_number — both fields must be present and non-null,
    since matching on missing/None fields would produce false positives.
    """
    if not vendor_name or not invoice_number:
        return False
    existing = (
        db.query(models.Invoice)
        .filter(
            models.Invoice.vendor_name == vendor_name,
            models.Invoice.invoice_number == invoice_number,
            models.Invoice.status == models.InvoiceStatus.CONFIRMED,
        )
        .first()
    )
    return existing is not None


def _compute_needs_review(extraction: ExtractionResult, is_duplicate: bool) -> bool:
    """
    Audit finding addressed: 'no confidence-based gating: an extraction with
    near-zero real content ... can still be clicked through to Confirmed
    with no warning.' Flags an extraction for mandatory human review when
    OCR confidence is low, the vendor came from a weak fallback heuristic,
    or a core field failed to extract at all.
    """
    if is_duplicate:
        return True
    if extraction.confidence < settings.MIN_CONFIDENCE_THRESHOLD:
        return True
    if extraction.parsed.vendor_is_fallback:
        return True
    if extraction.parsed.total_amount is None:
        return True
    if extraction.parsed.invoice_number is None:
        return True
    return False


def create_pending_invoice(db: Session, file_name: str) -> models.Invoice:
    """
    Inserts a placeholder row with status=PROCESSING before OCR runs, so the
    API can return immediately and the frontend can poll for completion
    instead of blocking the whole request on a CPU-bound OCR job.

    Audit finding addressed (partially): "OCR extraction runs synchronously
    inside the request/response cycle ... blocks that worker entirely."
    This moves the work off the request thread via FastAPI BackgroundTasks.
    It is a lighter-weight mitigation than a real task queue (Celery/RQ) —
    see LIMITATIONS.md for why a full queue wasn't added under this deadline.
    """
    invoice = models.Invoice(file_name=file_name, status=models.InvoiceStatus.PROCESSING)
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


def save_extraction_result(
    db: Session, invoice_id: UUID, extraction: ExtractionResult
) -> Optional[models.Invoice]:
    """Called from the background task once OCR + parsing finishes."""
    invoice = get_invoice(db, invoice_id)
    if invoice is None:
        logger.warning("invoice_not_found_for_result", extra={"invoice_id": str(invoice_id)})
        return None

    is_duplicate = _check_duplicate(
        db, extraction.parsed.vendor_name, extraction.parsed.invoice_number
    )
    needs_review = _compute_needs_review(extraction, is_duplicate)

    invoice.vendor_name = extraction.parsed.vendor_name
    invoice.vendor_is_fallback = extraction.parsed.vendor_is_fallback
    invoice.invoice_number = extraction.parsed.invoice_number
    invoice.invoice_date = extraction.parsed.invoice_date
    invoice.invoice_date_normalized = _to_date(extraction.parsed.invoice_date_normalized)
    invoice.total_amount = extraction.parsed.total_amount
    invoice.currency = extraction.parsed.currency
    invoice.raw_ocr_text = extraction.raw_text
    invoice.confidence_score = extraction.confidence
    invoice.needs_review = needs_review
    invoice.is_duplicate = is_duplicate
    invoice.status = models.InvoiceStatus.PENDING_REVIEW

    invoice.line_items.clear()
    for item in extraction.parsed.line_items:
        invoice.line_items.append(
            models.InvoiceLineItem(
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.line_total,
            )
        )

    db.commit()
    db.refresh(invoice)
    logger.info(
        "invoice_extracted",
        extra={"invoice_id": str(invoice.id), "confidence": extraction.confidence,
               "needs_review": needs_review, "is_duplicate": is_duplicate},
    )
    return invoice


def mark_invoice_failed(db: Session, invoice_id: UUID, error_message: str) -> None:
    invoice = get_invoice(db, invoice_id)
    if invoice is None:
        return
    invoice.status = models.InvoiceStatus.FAILED
    invoice.error_message = error_message
    db.commit()
    logger.error("invoice_processing_failed", extra={"invoice_id": str(invoice_id), "error": error_message})


def create_invoice_from_extraction(
    db: Session, file_name: str, extraction: ExtractionResult
) -> models.Invoice:
    """Kept for the synchronous test path (see tests/test_api.py) — the live
    API uses create_pending_invoice + save_extraction_result via a
    background task instead (see routers/invoices.py)."""
    is_duplicate = _check_duplicate(
        db, extraction.parsed.vendor_name, extraction.parsed.invoice_number
    )
    needs_review = _compute_needs_review(extraction, is_duplicate)

    invoice = models.Invoice(
        file_name=file_name,
        vendor_name=extraction.parsed.vendor_name,
        vendor_is_fallback=extraction.parsed.vendor_is_fallback,
        invoice_number=extraction.parsed.invoice_number,
        invoice_date=extraction.parsed.invoice_date,
        invoice_date_normalized=_to_date(extraction.parsed.invoice_date_normalized),
        total_amount=extraction.parsed.total_amount,
        currency=extraction.parsed.currency,
        raw_ocr_text=extraction.raw_text,
        confidence_score=extraction.confidence,
        needs_review=needs_review,
        is_duplicate=is_duplicate,
        status=models.InvoiceStatus.PENDING_REVIEW,
    )
    for item in extraction.parsed.line_items:
        invoice.line_items.append(
            models.InvoiceLineItem(
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.line_total,
            )
        )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    logger.info(
        "invoice_extracted",
        extra={"invoice_id": str(invoice.id), "confidence": extraction.confidence,
               "needs_review": needs_review, "is_duplicate": is_duplicate},
    )
    return invoice


def get_invoice(db: Session, invoice_id: UUID) -> Optional[models.Invoice]:
    return db.query(models.Invoice).filter(models.Invoice.id == invoice_id).first()


def list_invoices(db: Session, skip: int = 0, limit: int = 50) -> List[models.Invoice]:
    return (
        db.query(models.Invoice)
        .order_by(models.Invoice.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def update_invoice(
    db: Session, invoice: models.Invoice, updates: schemas.InvoiceUpdateRequest
) -> models.Invoice:
    # Audit finding addressed: confidence-gated confirmation. An invoice
    # flagged needs_review or is_duplicate cannot move to CONFIRMED unless
    # the reviewer explicitly sets override_review_flag=true.
    if (invoice.needs_review or invoice.is_duplicate) and not updates.override_review_flag:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This invoice is flagged for review "
                f"(needs_review={invoice.needs_review}, is_duplicate={invoice.is_duplicate}) "
                "and cannot be confirmed without an explicit override. "
                "Re-submit with override_review_flag=true after checking the fields."
            ),
        )

    data = updates.model_dump(exclude_unset=True, exclude={"line_items", "override_review_flag"})
    for key, value in data.items():
        setattr(invoice, key, value)
    if "invoice_date" in data:
        invoice.invoice_date_normalized = _to_date(normalize_date(data["invoice_date"]))

    if updates.line_items is not None:
        invoice.line_items.clear()
        for item in updates.line_items:
            invoice.line_items.append(
                models.InvoiceLineItem(
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    line_total=item.line_total,
                )
            )

    invoice.status = models.InvoiceStatus.CONFIRMED
    db.commit()
    db.refresh(invoice)
    logger.info("invoice_confirmed", extra={"invoice_id": str(invoice.id)})
    return invoice


def delete_invoice(db: Session, invoice: models.Invoice) -> None:
    db.delete(invoice)
    db.commit()
    logger.info("invoice_deleted", extra={"invoice_id": str(invoice.id)})
