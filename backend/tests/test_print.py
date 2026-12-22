"""print.structure and texture.glcm_fft on synthetic prints whose answers are known."""

import json

import cv2
import numpy as np
import pytest

from wardrobe_lab.analysis.base import REGISTRY, ItemContext, Upstream, resolve_params
from wardrobe_lab.analysis.colour import KMEANS_LAB
from wardrobe_lab.analysis.print_structure import PRINT_STRUCTURE, edge_map
from wardrobe_lab.analysis.texture import (
    TEXTURE,
    band_rms,
    denoise,
    entropy_bits,
    glcm,
    glcm_props,
    hann2,
    inscribed_square,
    spectrum,
)

TAN = (195, 154, 109)
BLACK = (32, 19, 11)
BACKDROP = (120, 160, 200)


def canvas(size: int = 600, pad: int = 20, ground=TAN):
    img = np.full((size, size, 3), BACKDROP, np.uint8)
    mask = np.zeros((size, size), np.uint8)
    mask[pad : size - pad, pad : size - pad] = 1
    img[mask > 0] = ground
    return img, mask


def spot_grid(per_side: int, radius: int, size: int = 600, pad: int = 20, colour=BLACK):
    img, mask = canvas(size, pad)
    step = (size - 2 * pad) / per_side
    for i in range(per_side):
        for j in range(per_side):
            c = (round(pad + (j + 0.5) * step), round(pad + (i + 0.5) * step))
            cv2.circle(img, c, radius, colour, -1, lineType=cv2.LINE_8)
    return img, mask


def measure(img, mask, **overrides):
    colour = KMEANS_LAB.run(ItemContext(img, mask), resolve_params(KMEANS_LAB, {}))
    assert colour.status == "ok" and colour.values is not None
    ctx = ItemContext(img, mask, {KMEANS_LAB.name: Upstream(1, "1.0.0", colour.values)})
    return PRINT_STRUCTURE.run(ctx, resolve_params(PRINT_STRUCTURE, overrides))


def texture(img, mask):
    return TEXTURE.run(ItemContext(img, mask), resolve_params(TEXTURE, {}))


def test_registered_with_dependency() -> None:
    assert REGISTRY["print.structure"] is PRINT_STRUCTURE
    assert PRINT_STRUCTURE.requires == ("colour.kmeans_lab",)
    assert REGISTRY["texture.glcm_fft"] is TEXTURE


@pytest.mark.parametrize(("per_side", "radius"), [(5, 30), (10, 14), (20, 6)])
def test_spot_grids_count_their_motifs(per_side: int, radius: int) -> None:
    r = measure(*spot_grid(per_side, radius))
    assert r.status == "ok" and r.values is not None
    n = per_side**2
    assert r.values["motifs"]["count"] == pytest.approx(n, rel=0.03)  # R4.1
    # Density is per 10,000 measured (eroded) item pixels.
    expected = r.values["motifs"]["count"] / r.values["n_pixels"] * 10_000
    assert r.values["motifs"]["density_per_10k"] == pytest.approx(expected, abs=1e-3)
    assert r.values["motifs"]["area_median_px"] == pytest.approx(np.pi * radius**2, rel=0.1)
    assert len(r.values["motifs"]["rows"]) == r.values["motifs"]["count"]


def test_plain_item_has_no_edges_or_motifs() -> None:
    img, mask = canvas()
    rng = np.random.default_rng(3)
    img = np.clip(img + rng.normal(0, 1.5, img.shape), 0, 255).astype(np.uint8)
    r = measure(img, mask)
    assert r.values is not None
    assert r.values["edges"]["density"] < 0.001  # R4.1: ≈ 0
    assert r.values["motifs"]["count"] == 0
    assert r.values["contrast"]["ground_darkest_print"] is None


def test_outline_is_not_counted_as_an_edge() -> None:
    img, mask = canvas(ground=(20, 20, 20))  # dark item on light backdrop: strong outline
    r = measure(img, mask)
    assert r.values is not None and r.values["edges"]["pixels"] == 0


