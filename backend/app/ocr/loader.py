"""
Loads an uploaded invoice file (image or PDF) into a list of OpenCV
(numpy) images — one per page. PDFs are rendered at 300 DPI via PyMuPDF
so scanned multi-page invoices work the same as single images.
"""
from __future__ import annotations

from pathlib import Path
from typing import List

import cv2
import numpy as np


def load_pages(file_path: str) -> List[np.ndarray]:
    ext = Path(file_path).suffix.lower()

    if ext == ".pdf":
        return _load_pdf_pages(file_path)

    image = cv2.imread(file_path)
    if image is None:
        raise ValueError(f"Could not read image file: {file_path}")
    return [image]


def _load_pdf_pages(file_path: str, dpi: int = 300) -> List[np.ndarray]:
    import fitz  # PyMuPDF

    pages = []
    zoom = dpi / 72
    matrix = fitz.Matrix(zoom, zoom)

    doc = fitz.open(file_path)
    try:
        for page in doc:
            pix = page.get_pixmap(matrix=matrix)
            img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                pix.height, pix.width, pix.n
            )
            if pix.n == 4:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGBA2BGR)
            elif pix.n == 3:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
            pages.append(img_array)
    finally:
        doc.close()

    if not pages:
        raise ValueError(f"PDF has no pages: {file_path}")
    return pages
