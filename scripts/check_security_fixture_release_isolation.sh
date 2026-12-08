#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SDK_ROOT="$(printenv ANDROID_HOME 2>/dev/null || true)"
if [ -z "$SDK_ROOT" ]; then
  SDK_ROOT="$(printenv ANDROID_SDK_ROOT 2>/dev/null || true)"
fi
BUILD_TOOLS="$SDK_ROOT/build-tools"
RELEASE_DIR="$ROOT/build_workspace/app/build/outputs/apk/release"
OUT_DIR="$ROOT/output_artifacts/provider-caller-security-fixture"
REPORT="$OUT_DIR/release-isolation.txt"

mkdir -p "$OUT_DIR"
: > "$REPORT"

AAPT="$(find "$BUILD_TOOLS" -type f -name aapt | sort | tail -n 1)"
[ -x "$AAPT" ] || { echo "[FAIL] aapt unavailable" | tee -a "$REPORT"; exit 1; }

RELEASE_APK="$(find "$RELEASE_DIR" -type f -name '*.apk' | head -n 1)"
[ -n "$RELEASE_APK" ] && [ -f "$RELEASE_APK" ] \
  || { echo "[FAIL] Release APK missing" | tee -a "$REPORT"; exit 1; }

MANIFEST="$OUT_DIR/release-manifest-tree.txt"
"$AAPT" dump xmltree "$RELEASE_APK" AndroidManifest.xml > "$MANIFEST"

if grep -Eiq 'SecurityHostApplication|SecurityFixtureControlActivity|com\.veyravault\.securitycaller|testOnly' "$MANIFEST"; then
  echo "[FAIL] Test-only fixture marker found in Release Manifest" | tee -a "$REPORT"
  exit 1
fi

if ! grep -q 'VaultApp' "$MANIFEST"; then
  echo "[FAIL] Normal VaultApp Application was not found in Release Manifest" | tee -a "$REPORT"
  exit 1
fi

DEX_MARKERS="$(unzip -Z1 "$RELEASE_APK" | grep -E '^classes([0-9]+)?\.dex$' || true)"
[ -n "$DEX_MARKERS" ] || { echo "[FAIL] Release APK has no DEX entries" | tee -a "$REPORT"; exit 1; }
for dex in $DEX_MARKERS; do
  if unzip -p "$RELEASE_APK" "$dex" | strings | grep -Eiq 'SecurityHostApplication|SecurityFixtureControlActivity|SecurityCallerPreflight|com\.veyravault\.securitycaller'; then
    echo "[FAIL] Test-only fixture class/string found in Release DEX: $dex" | tee -a "$REPORT"
    exit 1
  fi
done

{
  echo "result=PASS"
  echo "release_apk=$RELEASE_APK"
  echo "release_apk_sha256=$(shasum -a 256 "$RELEASE_APK" | awk '{print $1}')"
  echo "application=VaultApp"
  echo "fixture_application=ABSENT"
  echo "fixture_activity=ABSENT"
  echo "caller_package=ABSENT"
  echo "testOnly=ABSENT"
} | tee -a "$REPORT"

echo "[PASS] Test-only Engine security fixture is absent from the production Release Manifest and DEX."
