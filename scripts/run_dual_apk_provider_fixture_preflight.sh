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
RESULT="BLOCKED"
CLEANUP="NOT_ATTEMPTED"
SIGNER_TMP=""

mkdir -p "$OUT_DIR"
: > "$REPORT"

fail() {
  echo "[BLOCKED] $*" | tee -a "$REPORT" >&2
  exit 1
}

cleanup() {
  EXIT_CODE=$?
  trap - EXIT
  set +e

  if [ -n "$SIGNER_TMP" ] && [ -d "$SIGNER_TMP" ]; then
    rm -rf "$SIGNER_TMP"
  fi

  if [ "$CALLER_INSTALLED" -eq 1 ]; then
    "$ADB" -s "$SERIAL" uninstall "$CALLER_PACKAGE_EXPECTED" >/dev/null 2>&1
    CALLER_REMOVE=$?
  else
    CALLER_REMOVE=0
  fi
  if [ "$HOST_INSTALLED" -eq 1 ]; then
    "$ADB" -s "$SERIAL" uninstall "$HOST_PACKAGE_EXPECTED" >/dev/null 2>&1
    HOST_REMOVE=$?
  else
    HOST_REMOVE=0
  fi

  if [ "$CALLER_REMOVE" -eq 0 ] && [ "$HOST_REMOVE" -eq 0 ]; then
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

KEYTOOL="$(command -v keytool || true)"
OPENSSL="$(command -v openssl || true)"
[ -x "$KEYTOOL" ] || fail "keytool is unavailable"
[ -x "$OPENSSL" ] || fail "OpenSSL is unavailable"

KEY_PROPERTIES="$ROOT/build_workspace/gradle.properties"
HOST_KEYSTORE="$ROOT/build_workspace/security-fixture-keys/host-security-fixture.jks"
CALLER_KEYSTORE="$ROOT/build_workspace/security-fixture-keys/caller-security-fixture.jks"
[ -f "$KEY_PROPERTIES" ] || fail "Disposable fixture Gradle properties are missing"
[ -f "$HOST_KEYSTORE" ] || fail "Host fixture keystore is missing"
[ -f "$CALLER_KEYSTORE" ] || fail "Caller fixture keystore is missing"

# Read exactly one property without logging it. Passwords stay in shell-local
# variables and are never exported, echoed or written to the evidence bundle.
read_fixture_property() {
  python3 - "$KEY_PROPERTIES" "$1" <<'PY'
import sys
path, wanted = sys.argv[1:3]
values = []
with open(path, "r", encoding="utf-8") as handle:
    for raw in handle:
        line = raw.strip()
        if not line or line.startswith(("#", "!")):
            continue
        key, separator, value = line.partition("=")
        if separator and key.strip() == wanted:
            values.append(value.strip())
if len(values) != 1 or not values[0]:
    raise SystemExit("Required disposable fixture property is missing or duplicated: " + wanted)
sys.stdout.write(values[0])
PY
}

HOST_STORE_PASSWORD="$(read_fixture_property securityFixtureHostStorePassword)" \
  || fail "Host fixture keystore password property is invalid"
CALLER_STORE_PASSWORD="$(read_fixture_property securityFixtureCallerStorePassword)" \
  || fail "Caller fixture keystore password property is invalid"

SIGNER_TMP="$(mktemp -d "$OUT_DIR/signer-check.XXXXXX")"
chmod 700 "$SIGNER_TMP"
umask 077
printf '%s' "$HOST_STORE_PASSWORD" > "$SIGNER_TMP/host-storepass"
printf '%s' "$CALLER_STORE_PASSWORD" > "$SIGNER_TMP/caller-storepass"
unset HOST_STORE_PASSWORD CALLER_STORE_PASSWORD

# apksigner validates the Android signing schemes. Certificate identity is
# independently extracted from the APK's V1 PKCS#7 signer and matched to its
# exact per-fixture JKS alias. A parser mismatch can no longer silently block
# two genuinely different fixture keys or allow an unexpected key through.
"$APKSIGNER" verify --verbose "$HOST_APK" > "$SIGNER_TMP/host-apksigner.txt" 2>&1 \
  || fail "Host APK signature verification failed"
"$APKSIGNER" verify --verbose "$CALLER_APK" > "$SIGNER_TMP/caller-apksigner.txt" 2>&1 \
  || fail "Caller APK signature verification failed"

extract_apk_v1_signer_sha256() {
  local apk="$1"
  local label="$2"
  local entries
  local entry_count
  local signature_entry
  local certificate_pem
  local certificate_count

  entries="$(unzip -Z1 "$apk" | grep -Ei '^META-INF/[^/]+\.(RSA|DSA|EC)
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
  echo "host_cert_sha256=$HOST_CERT"
  echo "caller_cert_sha256=$CALLER_CERT"
  echo "host_arm64_native_libraries:"
  printf '%s\n' "$HOST_NATIVE_LIST"
} >> "$REPORT"

"$ADB" -s "$SERIAL" logcat -c
"$ADB" -s "$SERIAL" install -t -r "$HOST_APK" | tee -a "$REPORT"
HOST_INSTALLED=1
"$ADB" -s "$SERIAL" install -r "$CALLER_APK" | tee -a "$REPORT"
CALLER_INSTALLED=1

"$ADB" -s "$SERIAL" shell pm list packages -U > "$OUT_DIR/packages-with-uids.txt"
grep -F "package:$HOST_PACKAGE_EXPECTED " "$OUT_DIR/packages-with-uids.txt" >> "$REPORT" \
  || fail "Host package UID is absent from PackageManager output"
grep -F "package:$CALLER_PACKAGE_EXPECTED " "$OUT_DIR/packages-with-uids.txt" >> "$REPORT" \
  || fail "Caller package UID is absent from PackageManager output"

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
 || true)"
  entry_count="$(printf '%s\n' "$entries" | awk 'NF { n++ } END { print n+0 }')"
  [ "$entry_count" -eq 1 ] || fail "$label APK must contain exactly one V1 signer entry; found $entry_count"

  signature_entry="$(printf '%s\n' "$entries" | sed -n '1p')"
  "$OPENSSL" version >/dev/null 2>&1 || fail "OpenSSL is unavailable"
  unzip -p "$apk" "$signature_entry" > "$SIGNER_TMP/$label-signer.p7b" \
    || fail "$label APK signer entry could not be extracted"

  certificate_pem="$SIGNER_TMP/$label-signer-chain.pem"
  "$OPENSSL" pkcs7 -inform DER -in "$SIGNER_TMP/$label-signer.p7b" \
    -print_certs -out "$certificate_pem" 2>"$SIGNER_TMP/$label-openssl.stderr" \
    || fail "$label APK signer PKCS#7 certificate could not be parsed"
  certificate_count="$(grep -c -- '-----BEGIN CERTIFICATE-----' "$certificate_pem" || true)"
  [ "$certificate_count" -eq 1 ] \
    || fail "$label APK must contain exactly one signer certificate; found $certificate_count"

  "$OPENSSL" x509 -in "$certificate_pem" -outform DER 2>"$SIGNER_TMP/$label-x509.stderr" \
    | shasum -a 256 | awk '{print tolower($1)}'
}

