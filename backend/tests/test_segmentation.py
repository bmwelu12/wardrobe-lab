"""segmentation.grabcut on synthetic photographs with known masks (REQUIREMENTS R2.1, R2.4)."""

import numpy as np
import pytest

from tests.fixtures import scenes as S
from wardrobe_lab.analysis.segmentation import (
    Rect,
    Stroke,
    auto_segment,
    cutout,
    iou,
    outline,
    refine_segment,
)


@pytest.mark.parametrize("scene", S.scenes(), ids=lambda s: s.name)
def test_plain_backdrop_scenes_reach_iou_095(scene: S.Scene) -> None:
    r = auto_segment(scene.pixels)
    assert r.status == "ok" and r.mask is not None and r.quality is not None
    assert iou(r.mask, scene.truth) >= 0.95
    assert r.quality.backdrop_plain
    assert r.quality.warnings() == []
    assert r.quality.coverage == pytest.approx(scene.truth.mean(), abs=0.01)


def test_bag_handle_gap_stays_open() -> None:
    scene = S.scenes()[2]
    r = auto_segment(scene.pixels)
    assert r.mask is not None
    # Centre of the handle loop is backdrop and must not be filled in.
    assert r.mask[340, 385] == 0
    assert r.mask[420 - 150, 385] == 1  # top of the handle itself


def test_segmentation_is_deterministic() -> None:
    scene = S.scenes()[0]
    a, b = auto_segment(scene.pixels), auto_segment(scene.pixels)
    assert a.mask is not None and b.mask is not None
    assert np.array_equal(a.mask, b.mask)
    assert a.quality == b.quality


@pytest.mark.parametrize(
    ("scene", "warning"),
    [
        (S.camel_on_beige(), "close in colour"),
        (S.zebra_on_cream(), "parts of the item may be missing"),
        (S.busy_backdrop(), "busy backdrop"),
    ],
    ids=["camel on beige", "zebra on cream", "busy backdrop"],
)
def test_hard_cases_are_flagged(scene: S.Scene, warning: str) -> None:
    r = auto_segment(scene.pixels)
    assert r.quality is not None
    assert any(warning in w for w in r.quality.warnings())


def test_uniform_photo_fails_with_a_reason() -> None:
    blank = np.full((600, 400, 3), 230, np.uint8)
    r = auto_segment(blank)
    assert r.status == "failed" and r.mask is None
    assert r.failure_reason == "the photo is uniform: no item to isolate"


def test_print_filling_the_frame_is_flagged() -> None:
    # A fabric close-up with no backdrop: the ground colour looks like backdrop,
    # so only motifs are found. That must be flagged, never passed off silently.
    r = auto_segment(S.leopard(9))
    assert r.quality is not None
    assert any("parts of the item may be missing" in w for w in r.quality.warnings())


def test_mask_covering_nearly_everything_fails() -> None:
    scene = S.scenes()[0]
    r = refine_segment(
        scene.pixels, None, Rect(0, 0, S.W, S.H), [Stroke("item", 2000, [(384, 512)])]
    )
    assert r.status == "failed"
    assert r.failure_reason is not None and "covers" in r.failure_reason


def test_item_touching_edge_is_flagged() -> None:
    truth = np.zeros((S.H, S.W), np.uint8)
    truth[200:, 250:520] = 1  # runs off the bottom of the frame
    pix = S.compose(S.leopard(10), truth, seed=10)
    r = auto_segment(pix)
    assert r.quality is not None and r.quality.touches_edge
    assert any("edge" in w for w in r.quality.warnings())


LOOSE_FRAME = Rect(285, 85, 200, 860)


def test_strokes_rescue_light_stripes_on_cream() -> None:
    scene = S.zebra_on_cream()
    auto = auto_segment(scene.pixels)
    assert auto.mask is not None and iou(auto.mask, scene.truth) < 0.5
    strokes = [Stroke("item", 20, [(x, 130), (x, 900)]) for x in (320, 385, 450)]
    r = refine_segment(scene.pixels, auto.mask, LOOSE_FRAME, strokes)
    assert r.status == "ok" and r.mask is not None
    assert iou(r.mask, scene.truth) >= 0.95
    assert r.quality is not None and r.quality.rect_source == "owner"


def test_background_strokes_trim_a_low_contrast_mask() -> None:
    scene = S.camel_on_beige()
    framed = refine_segment(scene.pixels, None, LOOSE_FRAME, [])
    assert framed.mask is not None
    bg = [
        Stroke("background", 10, [(291, 90), (291, 940)]),
        Stroke("background", 10, [(480, 90), (480, 940)]),
        Stroke("background", 10, [(290, 92), (480, 92)]),
        Stroke("background", 10, [(290, 938), (480, 938)]),
    ]
    r = refine_segment(scene.pixels, framed.mask, None, bg)
    assert r.mask is not None and iou(r.mask, scene.truth) >= 0.95


def test_strokes_are_absolute() -> None:
    scene = S.scenes()[0]
    auto = auto_segment(scene.pixels)
    keep = Stroke("item", 9, [(20, 20)])  # a dot on the backdrop
    drop = Stroke("background", 9, [(380, 500)])  # a dot in the middle of the coat
    r = refine_segment(scene.pixels, auto.mask, None, [keep, drop])
    assert r.mask is not None
    assert r.mask[20, 20] == 1  # kept even though disconnected
    assert r.mask[500, 380] == 0


def test_corrections_that_remove_everything_fail() -> None:
    scene = S.scenes()[0]
    r = refine_segment(scene.pixels, None, None, [Stroke("background", 4000, [(384, 512)])])
    assert r.status == "failed"


def test_outline_and_cutout() -> None:
    scene = S.scenes()[4]  # rectangle scarf
    r = auto_segment(scene.pixels)
    assert r.mask is not None
    polys = outline(r.mask)
    assert len(polys) == 1 and 4 <= len(polys[0]) <= 12
    xs, ys = zip(*polys[0], strict=True)
    assert (min(xs), min(ys), max(xs), max(ys)) == pytest.approx((300, 100, 470, 930), abs=2)
    rgba = cutout(scene.pixels, r.mask)
    assert rgba.shape == (*scene.pixels.shape[:2], 4)
    assert rgba[500, 385, 3] == 255 and rgba[20, 20, 3] == 0


def test_iou() -> None:
    a = np.zeros((10, 10), np.uint8)
    b = np.zeros((10, 10), np.uint8)
    a[:5], b[:, :5] = 1, 1
    assert iou(a, b) == pytest.approx(25 / 75)
    assert iou(np.zeros_like(a), np.zeros_like(a)) == 1.0
