"""Generate an Ed25519 QR signing key.

    uv run python -m app.scripts.gen_signing_key --kid gtclocal --out-dir ../../keys

Prints only the public key and its fingerprint. Production keys (gtc27a) are generated on the API server itself.
"""

import argparse
import sys
from pathlib import Path

from app.services.signing_keys import KeyError_, b64url, fingerprint, generate_key_files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kid", required=True, help="key id, e.g. gtc27a (production), gtcstg1, gtclocal")
    parser.add_argument("--out-dir", type=Path, default=Path("../../keys"))
    args = parser.parse_args(argv)
    try:
        priv, pub, vk = generate_key_files(args.kid, args.out_dir)
    except KeyError_ as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"kid:         {args.kid}")
    print(f"public key:  {b64url(bytes(vk))}")
    print(f"fingerprint: {fingerprint(vk)}")
    print(f"private key: {priv} (mode 600, never commit or share)")
    print(f"public key:  {pub}")
    print("Next: set QR_SIGNING_KID and QR_SIGNING_KEY_PATH; back up the private file offline (see keys/README.md).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
