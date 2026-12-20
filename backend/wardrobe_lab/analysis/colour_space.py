"""Colour-space helpers shared by analyzers."""

from __future__ import annotations

import cv2
import numpy as np
from numpy.typing import NDArray


def srgb_to_lab(pixels: NDArray[np.uint8]) -> NDArray[np.float32]:
    """sRGB (uint8, RGB order) → CIELAB (D65): L in 0–100, a/b roughly −128–127."""
    rgb = pixels.astype(np.float32) / 255.0
    return np.asarray(cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB), dtype=np.float32)


def delta_e76(lab: NDArray[np.float32], ref: NDArray[np.float32]) -> NDArray[np.float32]:
    """CIE76 colour difference (Euclidean distance in CIELAB) to a reference colour.

    Used for segmentation, where speed matters and only large differences count.
    Colour reporting uses CIEDE2000 (M4).
    """
    return np.asarray(np.linalg.norm(lab - ref.reshape(1, 1, 3), axis=2), dtype=np.float32)
