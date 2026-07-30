# Known Limitations & Roadmap

Written after an internal audit flagged several gaps. This documents what
was fixed, what was mitigated with a lighter-weight approach given a hard
deadline, and what is genuinely deferred with the reasoning why — so this
is a transparent trade-off record, not a claim of a fully finished system.

## Fixed (round 2 — after a second audit pass)

- **Single shared API key, not per-user accounts** → real user accounts
  (`users` table, PBKDF2-hashed passwords, signed session tokens — stdlib
  only, no new dependency) via `POST /api/auth/login` /
  `POST /api/auth/users`. The old `X-API-Key` still works as a legacy
  fallback for scripts, but the frontend now requires a real login.
- **Hardcoded vocabulary breaks on OCR-garbled labels** (e.g. "Invoice" OCR'd
  as "Involce") → added a conservative fuzzy-matching fallback
  (`difflib`, threshold 0.82, checked only against short label-like
  prefixes) that catches near-miss terminology exact matching would miss.
  This **mitigates, does not eliminate** the underlying limitation — see
  below.
- **Documentation claimed OCR runs synchronously** — this was already
  fixed in a previous pass (FastAPI `BackgroundTasks`, see
  `ARCHITECTURE.md`) but a since-generated docx summary of the project
  still stated the old, inaccurate claim. Correcting it here: OCR does
  **not** block the request/response cycle as of this version.

## Still NOT eliminated — genuinely can't be with a rule-based parser

- **Field extraction is still keyword/regex-based, not a trained model.**
  Fuzzy matching (above) reduces failures from *typos and minor OCR
  noise* in already-known label styles. It does **not** help with an
  invoice using genuinely novel terminology or layout the vocabulary has
  never seen — that still needs a `keywords.json` entry. A real fix
  (LayoutLM/Donut or similar) remains out of scope for the reasons in the
  "Genuinely deferred" section below (multi-GB dependency, build-time
  risk on hardware that already struggled with the current lightweight
  image).

## Fixed (round 1)

- **Total-amount bug**: `"total"` matched inside `"subtotal"`, picking the
  wrong amount. Fixed by excluding subtotal lines before searching for the
  total (regression test: `test_extract_total_ignores_subtotal`).
- **No auth on any endpoint** → shared-secret `X-API-Key` header, required
  on every `/api/invoices/*` route (`app/auth.py`).
- **CORS wildcard `*`** → restricted to an explicit origin allowlist via
  `CORS_ORIGINS` env var.
- **No rate limiting** → in-memory sliding-window limiter on `/extract`
  (`app/rate_limit.py`).
- **No confidence-based gating** → extractions below `MIN_CONFIDENCE_THRESHOLD`,
  with a fallback-guessed vendor, or missing a core field are flagged
  `needs_review`; confirming requires an explicit `override_review_flag`.
- **No duplicate detection** → same vendor + invoice number against an
  already-confirmed invoice is flagged `is_duplicate`, same override gate.
- **Invoice date stored as raw string only** → now also stored normalized
  as an ISO date (`invoice_date_normalized`) where parseable; the raw
  string is kept alongside it rather than discarded.
- **Hardcoded plaintext DB credentials** → moved to `.env` (gitignored),
  referenced via `env_file` in `docker-compose.yml`.
- **No file-content validation** → uploaded files are checked by magic
  bytes (`app/file_validation.py`), not just their extension.
- **No structured logging** → key=value structured log lines
  (`app/logging_config.py`).
- **Hardcoded parser vocabulary** → moved to `app/ocr/keywords.json`, so
  a new vendor's terminology can be added without a code change/redeploy.
- **No API tests / no integration test** → `tests/test_api.py` covers
  extract → poll → list → confirm (with override) → delete, against an
  in-memory SQLite DB with the OCR engine mocked (parser logic itself is
  real, not mocked).
- **Frontend was mid-migration (Streamlit → React), never finished** →
  rebuilt as a complete React + Vite app (`frontend/`), served via nginx.
- **Synchronous in-request OCR blocking the worker** → moved to FastAPI
  `BackgroundTasks`: `/extract` returns immediately with `status=processing`,
  the frontend polls `GET /api/invoices/{id}` until it resolves.

## Deliberately mitigated with a lighter approach (not the "textbook" fix)

These have a partial/pragmatic fix now, with the full version documented
as follow-up rather than attempted under this deadline:

- **Background job queue**: `BackgroundTasks` (used above) runs the OCR job
  outside the request/response cycle within the *same process* — it is
  not a distributed queue. Under real production load (many concurrent
  uploads, multiple backend replicas), this should become Celery/RQ +
  Redis so jobs survive a backend restart and can be distributed across
  workers. Not implemented here because adding Redis + a queue library
  under a hard deadline, on a machine where Docker builds were already
  timing out, was judged higher-risk than the problem it solves at
  current (single-user finance team) scale.
- **Rate limiting**: in-memory, per-process. With multiple backend
  replicas the effective limit multiplies by replica count. A shared
  store (Redis) fixes this — same reasoning as above for not adding it now.
- **Parser vocabulary extension**: `keywords.json` broadened coverage
  (e.g. "Order Number" as an invoice-number synonym) and a stricter
  "looks like a label value, not a body sentence" guard was added after
  testing surfaced a real false-positive (a document mentioning the word
  "vendor" mid-sentence was briefly mistaken for a labeled field — see
  `test_extract_vendor_fallback_is_flagged`). This is still fundamentally
  rule-based, not a learned model — see the "AI model" item below.

## Genuinely deferred (documented, not implemented)

- **Trained document-extraction model (LayoutLM / Donut / Qwen-VL)**: the
  original brief listed these as suggested models. `Donut` is wired into
  `app/ocr/engine.py` as a swappable engine (`OCR_ENGINE=donut`) but is
  **not** the default and was not integrated as an automatic fallback when
  Tesseract confidence is low. Reasoning: Donut requires `torch` +
  `transformers` (~2-3GB of additional image weight), which was tested
  earlier in this project and caused Docker builds to take significantly
  longer — on a machine that was *already* timing out building the much
  smaller Tesseract-only image. Adding a multi-GB dependency the night
  before a deadline, on hardware already struggling to build the current
  image, was judged more likely to cause total build failure than to ship
  a working improvement. The `needs_review` confidence gate is the
  interim safety net: instead of a smarter model catching bad extractions
  automatically, a human catches them at confirmation time.
- **Horizontal scaling / shared object storage (S3-compatible)**: uploaded
  files are still stored on a local Docker volume, which doesn't work
  across multiple backend replicas. Out of scope for a single-instance
  deployment.
- **~~Multi-user auth / roles~~ — resolved above** (round 2): real user
  accounts with roles now exist. What's still missing: no forced password
  rotation, no lockout after repeated failed logins, and `role` is stored
  but not yet enforced anywhere (e.g. a "reviewer" can call
  `POST /api/auth/users` just like an "admin" — see the scope note in
  `routers/auth.py`). Fine for one trusted internal team; a stricter
  permission model is needed for a larger or less-trusted user base.
- **Labeled evaluation set with precision/recall**: `confidence_score` is
  still raw OCR word-confidence, not a validated field-level accuracy
  metric. See `EVALUATION.md` for a small starting evaluation harness —
  building a large labeled ground-truth set was out of scope for this pass.
- **TLS/HTTPS termination**: not configured in `docker-compose.yml` (local
  dev setup). A real deployment needs a reverse proxy (nginx/Traefik) with
  a certificate in front of both services.
