"""
A small starting evaluation harness for field-level extraction accuracy.

Audit finding addressed: "confidence score is raw OCR word-confidence, not
validated extraction accuracy ... no evaluation methodology or accuracy
metrics against a labeled test set."

This is intentionally small (2 labeled samples) rather than a claim of a
comprehensive benchmark — see LIMITATIONS.md for why a larger labeled set
was out of scope under this deadline. It establishes the *pattern*
(ground truth in, parser output out, per-field accuracy reported) so more
labeled samples can be dropped in later without changing this script.

Usage:
    cd backend
    python evaluation/run_eval.py
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.ocr.parser import parse_invoice_text

LABELED_SAMPLES = [
    {
        "name": "english_clean_invoice",
        "raw_text": """Casalonga Alimentari S.r.l.
Fornitore: Fresh Valley Produce Ltd
Invoice Number: INV-2026-0417
Invoice Date: 12/03/2026
Tomatoes crate          10       15.00      150.00
Subtotal: 150.00
Total: 165.00 EUR
""",
        "expected": {
            "vendor_name": "Fresh Valley Produce Ltd",
            "invoice_number": "INV-2026-0417",
            "invoice_date_normalized": "2026-03-12",
            "total_amount": 165.00,
        },
    },
    {
        "name": "italian_clean_invoice",
        "raw_text": """Ragione Sociale: Latteria Sorrentina S.p.A.
Numero Fattura: FAT-2026-8821
Data Fattura: 03/04/2026
Mozzarella          20      4,50      90,00
Totale documento: 138,00 EUR
""",
        "expected": {
            "vendor_name": "Latteria Sorrentina S.p.A.",
            "invoice_number": "FAT-2026-8821",
            "invoice_date_normalized": "2026-04-03",
            "total_amount": 138.00,
        },
    },
]

FIELDS = ["vendor_name", "invoice_number", "invoice_date_normalized", "total_amount"]


def run():
    field_correct = {f: 0 for f in FIELDS}
    total = len(LABELED_SAMPLES)

    print(f"Running evaluation on {total} labeled sample(s)...\n")
    for sample in LABELED_SAMPLES:
        parsed = parse_invoice_text(sample["raw_text"])
        print(f"--- {sample['name']} ---")
        for field in FIELDS:
            actual = getattr(parsed, field)
            expected = sample["expected"][field]
            ok = actual == expected
            field_correct[field] += int(ok)
            mark = "✓" if ok else "✗"
            print(f"  {mark} {field}: expected={expected!r} actual={actual!r}")
        print()

    print("=== Field-level accuracy ===")
    for field in FIELDS:
        acc = field_correct[field] / total * 100
        print(f"  {field}: {acc:.0f}% ({field_correct[field]}/{total})")


if __name__ == "__main__":
    run()
