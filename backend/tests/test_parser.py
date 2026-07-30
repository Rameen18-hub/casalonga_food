"""
Unit tests for the regex-based invoice parser (app/ocr/parser.py).
Runs standalone — no OCR, no database, no Docker needed.
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.ocr.parser import (
    parse_invoice_text,
    extract_total,
    extract_vendor,
    extract_invoice_number,
    extract_date,
    extract_currency,
    extract_line_items,
    normalize_date,
    _normalize_amount,
)


SAMPLE_INVOICE_TEXT = """Casalonga Alimentari S.r.l.
Fornitore: Fresh Valley Produce Ltd
123 Market Street, Milan, Italy

Invoice Number: INV-2026-0417
Invoice Date: 12/03/2026

Description          Qty     Unit Price    Total

Tomatoes crate          10       15.00      150.00
Olive oil 5L             4       22.50       90.00
Mozzarella 1kg            8       9.75       78.00

Subtotal: 318.00
Tax (10%): 31.80
Total: 349.80 EUR
"""

ITALIAN_INVOICE_TEXT = """Ragione Sociale: Latteria Sorrentina S.p.A.
Numero Fattura: FAT-2026-8821
Data Fattura: 03/04/2026

Descrizione        Qta     Prezzo    Totale
Mozzarella          20      4,50      90,00
Ricotta             15      3,20      48,00

Totale documento: 138,00 EUR
"""

UNFAMILIAR_FORMAT_TEXT = """Global Produce Trading Co.
Order Number: ORD-99123
Ship Date: 01/02/2026

No explicit vendor label here at all, no total keyword either.
"""


def test_extract_total_ignores_subtotal():
    """
    Regression test for the bug found during evaluation: 'total' is a
    substring of 'subtotal', so a naive keyword search on TOTAL_KEYWORDS
    was matching the Subtotal line (318.00) instead of the real Total
    line (349.80) because Subtotal appears first in the document.
    """
    lines = [ln.strip() for ln in SAMPLE_INVOICE_TEXT.splitlines() if ln.strip()]
    total = extract_total(lines)
    assert total == 349.80, f"Expected 349.80 (real total), got {total} (likely picked up subtotal)"


def test_extract_vendor_labeled():
    lines = [ln.strip() for ln in SAMPLE_INVOICE_TEXT.splitlines() if ln.strip()]
    vendor, is_fallback = extract_vendor(lines)
    assert vendor == "Fresh Valley Produce Ltd"
    assert is_fallback is False


def test_extract_vendor_fallback_is_flagged():
    """Audit finding: unfamiliar invoice formats should degrade visibly
    (flagged) rather than silently look like a confident match."""
    lines = [ln.strip() for ln in UNFAMILIAR_FORMAT_TEXT.splitlines() if ln.strip()]
    vendor, is_fallback = extract_vendor(lines)
    assert is_fallback is True


def test_extract_invoice_number():
    lines = [ln.strip() for ln in SAMPLE_INVOICE_TEXT.splitlines() if ln.strip()]
    number = extract_invoice_number(lines)
    assert number == "INV-2026-0417"


def test_extract_invoice_number_alt_terminology():
    """Vocabulary now includes 'order number' etc (keywords.json), so
    unfamiliar-but-common terminology is still recognized instead of
    silently failing."""
    lines = [ln.strip() for ln in UNFAMILIAR_FORMAT_TEXT.splitlines() if ln.strip()]
    number = extract_invoice_number(lines)
    assert number == "ORD-99123"


def test_extract_date():
    lines = [ln.strip() for ln in SAMPLE_INVOICE_TEXT.splitlines() if ln.strip()]
    date = extract_date(lines)
    assert date == "12/03/2026"


def test_normalize_date_to_iso():
    assert normalize_date("12/03/2026") == "2026-03-12"
    assert normalize_date("03/04/2026") == "2026-04-03"
    assert normalize_date(None) is None
    assert normalize_date("not a date") is None


def test_extract_currency_eur():
    assert extract_currency(SAMPLE_INVOICE_TEXT) == "EUR"


def test_extract_line_items():
    lines = [ln.strip() for ln in SAMPLE_INVOICE_TEXT.splitlines() if ln.strip()]
    items = extract_line_items(lines)
    assert len(items) == 3
    assert items[0].description == "Tomatoes crate"
    assert items[0].quantity == 10
    assert items[0].unit_price == 15.00
    assert items[0].line_total == 150.00


def test_normalize_amount_eu_format():
    assert _normalize_amount("1.234,56") == 1234.56


def test_normalize_amount_us_format():
    assert _normalize_amount("1,234.56") == 1234.56


def test_normalize_amount_plain():
    assert _normalize_amount("349.80") == 349.80


def test_full_pipeline_english_invoice():
    parsed = parse_invoice_text(SAMPLE_INVOICE_TEXT)
    assert parsed.vendor_name == "Fresh Valley Produce Ltd"
    assert parsed.vendor_is_fallback is False
    assert parsed.invoice_number == "INV-2026-0417"
    assert parsed.invoice_date == "12/03/2026"
    assert parsed.invoice_date_normalized == "2026-03-12"
    assert parsed.total_amount == 349.80
    assert parsed.currency == "EUR"
    assert len(parsed.line_items) == 3


def test_full_pipeline_italian_invoice():
    parsed = parse_invoice_text(ITALIAN_INVOICE_TEXT)
    assert parsed.vendor_name == "Latteria Sorrentina S.p.A."
    assert parsed.invoice_number == "FAT-2026-8821"
    assert parsed.invoice_date == "03/04/2026"
    assert parsed.total_amount == 138.00
    assert len(parsed.line_items) == 2


def test_full_pipeline_unfamiliar_format_flags_fallback():
    parsed = parse_invoice_text(UNFAMILIAR_FORMAT_TEXT)
    assert parsed.vendor_is_fallback is True
    assert parsed.invoice_number == "ORD-99123"


def test_fuzzy_matching_handles_ocr_noise_in_invoice_number_label():
    """
    Audit finding (mitigation, not full fix): OCR sometimes garbles a label
    itself (e.g. 'Invoice' -> 'Involce'). Exact keyword matching would miss
    this entirely; the fuzzy fallback catches close variants.
    """
    text = """Some Vendor Ltd
Involce Number: XYZ-2026-500
Ship Date: 01/01/2026
"""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    number = extract_invoice_number(lines)
    assert number == "XYZ-2026-500"


def test_fuzzy_matching_is_conservative_about_unrelated_labels():
    """Fuzzy matching must not fire on labels that are only vaguely
    similar — the threshold should keep genuinely unrelated fields out."""
    text = """Some Vendor Ltd
Delivery Method: Express
Ship Date: 01/01/2026
"""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    number = extract_invoice_number(lines)
    assert number is None
