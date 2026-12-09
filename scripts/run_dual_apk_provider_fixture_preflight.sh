#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SDK_ROOT="$(printenv ANDROID_HOME 2>/dev/null || true)"
if [ -z "$SDK_ROOT" ]; then
  SDK_ROOT="$(printenv ANDROID_SDK_ROOT 2>/dev/null || true)"
fi
if [ -z "$SDK_ROOT" ]; then
  echo "[BLOCKED] ANDROID_HOME/ANDROID_SDK_ROOT is missing" >&2
  exit 2
fi

ADB="$SDK_ROOT/platform-tools/adb"
BUILD_TOOLS="$SDK_ROOT/build-tools"
HOST_APK="$ROOT/build_workspace/app/build/outputs/apk/engineSecurity/app-engineSecurity.apk"
CALLER_APK="$ROOT/build_workspace/security-caller/build/outputs/apk/debug/security-caller-debug.apk"
HOST_PACKAGE_EXPECTED="com.veyravault.space.securityfixture"
CALLER_PACKAGE_EXPECTED="com.veyravault.securitycaller"
HOST_ACTIVITY="com.veyravault.space.securityfixture/com.veyravault.space.security.SecurityFixtureControlActivity"
CALLER_ACTIVITY="com.veyravault.securitycaller/com.veyravault.securitycaller.CallerPreflightActivity"
SERIAL="emulator-5554"
OUT_DIR="$ROOT/output_artifacts/provider-caller-security-fixture"
REPORT="$OUT_DIR/install-preflight.txt"
HOST_INSTALLED=0
CALLER_INSTALLED=0
SMOKE_ATTEMPTED=0
RESULT="BLOCKED"
CLEANUP="NOT_ATTEMPTED"

mkdir -p "$OUT_DIR"
: > "$REPORT"

fail() {
  echo "[BLOCKED] $*" | tee -a "$REPORT" >&2
  exit 1
}

remove_if_installed() {
  local package="$1"
  local installed
  installed="$("$ADB" -s "$SERIAL" shell pm list packages "$package" 2>/dev/null | tr -d '\\r' || true)"
  if printf '%s\\n' "$installed" | grep -Fqx "package:$package"; then
    "$ADB" -s "$SERIAL" uninstall "$package" >/dev/null 2>&1
    return $?
  fi
  return 0
}

cleanup() {
  EXIT_CODE=$?
  trap - EXIT
  set +e

  if [ "$SMOKE_ATTEMPTED" -eq 1 ]; then
    remove_if_installed "com.veyravault.securityfixture.installsmoke"
    SMOKE_REMOVE=$?
  else
    SMOKE_REMOVE=0
  fi
  if [ "$CALLER_INSTALLED" -eq 1 ]; then
    remove_if_installed "$CALLER_PACKAGE_EXPECTED"
    CALLER_REMOVE=$?
  else
    CALLER_REMOVE=0
  fi
  if [ "$HOST_INSTALLED" -eq 1 ]; then
    remove_if_installed "$HOST_PACKAGE_EXPECTED"
    HOST_REMOVE=$?
  else
    HOST_REMOVE=0
  fi

  if [ "$CALLER_REMOVE" -eq 0 ] && [ "$HOST_REMOVE" -eq 0 ] && [ "$SMOKE_REMOVE" -eq 0 ]; then
    CLEANUP="PASS"
  else
    CLEANUP="FAIL"
    RESULT="FAIL"
    EXIT_CODE=1
  fi

  {
    echo "result=$RESULT"
    echo "cleanup=$CLEANUP"
  } >> "$REPORT"

  echo "[INFO] Preflight result=$RESULT cleanup=$CLEANUP report=$REPORT"
  exit "$EXIT_CODE"
}
trap cleanup EXIT

[ -x "$ADB" ] || fail "Android adb is not executable: $ADB"
APKSIGNER="$(find "$BUILD_TOOLS" -type f -name apksigner | sort | tail -n 1)"
AAPT="$(find "$BUILD_TOOLS" -type f -name aapt | sort | tail -n 1)"
[ -x "$APKSIGNER" ] || fail "apksigner is unavailable"
[ -x "$AAPT" ] || fail "aapt is unavailable"
command -v unzip >/dev/null 2>&1 || fail "unzip is unavailable"

[ -f "$HOST_APK" ] || fail "Host fixture APK is missing: $HOST_APK"
[ -f "$CALLER_APK" ] || fail "Caller APK is missing: $CALLER_APK"

