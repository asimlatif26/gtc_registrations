#!/usr/bin/env bash
# Runs inside the gtc-gate-builder container (started by build-apk.sh). Repo is mounted at its host path.
set -euo pipefail
cd "$(dirname "$0")/.."
# Accept the Android SDK licences (standard for unattended builds); Gradle then downloads the SDK parts it needs
# (platform, build-tools, NDK, CMake) into the gtc-gate-sdk volume on the first build.
(yes | sdkmanager --sdk_root="$ANDROID_HOME" --licenses >/dev/null) || true
test -f "$ANDROID_HOME/licenses/android-sdk-license" || { echo "SDK licences not accepted" >&2; exit 1; }
if [ -f /signing/release.jks ]; then
  set -a; . /signing/signing.env; set +a
  export ORG_GRADLE_PROJECT_GTC_GATE_STORE_FILE=/signing/release.jks \
         ORG_GRADLE_PROJECT_GTC_GATE_STORE_PASSWORD="$GTC_GATE_STORE_PASSWORD" \
         ORG_GRADLE_PROJECT_GTC_GATE_KEY_ALIAS="$GTC_GATE_KEY_ALIAS" \
         ORG_GRADLE_PROJECT_GTC_GATE_KEY_PASSWORD="$GTC_GATE_KEY_PASSWORD"
else
  echo "WARNING: no signing key mounted; the APK is signed with the debug key (test only)" >&2
fi
cp package.json /tmp/package.json.bak            # prebuild rewrites the "android" script; keep the repo file as is
CI=1 npx expo prebuild --platform android --clean --no-install
cp /tmp/package.json.bak package.json
(cd android && ./gradlew --no-daemon --console=plain assembleRelease)
version=$(node -p "require('./app.json').expo.version")
mkdir -p dist-apk
cp android/app/build/outputs/apk/release/app-release.apk "dist-apk/gtc-gate-$version.apk"
"$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1)/apksigner" verify --print-certs "dist-apk/gtc-gate-$version.apk" | head -2
echo "APK: $(pwd)/dist-apk/gtc-gate-$version.apk  (API: $GTC_GATE_API_URL)"
