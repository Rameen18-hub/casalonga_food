"""
API-level tests for the FastAPI endpoints.

Audit finding addressed: "There are no tests for the FastAPI endpoints
(extract/list/get/update/delete)" and "no integration test exercising the
full pipeline end-to-end."

Runs against an in-memory SQLite database (see app/models.py::GUID) and
mocks the OCR pipeline itself (no Tesseract binary required) so this suite
runs anywhere Python + pytest run — no Docker, no Postgres, no Tesseract.
The parser logic it feeds through is the real one; only the OCR *engine*
call is mocked.
"""
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

# These must be set BEFORE importing anything under app/, since
# app/config.py and app/database.py read them at import time.
os.environ["API_KEY"] = "test-key-123"
os.environ["DATABASE_URL"] = "sqlite:///./test_api.db"

from fastapi.testclient import TestClient

from app.main import app
from app.database import Base, SessionLocal, engine, get_db
from app.routers import invoices as invoices_router
from app.ocr.pipeline import ExtractionResult
from app.ocr.parser import parse_invoice_text


def override_get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

HEADERS = {"X-API-Key": "test-key-123"}

SAMPLE_TEXT = """Casalonga Alimentari S.r.l.
Fornitore: Fresh Valley Produce Ltd
Invoice Number: INV-2026-0417
Invoice Date: 12/03/2026
Tomatoes crate          10       15.00      150.00
Subtotal: 150.00
Total: 165.00 EUR
"""


@pytest.fixture(autouse=True)
def _fresh_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(monkeypatch):
    """
    Replaces the real OCR pipeline (loader -> preprocess -> Tesseract ->
    parser) with a fake that skips image/Tesseract work but still runs the
    real regex parser against known sample text — this tests the API +
    DB + parser wiring without needing Tesseract installed.
    """
    def fake_run_pipeline(file_path: str) -> ExtractionResult:
        parsed = parse_invoice_text(SAMPLE_TEXT)
        return ExtractionResult(parsed=parsed, raw_text=SAMPLE_TEXT, confidence=92.0)

    monkeypatch.setattr(invoices_router, "run_pipeline", fake_run_pipeline)

    with TestClient(app) as c:
        yield c


def _upload_sample(client):
    # A minimal valid PNG signature is enough for file_validation to pass.
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    files = {"file": ("invoice.png", io.BytesIO(png_bytes), "image/png")}
    return client.post("/api/invoices/extract", files=files, headers=HEADERS)


def test_health_check_no_auth_required(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_extract_requires_api_key(client):
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    files = {"file": ("invoice.png", io.BytesIO(png_bytes), "image/png")}
    resp = client.post("/api/invoices/extract", files=files)  # no X-API-Key header
    assert resp.status_code == 401


def test_extract_rejects_fake_file_signature(client):
    """A .png-named file with non-image bytes must be rejected — the audit
    flagged extension-only validation as a security gap."""
    files = {"file": ("evil.png", io.BytesIO(b"not a real png"), "image/png")}
    resp = client.post("/api/invoices/extract", files=files, headers=HEADERS)
    assert resp.status_code == 400


def test_extract_accepts_valid_file_and_returns_processing(client):
    resp = _upload_sample(client)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "processing"
    assert data["file_name"] == "invoice.png"


def test_full_extract_then_get_flow(client):
    """
    Extraction runs via FastAPI BackgroundTasks; TestClient executes
    background tasks synchronously before returning the response context,
    so by the time we GET the invoice back, the fake pipeline has already run.
    """
    extract_resp = _upload_sample(client)
    invoice_id = extract_resp.json()["id"]

    get_resp = client.get(f"/api/invoices/{invoice_id}", headers=HEADERS)
    assert get_resp.status_code == 200
    data = get_resp.json()
    assert data["status"] == "pending_review"
    assert data["vendor_name"] == "Fresh Valley Produce Ltd"
    assert data["total_amount"] == 165.00  # regression check: not the subtotal (150.00)
    assert data["invoice_date_normalized"] == "2026-03-12"


def test_list_invoices(client):
    _upload_sample(client)
    resp = client.get("/api/invoices", headers=HEADERS)
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_confirm_blocked_without_override_when_needs_review(client):
    """
    High-confidence sample above (92%, all fields found) should NOT need
    review. This test forces a low-confidence path by uploading twice with
    the same vendor+invoice number to trigger is_duplicate=True, which also
    requires override_review_flag.
    """
    extract_resp = _upload_sample(client)
    invoice_id = extract_resp.json()["id"]
    confirm_resp = client.put(
        f"/api/invoices/{invoice_id}",
        json={"vendor_name": "Fresh Valley Produce Ltd"},
        headers=HEADERS,
    )
    assert confirm_resp.status_code == 200  # first one is not a duplicate yet

    # Second identical invoice IS a duplicate of the now-confirmed first one.
    extract_resp_2 = _upload_sample(client)
    invoice_id_2 = extract_resp_2.json()["id"]
    get_resp_2 = client.get(f"/api/invoices/{invoice_id_2}", headers=HEADERS)
    assert get_resp_2.json()["is_duplicate"] is True

    blocked_resp = client.put(
        f"/api/invoices/{invoice_id_2}",
        json={"vendor_name": "Fresh Valley Produce Ltd"},
        headers=HEADERS,
    )
    assert blocked_resp.status_code == 409

    overridden_resp = client.put(
        f"/api/invoices/{invoice_id_2}",
        json={"vendor_name": "Fresh Valley Produce Ltd", "override_review_flag": True},
        headers=HEADERS,
    )
    assert overridden_resp.status_code == 200
    assert overridden_resp.json()["status"] == "confirmed"


def test_delete_invoice(client):
    extract_resp = _upload_sample(client)
    invoice_id = extract_resp.json()["id"]
    del_resp = client.delete(f"/api/invoices/{invoice_id}", headers=HEADERS)
    assert del_resp.status_code == 204
    get_resp = client.get(f"/api/invoices/{invoice_id}", headers=HEADERS)
    assert get_resp.status_code == 404


def test_get_nonexistent_invoice_404(client):
    resp = client.get("/api/invoices/00000000-0000-0000-0000-000000000000", headers=HEADERS)
    assert resp.status_code == 404