HOST_ARCH="$(uname -m)"
[ "$HOST_ARCH" = "arm64" ] || fail "Expected Apple Silicon host, got $HOST_ARCH"

HOST_ID="$("$AAPT" dump badging "$HOST_APK" | sed -n "s/^package: name='\([^']*\)'.*/\1/p" | head -n 1)"
CALLER_ID="$("$AAPT" dump badging "$CALLER_APK" | sed -n "s/^package: name='\([^']*\)'.*/\1/p" | head -n 1)"
[ "$HOST_ID" = "$HOST_PACKAGE_EXPECTED" ] || fail "Unexpected Host package ID: $HOST_ID"
[ "$CALLER_ID" = "$CALLER_PACKAGE_EXPECTED" ] || fail "Unexpected Caller package ID: $CALLER_ID"

HOST_NATIVE_LIST="$(unzip -Z1 "$HOST_APK" | grep '^lib/arm64-v8a/.*\.so$' || true)"
printf '%s\n' "$HOST_NATIVE_LIST" | grep -q '^lib/arm64-v8a/libblackbox\.so$' \
  || fail "Host APK does not contain lib/arm64-v8a/libblackbox.so"
if unzip -Z1 "$CALLER_APK" | grep -q '^lib/.*\.so$'; then
  fail "Caller APK unexpectedly contains native libraries"
fi

python3 "$ROOT/scripts/check_provider_fixture_apk_signers.py" \
  --host-apk "$HOST_APK" \
  --caller-apk "$CALLER_APK" \
  --workspace "$ROOT/build_workspace" \
  --android-sdk "$SDK_ROOT" >> "$REPORT" \
  || fail "Host/Caller APK signer verification failed"

"$ADB" -s "$SERIAL" wait-for-device
BOOTED="false"
for _ in $(seq 1 90); do
  BOOTED="$("$ADB" -s "$SERIAL" shell getprop sys.boot_completed | tr -d '\r')"
  [ "$BOOTED" = "1" ] && break
  sleep 2
done
[ "$BOOTED" = "1" ] || fail "Android emulator did not finish booting"

API_LEVEL="$("$ADB" -s "$SERIAL" shell getprop ro.build.version.sdk | tr -d '\r')"
DEVICE_ABI="$("$ADB" -s "$SERIAL" shell getprop ro.product.cpu.abi | tr -d '\r')"
ABI_LIST="$("$ADB" -s "$SERIAL" shell getprop ro.product.cpu.abilist | tr -d '\r')"
FINGERPRINT="$("$ADB" -s "$SERIAL" shell getprop ro.build.fingerprint | tr -d '\r')"
[ "$API_LEVEL" = "30" ] || fail "Expected Android API 30, got $API_LEVEL"
case "$ABI_LIST" in
  *arm64-v8a*) ;;
  *) fail "Emulator does not advertise arm64-v8a: $ABI_LIST" ;;
esac
[ "$DEVICE_ABI" = "arm64-v8a" ] || fail "Primary emulator ABI is not arm64-v8a: $DEVICE_ABI"

{
  echo "runner_arch=$HOST_ARCH"
  echo "api_level=$API_LEVEL"
  echo "device_abi=$DEVICE_ABI"
  echo "abi_list=$ABI_LIST"
  echo "build_fingerprint=$FINGERPRINT"
  echo "host_package=$HOST_ID"
  echo "caller_package=$CALLER_ID"
  echo "host_apk_sha256=$(shasum -a 256 "$HOST_APK" | awk '{print $1}')"
  echo "caller_apk_sha256=$(shasum -a 256 "$CALLER_APK" | awk '{print $1}')"
  echo "host_arm64_native_libraries:"
  printf '%s\n' "$HOST_NATIVE_LIST"
} >> "$REPORT"

"$ADB" -s "$SERIAL" logcat -c
SMOKE_APK="$ROOT/build_workspace/security-fixture-install-smoke.apk"
SMOKE_REPORT="$OUT_DIR/smoke-install.txt"
python3 "$ROOT/scripts/create_provider_fixture_install_smoke_apk.py" \
  --workspace "$ROOT/build_workspace" \
  --android-sdk "$SDK_ROOT" \
  --output "$SMOKE_APK" > "$SMOKE_REPORT" 2>&1 \
  || fail "Could not build and verify synthetic install smoke APK"
