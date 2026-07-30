"""
Application configuration, loaded from environment variables.
"""
import os
from dotenv import load_dotenv

load_dotenv()


def _split_csv(raw: str) -> list:
    return [item.strip() for item in raw.split(",") if item.strip()]


class Settings:
    APP_NAME: str = "Casalonga Foods - Invoice OCR Pipeline"
    APP_VERSION: str = "1.1.0"

    # Database
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://invoice_user:invoice_pass@localhost:5432/invoice_db",
    )

    # OCR
    OCR_ENGINE: str = os.getenv("OCR_ENGINE", "tesseract")  # tesseract | paddleocr | donut
    TESSERACT_LANGS: str = os.getenv("TESSERACT_LANGS", "eng+ita")
    # Below this OCR word-confidence, an extraction is flagged needs_review
    # and cannot be confirmed without an explicit override (see crud.py).
    MIN_CONFIDENCE_THRESHOLD: float = float(os.getenv("MIN_CONFIDENCE_THRESHOLD", "60"))

    # File upload
    MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "15"))
    ALLOWED_EXTENSIONS: set = {".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".pdf"}
    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "/app/storage/uploads")

    # Security
    # API_KEY: legacy shared-secret fallback for scripts/service calls (kept
    # for backwards compatibility). Real users should log in instead — see
    # app/security.py and app/routers/auth.py.
    API_KEY: str = os.getenv("API_KEY", "")
    SESSION_SECRET: str = os.getenv("SESSION_SECRET", "")
    # Seeded once on first startup if the users table is empty. Change the
    # password after first login — there's no forced-rotation yet (see
    # LIMITATIONS.md).
    ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "")
    CORS_ORIGINS: list = _split_csv(
        os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
    )

    # Rate limiting (simple in-memory sliding window — see app/rate_limit.py).
    # A proper deployment behind multiple workers should move this to Redis;
    # documented as a known limitation, not implemented here (see LIMITATIONS.md).
    RATE_LIMIT_REQUESTS: int = int(os.getenv("RATE_LIMIT_REQUESTS", "10"))
    RATE_LIMIT_WINDOW_SECONDS: int = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))


settings = Settings()
