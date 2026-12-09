#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SDK_ROOT="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
if [[ -z "$SDK_ROOT" ]]; then
  echo "[BLOCKED] ANDROID_HOME/ANDROID_SDK_ROOT is missing" >&2
  exit 2
fi

export ANDROID_HOME="$SDK_ROOT"
export ANDROID_SDK_ROOT="$SDK_ROOT"
export ANDROID_AVD_HOME="${ANDROID_AVD_HOME:-$HOME/.android/avd}"
mkdir -p "$ANDROID_AVD_HOME"

CMDLINE_DIR="$SDK_ROOT/cmdline-tools"
SDKMANAGER="$CMDLINE_DIR/latest/bin/sdkmanager"
AVDMANAGER="$CMDLINE_DIR/latest/bin/avdmanager"
ADB="$SDK_ROOT/platform-tools/adb"
EMULATOR="$SDK_ROOT/emulator/emulator"
AVD_NAME="provider-caller-arm64-fixture"
SYSTEM_IMAGE="system-images;android-30;google_apis;arm64-v8a"
SERIAL="emulator-5554"
OUT_DIR="$ROOT/output_artifacts/provider-caller-security-fixture"
EMULATOR_LOG="$OUT_DIR/emulator-runtime.txt"
EMULATOR_PID=""

mkdir -p "$OUT_DIR"
: > "$EMULATOR_LOG"

fail() {
  echo "[BLOCKED] $*" | tee -a "$EMULATOR_LOG" >&2
  exit 1
}

cleanup() {
  local exit_code=$?
  trap - EXIT
  set +e
  if [[ -n "$EMULATOR_PID" ]] && [[ -x "$ADB" ]]; then
    "$ADB" -s "$SERIAL" emu kill >> "$EMULATOR_LOG" 2>&1
  fi
  if [[ -n "$EMULATOR_PID" ]]; then
    wait "$EMULATOR_PID" 2>/dev/null
  fi
  echo "emulator_cleanup=attempted" >> "$EMULATOR_LOG"
  exit "$exit_code"
}
trap cleanup EXIT

if [[ ! -x "$SDKMANAGER" ]]; then
  mkdir -p "$CMDLINE_DIR"
  TEMP_DIR="$(mktemp -d)"
  trap 'rm -rf "$TEMP_DIR"; cleanup' EXIT
  curl -fsSL "https://dl.google.com/android/repository/commandlinetools-mac-14742923_latest.zip" \
    -o "$TEMP_DIR/commandlinetools.zip"
  unzip -q "$TEMP_DIR/commandlinetools.zip" -d "$TEMP_DIR"
  rm -rf "$CMDLINE_DIR/latest"
  mv "$TEMP_DIR/cmdline-tools" "$CMDLINE_DIR/latest"
  rm -rf "$TEMP_DIR"
  trap cleanup EXIT
fi

[[ -x "$SDKMANAGER" ]] || fail "sdkmanager is unavailable: $SDKMANAGER"
[[ -x "$AVDMANAGER" ]] || fail "avdmanager is unavailable: $AVDMANAGER"
[[ "$(uname -m)" == "arm64" ]] || fail "Expected Apple Silicon runner, got $(uname -m)"

export PATH="$SDK_ROOT/platform-tools:$SDK_ROOT/emulator:$CMDLINE_DIR/latest/bin:$PATH"

echo "[INFO] Accepting Android SDK licenses" | tee -a "$EMULATOR_LOG"
printf 'y\n%.0s' {1..100} | "$SDKMANAGER" --licenses >/dev/null
echo "[INFO] Installing API-30 Google APIs ARM64 emulator fixture components" | tee -a "$EMULATOR_LOG"
printf 'y\n%.0s' {1..100} | "$SDKMANAGER" --install \
  "build-tools;37.0.0" platform-tools "platforms;android-30" emulator "$SYSTEM_IMAGE" \
  >/dev/null

[[ -x "$ADB" ]] || fail "adb is unavailable"
[[ -x "$EMULATOR" ]] || fail "Android emulator binary is unavailable"

echo "[INFO] Requiring native ARM64 hardware virtualization before AVD creation" | tee -a "$EMULATOR_LOG"
ACCEL_OUTPUT="$("$EMULATOR" -accel-check 2>&1)" || fail "Android Emulator -accel-check failed; software TCG fallback is forbidden"
printf '%s\\n' "$ACCEL_OUTPUT" | tail -c 4000 >> "$EMULATOR_LOG"
if ! grep -Eiq 'KVM \\(version [0-9]+\\) is installed and usable|Hypervisor\\.Framework .*Version' <<< "$ACCEL_OUTPUT"; then
  fail "No usable KVM or Hypervisor.Framework accelerator; refusing unaccelerated ARM64 boot"
fi
echo "hardware_acceleration=PASS" >> "$EMULATOR_LOG"

