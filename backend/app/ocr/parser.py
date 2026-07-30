"""
Turns raw OCR text into structured invoice fields.

Approach: rule-based / regex extraction with bilingual (English + Italian)
keyword support loaded from keywords.json, since Casalonga Foods is based
in Italy and invoices may be in either language, and vocabulary needs to be
extendable without a code deploy (see keywords.json).

This is the layer to swap out for LayoutLM/Donut later if rule-based
extraction proves too brittle for a particular vendor's invoice layout —
see LIMITATIONS.md for the reasoning behind keeping this rule-based for now.
"""
from __future__ import annotations

import json
import re
import difflib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional


AMOUNT_PATTERN = re.compile(
    r"(?:[€$£]|EUR|USD)?\s?(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2}))\s?(?:[€$£]|EUR|USD)?"
)

DATE_PATTERNS = [
    re.compile(r"\b(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4})\b"),
    re.compile(
        r"\b(\d{1,2}\s+(?:gen(?:naio)?|feb(?:braio)?|mar(?:zo)?|apr(?:ile)?|mag(?:gio)?|"
        r"giu(?:gno)?|lug(?:lio)?|ago(?:sto)?|set(?:tembre)?|ott(?:obre)?|nov(?:embre)?|"
        r"dic(?:embre)?|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
        r"\s+\d{2,4})\b",
        re.IGNORECASE,
    ),
]

# --- Externalized vocabulary (keywords.json) -------------------------------
_KEYWORDS_PATH = Path(__file__).parent / "keywords.json"