HOST_CERT="$(extract_apk_v1_signer_sha256 "$HOST_APK" host)" \
  || fail "Host APK signer certificate extraction failed"
CALLER_CERT="$(extract_apk_v1_signer_sha256 "$CALLER_APK" caller)" \
  || fail "Caller APK signer certificate extraction failed"

HOST_KEY_CERT="$(keytool -exportcert -keystore "$HOST_KEYSTORE" -storetype JKS \
  -storepass:file "$SIGNER_TMP/host-storepass" -alias host-fixture 2>"$SIGNER_TMP/host-keytool.stderr" \
  | shasum -a 256 | awk '{print tolower($1)}')" \
  || fail "Host fixture keystore certificate export failed"
CALLER_KEY_CERT="$(keytool -exportcert -keystore "$CALLER_KEYSTORE" -storetype JKS \
  -storepass:file "$SIGNER_TMP/caller-storepass" -alias caller-fixture 2>"$SIGNER_TMP/caller-keytool.stderr" \
  | shasum -a 256 | awk '{print tolower($1)}')" \
  || fail "Caller fixture keystore certificate export failed"

[ -n "$HOST_CERT" ] && [ -n "$CALLER_CERT" ] \
  || fail "APK signer certificate fingerprint extraction returned an empty value"
[ "$HOST_CERT" = "$HOST_KEY_CERT" ] \
  || fail "Host APK signer does not match the Host fixture keystore"
[ "$CALLER_CERT" = "$CALLER_KEY_CERT" ] \
  || fail "Caller APK signer does not match the Caller fixture keystore"
[ "$HOST_CERT" != "$CALLER_CERT" ] \
  || fail "Host and Caller fixture keys unexpectedly share one signer certificate"

{
  echo "host_apksigner_verify=PASS"
  echo "caller_apksigner_verify=PASS"
  echo "host_apk_signer_sha256=$HOST_CERT"
  echo "caller_apk_signer_sha256=$CALLER_CERT"
  echo "host_keystore_match=PASS"
  echo "caller_keystore_match=PASS"
  echo "distinct_apk_signers=PASS"
} >> "$REPORT"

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
  echo "host_cert_sha256=$HOST_CERT"
  echo "caller_cert_sha256=$CALLER_CERT"
  echo "host_arm64_native_libraries:"
  printf '%s\n' "$HOST_NATIVE_LIST"
} >> "$REPORT"

"$ADB" -s "$SERIAL" logcat -c
"$ADB" -s "$SERIAL" install -t -r "$HOST_APK" | tee -a "$REPORT"
HOST_INSTALLED=1
"$ADB" -s "$SERIAL" install -r "$CALLER_APK" | tee -a "$REPORT"
CALLER_INSTALLED=1

"$ADB" -s "$SERIAL" shell pm list packages -U > "$OUT_DIR/packages-with-uids.txt"
grep -F "package:$HOST_PACKAGE_EXPECTED " "$OUT_DIR/packages-with-uids.txt" >> "$REPORT" \
  || fail "Host package UID is absent from PackageManager output"
grep -F "package:$CALLER_PACKAGE_EXPECTED " "$OUT_DIR/packages-with-uids.txt" >> "$REPORT" \
  || fail "Caller package UID is absent from PackageManager output"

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
