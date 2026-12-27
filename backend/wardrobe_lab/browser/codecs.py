"""Codecs for the browser build, so its pixels are the server's pixels.

Pyodide's Pillow decodes JPEG with IJG libjpeg 9, where the server's Pillow uses
libjpeg-turbo, and it has no LittleCMS. Both change the pixels a photograph is measured on
(by one or two levels in places, which moves masks and measurements). The browser build
therefore installs:

- a JPEG decoder that hands the file to libjpeg-turbo compiled to WebAssembly (the decoder
  of @jsquash/jpeg) and gives Pillow its pixels; everything else (format checks, EXIF
  orientation, the ICC profile, MPO frames) is still Pillow's own parsing;
- a colour-profile conversion (normalise.ICC_TO_SRGB) that runs LittleCMS compiled to
  WebAssembly (lcms-wasm) with ImageCms.profileToProfile's settings: perceptual intent,
  8-bit RGBA in and out, no flags, to LittleCMS's built-in sRGB profile.

Both give the same bytes as the server for every case in the parity test
(scripts/engine_parity.py). The functions doing the work are passed in, so the server's
tests can install Pillow-backed ones and check the plumbing without a browser.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
from PIL import Image, ImageFile

from wardrobe_lab.analysis import normalise

#: data -> (width, height, RGBA bytes); raises on a file it cannot decode.
DecodeJpeg = Callable[[bytes], tuple[int, int, bytes]]
#: (icc profile, RGBA bytes, pixel count) -> RGBA bytes in sRGB; raises ValueError when the
#: profile cannot be read or describes no RGB colours.
IccToSrgb = Callable[[bytes, bytes, int], bytes]

_decode: DecodeJpeg | None = None


class JpegDecoder(ImageFile.PyDecoder):
    """Pillow decoder "jpeg" that decodes with an external libjpeg-turbo."""

    _pulls_fd = True

    def decode(self, buffer: bytes | Any) -> tuple[int, int]:
        assert self.fd is not None and _decode is not None
        w, h, rgba = _decode(self.fd.read())
        if (w, h) != (self.state.xsize, self.state.ysize):
            raise OSError(f"decoded {w}×{h}, expected {self.state.xsize}×{self.state.ysize}")
        arr = np.frombuffer(rgba, np.uint8).reshape(h, w, 4)
        if self.mode == "RGB":
            self.set_as_raw(arr[..., :3].tobytes(), "RGB")
        elif self.mode == "L":  # libjpeg-turbo repeats the grey level in R, G and B
            self.set_as_raw(arr[..., 0].tobytes(), "L")
        else:
            raise OSError(f"{self.mode} JPEG files cannot be read here; save as an RGB JPEG")
        return -1, 0


def icc_converter(to_srgb: IccToSrgb) -> Callable[[Image.Image, bytes, str], Image.Image]:
    """normalise.ICC_TO_SRGB from an external LittleCMS (image mode RGB or RGBA)."""

    def convert(img: Image.Image, icc: bytes, mode: str) -> Image.Image:
        if img.mode not in ("RGB", "RGBA"):
            raise normalise.ImageRejected(f"{img.mode} images with a colour profile are not read")
        rgba = img.convert("RGBA")
        out = np.frombuffer(to_srgb(icc, rgba.tobytes(), img.width * img.height), np.uint8)
        arr = out.reshape(img.height, img.width, 4).copy()
        if mode == "RGB":
            return Image.fromarray(np.ascontiguousarray(arr[..., :3]), "RGB")
        arr[..., 3] = np.asarray(rgba)[..., 3]  # Pillow copies the source alpha too
        return Image.fromarray(arr, "RGBA")

    return convert


def install(decode_jpeg: DecodeJpeg, icc_to_srgb: IccToSrgb) -> None:
    global _decode
    _decode = decode_jpeg
    Image.register_decoder("jpeg", JpegDecoder)
    normalise.ICC_TO_SRGB = icc_converter(icc_to_srgb)


def uninstall() -> None:
    """Back to Pillow's own decoder and conversion (tests)."""
    global _decode
    _decode = None
    Image.DECODERS.pop("jpeg", None)
    normalise.ICC_TO_SRGB = None


def install_from_js(decode_jpeg: Any, icc_to_srgb: Any) -> None:  # pragma: no cover - Pyodide
    """install() with the worker's JavaScript functions (frontend/src/engine/codecs.ts)."""
    from pyodide.ffi import JsException, to_js  # type: ignore[import-not-found]

    def dec(data: bytes) -> tuple[int, int, bytes]:
        r = decode_jpeg(to_js(data))
        return int(r.width), int(r.height), bytes(r.data.to_py())

    def icc(profile: bytes, rgba: bytes, n: int) -> bytes:
        try:
            return bytes(icc_to_srgb(to_js(profile), to_js(rgba), n).to_py())
        except JsException as exc:
            raise ValueError(str(exc)) from exc

    install(dec, icc)