def test_two_spot_sizes_are_told_apart() -> None:
    small = measure(*spot_grid(10, 5)).values
    large = measure(*spot_grid(10, 15)).values
    assert small and large
    ratio = large["motifs"]["area_median_px"] / small["motifs"]["area_median_px"]
    assert ratio == pytest.approx(9, rel=0.15)  # R4.4: (15/5)² ≈ 9


def test_black_white_has_more_contrast_than_grey_grey() -> None:
    bw = measure(*spot_grid(10, 14, colour=(10, 10, 10)))
    img, mask = spot_grid(10, 14, colour=(110, 110, 110))
    img[(mask > 0) & (img == TAN).all(axis=2)] = (130, 130, 130)
    gg = measure(img, mask)
    b, g = bw.values, gg.values
    assert b and g
    assert b["contrast"]["rms"] > g["contrast"]["rms"]  # R4.2, all three
    assert b["contrast"]["michelson"] > g["contrast"]["michelson"]
    bde = b["contrast"]["ground_darkest_print"]["delta_e00"]
    assert bde > g["contrast"]["ground_darkest_print"]["delta_e00"]


def test_edges_are_l_steps_of_about_ten_or_more() -> None:
    for step, found in [(5, False), (8, False), (12, True), (30, True)]:
        lab = np.full((100, 100), 50.0)
        lab[:, 50:] += step
        assert bool(edge_map(lab, 30, 60, 1.0).any()) is found


def test_print_layer_is_everything_but_the_ground() -> None:
    r = measure(*spot_grid(10, 14))
    assert r.values is not None
    spots = 100 * np.pi * 14**2
    assert r.values["print_share"] == pytest.approx(spots / r.values["n_pixels"], rel=0.05)
    assert set(np.unique(r.artefacts["print_layer"])) == {0, 255}
    assert r.artefacts["edges"].shape == (600, 600)


def test_print_structure_is_deterministic() -> None:
    a = measure(*spot_grid(10, 14))
    b = measure(*spot_grid(10, 14))
    assert json.dumps(a.values, sort_keys=True) == json.dumps(b.values, sort_keys=True)


# ---- GLCM, entropy, frequency ----

HARALICK = np.array([[0, 0, 1, 1], [0, 0, 1, 1], [0, 2, 2, 2], [2, 2, 3, 3]])


def naive_glcm(q, valid, levels, dy, dx):
    m = np.zeros((levels, levels))
    h, w = q.shape
    for y in range(h):
        for x in range(w):
            y2, x2 = y + dy, x + dx
            if 0 <= y2 < h and 0 <= x2 < w and valid[y, x] and valid[y2, x2]:
                m[q[y, x], q[y2, x2]] += 1
    m = m + m.T
    return m / m.sum()


def test_glcm_matches_the_hand_computed_matrix() -> None:
    valid = np.ones_like(HARALICK, bool)
    expected = np.array([[4, 2, 1, 0], [2, 4, 0, 0], [1, 0, 6, 1], [0, 0, 1, 2]]) / 24
    np.testing.assert_allclose(glcm(HARALICK, valid, 4, 1, 0), expected)
    props = glcm_props(expected)
    assert props["contrast"] == pytest.approx(14 / 24)
    assert props["homogeneity"] == pytest.approx(19.4 / 24)
    assert props["energy"] == pytest.approx(np.sqrt(84 / 576))


@pytest.mark.parametrize(
    ("angle", "dy", "dx"), [(0, 0, 1), (45, -1, 1), (90, -1, 0), (135, -1, -1)]
)
@pytest.mark.parametrize("d", [1, 2])
def test_glcm_directions_and_masking(angle: int, dy: int, dx: int, d: int) -> None:
    rng = np.random.default_rng(angle + d)
    q = rng.integers(0, 6, (9, 11))
    valid = rng.random((9, 11)) > 0.25
    np.testing.assert_allclose(glcm(q, valid, 6, d, angle), naive_glcm(q, valid, 6, dy * d, dx * d))


def test_entropy_in_bits() -> None:
    assert entropy_bits(np.full(100, 50.0), 64) == 0.0
    assert entropy_bits(np.r_[np.full(50, 10.0), np.full(50, 90.0)], 64) == pytest.approx(1.0)
    assert entropy_bits(np.linspace(0, 99.99, 6400), 64) == pytest.approx(6.0)


