// QR token parsing and stateless verification, steps 1-4 of QR_SPEC.md §4, mirroring apps/api/app/services/qr.py.
// Pure TypeScript (no React Native imports) so it runs in Node tests against the shared JSON vectors.
// Signature checking is injected: @noble/ed25519 in the app, node:crypto in tests.

export type Verdict = "ok" | "not_ours" | "unknown_issuer" | "forged" | "expired";
export type Payload = Record<string, string | number>;
export type Result = { verdict: Verdict; tag?: "GTC1" | "GTS1"; payload?: Payload };
export type Ed25519Verify = (publicKey: Uint8Array, message: Uint8Array, signature: Uint8Array) => boolean;

export const CARD_TAG = "GTC1";
export const SLIP_TAG = "GTS1";
const MAX_TOKEN_LEN = 400;
const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";

export function b64urlDecode(s: string): Uint8Array {
  const out: number[] = [];
  let buf = 0;
  let bits = 0;
  for (const ch of s.replace(/=+$/, "")) {
    const v = B64.indexOf(ch);
    if (v < 0) throw new Error("bad base64url");
    buf = (buf << 6) | v;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      out.push((buf >> bits) & 0xff);
    }
  }
  return Uint8Array.from(out);
}

const utf8 = (b: Uint8Array) => new TextDecoder().decode(b);
const ascii = (s: string) => Uint8Array.from(s, (c) => c.charCodeAt(0));

/** Minimal CBOR decoder: unsigned/negative ints, byte/text strings, arrays, maps, true/false/null. */
export function cborDecode(data: Uint8Array): unknown {
  let i = 0;
  const arg = (info: number): number => {
    if (info < 24) return info;
    const n = info === 24 ? 1 : info === 25 ? 2 : info === 26 ? 4 : info === 27 ? 8 : -1;
    if (n < 0 || i + n > data.length) throw new Error("bad cbor length");
    let v = 0;
    for (let k = 0; k < n; k++) v = v * 256 + data[i++];
    return v;
  };
  const item = (): unknown => {
    if (i >= data.length) throw new Error("truncated cbor");
    const b = data[i++];
    const major = b >> 5;
    const info = b & 31;
    switch (major) {
      case 0:
        return arg(info);
      case 1:
        return -1 - arg(info);
      case 2: {
        const n = arg(info);
        const v = data.slice(i, i + n);
        i += n;
        return v;
      }
      case 3: {
        const n = arg(info);
        if (i + n > data.length) throw new Error("truncated text");
        const v = utf8(data.slice(i, i + n));
        i += n;
        return v;
      }
      case 4: {
        const n = arg(info);
        return Array.from({ length: n }, item);
      }
      case 5: {
        const n = arg(info);
        const m: Record<string, unknown> = {};
        for (let k = 0; k < n; k++) m[String(item())] = item();
        return m;
      }
      case 7:
        if (info === 20) return false;
        if (info === 21) return true;
        if (info === 22) return null;
        throw new Error("unsupported cbor simple value");
      default:
        throw new Error("unsupported cbor type");
    }
  };
  const v = item();
  if (i !== data.length) throw new Error("trailing cbor bytes");
  return v;
}

/** Steps 1-4. Never throws on bad input. `keys` maps kid -> raw 32-byte public key. */
export function verify(token: string, keys: Map<string, Uint8Array>, nowSec: number, ed25519: Ed25519Verify): Result {
  if (typeof token !== "string" || token.length > MAX_TOKEN_LEN) return { verdict: "not_ours" };
  const parts = token.trim().split(".");
  if (parts.length !== 3 || (parts[0] !== CARD_TAG && parts[0] !== SLIP_TAG)) return { verdict: "not_ours" };
  const [tag, body, sig] = parts as ["GTC1" | "GTS1", string, string];
  let payload: Payload;
  let signature: Uint8Array;
  try {
    const p = cborDecode(b64urlDecode(body));
    if (!p || typeof p !== "object" || Array.isArray(p) || p instanceof Uint8Array) return { verdict: "forged", tag };
    payload = p as Payload;
    signature = b64urlDecode(sig);
  } catch {
    return { verdict: "forged", tag };
  }
  const key = keys.get(String(payload.k));
  if (!key) return { verdict: "unknown_issuer", tag };
  let ok = false;
  try {
    ok = signature.length === 64 && ed25519(key, ascii(`${tag}.${body}`), signature);
  } catch {
    ok = false;
  }
  if (!ok) return { verdict: "forged", tag };
  if (typeof payload.x !== "number" || nowSec >= payload.x) return { verdict: "expired", tag, payload };
  return { verdict: "ok", tag, payload };
}
