"""
Invoice API routes:
    POST   /api/invoices/extract       - upload a file, kick off OCR in the background, return status=processing
    GET    /api/invoices               - list invoices
    GET    /api/invoices/{id}          - get one invoice (poll this for status after extract)
    PUT    /api/invoices/{id}          - finance user confirms/corrects extracted fields
    DELETE /api/invoices/{id}          - remove an invoice

All endpoints require X-API-Key (see app/auth.py) when API_KEY is configured.
/extract is additionally rate-limited (see app/rate_limit.py).
"""
import logging
import os
import uuid
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app import crud, schemas
from app.auth import require_auth
from app.config import settings
from app.database import SessionLocal, get_db
from app.file_validation import validate_file_signature
from app.ocr.pipeline import run_pipeline
from app.rate_limit import rate_limit

logger = logging.getLogger("casalonga.invoices")

router = APIRouter(
    prefix="/api/invoices",
    tags=["invoices"],
    dependencies=[Depends(require_auth)],
)


def _validate_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: {sorted(settings.ALLOWED_EXTENSIONS)}",
        )
    return ext


def _run_extraction_job(invoice_id: UUID, saved_path: str) -> None:
    """Runs in the background (outside the request/response cycle) so a
    slow OCR job never blocks the API worker. Uses its own DB session since
    the request-scoped session from get_db() is already closed by the time
    this runs."""
    db = SessionLocal()
    try:
        extraction = run_pipeline(saved_path)
        crud.save_extraction_result(db, invoice_id, extraction)
    except Exception as exc:
        logger.exception("background_extraction_failed", extra={"invoice_id": str(invoice_id)})
        crud.mark_invoice_failed(db, invoice_id, str(exc))
    finally:
        db.close()


@router.post(
    "/extract",
    response_model=schemas.InvoiceExtractResponse,
    dependencies=[Depends(rate_limit)],
)
async def extract_invoice(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    ext = _validate_extension(file.filename)

    contents = await file.read()
    size_mb = len(contents) / (1024 * 1024)
    if size_mb > settings.MAX_UPLOAD_SIZE_MB:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.MAX_UPLOAD_SIZE_MB}MB limit.",
        )

    # Trust actual file bytes over the client-supplied extension.
    validate_file_signature(contents, file.filename)

    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    saved_name = f"{uuid.uuid4()}{ext}"
    saved_path = os.path.join(settings.UPLOAD_DIR, saved_name)
    with open(saved_path, "wb") as f:
        f.write(contents)

    invoice = crud.create_pending_invoice(db, file.filename)
    background_tasks.add_task(_run_extraction_job, invoice.id, saved_path)
    return invoice


@router.get("", response_model=list[schemas.InvoiceListItem])
def list_invoices(skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    return crud.list_invoices(db, skip=skip, limit=limit)


@router.get("/{invoice_id}", response_model=schemas.InvoiceExtractResponse)
def get_invoice(invoice_id: UUID, db: Session = Depends(get_db)):
    invoice = crud.get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return invoice


@router.put("/{invoice_id}", response_model=schemas.InvoiceExtractResponse)
def update_invoice(invoice_id: UUID, updates: schemas.InvoiceUpdateRequest, db: Session = Depends(get_db)):
    invoice = crud.get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return crud.update_invoice(db, invoice, updates)


@router.delete("/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invoice(invoice_id: UUID, db: Session = Depends(get_db)):
    invoice = crud.get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    crud.delete_invoice(db, invoice)
