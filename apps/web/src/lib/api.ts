// Base URL of the FastAPI service. Locally: http://localhost:8000
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type PublicKey = { kid: string; alg: "Ed25519"; public_key: string; fingerprint: string };

export async function fetchPublicKeys(): Promise<PublicKey[]> {
  const res = await fetch(`${API_URL}/public/keys`, { cache: "no-store" });
  if (!res.ok) throw new Error(`API returned ${res.status}`);
  return res.json();
}
