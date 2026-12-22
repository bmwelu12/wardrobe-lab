"""`colour.correction`: grey-card colour correction for a photo session (ARCHITECTURE.md,
"Photo sessions and colour correction").

In one photograph per session the owner draws a rectangle round an 18 % grey card. The
card is checked, then gives one correction for every photograph in the session:

1. **Patch.** The rectangle shrunk by 15 % on every side (so the card's edge, border
   and any shadow at the rim stay out), in the working image (sRGB, 8 bit).
2. **Checks.** Refused, with the reason, when the patch is too small (under 16 px a
   side); clipped (more than 0.5 % of its pixels at 250 or above, or 5 or below, in any
   channel: their true value is unknown); too dark (mean L* under 15); unevenly lit (the
   brightest and darkest of a 3 × 3 grid of blocks differ by more than 6 % in
   luminance); or not uniform (standard deviation of L* above 4: texture, print or
   something else inside the rectangle).
3. **Gains.** In linear RGB (sRGB primaries, D65), the patch mean m = (m_R, m_G, m_B) and
   its luminance Y = 0.2126·m_R + 0.7152·m_G + 0.0722·m_B. White balance makes the card
   neutral at the same luminance: w_c = Y ÷ m_c. Exposure brings it to the card's
   nominal lightness, L* 50 (Y_t = 0.1842): e = Y_t ÷ Y. Each channel is multiplied by
   g_c = e·w_c.
4. **Apply.** Every pixel: sRGB → linear, × g, clipped to 0–1, → sRGB, rounded to 8 bit.
   The share of pixels clipped by the correction is reported.

Pure functions: no files, no database. Any change to the output for the same input needs a
new version.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from wardrobe_lab.analysis.colour_space import lab_from_srgb

NAME = "colour.correction"
VERSION = "1.0.0"
LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float64)

DEFAULT_PARAMS: Mapping[str, Any] = {
    "card": "18% grey",
    "card_l_star": 50.0,
    "inset": 0.15,
    "min_side_px": 16,
    "clip_high": 250,
    "clip_low": 5,
    "max_clipped_share": 0.005,
    "min_l_star": 15.0,
    "grid": 3,
    "max_block_spread": 0.06,
    "max_l_sd": 4.0,
}

SUMMARY = (
    "Grey-card correction per photo session: per-channel gains in linear RGB that make an "
    "18 % grey card neutral, and an exposure scale that brings it to L* 50, applied to "
    "every photograph in the session. The card patch is checked for clipping, evenness "
    "and uniformity first."
)
LIMITATIONS = (
    "A diagonal (von Kries-style) correction in sRGB's linear RGB, not in the camera's own "
    "colour space: it neutralises the card exactly, and colours less so the further the "
    "light is from daylight or the more the camera's processing mixed the channels.",
    "One card, one light: photographs in the session must share the light the card saw. "
    "Mixed light (a window and a lamp) cannot be corrected by one set of gains.",
    "The exposure scale makes lightness comparable across sessions only if the card and "
    "the garment are lit alike; a card in the shade of the garment is not.",
    "Highlights already clipped in the photograph stay clipped; the correction can clip "
    "more (the share is reported).",
)


class CardRefused(ValueError):
    """The card patch fails a check; the message says why and what to do."""


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int


def to_linear(srgb: NDArray[np.uint8] | NDArray[np.floating]) -> NDArray[np.float64]:
    c = np.asarray(srgb, dtype=np.float64) / 255.0
    return np.asarray(
        np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4), dtype=np.float64
    )


def to_srgb8(linear: NDArray[np.floating]) -> NDArray[np.uint8]:
    c = np.clip(np.asarray(linear, dtype=np.float64), 0.0, 1.0)
    s = np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)
    return np.asarray(np.clip(np.rint(s * 255.0), 0, 255), dtype=np.uint8)


def y_from_l_star(l_star: float) -> float:
    f = (l_star + 16.0) / 116.0
    return float(f**3 if f > 6 / 29 else 3 * (6 / 29) ** 2 * (f - 4 / 29))


def inner(rect: Rect, shape: tuple[int, ...], inset: float) -> Rect:
    """The rectangle clipped to the image, shrunk by `inset` of its size on every side."""
    h_img, w_img = shape[:2]
    x0, y0 = max(0, rect.x), max(0, rect.y)
    x1, y1 = min(w_img, rect.x + rect.w), min(h_img, rect.y + rect.h)
    dx, dy = round((x1 - x0) * inset), round((y1 - y0) * inset)
    return Rect(x0 + dx, y0 + dy, max(0, x1 - x0 - 2 * dx), max(0, y1 - y0 - 2 * dy))


def check_card(
    pixels: NDArray[np.uint8], rect: Rect, params: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Measure the card patch and derive the gains. Raises CardRefused with the reason."""
    p = {**DEFAULT_PARAMS, **(params or {})}
    r = inner(rect, pixels.shape, float(p["inset"]))
    if min(r.w, r.h) < int(p["min_side_px"]):
        raise CardRefused(
            f"the card patch is too small ({r.w} × {r.h} px inside the margin; at least "
            f"{p['min_side_px']} px a side): draw the rectangle round a larger card, or "
            "photograph it closer"
        )
    patch = pixels[r.y : r.y + r.h, r.x : r.x + r.w].reshape(-1, 3)
    clipped = float(np.mean(np.any((patch >= p["clip_high"]) | (patch <= p["clip_low"]), axis=1)))
    if clipped > float(p["max_clipped_share"]):
        raise CardRefused(
            f"the card is clipped: {clipped:.1%} of its pixels are at the end of the range "
            "in at least one channel, so their true colour is unknown. Lower the exposure "
            "(or add light, if it is the dark end) and photograph the card again"
        )
    lab = lab_from_srgb(patch)
    l_mean, l_sd = float(lab[:, 0].mean()), float(lab[:, 0].std())
    if l_mean < float(p["min_l_star"]):
        raise CardRefused(
            f"the card is too dark to correct reliably (mean L* {l_mean:.1f}; at least "
            f"{p['min_l_star']:g}): add light or raise the exposure"
        )
    if l_sd > float(p["max_l_sd"]):
        raise CardRefused(
            f"the patch is not uniform (L* varies by {l_sd:.1f} sd; at most "
            f"{p['max_l_sd']:g}): is something other than the card inside the rectangle?"
        )
    lin = to_linear(patch).reshape(r.h, r.w, 3)
    g = int(p["grid"])
    blocks = [
        float(
            (
                lin[i * r.h // g : (i + 1) * r.h // g, j * r.w // g : (j + 1) * r.w // g] @ LUMA
            ).mean()
        )
        for i in range(g)
        for j in range(g)
    ]
    spread = (max(blocks) - min(blocks)) / float(np.mean(blocks))
    if spread > float(p["max_block_spread"]):
        raise CardRefused(
            f"the light is uneven across the card: {spread:.1%} from its brightest to its "
            f"darkest part (at most {float(p['max_block_spread']):.0%}). Light it evenly, "
            "keep it out of shadows, or tilt it away from glare"
        )
    m = lin.reshape(-1, 3).mean(axis=0)
    y = float(m @ LUMA)
    y_target = y_from_l_star(float(p["card_l_star"]))
    white_balance = y / m
    exposure = y_target / y
    gains = exposure * white_balance
    return {
        "patch": {"x": r.x, "y": r.y, "w": r.w, "h": r.h},
        "mean_srgb": [round(float(v), 2) for v in patch.mean(axis=0)],
        "mean_linear": [round(float(v), 6) for v in m],
        "mean_lab": [round(float(v), 3) for v in lab.mean(axis=0)],
        "l_sd": round(l_sd, 3),
        "clipped_share": round(clipped, 5),
        "block_spread": round(spread, 5),
        "white_balance": [round(float(v), 6) for v in white_balance],
        "exposure": round(float(exposure), 6),
        "gains": [round(float(v), 6) for v in gains],
        "target_l_star": float(p["card_l_star"]),
        "params": p,
    }


def apply(pixels: NDArray[np.uint8], gains: list[float]) -> tuple[NDArray[np.uint8], float]:
    """The corrected image and the share of pixels the correction clipped in any channel."""
    out = to_linear(pixels) * np.asarray(gains, dtype=np.float64)
    clipped = float(np.mean(np.any(out > 1.0, axis=-1)))
    return to_srgb8(out), clipped
