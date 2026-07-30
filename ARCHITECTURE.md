# Architecture

```
┌────────────────┐        X-API-Key         ┌───────────────────┐
│  React frontend │ ───────────────────────▶ │   FastAPI backend │
│  (nginx, :3000) │ ◀─────────────────────── │       (:8000)     │
└────────────────┘                           └─────────┬──────────┘
                                                          │
                                       BackgroundTasks    │  SQLAlchemy
                                       (async OCR job)    │
                                                          ▼
                                              ┌───────────────────┐
                                              │    PostgreSQL      │
                                              │      (:5432)       │
                                              └───────────────────┘
```

## Request flow: uploading an invoice

1. `POST /api/invoices/extract` — file is validated (extension + magic
   bytes + size), saved to disk, and a placeholder `Invoice` row is
   inserted with `status=processing`. The response returns immediately
   with that row.
2. A FastAPI `BackgroundTask` runs the OCR pipeline outside the
   request/response cycle: `loader → preprocess → engine → parser`.
3. On completion, the row is updated to `status=pending_review` with all
   extracted fields, or `status=failed` with `error_message` set.
4. The frontend polls `GET /api/invoices/{id}` every 1.5s while
   `status=processing`.

## OCR pipeline (`backend/app/ocr/`)

| Module | Responsibility |
|---|---|
| `loader.py` | Loads an image or PDF into per-page OpenCV arrays |
| `preprocess.py` | Grayscale → orientation fix → denoise → **deskew** → upscale → threshold |
| `engine.py` | Runs OCR — Tesseract by default; PaddleOCR/Donut are swappable via `OCR_ENGINE` |
| `keywords.json` | Externalized bilingual (EN/IT) field-label vocabulary — editable without a redeploy |
| `parser.py` | Regex/keyword field extraction against `keywords.json`, date normalization, subtotal-vs-total disambiguation |
| `pipeline.py` | Orchestrates the above into one `ExtractionResult` |

## Review & confirmation gating

An extraction is flagged `needs_review` when: OCR confidence is below
`MIN_CONFIDENCE_THRESHOLD`, the vendor name came from a weak fallback
heuristic instead of a labeled match, or a core field (total, invoice
number) failed to extract. It's flagged `is_duplicate` when a *confirmed*
invoice already exists with the same vendor + invoice number. Either flag
blocks `PUT /api/invoices/{id}` (confirm) unless the caller explicitly
sends `override_review_flag: true` — this is enforced server-side, not
just hidden by the UI, so it can't be bypassed by calling the API directly.

## Security

- All `/api/invoices/*` routes require `X-API-Key` (see `app/auth.py`) —
  disabled only when `API_KEY` is unset, for local dev convenience.
- CORS is restricted to an explicit origin allowlist (`CORS_ORIGINS`).
- Uploaded file content is checked by magic bytes, not just extension.
- `/extract` is rate-limited per client IP (`app/rate_limit.py`).
- Credentials live in `.env` (gitignored), not committed to the repo.

See `LIMITATIONS.md` for what's intentionally *not* covered yet, and why.
