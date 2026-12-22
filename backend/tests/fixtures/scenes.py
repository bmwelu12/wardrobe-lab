"""Synthetic product photographs with known ground-truth masks.

Each scene is an item with a procedural print on a backdrop, optionally with
a soft shadow, sensor noise and uneven light. The true mask is known exactly,
so segmentation can be scored by intersection over union.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

W, H = 768, 1024


@dataclass(frozen=True)
class Scene:
    name: str
    pixels: NDArray[np.uint8]
    truth: NDArray[np.uint8]


def _rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def coat_mask() -> NDArray[np.uint8]:
    m = np.zeros((H, W), np.uint8)
    pts = np.array(
        [
            (250, 150),
            (518, 150),
            (640, 280),
            (600, 330),
            (550, 290),
            (565, 900),
            (203, 900),
            (218, 290),
            (168, 330),
            (128, 280),
        ],
        np.int32,
    )
    cv2.fillPoly(m, [pts], 1)
    return m


def bag_mask() -> NDArray[np.uint8]:
    m = np.zeros((H, W), np.uint8)
    cv2.rectangle(m, (180, 420), (590, 820), 1, -1)
    cv2.ellipse(m, (385, 420), (130, 150), 0, 180, 360, 1, 28)  # handle with an open gap
    return m


def scarf_mask() -> NDArray[np.uint8]:
    m = np.zeros((H, W), np.uint8)
    cv2.rectangle(m, (300, 100), (470, 930), 1, -1)
    return m


def leopard(seed: int, ground: tuple[int, int, int] = (196, 154, 108)) -> NDArray[np.uint8]:
    rng = _rng(seed)
    img = np.full((H, W, 3), ground, np.uint8)
    for _ in range(420):
        x, y, r = int(rng.integers(0, W)), int(rng.integers(0, H)), int(rng.integers(8, 18))
        cv2.ellipse(img, (x, y), (r, int(r * 0.8)), 0, 0, 360, (28, 20, 16), max(2, r // 3))
        cv2.ellipse(img, (x, y), (r // 2, r // 3), 0, 0, 360, (120, 80, 48), -1)
    return img


def zebra() -> NDArray[np.uint8]:
    yy, xx = np.mgrid[0:H, 0:W]
    v = np.sin(xx / 18 + 2.0 * np.sin(yy / 90))
    return np.where(v[..., None] > 0, [240, 236, 228], [18, 16, 15]).astype(np.uint8)


def compose(
    pattern: NDArray[np.uint8],
    truth: NDArray[np.uint8],
    *,
    backdrop: tuple[int, int, int] = (226, 222, 214),
    shadow: bool = True,
    noise: float = 3.0,
    vignette: float = 0.06,
    seed: int = 0,
) -> NDArray[np.uint8]:
    rng = _rng(seed)
    img = np.empty((H, W, 3), np.float32)
    img[:] = backdrop
    if shadow:
        s = cv2.GaussianBlur(np.roll(truth, (14, 10), (0, 1)).astype(np.float32), (0, 0), 14)
        img *= (1 - 0.18 * s)[..., None]
    if vignette:
        yy, xx = np.mgrid[0:H, 0:W]
        r = np.hypot((xx - W / 2) / W, (yy - H / 2) / H)
        img *= (1 - vignette * r / r.max())[..., None]
    t = truth.astype(bool)
    img[t] = pattern[t]
    img += rng.normal(0, noise, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


def scenes() -> list[Scene]:
    return [
        Scene("leopard coat", compose(leopard(1), coat_mask(), seed=1), coat_mask()),
        Scene(
            "zebra scarf on grey",
            compose(zebra(), scarf_mask(), backdrop=(150, 150, 152), seed=2),
            scarf_mask(),
        ),
        Scene("leopard bag with handle", compose(leopard(3), bag_mask(), seed=3), bag_mask()),
        Scene(
            "leopard coat on grey",
            compose(leopard(4), coat_mask(), backdrop=(160, 160, 162), seed=4),
            coat_mask(),
        ),
        Scene(
            "black scarf, no shadow",
            compose(np.full((H, W, 3), 20, np.uint8), scarf_mask(), shadow=False, seed=5),
            scarf_mask(),
        ),
    ]


def camel_on_beige() -> Scene:
    """Hard case: a plain camel item on a beige backdrop (low contrast)."""
    truth = scarf_mask()
    pix = compose(
        np.full((H, W, 3), (205, 180, 145), np.uint8), truth, backdrop=(214, 196, 168), seed=6
    )
    return Scene("camel on beige", pix, truth)


def zebra_on_cream() -> Scene:
    """Hard case: white stripes nearly the colour of a cream backdrop."""
    return Scene("zebra on cream", compose(zebra(), scarf_mask(), seed=8), scarf_mask())


def busy_backdrop() -> Scene:
    truth = coat_mask()
    rng = _rng(7)
    bg = rng.integers(40, 220, (H // 16, W // 16, 3)).astype(np.uint8)
    bg = cv2.resize(bg, (W, H), interpolation=cv2.INTER_NEAREST)
    pix = bg.copy()
    pix[truth.astype(bool)] = leopard(7)[truth.astype(bool)]
    return Scene("busy backdrop", pix, truth)


def leopard_coat_detail() -> Scene:
    """A close view of the first leopard coat (M14): the same print and colours at twice the
    scale, on the same silhouette, so it isolates like the front."""
    pattern = leopard(1)
    h, w = pattern.shape[:2]
    big = cv2.resize(pattern[: h // 2, : w // 2], (w, h), interpolation=cv2.INTER_NEAREST)
    return Scene("leopard coat detail", compose(big, coat_mask(), seed=11), coat_mask())
