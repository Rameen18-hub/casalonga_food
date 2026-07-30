"""
Image preprocessing pipeline for scanned/photographed invoices.

Handles the core engineering challenge of this project: invoices coming in
rotated, skewed, noisy, or at odd contrast levels must still be OCR-readable.

Pipeline:
    1. Load (grayscale)
    2. Correct 90/180/270-degree orientation
    3. Denoise
    4. Deskew (detect + correct small rotation angle)
    5. Upscale small images (OCR engines do better on higher DPI)
    6. Adaptive threshold (binarize for cleaner OCR)
"""
from __future__ import annotations

import cv2
import numpy as np


def to_grayscale(image: np.ndarray) -> np.ndarray:
    if len(image.shape) == 3:
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return image


def denoise(gray: np.ndarray) -> np.ndarray:
    return cv2.fastNlMeansDenoising(gray, h=10, templateWindowSize=7, searchWindowSize=21)


def deskew(gray: np.ndarray) -> tuple[np.ndarray, float]:
    """
    Detects the dominant skew angle of text in the image and rotates the
    image to correct it. Returns (corrected_image, angle_used).

    Approach: threshold the image to isolate text/ink pixels, find the
    minimum-area bounding rectangle around all non-zero pixels, and use its
    angle to determine the rotation needed.
    """
    thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thresh > 0))

    if coords.shape[0] < 20:
        # Not enough ink pixels to reliably estimate skew — skip.
        return gray, 0.0

    angle = cv2.minAreaRect(coords)[-1]

    # cv2.minAreaRect returns angle in [-90, 0); normalize to a small
    # rotation correction rather than blindly rotating a near-square box.
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle

    # Skip correction for negligible skew to avoid introducing artifacts.
    if abs(angle) < 0.3:
        return gray, 0.0

    (h, w) = gray.shape[:2]
    center = (w // 2, h // 2)
    rotation_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(
        gray, rotation_matrix, (w, h),
        flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE,
    )
    return rotated, float(angle)


def correct_orientation_90(gray: np.ndarray) -> np.ndarray:
    """
    Some scans come in fully rotated (90/180/270 degrees) rather than
    lightly skewed. This uses Tesseract's own orientation detection (OSD)
    as a coarse pre-pass. Falls back silently if OSD is inconclusive.
    """
    try:
        import pytesseract
        osd = pytesseract.image_to_osd(gray)
        rotate_deg = 0
        for line in osd.splitlines():
            if line.startswith("Rotate:"):
                rotate_deg = int(line.split(":")[1].strip())
                break
        if rotate_deg in (90, 180, 270):
            rot_map = {
                90: cv2.ROTATE_90_COUNTERCLOCKWISE,
                180: cv2.ROTATE_180,
                270: cv2.ROTATE_90_CLOCKWISE,
            }
            return cv2.rotate(gray, rot_map[rotate_deg])
    except Exception:
        # OSD can fail on very sparse/noisy images — that's fine, continue
        # with the image as-is rather than failing the whole pipeline.
        pass
    return gray


def adaptive_threshold(gray: np.ndarray) -> np.ndarray:
    return cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, blockSize=31, C=15,
    )


def upscale_if_small(gray: np.ndarray, min_width: int = 1500) -> np.ndarray:
    h, w = gray.shape[:2]
    if w < min_width:
        scale = min_width / w
        gray = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)
    return gray


def preprocess_for_ocr(image: np.ndarray) -> np.ndarray:
    """Full pipeline: grayscale -> orientation fix -> denoise -> deskew -> upscale -> threshold."""
    gray = to_grayscale(image)
    gray = correct_orientation_90(gray)
    gray = denoise(gray)
    gray, _angle = deskew(gray)
    gray = upscale_if_small(gray)
    thresholded = adaptive_threshold(gray)
    return thresholded
