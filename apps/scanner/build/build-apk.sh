#!/usr/bin/env bash
# Build the GTC Gate APK in Docker; nothing Android is installed on this machine (VERIFIER_APP.md §9).
#   GTC_GATE_API_URL=https://<api-host> apps/scanner/build/build-apk.sh   -> apps/scanner/dist-apk/gtc-gate-<version>.apk
# Signing key: ~/gtc-gate-signing/{release.jks,signing.env} (override with GTC_GATE_SIGNING_DIR), mounted read-only.
set -euo pipefail
: "${GTC_GATE_API_URL:?set GTC_GATE_API_URL to the API address the phones will use}"
app="$(cd "$(dirname "$0")/.." && pwd)"
signing="${GTC_GATE_SIGNING_DIR:-$HOME/gtc-gate-signing}"
docker build -q -t gtc-gate-builder --build-arg UID="$(id -u)" --build-arg GID="$(id -g)" "$app/build" >/dev/null
mounts=(-v "$app:$app" -v gtc-gate-sdk:/android-sdk -v gtc-gate-gradle:/cache/gradle)
[ -d "$signing" ] && mounts+=(-v "$signing:/signing:ro")
docker run --rm "${mounts[@]}" -e GTC_GATE_API_URL gtc-gate-builder bash "$app/build/inside.sh"