def test_inscribed_square_is_the_largest() -> None:
    valid = np.zeros((50, 80), bool)
    valid[5:35, 10:70] = True  # 30 tall: the square is 29 or 30 wide
    x, y, side = inscribed_square(valid)
    assert side >= 29 and valid[y : y + side, x : x + side].all()


def test_stripes_report_their_period() -> None:
    n = 256
    xs = np.arange(n)
    patch = np.where((xs // 8) % 2 == 0, 30.0, 70.0)[None, :].repeat(n, axis=0)  # period 16
    hf, period, prominence, _, _ = spectrum(patch, 0.1)
    assert period == pytest.approx(16, rel=0.03)
    assert prominence is not None and prominence > 10
    assert 0.05 < hf < 0.3  # odd harmonics of a square wave lie above 0.1 cycles/px


def ordered_textures():
    size = 300
    flat, mask = canvas(size, 10, ground=(128, 128, 128))
    stripes = flat.copy()
    xs = np.arange(size)
    band = ((xs // 8) % 2 == 0)[None, :].repeat(size, axis=0) & (mask > 0)
    stripes[band] = (60, 60, 60)
    noise = flat.copy()
    rng = np.random.default_rng(7)
    # A fine random texture in 2×2-px cells: coarser than sensor noise, which the denoise of
    # texture.glcm_fft 1.1 is meant to suppress (see the per-pixel noise test below).
    g = rng.integers(0, 256, (size // 2, size // 2), dtype=np.uint8).repeat(2, 0).repeat(2, 1)
    noise[mask > 0] = np.stack([g, g, g], axis=2)[mask > 0]
    return mask, flat, stripes, noise


def test_complexity_orders_flat_stripes_noise_on_every_metric() -> None:
    mask, *images = ordered_textures()
    t = [texture(img, mask).values for img in images]
    p = [measure(img, mask).values for img in images]
    assert all(t) and all(p)

    def increasing(xs: list[float]) -> bool:
        return xs[0] < xs[1] < xs[2]

    assert increasing([v["entropy_bits"] for v in t])  # R4.3
    assert increasing([v["glcm"]["mean"]["contrast"] for v in t])
    assert increasing([-v["glcm"]["mean"]["homogeneity"] for v in t])
    assert increasing([v["fft"]["high_freq_share"] for v in t])
    assert increasing([v["fft"]["high_freq_rms"] for v in t])
    assert increasing([v["edges"]["density"] for v in p])
    assert t[0]["entropy_bits"] == 0.0 and t[0]["fft"]["period_px"] is None


def test_texture_stores_the_patch_and_spectrum() -> None:
    mask, _, stripes, _ = ordered_textures()
    r = texture(stripes, mask)
    assert r.values is not None
    patch = r.values["fft"]["patch"]
    eroded_side = 300 - 2 * 10 - 2 * 3
    assert patch["side"] in (eroded_side - 1, eroded_side)
    assert r.values["fft"]["period_px"] == pytest.approx(16, rel=0.05)
    assert r.artefacts["spectrum"].shape == (128, 128)
    assert len(r.values["glcm"]["table"]) == 8


def test_too_small_items_fail_with_a_reason() -> None:
    img, mask = canvas(60, 25)
    r = texture(img, mask)
    assert r.status == "failed" and "too few item pixels" in (r.failure_reason or "")


def test_denoise_suppresses_per_pixel_noise_but_keeps_print_edges() -> None:
    """v1.1: GLCM and entropy run on L* smoothed with σ = 1 px inside the mask. Independent
    per-pixel noise loses most of its GLCM contrast; a print's 8-px stripes keep theirs."""
    mask, flat, stripes, _ = ordered_textures()
    pixel_noise = flat.copy()
    g = np.random.default_rng(7).integers(0, 256, mask.shape, dtype=np.uint8)
    pixel_noise[mask > 0] = np.stack([g, g, g], axis=2)[mask > 0]

    def contrast(img, sigma: float) -> float:
        p = resolve_params(TEXTURE, {"denoise_sigma_px": sigma})
        v = TEXTURE.run(ItemContext(img, mask), p).values
        assert v is not None
        return float(v["glcm"]["mean"]["contrast"])

    assert contrast(pixel_noise, 1.0) < 0.1 * contrast(pixel_noise, 0.0)
    assert contrast(stripes, 1.0) > 0.6 * contrast(stripes, 0.0)


def test_denoise_never_mixes_in_the_backdrop() -> None:
    l_star = np.full((40, 40), 80.0)
    inside = np.zeros((40, 40), bool)
    inside[10:30, 10:30] = True
    l_star[inside] = 20.0
    out = denoise(l_star, inside, 1.0)
    assert np.allclose(out[inside], 20.0)  # a flat item stays flat up to its edge
    assert np.array_equal(out[~inside], l_star[~inside])
    assert denoise(l_star, inside, 0.0) is l_star


def test_plain_items_score_lowest_on_high_frequency_energy() -> None:
    """The v1.0 limitation: on a plain item the share above 0.1 cycles/px is mostly sensor
    noise, so the plainest scene scored the highest share. The RMS ranks it lowest."""
    from tests.fixtures.scenes import scenes

    got = {s.name: texture(s.pixels, s.truth).values["fft"] for s in scenes()}
    plain = got["black scarf, no shadow"]
    prints = [v for k, v in got.items() if k != "black scarf, no shadow"]
    assert plain["high_freq_share"] > max(v["high_freq_share"] for v in prints)  # the old flaw
    assert plain["high_freq_rms"] < 2.0  # about the noise level, σ = 3 on 0–255
    assert all(v["high_freq_rms"] > 3 * plain["high_freq_rms"] for v in prints)


def test_band_rms_is_parseval() -> None:
    """A sine of amplitude A has RMS A/√2; all of it above the cutoff when its frequency is."""
    n = 256
    xs = np.arange(n)
    patch = 10.0 * np.sin(2 * np.pi * 0.25 * xs)[None, :].repeat(n, axis=0)
    win = hann2(n)
    power = np.abs(np.fft.fft2(patch * win)) ** 2
    hf, ac = band_rms(power, win, 0.1)
    assert hf == pytest.approx(10 / np.sqrt(2), rel=0.02)
    assert ac == pytest.approx(hf, rel=1e-6)
    low = 10.0 * np.sin(2 * np.pi * (8 / n) * xs)[None, :].repeat(n, axis=0)
    hf_low, ac_low = band_rms(np.abs(np.fft.fft2(low * win)) ** 2, win, 0.1)
    assert hf_low < 0.01 and ac_low == pytest.approx(10 / np.sqrt(2), rel=0.02)


def test_jpeg_resave_moves_entropy_and_homogeneity_little() -> None:
    """Bounds fixed before the test (Phase 2, M12): re-saving a photograph as JPEG at quality
    95, 85 or 75 moves L* entropy by at most 0.15 bits and mean GLCM homogeneity by at most
    0.05, on every synthetic scene; and less than without the denoise."""
    import io

    from PIL import Image

    from tests.fixtures.scenes import scenes

    def resave(img, quality: int):
        buf = io.BytesIO()
        Image.fromarray(img).save(buf, format="JPEG", quality=quality)
        return np.asarray(Image.open(io.BytesIO(buf.getvalue())).convert("RGB"))

    def stats(img, mask, sigma: float) -> tuple[float, float]:
        p = resolve_params(TEXTURE, {"denoise_sigma_px": sigma})
        v = TEXTURE.run(ItemContext(img, mask), p).values
        assert v is not None
        return float(v["entropy_bits"]), float(v["glcm"]["mean"]["homogeneity"])

    worst = {1.0: [0.0, 0.0], 0.0: [0.0, 0.0]}
    for s in scenes():
        for sigma in worst:
            e0, h0 = stats(s.pixels, s.truth, sigma)
            for q in (95, 85, 75):
                e1, h1 = stats(resave(s.pixels, q), s.truth, sigma)
                worst[sigma][0] = max(worst[sigma][0], abs(e1 - e0))
                worst[sigma][1] = max(worst[sigma][1], abs(h1 - h0))
    assert worst[1.0][0] <= 0.15 and worst[1.0][1] <= 0.05
    assert worst[1.0][0] < worst[0.0][0] and worst[1.0][1] < worst[0.0][1]
