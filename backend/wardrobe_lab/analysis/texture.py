"""`texture.glcm_fft`: visual complexity of the isolated item (ARCHITECTURE.md, "Texture").

All on L* (CIELAB lightness) inside the mask eroded by 3 px.

Denoise (v1.1): for the co-occurrence matrices and the entropy, L* is first smoothed with a
Gaussian of σ = 1 px, mask-aware (normalised convolution: only item pixels contribute), so
sensor noise and JPEG blocking move them less. The frequency measures use unsmoothed L*.

1. Grey-level co-occurrence matrices: L* quantised to 32 levels, distances {1, 4},
   angles {0°, 45°, 90°, 135°}, counting only pairs whose two pixels are both in the item;
   symmetric and normalised. Contrast, homogeneity, energy and correlation per matrix
   (scikit-image definitions), and their means.
2. Shannon entropy of the L* histogram (64 bins over 0–100), in bits.
3. Frequency content: the largest square that fits entirely inside the item (so the
   outline adds no energy), mean removed, Hann-windowed, FFT. Reported: the high-frequency
   energy as an RMS amplitude in L* units (v1.1; by Parseval, the square root of the mean
   power above 0.1 cycles/px, corrected for the window), the share of spectral energy above
   0.1 cycles/px, and the dominant period from the peak of the radially averaged power
   spectrum, with the peak's prominence.

Why the RMS (v1.1): the share is a ratio. On a plain item almost all of the little energy
there is comes from sensor noise, which is high-frequency, so a plain item scored the
highest share (v1.0). The RMS weights the share by the patch's total AC power: plain items
score near the noise level (about 1 L*), prints well above it.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from wardrobe_lab.analysis.base import ItemContext, Measured, register
from wardrobe_lab.analysis.colour_space import lab_from_srgb

ANGLES = {0: (0, 1), 45: (-1, 1), 90: (-1, 0), 135: (-1, -1)}  # (dy, dx) per unit distance


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else float(round(float(x), nd))


def erode(mask: NDArray[np.uint8], px: int) -> NDArray[np.bool_]:
    m = (mask > 0).astype(np.uint8)
    if px > 0:
        return np.asarray(cv2.erode(m, np.ones((2 * px + 1, 2 * px + 1), np.uint8))) > 0
    return m > 0


def lightness(pixels: NDArray[np.uint8]) -> NDArray[np.float64]:
    """L* of every pixel (H×W), exact sRGB → CIELAB (D65)."""
    h, w, _ = pixels.shape
    return lab_from_srgb(pixels.reshape(-1, 3))[:, 0].reshape(h, w)


def quantise(l_star: NDArray[np.float64], levels: int) -> NDArray[np.int64]:
    return np.clip(np.floor(l_star / 100.0 * levels), 0, levels - 1).astype(np.int64)


def glcm(
    q: NDArray[np.int64], valid: NDArray[np.bool_], levels: int, d: int, angle: int
) -> NDArray[np.float64]:
    """Symmetric, normalised co-occurrence matrix of pairs (p, p + d·direction), both valid."""
    dy, dx = ANGLES[angle][0] * d, ANGLES[angle][1] * d
    h, w = q.shape
    ys = slice(max(0, -dy), h - max(0, dy))
    xs = slice(max(0, -dx), w - max(0, dx))
    ys2 = slice(ys.start + dy, ys.stop + dy)
    xs2 = slice(xs.start + dx, xs.stop + dx)
    both = valid[ys, xs] & valid[ys2, xs2]
    a = q[ys, xs][both]
    b = q[ys2, xs2][both]
    m = np.bincount(a * levels + b, minlength=levels * levels).reshape(levels, levels).astype(float)
    m = m + m.T
    total = m.sum()
    return np.asarray(m / total if total > 0 else m, dtype=np.float64)


def glcm_props(p: NDArray[np.float64]) -> dict[str, float]:
    n = p.shape[0]
    i, j = np.mgrid[0:n, 0:n].astype(float)
    contrast = float((p * (i - j) ** 2).sum())
    homogeneity = float((p / (1.0 + (i - j) ** 2)).sum())
    asm = float((p**2).sum())
    mu = float((i * p).sum())
    var = float(((i - mu) ** 2 * p).sum())
    # A single grey level has no variance; scikit-image reports correlation 1 then.
    corr = 1.0 if var < 1e-15 else float(((i - mu) * (j - mu) * p).sum() / var)
    return {
        "contrast": contrast,
        "homogeneity": homogeneity,
        "energy": float(np.sqrt(asm)),
        "correlation": corr,
    }


def denoise(
    l_star: NDArray[np.float64], inside: NDArray[np.bool_], sigma: float
) -> NDArray[np.float64]:
    """Mask-aware Gaussian smoothing: Σ g·L·m ÷ Σ g·m, so the backdrop never bleeds in.
    Pixels outside the mask are returned unchanged. σ = 0 returns L* as it is."""
    if sigma <= 0:
        return l_star
    m = inside.astype(np.float64)
    num = np.asarray(cv2.GaussianBlur(l_star * m, (0, 0), sigma, borderType=cv2.BORDER_REFLECT))
    den = np.asarray(cv2.GaussianBlur(m, (0, 0), sigma, borderType=cv2.BORDER_REFLECT))
    out = np.where(inside & (den > 1e-9), num / np.maximum(den, 1e-9), l_star)
    return np.asarray(out, dtype=np.float64)


def entropy_bits(values: NDArray[np.float64], bins: int) -> float:
    h, _ = np.histogram(values, bins=bins, range=(0.0, 100.0))
    p = h[h > 0] / h.sum()
    return float(-(p * np.log2(p)).sum()) if p.size else 0.0


def inscribed_square(valid: NDArray[np.bool_]) -> tuple[int, int, int]:
    """Largest axis-aligned square of valid pixels: (x, y, side). First found on ties."""
    padded = np.pad(valid.astype(np.uint8), 1)
    # Chessboard distance to the nearest invalid pixel: a (2d − 1)-wide square fits around it.
    dist = np.asarray(cv2.distanceTransform(padded, cv2.DIST_C, 3))[1:-1, 1:-1]
    d = int(np.max(dist))
    if d <= 0:
        return 0, 0, 0
    cy, cx = np.unravel_index(int(np.argmax(dist)), dist.shape)
    half = d - 1
    return int(cx) - half, int(cy) - half, 2 * half + 1


def band_rms(
    power: NDArray[np.float64], window: NDArray[np.float64], cutoff: float
) -> tuple[float, float]:
    """(RMS amplitude above `cutoff` cycles/px, RMS of all AC power), in the patch's units.

    Parseval for numpy's unnormalised FFT: Σ|X|² = N·Σx², N = n² pixels. Dividing by
    N·Σw² instead of N² undoes the Hann window's loss of energy (on average)."""
    n = power.shape[0]
    f = np.fft.fftfreq(n)
    r = np.sqrt(f[None, :] ** 2 + f[:, None] ** 2)
    scale = n * n * float((window**2).sum())
    if scale <= 0:
        return 0.0, 0.0
    return (
        float(np.sqrt(power[r > cutoff].sum() / scale)),
        float(np.sqrt(power[r > 0].sum() / scale)),
    )


