# Casalonga Foods — Invoice Data Extraction

An OCR pipeline that automatically extracts vendor, invoice number, date,
total amount, and line items from supplier invoices — built for
**Casalonga Foods** (Italy, food production) to replace manual invoice
retyping by the finance team.

This version incorporates fixes from an internal audit — see
`LIMITATIONS.md` for the full list of what was fixed, what was mitigated
with a lighter-weight approach under a tight deadline, and what's
genuinely deferred (with reasoning).

## Business Problem

Casalonga's finance team currently retypes every supplier invoice by hand
into their system, which is slow and error-prone. This pipeline extracts
the structured data automatically, letting the team just review and
confirm instead of typing from scratch.

## Tech Stack

Python · FastAPI · OpenCV · Tesseract OCR · PostgreSQL · Docker ·
React + Vite (served via nginx)

See `ARCHITECTURE.md` for the full request flow and pipeline breakdown,
and `API.md` for the endpoint reference.

## Quick Start

```bash
cp .env.example .env
# then edit .env: set a real API_KEY and POSTGRES_PASSWORD

docker compose build
docker compose up -d
```

- Frontend: http://localhost:3000
- Backend API docs (Swagger): http://localhost:8000/docs

First-time build downloads Tesseract, Python, and Node dependencies, so it
can take a few minutes. Subsequent starts are fast. The React frontend
build is intentionally lighter than the old Streamlit image (no Python
runtime in the final image — see `frontend/Dockerfile`).

**Note on `API_KEY`**: every `/api/invoices/*` endpoint requires the
`X-API-Key` header once `API_KEY` is set in `.env`. The frontend reads
`VITE_API_KEY` at build time to send it automatically. Keep `.env`'s
`API_KEY` and `VITE_API_KEY` in sync.

## Running Tests

```bash
cd backend
pip install -r requirements.txt
pytest tests/ -v          # 24 tests: parser unit tests + full API integration tests
python evaluation/run_eval.py   # field-level accuracy on labeled samples
```

Tests run without Docker, Postgres, or Tesseract — they use an in-memory
SQLite DB and a mocked OCR engine call (the real parser logic is still
exercised, not mocked).

## Project Structure

```
casalonga-invoice-ocr/
├── backend/
│   ├── app/
│   │   ├── main.py, config.py, database.py, models.py, schemas.py, crud.py
│   │   ├── auth.py              # API key dependency
│   │   ├── rate_limit.py        # in-memory rate limiter
│   │   ├── file_validation.py   # magic-byte file signature check
│   │   ├── logging_config.py    # structured logging
│   │   ├── routers/invoices.py
│   │   └── ocr/
│   │       ├── keywords.json    # externalized parser vocabulary
│   │       ├── loader.py, preprocess.py, engine.py, parser.py,
│   │       ├── donut_parser.py, pipeline.py
│   ├── tests/test_parser.py, test_api.py
│   ├── evaluation/run_eval.py
│   ├── requirements.txt, Dockerfile
├── frontend/                    # React + Vite, served via nginx
│   ├── src/
│   │   ├── App.jsx, main.jsx, api.js, styles.css
│   │   └── components/UploadTab.jsx, ReviewTab.jsx, AllInvoicesTab.jsx
│   ├── package.json, vite.config.js, Dockerfile, nginx.conf
├── scripts/generate_sample_invoice.py
├── sample_data/                 # sample_invoice.png + skewed version
├── docker-compose.yml
├── .env.example
├── ARCHITECTURE.md
├── API.md
├── LIMITATIONS.md
└── README.md
```

## Known Fixes Applied (short version — see `LIMITATIONS.md` for detail)

- Total-amount bug ("total" substring-matched inside "subtotal")
- No authentication → API key on every endpoint
- CORS wildcard → restricted origins
- No rate limiting → per-IP limiter on `/extract`
- No confidence gating → `needs_review` + `is_duplicate` flags block
  confirmation without explicit override
- Raw unvalidated invoice date → normalized ISO date stored alongside it
- Hardcoded plaintext DB credentials → `.env`
- Extension-only file validation → magic-byte signature check
- No structured logging → key=value log lines
- Hardcoded parser vocabulary → `keywords.json`
- No API/integration tests → 24 passing tests (parser + full API flow)
- Streamlit→React migration left unfinished → complete React frontend
- Synchronous OCR blocking the request → FastAPI BackgroundTasks + polling

## What's Deferred (and why)

A trained document-AI model (LayoutLM/Donut), a real distributed task
queue (Celery/Redis), and horizontal-scale object storage (S3) were in the
original brief/audit but are **not** implemented in this pass — each is
documented in `LIMITATIONS.md` with the specific reasoning (mainly: adding
multi-GB ML dependencies or new infrastructure under a hard deadline, on a
machine where even the current lightweight build was timing out, was
judged higher-risk than the gap it would close at current scale). The
`needs_review` gate is the interim safety net in place of an automatic
model-based fallback.

## Logging in

On first startup, one admin account is seeded automatically from
`ADMIN_USERNAME` / `ADMIN_PASSWORD` in `.env`. Log in with those at
http://localhost:3000, then create additional accounts for the rest of
the finance team via `POST /api/auth/users` (see `API.md`) — no frontend
"add user" screen exists yet, so this is done via the API/Swagger docs at
`/docs` for now.
