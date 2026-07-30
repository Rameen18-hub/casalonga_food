"""
Casalonga Foods — Invoice Data Extraction API.

Run locally:
    uvicorn app.main:app --reload --port 8000

Docs available at /docs (Swagger UI) once running.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import SessionLocal, init_db
from app.logging_config import configure_logging
from app.routers import auth, invoices
from app.security import hash_password

configure_logging()

app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION)

# CORS restricted to known origins (audit finding: CORS was wildcard "*").
# Configure via CORS_ORIGINS env var for other deployments.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "X-API-Key", "Authorization"],
)

app.include_router(auth.router)
app.include_router(invoices.router)


@app.on_event("startup")
def on_startup():
    init_db()
    _seed_admin_user()


def _seed_admin_user():
    """
    Creates one admin account on first startup if the users table is
    empty, from ADMIN_USERNAME/ADMIN_PASSWORD. If ADMIN_PASSWORD isn't
    set, no account is seeded and only the legacy API_KEY (if any) works
    until someone is created via POST /api/auth/users.
    """
    from app import models

    if not settings.ADMIN_PASSWORD:
        return

    db = SessionLocal()
    try:
        existing = db.query(models.User).first()
        if existing:
            return
        password_hash, password_salt = hash_password(settings.ADMIN_PASSWORD)
        admin = models.User(
            username=settings.ADMIN_USERNAME,
            password_hash=password_hash,
            password_salt=password_salt,
            role="admin",
        )
        db.add(admin)
        db.commit()
    finally:
        db.close()


@app.get("/health")
def health_check():
    return {"status": "ok", "service": settings.APP_NAME, "ocr_engine": settings.OCR_ENGINE}


@app.get("/")
def root():
    return {
        "message": "Casalonga Foods Invoice OCR API",
        "docs": "/docs",
        "health": "/health",
    }
