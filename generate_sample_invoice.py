"""
Generates a synthetic sample invoice PNG for testing/demoing the pipeline
without needing a real scanned document. Also generates a slightly
rotated version to exercise the deskew step.

Usage:
    python scripts/generate_sample_invoice.py
"""
from PIL import Image, ImageDraw, ImageFont
import os

OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "sample_data")
os.makedirs(OUT_DIR, exist_ok=True)


def build_invoice_image() -> Image.Image:
    img = Image.new("RGB", (1000, 1300), "white")
    draw = ImageDraw.Draw(img)

    try:
        font_bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28)
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
        font_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
    except Exception:
        font_bold = font = font_small = ImageFont.load_default()

    y = 40
    draw.text((40, y), "Casalonga Alimentari S.r.l.", font=font_bold, fill="black")
    y += 45
    draw.text((40, y), "Fornitore: Fresh Valley Produce Ltd", font=font, fill="black")
    y += 30
    draw.text((40, y), "123 Market Street, Milan, Italy", font=font_small, fill="black")
    y += 50
    draw.text((40, y), "Invoice Number: INV-2026-0417", font=font, fill="black")
    y += 30
    draw.text((40, y), "Invoice Date: 12/03/2026", font=font, fill="black")
    y += 60

    draw.text((40, y), "Description          Qty     Unit Price    Total", font=font_small, fill="black")
    y += 30
    draw.line((40, y, 960, y), fill="black", width=1)
    y += 15
    rows = [
        ("Tomatoes crate",  "10",  "15.00",  "150.00"),
        ("Olive oil 5L",     "4",  "22.50",   "90.00"),
        ("Mozzarella 1kg",   "8",  "9.75",    "78.00"),
    ]
    for desc, qty, unit, total in rows:
        line = f"{desc:<20}  {qty:>5}  {unit:>10}  {total:>10}"
        draw.text((40, y), line, font=font_small, fill="black")
        y += 30

    y += 20
    draw.line((40, y, 960, y), fill="black", width=1)
    y += 20
    draw.text((40, y), "Subtotal: 318.00", font=font, fill="black")
    y += 30
    draw.text((40, y), "Tax (10%): 31.80", font=font, fill="black")
    y += 30
    draw.text((40, y), "Total: 349.80 EUR", font=font_bold, fill="black")

    return img


if __name__ == "__main__":
    invoice = build_invoice_image()
    straight_path = os.path.join(OUT_DIR, "sample_invoice.png")
    invoice.save(straight_path)
    print(f"Saved: {straight_path}")

    # Rotated version to exercise the deskew step in preprocessing.
    rotated = invoice.rotate(4, expand=True, fillcolor="white")
    rotated_path = os.path.join(OUT_DIR, "sample_invoice_skewed.png")
    rotated.save(rotated_path)
    print(f"Saved: {rotated_path}")