def _load_keywords() -> dict:
    with open(_KEYWORDS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


_KW = _load_keywords()
VENDOR_KEYWORDS = _KW["vendor_keywords"]
DATE_KEYWORDS = _KW["date_keywords"]
INVOICE_NO_KEYWORDS = _KW["invoice_no_keywords"]
TOTAL_KEYWORDS = _KW["total_keywords"]
# "total" is a substring of "subtotal" — a naive keyword search on
# TOTAL_KEYWORDS would match the Subtotal line before ever reaching the real
# Total line, if subtotal appears earlier in the document (regression test:
# tests/test_parser.py::test_extract_total_ignores_subtotal).
SUBTOTAL_MARKERS = _KW["subtotal_markers"]

COMPANY_SUFFIXES = re.compile(
    r"\b(s\.?r\.?l\.?|s\.?p\.?a\.?|s\.?n\.?c\.?|s\.?a\.?s\.?|ltd|inc|gmbh|llc|co\.?)\b",
    re.IGNORECASE,
)


@dataclass
class ParsedLineItem:
    description: Optional[str] = None
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    line_total: Optional[float] = None


@dataclass
class ParsedInvoice:
    vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None          # raw string as found in the document
    invoice_date_normalized: Optional[str] = None  # ISO 8601 (YYYY-MM-DD) if parseable
    total_amount: Optional[float] = None
    currency: str = "EUR"
    line_items: List[ParsedLineItem] = field(default_factory=list)
    # True when the vendor field had no explicit label match and fell back
    # to a low-confidence heuristic (first non-empty line). Audit finding:
    # invoices with unfamiliar terminology should degrade visibly, not
    # silently produce a field that looks legitimate.
    vendor_is_fallback: bool = False


def _normalize_amount(raw: str) -> Optional[float]:
    """Handles both '1.234,56' (Italian/EU) and '1,234.56' (US) formats."""
    raw = raw.strip()
    if not raw:
        return None
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        parts = raw.split(",")
        if len(parts[-1]) == 2:
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    try:
        return round(float(raw), 2)
    except ValueError:
        return None


_DATE_FORMATS = [
    "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
    "%d/%m/%y", "%d-%m-%y", "%d.%m.%y",
    "%Y-%m-%d", "%Y/%m/%d",
]


def normalize_date(raw_date: Optional[str]) -> Optional[str]:
    """
    Converts a raw parsed date string into ISO 8601 (YYYY-MM-DD) where
    possible. Audit finding addressed: 'Invoice date is stored as a raw,
    unvalidated string ... will break any downstream sorting, reporting, or
    ERP integration.' Returns None (not an exception) when the raw string
    doesn't match a known format — the raw string is still preserved
    separately so nothing is silently lost.
    """
    if not raw_date:
        return None
    candidate = raw_date.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(candidate, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _find_line_with_keyword(lines: List[str], keywords: List[str]) -> Optional[str]:
    for line in lines:
        low = line.lower()
        for kw in keywords:
            if kw in low:
                return line
    return None


_FUZZY_THRESHOLD = 0.82


def _find_line_with_keyword_fuzzy(lines: List[str], keywords: List[str]) -> Optional[str]:
    """
    Conservative fallback for OCR noise / near-miss terminology (e.g. OCR
    misreading "Invoice" as "Involce", or a vendor's own slight variant of
    a known label). Only checks the text before the first ':' on each
    line — a full-line fuzzy match against every keyword would be too
    permissive and would start matching unrelated prose (the same failure
    mode fixed in _looks_like_label_value). This mitigates, but does not
    eliminate, the hardcoded-vocabulary limitation — arbitrary new
    terminology still needs an entry in keywords.json to be recognized
    reliably (see LIMITATIONS.md).
    """
    for line in lines:
        if ":" not in line:
            continue
        prefix = line.split(":", 1)[0].strip().lower()
        if not prefix or len(prefix) > 40:
            continue
        for kw in keywords:
            ratio = difflib.SequenceMatcher(None, prefix, kw).ratio()
            if ratio >= _FUZZY_THRESHOLD:
                return line
    return None


def _extract_after_keyword(line: str, keywords: List[str]) -> Optional[str]:
    low = line.lower()
    for kw in keywords:
        idx = low.find(kw)
        if idx != -1:
            remainder = line[idx + len(kw):]
            remainder = remainder.lstrip(":").strip()
            if remainder:
                return remainder
    return None


def _looks_like_label_value(value: str) -> bool:
    """
    Guards against a keyword match inside a body sentence being mistaken
    for a real "Label: Value" line — e.g. a paragraph that happens to
    contain the word "vendor" mid-sentence should not be treated as
    confidently as an actual 'Vendor: Acme Corp' line. A real label value
    is short and doesn't read like prose.
    """
    value = value.strip()
    if not value or len(value) > 80:
        return False
    if len(value.split()) > 6:
        return False
    return True


def extract_vendor(lines: List[str]) -> tuple[Optional[str], bool]:
    """Returns (vendor_name, is_fallback). is_fallback=True means no
    explicit vendor label was found and a weaker heuristic was used —
    the caller should flag this for human review rather than trust it
    as confidently as a labeled match."""
    line = _find_line_with_keyword(lines, VENDOR_KEYWORDS)
    if line:
        value = _extract_after_keyword(line, VENDOR_KEYWORDS)
        if value and _looks_like_label_value(value):
            return value.strip(" -:"), False

    # Fuzzy fallback for OCR noise / near-miss terminology — still flagged
    # as fallback (needs review) since it's a lower-confidence match than
    # an exact label.
    fuzzy_line = _find_line_with_keyword_fuzzy(lines, VENDOR_KEYWORDS)
    if fuzzy_line:
        value = fuzzy_line.split(":", 1)[1].strip()
        if value and _looks_like_label_value(value):
            return value.strip(" -:"), True

    # Fallback: first line containing a company-type suffix (S.r.l., SpA, Ltd...)
    for line in lines[:15]:
        if COMPANY_SUFFIXES.search(line):
            return line.strip(), True

    # Last resort: first non-empty line of the document (often the letterhead)
    for line in lines:
        if line.strip():
            return line.strip(), True
    return None, True


_INVOICE_CODE_PATTERN = re.compile(r"\b[A-Za-z]{2,5}-\d{4}-\d{2,6}\b")


def extract_invoice_number(lines: List[str]) -> Optional[str]:
    line = _find_line_with_keyword(lines, INVOICE_NO_KEYWORDS)
    if line:
        value = _extract_after_keyword(line, INVOICE_NO_KEYWORDS)
        if value:
            match = re.search(r"[A-Za-z0-9\-/]+", value)
            if match:
                return match.group(0)

    fuzzy_line = _find_line_with_keyword_fuzzy(lines, INVOICE_NO_KEYWORDS)
    if fuzzy_line:
        value = fuzzy_line.split(":", 1)[1].strip()
        match = re.search(r"[A-Za-z0-9\-/]+", value)
        if match:
            return match.group(0)

    for candidate in lines:
        match = _INVOICE_CODE_PATTERN.search(candidate)
        if match:
            return match.group(0)
    return None


def extract_date(lines: List[str]) -> Optional[str]:
    line = _find_line_with_keyword(lines, DATE_KEYWORDS)
    search_space = [line] if line else lines
    for candidate in search_space:
        if not candidate:
            continue
        for pattern in DATE_PATTERNS:
            match = pattern.search(candidate)
            if match:
                return match.group(1)
    return None


def extract_total(lines: List[str]) -> Optional[float]:
    candidate_lines = [
        ln for ln in lines
        if not any(marker in ln.lower() for marker in SUBTOTAL_MARKERS)
    ]

    line = _find_line_with_keyword(candidate_lines, TOTAL_KEYWORDS)
    if line:
        amounts = AMOUNT_PATTERN.findall(line)
        if amounts:
            return _normalize_amount(amounts[-1])

    all_amounts = []
    for ln in lines:
        for raw in AMOUNT_PATTERN.findall(ln):
            value = _normalize_amount(raw)
            if value is not None:
                all_amounts.append(value)
    return max(all_amounts) if all_amounts else None


def extract_currency(text: str) -> str:
    if "€" in text or re.search(r"\bEUR\b", text, re.IGNORECASE):
        return "EUR"
    if "$" in text or re.search(r"\bUSD\b", text, re.IGNORECASE):
        return "USD"
    if "£" in text or re.search(r"\bGBP\b", text, re.IGNORECASE):
        return "GBP"
    return "EUR"  # default given the client is based in Italy


_NUMERIC_TOKEN = re.compile(r"^\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?$")
_SKIP_ROW_KEYWORDS = ("subtotal", "totale", "total", "tax", "iva", "vat")


def extract_line_items(lines: List[str]):
    items = []
    for raw_line in lines:
        line = raw_line.strip()
        low = line.lower()
        if any(kw in low for kw in _SKIP_ROW_KEYWORDS):
            continue

        tokens = line.split()
        if len(tokens) < 4:
            continue

        last_three = tokens[-3:]
        if all(_NUMERIC_TOKEN.match(t) for t in last_three):
            qty, unit, total = (_normalize_amount(t) for t in last_three)
            description = " ".join(tokens[:-3]).strip()
            if description and qty is not None:
                items.append(
                    ParsedLineItem(
                        description=description,
                        quantity=qty,
                        unit_price=unit,
                        line_total=total,
                    )
                )
    return items


def parse_invoice_text(raw_text: str) -> ParsedInvoice:
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]

    vendor_name, vendor_is_fallback = extract_vendor(lines)
    raw_date = extract_date(lines)

    return ParsedInvoice(
        vendor_name=vendor_name,
        vendor_is_fallback=vendor_is_fallback,
        invoice_number=extract_invoice_number(lines),
        invoice_date=raw_date,
        invoice_date_normalized=normalize_date(raw_date),
        total_amount=extract_total(lines),
        currency=extract_currency(raw_text),
        line_items=extract_line_items(lines),
    )
