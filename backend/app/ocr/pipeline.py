"""
Full invoice extraction pipeline: file -> pages -> preprocess -> OCR -> parse.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.ocr.loader import load_pages
from app.ocr.preprocess import preprocess_for_ocr
from app.ocr.engine import get_ocr_engine
from app.ocr.parser import parse_invoice_text, ParsedInvoice


@dataclass
class ExtractionResult:
    parsed: ParsedInvoice
    raw_text: str
    confidence: float


def run_pipeline(file_path: str) -> ExtractionResult:
    pages = load_pages(file_path)
    engine = get_ocr_engine()

    all_text = []
    confidences = []
    last_structured_data = None

    for page_image in pages:
        processed = preprocess_for_ocr(page_image)
        result = engine.run(processed)
        all_text.append(result.text)
        if result.avg_confidence:
            confidences.append(result.avg_confidence)
        if result.structured_data:
            last_structured_data = result.structured_data

    combined_text = "\n".join(all_text)
    avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

    if last_structured_data:
        from app.ocr.donut_parser import donut_json_to_parsed_invoice
        parsed = donut_json_to_parsed_invoice(last_structured_data)
    else:
        parsed = parse_invoice_text(combined_text)

    return ExtractionResult(
        parsed=parsed,
        raw_text=combined_text,
        confidence=round(avg_confidence, 2),
    )
