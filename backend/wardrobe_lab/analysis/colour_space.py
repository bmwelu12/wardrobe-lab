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


# --- Exact conversions for reported colours (IEC 61966-2-1 sRGB, D65, CIE 1976 L*a*b*) ---

SRGB_TO_XYZ = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ],
    dtype=np.float64,
)
XYZ_TO_SRGB = np.linalg.inv(SRGB_TO_XYZ)
D65_WHITE = np.array([0.95047, 1.0, 1.08883], dtype=np.float64)
_EPS = (6 / 29) ** 3
_KAPPA = 3 * (6 / 29) ** 2


def lab_from_srgb(rgb: NDArray[np.uint8] | NDArray[np.floating]) -> NDArray[np.float64]:
    """sRGB (0–255, last axis RGB) → CIELAB (D65), in float64. Any leading shape."""
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = lin @ SRGB_TO_XYZ.T / D65_WHITE
    f = np.where(xyz > _EPS, np.cbrt(xyz), xyz / _KAPPA + 4 / 29)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def srgb_from_lab(lab: NDArray[np.floating]) -> tuple[NDArray[np.int64], NDArray[np.bool_]]:
    """CIELAB (D65) → sRGB 0–255 integers, plus a flag for colours outside the sRGB gamut
    (those are clipped)."""
    lab = np.asarray(lab, dtype=np.float64)
    fy = (lab[..., 0] + 16) / 116
    fx = fy + lab[..., 1] / 500
    fz = fy - lab[..., 2] / 200
    f = np.stack([fx, fy, fz], axis=-1)
    xyz = np.where(f > 6 / 29, f**3, _KAPPA * (f - 4 / 29)) * D65_WHITE
    lin = xyz @ XYZ_TO_SRGB.T
    out_of_gamut = np.any((lin < -1e-4) | (lin > 1 + 1e-4), axis=-1)
    lin = np.clip(lin, 0.0, 1.0)
    c = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055)
    return np.rint(c * 255).astype(np.int64), out_of_gamut


def hex_from_srgb(rgb: NDArray[np.integer] | tuple[int, int, int]) -> str:
    r, g, b = (int(v) for v in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def srgb_from_hex(code: str) -> tuple[int, int, int]:
    n = int(code.lstrip("#"), 16)
    return (n >> 16) & 255, (n >> 8) & 255, n & 255


def delta_e00(
    lab1: NDArray[np.floating],
    lab2: NDArray[np.floating],
    kL: float = 1.0,
    kC: float = 1.0,
    kH: float = 1.0,
) -> NDArray[np.float64]:
    """CIEDE2000 colour difference (Sharma, Wu & Dalal 2005). Broadcasts over leading axes."""
    lab1 = np.asarray(lab1, dtype=np.float64)
    lab2 = np.asarray(lab2, dtype=np.float64)
    L1, a1, b1 = lab1[..., 0], lab1[..., 1], lab1[..., 2]
    L2, a2, b2 = lab2[..., 0], lab2[..., 1], lab2[..., 2]

    c_bar = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    c7 = c_bar**7
    g = 0.5 * (1 - np.sqrt(c7 / (c7 + 25.0**7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360
    h1p = np.where(c1p == 0, 0.0, h1p)
    h2p = np.where(c2p == 0, 0.0, h2p)

    d_lp = L2 - L1
    d_cp = c2p - c1p
    zero = (c1p * c2p) == 0
    dh = h2p - h1p
    dh = np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh))
    dh = np.where(zero, 0.0, dh)
    d_hp = 2 * np.sqrt(c1p * c2p) * np.sin(np.radians(dh / 2))

    l_bar = (L1 + L2) / 2
    c_barp = (c1p + c2p) / 2
    h_sum = h1p + h2p
    h_barp = np.where(
        zero,
        h_sum,
        np.where(
            np.abs(h1p - h2p) <= 180,
            h_sum / 2,
            np.where(h_sum < 360, (h_sum + 360) / 2, (h_sum - 360) / 2),
        ),
    )
    t = (
        1
        - 0.17 * np.cos(np.radians(h_barp - 30))
        + 0.24 * np.cos(np.radians(2 * h_barp))
        + 0.32 * np.cos(np.radians(3 * h_barp + 6))
        - 0.20 * np.cos(np.radians(4 * h_barp - 63))
    )
    d_theta = 30 * np.exp(-(((h_barp - 275) / 25) ** 2))
    cp7 = c_barp**7
    r_c = 2 * np.sqrt(cp7 / (cp7 + 25.0**7))
    s_l = 1 + 0.015 * (l_bar - 50) ** 2 / np.sqrt(20 + (l_bar - 50) ** 2)
    s_c = 1 + 0.045 * c_barp
    s_h = 1 + 0.015 * c_barp * t
    r_t = -np.sin(np.radians(2 * d_theta)) * r_c
    tl, tc, th = d_lp / (kL * s_l), d_cp / (kC * s_c), d_hp / (kH * s_h)
    return np.asarray(np.sqrt(tl**2 + tc**2 + th**2 + r_t * tc * th), dtype=np.float64)
