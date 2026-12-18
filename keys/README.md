# keys/

Local QR signing keys live here and are git-ignored. Create one with:

```bash
cd apps/api && uv run python -m app.scripts.gen_signing_key --kid gtclocal --out-dir ../../keys
```

- `<kid>.ed25519` — **private** seed (mode 0600). Never commit, copy into chat, or log. Production (`gtc27a`) is
  generated on the server only, then backed up offline (two encrypted USB copies held by different organizers).
- `<kid>.pub` — public key (base64url). Safe to share; the gate app and web bundle these, and `GET /public/keys` serves them.
