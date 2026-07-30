"""
ORM models: Invoice + InvoiceLineItem.
"""
import enum
import uuid
from datetime import datetime, date

from sqlalchemy import (
    Column, String, Float, DateTime, Date, Boolean, ForeignKey, Text, Integer, Enum, CHAR, TypeDecorator
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import relationship

from app.database import Base


class GUID(TypeDecorator):
    """
    Platform-independent UUID type: uses PostgreSQL's native UUID in
    production, and a CHAR(32) fallback for SQLite (used by the API test
    suite in tests/test_api.py, which runs without a real Postgres instance).
    """
    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID())
        return dialect.type_descriptor(CHAR(32))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if dialect.name == "postgresql":
            return str(value)
        if not isinstance(value, uuid.UUID):
            value = uuid.UUID(value)
        return value.hex

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        if not isinstance(value, uuid.UUID):
            value = uuid.UUID(value)
        return value


class InvoiceStatus(str, enum.Enum):
    PROCESSING = "processing"        # background OCR job still running
    PENDING_REVIEW = "pending_review"
    CONFIRMED = "confirmed"
    FAILED = "failed"


class User(Base):
    """
    Audit finding addressed: "Single shared API key today, not per-user
    accounts." Each finance-team member logs in with their own username
    and password instead of sharing one API key.
    """
    __tablename__ = "users"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    username = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    password_salt = Column(String, nullable=False)
    role = Column(String, default="reviewer", nullable=False)  # "admin" | "reviewer"
    created_at = Column(DateTime, default=datetime.utcnow)


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    file_name = Column(String, nullable=False)

    vendor_name = Column(String, nullable=True)
    # True when vendor_name came from a weak fallback heuristic rather than
    # an explicit label match — surfaced to the reviewer as a warning.
    vendor_is_fallback = Column(Boolean, default=False, nullable=False)

    invoice_number = Column(String, nullable=True)

    invoice_date = Column(String, nullable=True)  # raw, as parsed from OCR text
    invoice_date_normalized = Column(Date, nullable=True)  # ISO date, for sorting/reporting/ERP export

    total_amount = Column(Float, nullable=True)
    currency = Column(String, nullable=True, default="EUR")

    raw_ocr_text = Column(Text, nullable=True)
    confidence_score = Column(Float, nullable=True)  # 0-100, avg OCR word confidence

    # True when confidence_score is below MIN_CONFIDENCE_THRESHOLD or key
    # fields are missing/fallback — blocks confirmation without override.
    needs_review = Column(Boolean, default=False, nullable=False)
    # True when an existing CONFIRMED invoice with the same vendor_name +
    # invoice_number already exists at extraction time.
    is_duplicate = Column(Boolean, default=False, nullable=False)

    status = Column(Enum(InvoiceStatus), default=InvoiceStatus.PENDING_REVIEW, nullable=False)
    error_message = Column(Text, nullable=True)  # populated when status=FAILED

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    line_items = relationship(
        "InvoiceLineItem", back_populates="invoice",
        cascade="all, delete-orphan", lazy="joined"
    )


class InvoiceLineItem(Base):
    __tablename__ = "invoice_line_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    invoice_id = Column(GUID(), ForeignKey("invoices.id"), nullable=False)

    description = Column(String, nullable=True)
    quantity = Column(Float, nullable=True)
    unit_price = Column(Float, nullable=True)
    line_total = Column(Float, nullable=True)

    invoice = relationship("Invoice", back_populates="line_items")
