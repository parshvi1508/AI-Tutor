"""Image preprocessing before Surya OCR on scanned pages (spec 5.1).

Each step degrades gracefully to a no-op on failure: a preprocessing bug must
never block OCR of an otherwise-readable page.
"""

from __future__ import annotations

import logging

import numpy as np

logger = logging.getLogger(__name__)

LOW_CONTRAST_THRESHOLD = 40.0


def deskew(image: np.ndarray) -> np.ndarray:
    """Detect skew angle via Hough transform on edges and rotate to correct it."""
    import cv2

    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY) if image.ndim == 3 else image
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=100, minLineLength=100, maxLineGap=10)
    if lines is None:
        return image

    angles = []
    for line in lines:
        x1, y1, x2, y2 = line[0]
        if x2 == x1:
            continue
        angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        if -45 < angle < 45:
            angles.append(angle)

    if not angles:
        return image

    median_angle = float(np.median(angles))
    if abs(median_angle) < 0.1:
        return image

    h, w = image.shape[:2]
    center = (w // 2, h // 2)
    rotation_matrix = cv2.getRotationMatrix2D(center, median_angle, 1.0)
    return cv2.warpAffine(image, rotation_matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def denoise(image: np.ndarray) -> np.ndarray:
    """Bilateral filter: smooths noise while preserving text edges."""
    import cv2

    return cv2.bilateralFilter(image, d=9, sigmaColor=75, sigmaSpace=75)


def binarize_if_low_contrast(image: np.ndarray, threshold: float = LOW_CONTRAST_THRESHOLD) -> np.ndarray:
    """Otsu threshold when the page has low contrast (e.g. faded scans)."""
    import cv2

    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY) if image.ndim == 3 else image
    if float(gray.std()) >= threshold:
        return image

    _, binarized = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return cv2.cvtColor(binarized, cv2.COLOR_GRAY2RGB) if image.ndim == 3 else binarized


def preprocess_for_ocr(image: np.ndarray) -> np.ndarray:
    """Full pipeline: deskew -> denoise -> binarize-if-low-contrast.

    Falls back to the original image if opencv is unavailable or any step
    raises, so a preprocessing failure never blocks OCR.
    """
    try:
        result = deskew(image)
        result = denoise(result)
        result = binarize_if_low_contrast(result)
        return result
    except ImportError:
        logger.warning("opencv-python not installed, skipping OCR preprocessing")
        return image
    except Exception:
        logger.warning("OCR preprocessing failed, using original image", exc_info=True)
        return image