def hann2(n: int) -> NDArray[np.float64]:
    return np.asarray(np.outer(np.hanning(n), np.hanning(n)), dtype=np.float64)


def spectrum(
    patch: NDArray[np.float64], cutoff: float
) -> tuple[float, float | None, float | None, NDArray[np.float64], NDArray[np.float64]]:
    """(high-frequency share, dominant period px, peak prominence, radial profile, power)."""
    n = patch.shape[0]
    win = hann2(n)
    power = np.abs(np.fft.fft2((patch - patch.mean()) * win)) ** 2
    f = np.fft.fftfreq(n)
    r = np.sqrt(f[None, :] ** 2 + f[:, None] ** 2)
    ac = power[r > 0]
    total = float(ac.sum())
    ring = np.rint(r * n).astype(int)
    counts = np.bincount(ring.ravel(), minlength=n)
    sums = np.bincount(ring.ravel(), weights=power.ravel(), minlength=n)
    profile = np.where(counts > 0, sums / np.maximum(counts, 1), 0.0)[: n // 2 + 1]
    # Below about 1e-9 of the signal's own scale the patch is flat: nothing to measure.
    if total <= 1e-9 * max(1.0, float((patch**2).sum())) * n * n or total == 0:
        return 0.0, None, None, profile, power
    hf = float(power[r > cutoff].sum() / total)
    lo = 2  # skip the lowest rings: the window and residual shading live there
    band = profile[lo:]
    if band.size == 0:
        return hf, None, None, profile, power
    k = lo + int(np.argmax(band))
    med = float(np.median(band))
    prominence = float(profile[k] / med) if med > 0 else None
    return hf, n / k, prominence, profile, power


def spectrum_image(power: NDArray[np.float64], size: int) -> NDArray[np.uint8]:
    """Centred log-power image, scaled to 0–255, for figures."""
    lp = np.log1p(np.fft.fftshift(power))
    lo, hi = float(np.min(lp)), float(np.max(lp))
    img = np.zeros_like(lp) if hi <= lo else (lp - lo) / (hi - lo) * 255.0
    out = cv2.resize(img.astype(np.float32), (size, size), interpolation=cv2.INTER_AREA)
    return np.asarray(np.clip(np.rint(out), 0, 255), dtype=np.uint8)


class TextureGlcmFft:
    name = "texture.glcm_fft"
    version = "1.1.0"
    requires: tuple[str, ...] = ()
    summary = (
        "Visual complexity from lightness (L*): grey-level co-occurrence statistics "
        "(contrast, homogeneity, energy, correlation; 32 levels, distances 1 and 4, four "
        "directions) and entropy of the L* histogram, both after a mask-aware Gaussian "
        "denoise (σ 1 px); and the frequency content of the largest square inside the item "
        "(high-frequency energy as RMS L* above 0.1 cycles/px, its share of all energy, "
        "dominant period)."
    )
    limitations: tuple[str, ...] = (
        "Lightness only: two prints in different colours but equal lightness look alike here.",
        "Fabric weave, folds and photo noise add texture of their own; photograph items flat "
        "and evenly lit, at a similar distance.",
        "Periods and pixel distances are at the working scale (long side 1024 px), so they "
        "depend on how much of the frame the item fills.",
        "The frequency measures use one square patch; a print that changes across the item is "
        "represented by that patch only.",
        "The denoise also softens the finest real detail (about 2 px and below), and a JPEG "
        "re-save still moves entropy and homogeneity a little (see the tests for the bounds).",
        "The high-frequency share is kept for reference; on plain items it is mostly noise. "
        "Use the high-frequency energy (RMS) to compare items.",
    )
    default_params: Mapping[str, Any] = {
        "erode_px": 3,
        "denoise_sigma_px": 1.0,
        "min_pixels": 500,
        "levels": 32,
        "distances": [1, 4],
        "angles": [0, 45, 90, 135],
        "entropy_bins": 64,
        "fft_cutoff": 0.1,
        "fft_min_side": 32,
        "fft_max_side": 512,
        "spectrum_size": 128,
    }

    def run(self, ctx: ItemContext, params: Mapping[str, Any]) -> Measured:
        t0 = time.perf_counter()
        p = dict(params)

        def done(**kw: Any) -> Measured:
            return Measured(params=p, duration_ms=round((time.perf_counter() - t0) * 1000), **kw)

        valid = erode(ctx.mask, int(p["erode_px"]))
        n = int(valid.sum())
        if n < p["min_pixels"]:
            return done(
                status="failed",
                failure_reason=(
                    f"too few item pixels to measure texture ({n}; "
                    f"at least {p['min_pixels']} needed)"
                ),
            )
        l_star = lightness(ctx.pixels)
        smooth = denoise(l_star, ctx.mask > 0, float(p["denoise_sigma_px"]))
        levels = int(p["levels"])
        q = quantise(smooth, levels)
        table = []
        for d in p["distances"]:
            for a in p["angles"]:
                if a not in ANGLES:
                    raise ValueError(f"angle must be one of {sorted(ANGLES)}")
                props = glcm_props(glcm(q, valid, levels, int(d), int(a)))
                table.append(
                    {"distance": int(d), "angle": int(a), **{k: _r(v) for k, v in props.items()}}
                )
        means = {
            k: _r(float(np.mean(np.array([row[k] for row in table], dtype=np.float64))))
            for k in ("contrast", "homogeneity", "energy", "correlation")
        }
        by_distance = {
            str(d): {
                k: _r(
                    float(
                        np.mean(
                            np.array(
                                [row[k] for row in table if row["distance"] == d], dtype=np.float64
                            )
                        )
                    )
                )
                for k in ("contrast", "homogeneity", "energy", "correlation")
            }
            for d in p["distances"]
        }
        ent = entropy_bits(smooth[valid], int(p["entropy_bins"]))

        x, y, side = inscribed_square(valid)
        side = min(side, int(p["fft_max_side"]))
        artefacts: dict[str, NDArray[np.uint8]] = {}
        fft: dict[str, Any]
        if side < p["fft_min_side"]:
            fft = {
                "patch": None,
                "high_freq_rms": None,
                "ac_rms": None,
                "high_freq_share": None,
                "period_px": None,
                "peak_prominence": None,
                "profile": None,
                "note": f"no square of at least {p['fft_min_side']} px fits inside the item",
            }
        else:
            patch = l_star[y : y + side, x : x + side]
            hf, period, prom, profile, power = spectrum(patch, float(p["fft_cutoff"]))
            hf_rms, ac_rms = band_rms(power, hann2(side), float(p["fft_cutoff"]))
            artefacts["spectrum"] = spectrum_image(power, int(p["spectrum_size"]))
            fft = {
                "patch": {"x": x, "y": y, "side": side},
                "high_freq_rms": _r(hf_rms),
                "ac_rms": _r(ac_rms),
                "high_freq_share": _r(hf),
                "period_px": _r(period, 2),
                "peak_prominence": _r(prom, 2),
                "profile": [_r(float(v), 6) for v in profile],
                "note": None,
            }
        return done(
            status="ok",
            values={
                "n_pixels": n,
                "glcm": {
                    "levels": levels,
                    "table": table,
                    "mean": means,
                    "by_distance": by_distance,
                },
                "entropy_bits": _r(ent),
                "fft": fft,
            },
            artefacts=artefacts,
        )

    def summarise(self, values: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "entropy_bits": values["entropy_bits"],
            "glcm_contrast": values["glcm"]["mean"]["contrast"],
            "glcm_homogeneity": values["glcm"]["mean"]["homogeneity"],
            "high_freq_share": values["fft"]["high_freq_share"],
            "high_freq_rms": values["fft"].get("high_freq_rms"),
            "period_px": values["fft"]["period_px"],
        }


TEXTURE = register(TextureGlcmFft())
