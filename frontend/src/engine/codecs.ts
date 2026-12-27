// The two codecs that make the browser's pixels the server's pixels (see
// backend/wardrobe_lab/browser/codecs.py): libjpeg-turbo's decoder (from @jsquash/jpeg)
// and LittleCMS (lcms-wasm), both compiled to WebAssembly. The modules are passed in
// compiled, so the worker (fetch) and the parity check (Node, files) load them alike.
import mozjpegDec from "@jsquash/jpeg/codec/dec/mozjpeg_dec.js";
import { initEmscriptenModule } from "@jsquash/jpeg/utils.js";
import { instantiate, INTENT_PERCEPTUAL, TYPE_RGBA_8 } from "lcms-wasm";

export interface Decoded {
  width: number;
  height: number;
  data: Uint8Array; // RGBA
}

export interface Codecs {
  /** Synchronous: Pillow calls it from inside Image.load(). */
  decodeJpeg(data: Uint8Array): Decoded;
  /** RGBA pixels from the profile's colour space to sRGB, with ImageCms.profileToProfile's
   *  settings (perceptual intent, 8-bit RGBA, no flags). Throws when the profile cannot be
   *  read or describes no RGB colours. */
  iccToSrgb(profile: Uint8Array, rgba: Uint8Array, pixels: number): Uint8Array;
}

export interface CodecModules {
  jpeg: WebAssembly.Module;
  lcms: WebAssembly.Module;
}

export async function createCodecs(modules: CodecModules): Promise<Codecs> {
  const jpeg = await initEmscriptenModule(mozjpegDec, modules.jpeg);
  const lcms = await instantiate({
    instantiateWasm(imports, done) {
      void WebAssembly.instantiate(modules.lcms, imports).then(done);
      return {};
    },
    print: () => {},
    printErr: () => {},
  });
  const srgb = lcms.cmsCreate_sRGBProfile();
  return {
    decodeJpeg(data) {
      // Pillow applies the EXIF orientation itself, so the decoder must not
      // (preserveOrientation true would turn the pixels to the EXIF orientation).
      const img = jpeg.decode(data as Uint8Array<ArrayBuffer>, false);
      if (!img) throw new Error("the JPEG file could not be decoded");
      const px = img.data;
      return {
        width: img.width,
        height: img.height,
        data: new Uint8Array(px.buffer, px.byteOffset, px.byteLength),
      };
    },
    iccToSrgb(profile, rgba, pixels) {
      const src = lcms.cmsOpenProfileFromMem(profile, profile.byteLength);
      if (!src) throw new Error("the colour profile cannot be read");
      try {
        const xf = lcms.cmsCreateTransform(
          src,
          TYPE_RGBA_8,
          srgb,
          TYPE_RGBA_8,
          INTENT_PERCEPTUAL,
          0,
        );
        if (!xf) throw new Error("the colour profile does not describe RGB colours");
        try {
          return lcms.cmsDoTransform(xf, rgba, pixels);
        } finally {
          lcms.cmsDeleteTransform(xf);
        }
      } finally {
        lcms.cmsCloseProfile(src);
      }
    },
  };
}
