"""
Converts Donut's tagged output (e.g. <s_vendor>ABC Corp</s_vendor>) into
the same ParsedInvoice structure the regex parser produces, so the rest
of the pipeline (crud, API, frontend) doesn't need to know which OCR
engine was used. Only used when OCR_ENGINE=donut.
"""
from app.ocr.parser import ParsedInvoice, ParsedLineItem, _normalize_amount


def donut_json_to_parsed_invoice(donut_data: dict) -> ParsedInvoice:
    """
    donut_data is the dict returned by processor.token2json(sequence).
    Key names vary by model — this checks a few common variants used by
    invoice/receipt Donut models and falls back gracefully if a field
    is missing.
    """
    def get_any(d: dict, *keys):
        for k in keys:
            if k in d and d[k]:
                return d[k]
        return None

    vendor = get_any(donut_data, "vendor", "store_name", "company", "supplier", "nm")
    invoice_number = get_any(donut_data, "invoice_number", "receipt_no", "invoice_no", "no")
    invoice_date = get_any(donut_data, "date", "invoice_date")
    total_raw = get_any(donut_data, "total", "total_price", "grand_total")
    total_amount = _normalize_amount(str(total_raw)) if total_raw else None

    line_items = []
    items = donut_data.get("menu") or donut_data.get("items") or donut_data.get("line_items") or []
    if isinstance(items, dict):
        items = [items]
    for item in items:
        if not isinstance(item, dict):
            continue
        desc = get_any(item, "nm", "name", "description")
        qty = get_any(item, "cnt", "qty", "quantity")
        price = get_any(item, "price", "unit_price")
        line_total = get_any(item, "sub_total", "total", "line_total")
        line_items.append(
            ParsedLineItem(
                description=str(desc) if desc else None,
                quantity=_normalize_amount(str(qty)) if qty else None,
                unit_price=_normalize_amount(str(price)) if price else None,
                line_total=_normalize_amount(str(line_total)) if line_total else None,
            )
        )

    return ParsedInvoice(
        vendor_name=str(vendor) if vendor else None,
        invoice_number=str(invoice_number) if invoice_number else None,
        invoice_date=str(invoice_date) if invoice_date else None,
        total_amount=total_amount,
        line_items=line_items,
    )
