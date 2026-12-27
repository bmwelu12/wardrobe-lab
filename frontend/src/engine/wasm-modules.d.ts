// The part of lcms-wasm (LittleCMS compiled to WebAssembly) the engine uses.
declare module "lcms-wasm" {
  export interface Lcms {
    cmsOpenProfileFromMem(data: Uint8Array, size: number): number;
    cmsCreate_sRGBProfile(): number;
    cmsCloseProfile(profile: number): void;
    cmsCreateTransform(
      input: number,
      inFormat: number,
      output: number,
      outFormat: number,
      intent: number,
      flags: number,
    ): number;
    cmsDeleteTransform(transform: number): void;
    cmsDoTransform(transform: number, input: Uint8Array, pixels: number): Uint8Array;
  }
  export const TYPE_RGBA_8: number;
  export const INTENT_PERCEPTUAL: number;
  export function instantiate(options?: {
    instantiateWasm?: (
      imports: WebAssembly.Imports,
      done: (instance: WebAssembly.Instance) => void,
    ) => object;
    print?: (s: string) => void;
    printErr?: (s: string) => void;
  }): Promise<Lcms>;
}

// @jsquash/jpeg's emscripten decoder, used synchronously.
declare module "@jsquash/jpeg/utils.js" {
  export function initEmscriptenModule<T>(
    factory: unknown,
    wasm?: WebAssembly.Module,
  ): Promise<T & MozJpegDecoder>;
  interface MozJpegDecoder {
    decode(data: BufferSource, preserveOrientation: boolean): ImageData | null;
  }
}
