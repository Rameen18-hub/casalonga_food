"""
Pydantic schemas for request/response bodies.
"""
from typing import Optional, List
from uuid import UUID
from datetime import datetime, date
from pydantic import BaseModel, ConfigDict


class LineItemSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    description: Optional[str] = None
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    line_total: Optional[float] = None


class InvoiceExtractResponse(BaseModel):
    """Returned right after OCR + parsing, before the user confirms it."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_name: str
    vendor_name: Optional[str] = None
    vendor_is_fallback: bool = False
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    invoice_date_normalized: Optional[date] = None
    total_amount: Optional[float] = None
    currency: Optional[str] = None
    confidence_score: Optional[float] = None
    needs_review: bool = False
    is_duplicate: bool = False
    status: str
    error_message: Optional[str] = None
    line_items: List[LineItemSchema] = []
    raw_ocr_text: Optional[str] = None


class InvoiceUpdateRequest(BaseModel):
    """Body sent when finance user reviews/corrects extracted fields."""
    vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    total_amount: Optional[float] = None
    currency: Optional[str] = None
    line_items: Optional[List[LineItemSchema]] = None
    # Must be explicitly set true to confirm an invoice flagged needs_review
    # or is_duplicate — prevents silently confirming low-confidence data.
    override_review_flag: bool = False


class InvoiceListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_name: str
    vendor_name: Optional[str] = None
    invoice_date: Optional[str] = None
    invoice_date_normalized: Optional[date] = None
    total_amount: Optional[float] = None
    status: str
    needs_review: bool = False
    is_duplicate: bool = False
    created_at: datetime


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str


class UserCreateRequest(BaseModel):
    username: str
    password: str
    role: str = "reviewer"


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    username: str
    role: str
