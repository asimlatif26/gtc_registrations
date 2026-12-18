// Hermes has TextDecoder in recent React Native; this guard keeps older engines working for the QR decoder.
if (typeof globalThis.TextDecoder === "undefined") {
  class Utf8Decoder {
    decode(b: Uint8Array): string {
      let s = "";
      for (let i = 0; i < b.length; i++) s += String.fromCharCode(b[i]);
      try {
        return decodeURIComponent(escape(s));
      } catch {
        return s;
      }
    }
  }
  (globalThis as unknown as { TextDecoder: unknown }).TextDecoder = Utf8Decoder;
}
export {};
