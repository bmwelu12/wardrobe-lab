"""The browser engine (wardrobe_lab.browser) on the server: it gives the server's results,
its codec plumbing changes no pixel, and it imports nothing that needs a server.

The engine itself, in Pyodide, is checked against the server by scripts/engine_parity.py
with frontend's `npm run engine:parity` (Node) and scripts/engine-parity-browser.mjs
(Chromium), in CI.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageCms
from sqlalchemy import select

from tests.fixtures import scenes as S
from tests.fixtures.images import ORIENTATION, display_p3_icc
from tests.test_masks_api import png, upload_scene
from wardrobe_lab.analysis import normalise
from wardrobe_lab.browser import bridge, codecs, rpc
from wardrobe_lab.storage.files import MaskFileKind
from wardrobe_lab.storage.models import AnalysisResult, Photo

# --- the same results as the server ----------------------------------------------------


def test_the_bridge_measures_an_upload_as_the_server_does(client: TestClient) -> None:
    scene = S.scenes()[0]
    created = upload_scene(client, scene)
    session = client.app.state.session_factory()  # type: ignore[attr-defined]
    try:
        photo = session.get(Photo, created["primary_photo_id"])
        working_width = photo.working_width
        stored = {
            r.analyzer: {
                "status": r.status,
                "version": r.version,
                "params_hash": r.params_hash,
                "values": r.values,
                "summary": r.summary,
            }
            for r in session.scalars(
                select(AnalysisResult).where(AnalysisResult.photo_id == photo.id)
            )
            if r.is_current
        }
        store = client.app.state.store  # type: ignore[attr-defined]
        server_mask = store.mask_path(photo, 1, MaskFileKind.MASK).read_bytes()
    finally:
        session.close()

    prep = bridge.prepare(png(scene.pixels))
    assert prep["working_width"] == working_width and not prep["had_icc_profile"]
    iso = bridge.isolate(prep["working_png"])
    assert iso["status"] == "ok"
    assert np.array_equal(bridge.load_mask(iso["mask_png"]), bridge.load_mask(server_mask))
    results = bridge.analyse(prep["working_png"], iso["mask_png"])
    assert [r["analyzer"] for r in results] == [
        "colour.kmeans_lab",
        "print.structure",
        "texture.glcm_fft",
    ]
    for r in results:
        s = stored[r["analyzer"]]
        assert r["status"] == s["status"] == "ok"
        assert r["version"] == s["version"] and r["params_hash"] == s["params_hash"]
        assert r["values"] == s["values"]
        assert r["summary"] == {k: v for k, v in (s["summary"] or {}).items() if k != "inputs"}


def test_the_owner_k_and_a_frame_correction_go_through_the_bridge() -> None:
    prep = bridge.prepare(png(S.scenes()[0].pixels))
    iso = bridge.isolate(prep["working_png"])
    framed = bridge.refine(
        prep["working_png"], iso["mask_png"], {"x": 180, "y": 120, "width": 480, "height": 800}, []
    )
    assert framed["status"] == "ok" and framed["quality"]["rect_source"] == "owner"
    colour = bridge.analyse(
        prep["working_png"], framed["mask_png"], {"colour.kmeans_lab": {"k": 2}}
    )[0]
    assert colour["values"]["k_method"] == "owner" and colour["values"]["k"] == 2
    assert colour["overrides"] == {"k": 2}


def test_a_file_that_is_no_photograph_is_refused() -> None:
    assert bridge.prepare(b"") == {"rejected": "file is empty"}
    assert "rejected" in bridge.prepare(b"GIF89a not really")


# --- the codecs change no pixel ---------------------------------------------------------


def _cv2_jpeg(data: bytes) -> tuple[int, int, bytes]:
    """libjpeg-turbo through OpenCV, standing in for the WebAssembly decoder."""
    flags = cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION
    bgr = cv2.imdecode(np.frombuffer(data, np.uint8), flags)
    rgba = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGBA)
    return rgba.shape[1], rgba.shape[0], rgba.tobytes()


def _lcms_rgba(icc: bytes, rgba: bytes, n: int) -> bytes:
    """LittleCMS through Pillow, standing in for lcms-wasm."""
    try:
        src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
    except (OSError, ImageCms.PyCMSError) as exc:
        raise ValueError(str(exc)) from exc
    img = Image.frombytes("RGBA", (n, 1), rgba)
    out = ImageCms.profileToProfile(img, src, ImageCms.createProfile("sRGB"), outputMode="RGBA")
    assert out is not None
    return out.tobytes()


def _jpeg(img: Image.Image, **kw: object) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", **kw)
    return buf.getvalue()


@pytest.fixture
def installed() -> object:
    codecs.install(_cv2_jpeg, _lcms_rgba)
    yield
    codecs.uninstall()


def _cases() -> list[bytes]:
    img = Image.fromarray(S.scenes()[1].pixels)
    exif = Image.Exif()
    exif[ORIENTATION] = 6
    p3 = display_p3_icc()
    buf = io.BytesIO()
    img.save(buf, "PNG", icc_profile=p3)
    return [
        _jpeg(img, quality=90),
        _jpeg(img, quality=85, progressive=True),
        _jpeg(img.convert("L"), quality=90),
        _jpeg(img, quality=92, icc_profile=p3, exif=exif.tobytes()),
        buf.getvalue(),
    ]


def test_the_codecs_give_pillows_own_pixels(installed: object) -> None:
    for data in _cases():
        with_codecs = normalise.normalise(data)
        codecs.uninstall()
        try:
            own = normalise.normalise(data)
        finally:
            codecs.install(_cv2_jpeg, _lcms_rgba)
        assert np.array_equal(with_codecs.pixels, own.pixels)
        assert with_codecs.exif_orientation == own.exif_orientation
        assert with_codecs.had_icc_profile == own.had_icc_profile


def test_the_external_colour_conversion_is_used_only_without_littlecms(
    installed: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _cases()[3]
    calls: list[int] = []

    def counting(icc: bytes, rgba: bytes, n: int) -> bytes:
        calls.append(n)
        return _lcms_rgba(icc, rgba, n)

    monkeypatch.setattr(normalise, "ICC_TO_SRGB", codecs.icc_converter(counting))
    server = normalise.normalise(data)
    assert calls == []  # the server uses Pillow's LittleCMS
    monkeypatch.setattr(normalise, "ImageCms", None)
    browser = normalise.normalise(data)
    assert calls and np.array_equal(browser.pixels, server.pixels)


def test_an_unreadable_profile_is_refused_without_littlecms(
    installed: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(normalise, "ImageCms", None)
    img = Image.fromarray(S.scenes()[1].pixels)
    with pytest.raises(normalise.ImageRejected, match="colour profile could not be read"):
        normalise.normalise(_jpeg(img, icc_profile=b"not a profile" * 20))
    monkeypatch.setattr(normalise, "ICC_TO_SRGB", None)
    with pytest.raises(normalise.ImageRejected, match="cannot be converted"):
        normalise.normalise(_jpeg(img, icc_profile=display_p3_icc()))


def test_a_cmyk_jpeg_is_refused_with_a_reason(installed: object) -> None:
    img = Image.fromarray(S.scenes()[1].pixels).convert("CMYK")
    with pytest.raises(normalise.ImageRejected, match="CMYK JPEG"):
        normalise.normalise(_jpeg(img))


def test_the_display_p3_fixture_is_a_working_profile() -> None:
    p3 = ImageCms.ImageCmsProfile(io.BytesIO(display_p3_icc()))
    px = Image.fromarray(np.array([[[128, 128, 128], [200, 100, 50]]], np.uint8))
    out = np.asarray(ImageCms.profileToProfile(px, p3, ImageCms.createProfile("sRGB")))
    assert out[0, 0].tolist() == [128, 128, 128]  # same white point and tone curve as sRGB
    r, _, b = out[0, 1].tolist()
    assert r > 200 and b < 50  # a wider-gamut orange is more saturated in sRGB


# --- the worker's entry point -----------------------------------------------------------


def test_rpc_carries_files_beside_the_json() -> None:
    text, blobs = rpc.call(
        "prepare", json.dumps({"data": {"$blob": 0}}), [png(S.scenes()[4].pixels)]
    )
    out = json.loads(text)["ok"]
    assert out["working_png"] == {"$blob": 0} and out["thumbnail_jpeg"] == {"$blob": 1}
    assert Image.open(io.BytesIO(blobs[0])).size == (out["working_width"], out["working_height"])


def test_rpc_returns_a_refusal_for_rules_that_do_not_validate() -> None:
    text, _ = rpc.call(
        "recommend", json.dumps({"pieces": [], "rules_yaml": "version: 1\nnonsense: [\n"}), []
    )
    out = json.loads(text)
    assert out["kind"] == "rules" and "error" in out
    with pytest.raises(KeyError):
        rpc.call("open_the_database", "{}", [])


def test_recommend_explains_each_outfit_from_its_pieces() -> None:
    pieces = []
    for i, (sc, kind, cat, fam) in enumerate(
        [
            (S.scenes()[3], "garment", "dress", "leopard"),
            (S.scenes()[4], "garment", "knitwear", "none"),
            (S.scenes()[1], "accessory", "scarf", "zebra"),
        ],
        start=1,
    ):
        prep = bridge.prepare(png(sc.pixels))
        iso = bridge.isolate(prep["working_png"])
        by = {
            r["analyzer"]: r["values"] for r in bridge.analyse(prep["working_png"], iso["mask_png"])
        }
        record = {
            "item_id": i,
            "name": f"piece {i}",
            "type": kind,
            "category": cat,
            "print_family": fam,
        }
        pieces.append(
            bridge.piece(
                record, by["colour.kmeans_lab"], by["print.structure"], by["texture.glcm_fft"]
            )
        )
    rec = bridge.recommend(pieces)
    assert rec["outfits"], rec["stats"]
    for o in rec["outfits"]:
        assert o["explanation"] and all(
            set(line["items"]) <= set(o["item_ids"]) for line in o["explanation"]
        )
    ev = bridge.evaluate(pieces, rec["outfits"][0]["item_ids"])
    assert ev["score"] == rec["outfits"][0]["score"] and ev["explanation"]


# --- nothing from the server --------------------------------------------------------------


def test_the_engine_imports_nothing_that_needs_a_server() -> None:
    code = (
        "import sys, wardrobe_lab.browser.rpc, wardrobe_lab.browser.parity\n"
        "bad = sorted(m for m in sys.modules if m.split('.')[0] in "
        "('sqlalchemy', 'fastapi', 'starlette', 'alembic', 'uvicorn') "
        "or m.startswith(('wardrobe_lab.services', 'wardrobe_lab.api', 'wardrobe_lab.storage', "
        "'wardrobe_lab.analysis.methods', 'wardrobe_lab.config')))\n"
        "print(bad)"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"