python3 "$ROOT/scripts/wait_for_android_package_service.py" \
  --adb "$ADB" \
  --serial "$SERIAL" \
  --report "$SMOKE_REPORT" \
  --timeout-seconds 60 \
  || fail "Android Package Manager service is unavailable; smoke install is forbidden"
SMOKE_ATTEMPTED=1
echo "smoke_install_mode=non-streaming" >> "$SMOKE_REPORT"
"$ADB" -s "$SERIAL" install --no-streaming "$SMOKE_APK" >> "$SMOKE_REPORT" 2>&1 \
  || fail "Synthetic PackageInstaller smoke install failed; Host/Caller install is forbidden"
SMOKE_UID_LINE="$("$ADB" -s "$SERIAL" shell pm list packages -U com.veyravault.securityfixture.installsmoke | tr -d '\r')"
printf '%s\n' "$SMOKE_UID_LINE" >> "$SMOKE_REPORT"
python3 - "$SMOKE_UID_LINE" <<'PY'
import re
import sys
lines = [line.strip() for line in sys.argv[1].splitlines() if line.strip()]
if len(lines) != 1 or re.fullmatch(r"package:com\.veyravault\.securityfixture\.installsmoke uid:[0-9]+", lines[0]) is None:
    raise SystemExit("[BLOCKED] Smoke package did not receive exactly one numeric UID")
print("smoke_uid=" + lines[0].rsplit(":", 1)[1])
PY
"$ADB" -s "$SERIAL" uninstall com.veyravault.securityfixture.installsmoke >> "$SMOKE_REPORT" 2>&1 \
  || fail "Synthetic smoke package uninstall failed"
SMOKE_ATTEMPTED=0
if "$ADB" -s "$SERIAL" shell pm list packages com.veyravault.securityfixture.installsmoke | grep -q 'package:'; then
  fail "Synthetic smoke package remained installed after uninstall"
fi
echo "smoke_install=PASS" >> "$REPORT"
echo "smoke_uninstall=PASS" >> "$REPORT"

HOST_INSTALLED=1
"$ADB" -s "$SERIAL" install --no-streaming -t -r "$HOST_APK" | tee -a "$REPORT"
CALLER_INSTALLED=1
"$ADB" -s "$SERIAL" install --no-streaming -r "$CALLER_APK" | tee -a "$REPORT"

"$ADB" -s "$SERIAL" shell pm list packages -U > "$OUT_DIR/packages-with-uids.txt"
python3 "$ROOT/scripts/verify_provider_fixture_uids.py" \
  --packages-file "$OUT_DIR/packages-with-uids.txt" \
  --host-package "$HOST_PACKAGE_EXPECTED" \
  --caller-package "$CALLER_PACKAGE_EXPECTED" >> "$REPORT" \
  || fail "PackageManager did not prove unique, distinct Host/Caller UIDs"

"$ADB" -s "$SERIAL" shell am start -W -n "$HOST_ACTIVITY" | tee -a "$REPORT"
HOST_LOG="$OUT_DIR/host-startup-logcat.txt"
HOST_READY=0
for _ in $(seq 1 30); do
  "$ADB" -s "$SERIAL" logcat -d -s SecurityHost:I SecurityFixtureControl:I > "$HOST_LOG"
  if grep -q "ENGINE_CORE_READY" "$HOST_LOG"; then
    HOST_READY=1
    break
  fi
  sleep 2
done
[ "$HOST_READY" -eq 1 ] || fail "Host did not report ENGINE_CORE_READY; see $HOST_LOG"
grep -F "debug=false" "$HOST_LOG" >/dev/null || fail "Host BuildConfig.DEBUG is not false"

"$ADB" -s "$SERIAL" shell am start -W -n "$CALLER_ACTIVITY" \
  --es host_package "$HOST_PACKAGE" | tee -a "$REPORT"
CALLER_LOG="$OUT_DIR/caller-preflight-logcat.txt"
"$ADB" -s "$SERIAL" logcat -d -s SecurityCallerPreflight:I > "$CALLER_LOG"
if ! grep -q "FIXTURE_PREFLIGHT=PASS;" "$CALLER_LOG"; then
  cat "$CALLER_LOG" >> "$REPORT"
  fail "Caller UID/provider metadata preflight did not PASS; see $CALLER_LOG"
fi
cat "$CALLER_LOG" >> "$REPORT"

RESULT="PASS"
echo "[PASS] Host Engine startup, distinct app UIDs, distinct certificates and P0/P25/P49 metadata verified."
echo "[INFO] No ContentProvider.call or _Black_|_init_process_ request was sent."