echo "[INFO] Creating disposable AVD: $AVD_NAME" | tee -a "$EMULATOR_LOG"
printf 'no\n' | "$AVDMANAGER" create avd --force -n "$AVD_NAME" \
  --package "$SYSTEM_IMAGE" --device pixel_2 >/dev/null
AVD_CONFIG="$ANDROID_AVD_HOME/$AVD_NAME.avd/config.ini"
[[ -f "$AVD_CONFIG" ]] || fail "AVD config was not created"
printf '\nhw.cpu.ncore=3\n' >> "$AVD_CONFIG"

echo "[INFO] Launching ARM64 emulator with hardware acceleration required" | tee -a "$EMULATOR_LOG"
"$EMULATOR" -port 5554 -avd "$AVD_NAME" -accel on \
  -no-snapshot -no-window -gpu software -noaudio -no-boot-anim \
  -verbose -show-kernel >> "$EMULATOR_LOG" 2>&1 &
EMULATOR_PID=$!

DEVICE_READY=0
for _ in $(seq 1 180); do
  DEVICE_STATE="$("$ADB" devices | awk -v serial="$SERIAL" '$1 == serial {print $2; exit}')"
  if [[ "$DEVICE_STATE" == "device" ]]; then
    DEVICE_READY=1
    break
  fi
  if ! kill -0 "$EMULATOR_PID" 2>/dev/null; then
    fail "Emulator process exited before adb device became ready"
  fi
  sleep 2
done
[[ "$DEVICE_READY" -eq 1 ]] || fail "Timed out waiting for adb device"

echo "[INFO] Waiting for sys.boot_completed (max 1800 seconds)" | tee -a "$EMULATOR_LOG"
BOOTED=0
for _ in $(seq 1 900); do
  BOOT_VALUE="$("$ADB" -s "$SERIAL" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
  if [[ "$BOOT_VALUE" == "1" ]]; then
    BOOTED=1
    break
  fi
  if ! kill -0 "$EMULATOR_PID" 2>/dev/null; then
    fail "Emulator process exited before boot completed"
  fi
  sleep 2
done
[[ "$BOOTED" -eq 1 ]] || fail "Android emulator did not finish booting within 1800 seconds"

API_LEVEL="$("$ADB" -s "$SERIAL" shell getprop ro.build.version.sdk | tr -d '\r')"
DEVICE_ABI="$("$ADB" -s "$SERIAL" shell getprop ro.product.cpu.abi | tr -d '\r')"
ABI_LIST="$("$ADB" -s "$SERIAL" shell getprop ro.product.cpu.abilist | tr -d '\r')"
FINGERPRINT="$("$ADB" -s "$SERIAL" shell getprop ro.build.fingerprint | tr -d '\r')"
[[ "$API_LEVEL" == "30" ]] || fail "Expected API 30, got $API_LEVEL"
[[ "$DEVICE_ABI" == "arm64-v8a" ]] || fail "Expected arm64-v8a, got $DEVICE_ABI"
[[ "$ABI_LIST" == *"arm64-v8a"* ]] || fail "ABI list lacks arm64-v8a: $ABI_LIST"

echo "boot_completed=$BOOT_VALUE" >> "$EMULATOR_LOG"
echo "api_level=$API_LEVEL" >> "$EMULATOR_LOG"
echo "device_abi=$DEVICE_ABI" >> "$EMULATOR_LOG"
echo "abi_list=$ABI_LIST" >> "$EMULATOR_LOG"
echo "build_fingerprint=$FINGERPRINT" >> "$EMULATOR_LOG"

echo "[INFO] Waiting for PackageManager and ActivityManager (max 180 seconds)" | tee -a "$EMULATOR_LOG"
CORE_READY=0
for _ in $(seq 1 90); do
  PM_OUTPUT="$("$ADB" -s "$SERIAL" shell pm list packages -U 2>&1)" || PM_OUTPUT=""
  AM_OUTPUT="$("$ADB" -s "$SERIAL" shell am get-current-user 2>&1)" || AM_OUTPUT=""
  if [[ "$PM_OUTPUT" == *"package:"* ]] && [[ "$AM_OUTPUT" =~ ^[0-9]+$ ]]; then
    CORE_READY=1
    break
  fi
  sleep 2
done
[[ "$CORE_READY" -eq 1 ]] || fail "PackageManager/ActivityManager shell readiness not reached"
echo "package_manager_ready=PASS" >> "$EMULATOR_LOG"
echo "activity_manager_ready=PASS" >> "$EMULATOR_LOG"

# Diagnostic only: InputManager is not required by this headless shell-driven
# fixture. No keyboard, touch, or gesture events are injected.
INPUT_SERVICE="$("$ADB" -s "$SERIAL" shell service check input 2>&1 || true)"
echo "input_service_diagnostic=$INPUT_SERVICE" >> "$EMULATOR_LOG"
echo "[INFO] InputManager status recorded; no user input will be injected" | tee -a "$EMULATOR_LOG"

bash "$ROOT/scripts/run_dual_apk_provider_fixture_preflight.sh"
