// Native build settings for the GTC Gate APK (VERIFIER_APP.md §9), as a local config plugin so no extra packages are
// needed. Options: { cleartext: boolean }.
// 1. Plain-HTTP traffic is allowed ONLY when the build's API URL is http:// (office testing). https builds stay
//    HTTPS-only (Android default).
// 2. Release APKs are signed with the GTC Gate key when the Gradle properties GTC_GATE_STORE_FILE,
//    GTC_GATE_STORE_PASSWORD, GTC_GATE_KEY_ALIAS, GTC_GATE_KEY_PASSWORD are given (the build container passes them as
//    ORG_GRADLE_PROJECT_* env vars from ~/gtc-gate-signing). Without them: debug key, for a quick local test only.
const { withAndroidManifest, withAppBuildGradle, withGradleProperties } = require("expo/config-plugins");

const SIGNING = `
        release {
            if (project.hasProperty('GTC_GATE_STORE_FILE')) {
                storeFile file(GTC_GATE_STORE_FILE)
                storePassword GTC_GATE_STORE_PASSWORD
                keyAlias GTC_GATE_KEY_ALIAS
                keyPassword GTC_GATE_KEY_PASSWORD
            } else {
                initWith signingConfigs.debug
            }
        }`;

const withCleartext = (config, cleartext) =>
  withAndroidManifest(config, (c) => {
    const app = c.modResults.manifest.application[0];
    app.$["android:usesCleartextTraffic"] = String(cleartext);
    return c;
  });

const withSigning = (config) =>
  withAppBuildGradle(config, (c) => {
    let g = c.modResults.contents;
    if (!g.includes("GTC_GATE_STORE_FILE")) {
      g = g.replace(/signingConfigs\s*\{/, (m) => m + SIGNING);
      // the template's release buildType uses signingConfigs.debug; point it at ours
      g = g.replace(/(release\s*\{[^}]*?)signingConfig\s+signingConfigs\.debug/, "$1signingConfig signingConfigs.release");
    }
    c.modResults.contents = g;
    return c;
  });

// 3. Phone CPUs only (ARM): leaves out emulator (x86) code, roughly halving the APK.
const withArmOnly = (config) =>
  withGradleProperties(config, (c) => {
    c.modResults = c.modResults.filter((p) => p.key !== "reactNativeArchitectures");
    c.modResults.push({ type: "property", key: "reactNativeArchitectures", value: "armeabi-v7a,arm64-v8a" });
    return c;
  });

module.exports = (config, { cleartext = false } = {}) => withArmOnly(withSigning(withCleartext(config, cleartext)));
