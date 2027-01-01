#!/usr/bin/env python3
"""Source contract for the separately signed ARMv7 companion installer package."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PREPARE = (ROOT / "scripts/prepare_workspace.py").read_text(encoding="utf-8")
EMBED = (ROOT / "scripts/embed_runtime32_companion.py").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github/workflows/build-and-audit.yml").read_text(encoding="utf-8")
QUALIFICATION_WORKFLOW = (ROOT / ".github/workflows/linux-arm64-emulator-qualification.yml").read_text(encoding="utf-8")
INSTALLER = (ROOT / "app/src/main/java/com/veyravault/space/core/Runtime32Installer.java").read_text(encoding="utf-8")
CLIENT = (ROOT / "app/src/main/java/com/veyravault/space/core/Runtime32EngineClient.java").read_text(encoding="utf-8")
MANIFEST = (ROOT / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
FILE_PATHS = (ROOT / "app/src/main/res/xml/runtime32_file_paths.xml").read_text(encoding="utf-8")
RUNTIME_MANIFEST = (ROOT / "runtime32/src/main/AndroidManifest.xml").read_text(encoding="utf-8")

# Workspace generation creates an independent Android package which shares reviewed
# Java/resources but pins its native process to ARMv7 only.
runtime_module = PREPARE[
    PREPARE.index("runtime32_gradle_content ="):
    PREPARE.index("settings_gradle =", PREPARE.index("runtime32_gradle_content ="))
]
assert 'applicationId "com.veyravault.space.runtime32"' in runtime_module
runtime_release = runtime_module[runtime_module.index("release {{"):runtime_module.index("debug {{", runtime_module.index("release {{"))]
assert "vcsInfo {{" in runtime_release
assert "include = false" in runtime_release
assert 'abiFilters "armeabi-v7a"' in runtime_module
assert 'java.srcDirs = ["../app/src/main/java"]' in runtime_module
assert 'res.srcDirs = ["../app/src/main/res"]' in runtime_module
assert 'jniLibs.srcDirs = ["../app/src/main/jniLibs"]' in runtime_module
assert "implementation project(':Bcore')" in runtime_module
assert "modules = [\"':app'\", \"':Bcore'\", \"':runtime32'\"]" in PREPARE

# The companion APK is validated before it is embedded: exact package ID,
# one ELF32 ARM ABI, no 64-bit libraries, and the expected Bcore JNI library.
for required in (
    'EXPECTED_PACKAGE = "com.veyravault.space.runtime32"',
    'EXPECTED_ASSET = Path("app/src/main/assets/runtime32/companion.apk")',
    'REQUIRED_LIBRARY = "lib/armeabi-v7a/libblackbox.so"',
    'if header[:4] != b"\\x7fELF" or header[4] != 1 or header[5] != 1:',
    'int.from_bytes(header[18:20], "little") != 40',
    'not info.filename.startswith("lib/armeabi-v7a/")',
    "runtime32_companion_audit_report.txt",
):
    assert required in EMBED, required

# Release sequence is deliberate: build helper, audit/embed its unsigned bytes,
# then compile the host APK with the asset already present.
runtime_build = WORKFLOW.index("run: ./gradlew :runtime32:assembleRelease")
embed_step = WORKFLOW.index("run: python3 scripts/embed_runtime32_companion.py --workspace build_workspace")
host_build = WORKFLOW.index("run: ./gradlew :app:assembleRelease")
main_audit = WORKFLOW.index("run: python3 scripts/prepare_workspace.py --post-build")
separate_helper = WORKFLOW.index("Preserve and separately audit unsigned Runtime32 companion")
upload = WORKFLOW.index("name: VeyraVault-unsigned-build")
assert runtime_build < embed_step < host_build < main_audit < separate_helper < upload

# Both packages are distributed in the unsigned artifact and later signed with
# the same private release key; the embedded bytes must equal the signed helper.
sign_job = WORKFLOW[WORKFLOW.index("sign-release:"):]
assert "refs/heads/feat/veyra-vault-product-foundation" in sign_job
assert "unsigned/VeyraVault-Runtime32-unsigned.apk" in sign_job
assert '"$RUNNER_TEMP/veyravault-release.keystore"' in sign_job
assert sign_job.count('--ks "$RUNNER_TEMP/veyravault-release.keystore"') == 2
assert sign_job.index('signed/VeyraVault-Runtime32.apk') < sign_job.index(
    'zip -q -d "$RUNNER_TEMP/main-with-unsigned-companion.apk"'
)
assert sign_job.index('zip -q -d "$RUNNER_TEMP/main-with-unsigned-companion.apk"') < sign_job.index(
    'zip -0 -q "$RUNNER_TEMP/main-with-unsigned-companion.apk"'
)
assert sign_job.index('zip -0 -q "$RUNNER_TEMP/main-with-unsigned-companion.apk"') < sign_job.index(
    '"$ZIPALIGN" -f -p 4 "$RUNNER_TEMP/main-with-unsigned-companion.apk"'
)
assert 'cmp -s "$RUNNER_TEMP/extracted-runtime32.apk" signed/VeyraVault-Runtime32.apk' in sign_job
assert "Verified using v1 scheme (JAR signing): true" in sign_job
assert "Verified using v2 scheme (APK Signature Scheme v2): true" in sign_job
assert "Verified using v3 scheme (APK Signature Scheme v3): true" in sign_job

# The companion-dependent Runtime32 integration class is kept out of the
# generic API-28 and API-27 suites. Its dedicated E2E installs the helper only
# after verifying that the actual guest supports both ARM bitnesses.
default_test_step = WORKFLOW[
    WORKFLOW.index("Run Room Android instrumentation tests"):
    WORKFLOW.index("# Preserve raw Gradle/AndroidJUnit reports")
]
assert "Runtime32CompanionInstrumentationTest" in default_test_step
assert "android.testInstrumentationRunnerArguments.notClass=" in default_test_step
api27_runner = (ROOT / "scripts/run_android_api27_compatibility.sh").read_text(encoding="utf-8")
api21_class = "com.veyravault.space.core.LegacyApi21CompatibilityInstrumentationTest"
runtime32_class = "com.veyravault.space.core.Runtime32CompanionInstrumentationTest"
assert "notClass=" + api21_class + "," + runtime32_class in api27_runner

e2e_runtime32 = Path(ROOT / ".github/workflows/split-apk-engine-e2e.yml").read_text(encoding="utf-8")
# The independent Runtime32 job may proceed after a producer failure, but never
# after cancellation or skip. It must validate same-run artifacts and derive
# metadata before attempting emulator installation/boot.
assert "always() && (needs.split-engine-e2e.result == 'success' || needs.split-engine-e2e.result == 'failure')" in e2e_runtime32
assert "name: Preflight same-run Runtime32 inputs and derive instrumentation metadata" in e2e_runtime32
preflight_start = e2e_runtime32.index("name: Preflight same-run Runtime32 inputs and derive instrumentation metadata")
emulator_setup = e2e_runtime32.index("name: Install API 30 ARM64 emulator base and prepare AVD")
assert preflight_start < emulator_setup
preflight_block = e2e_runtime32[preflight_start:emulator_setup]
for required_input in (
    "host-debug.apk",
    "instrumentation-debug.apk",
    "runtime32-debug.apk",
    "split-fixture.aab",
    "bundletool-all-1.18.3.jar",
):
    assert required_input in preflight_block, required_input
assert "zipfile.ZipFile" in preflight_block
assert 'apkanalyzer, "manifest", "print"' in preflight_block
assert 'instrumentation-package-metadata.txt' in preflight_block
assert "Runtime32CompanionInstrumentationTest" in e2e_runtime32
assert "com.veyravault.space.core.Runtime32CompanionInstrumentationTest" in e2e_runtime32
assert "install-runtime32-companion.txt" in e2e_runtime32
assert "runtime32-e2e-status.txt" in e2e_runtime32
assert "NOT_RUN: API 30 ARM64 image reports no armeabi-v7a 32-bit process ABI" in e2e_runtime32
assert e2e_runtime32.index("install-runtime32-companion.txt") < e2e_runtime32.index(
    "com.veyravault.space.core.Runtime32CompanionInstrumentationTest"
)
# The primary Split APK Engine job remains native ARM64 and fail-closed on
# Hypervisor.Framework; it is not silently downgraded to software acceleration.
split_engine_job = e2e_runtime32[
    e2e_runtime32.index("  split-engine-e2e:"):
    e2e_runtime32.index("  runtime32-abi32-e2e:")
]
assert '"$SDK_ROOT/emulator/emulator" -accel-check' in split_engine_job
assert "grep -Fq 'Hypervisor.Framework'" in split_engine_job
assert "-accel on" in split_engine_job
assert "guest_acceleration=hardware_hvf_forced" in split_engine_job
assert "-accel off" not in split_engine_job

# Runtime32's dedicated integration job opts into TCG because actual hosted
# macOS QEMU logs prove that HVF initialization fails on this ARM64 runner.
runtime32_job = e2e_runtime32[e2e_runtime32.index("  runtime32-abi32-e2e:"):]
assert "runs-on: macos-15" in runtime32_job
assert 'ANDROID_I_WANT_MY_TCG: "yes"' in runtime32_job
runtime32_tcg_boot_steps = [
    step
    for step in runtime32_job.split("      - name: ")
    if 'ANDROID_I_WANT_MY_TCG: "yes"' in step
]
assert len(runtime32_tcg_boot_steps) == 1, (
    "Runtime32 E2E must contain exactly one step-level TCG opt-in"
)
runtime32_tcg_boot = runtime32_tcg_boot_steps[0]
assert 'ANDROID_EMULATOR_FEATURES: "-HVF"' in runtime32_tcg_boot
assert "guest_acceleration=software_tcg_forced" in runtime32_job
assert "software_tcg_forced" + chr(92) + "n" in runtime32_job
assert "software_tcg_forced" + chr(92) + chr(92) + "n" not in runtime32_job
assert "-accel off" in runtime32_job
assert "-accel on" not in runtime32_job
assert "Hypervisor.Framework" not in runtime32_job
assert "timeout-minutes: 300" in runtime32_job

# The separate macOS ARM64 ABI qualification must pass the same TCG opt-in
# to the Emulator process, rather than only supplying -accel off. Locate the
# boot step by its technical opt-in, not its human-readable display name.
macos_tcg_job_start = QUALIFICATION_WORKFLOW.index(
    "  qualify-macos-arm64-tcg-runtime32:"
)
macos_tcg_next_job = re.search(
    r"(?m)^  [a-z0-9_-]+:\\s*$",
    QUALIFICATION_WORKFLOW[macos_tcg_job_start + 1:],
)
macos_tcg_job_end = (
    macos_tcg_job_start + 1 + macos_tcg_next_job.start()
    if macos_tcg_next_job
    else len(QUALIFICATION_WORKFLOW)
)
macos_tcg_job = QUALIFICATION_WORKFLOW[macos_tcg_job_start:macos_tcg_job_end]
assert "system-images;android-30;default;arm64-v8a" in macos_tcg_job
assert "system-images;android-30;aosp_atd;arm64-v8a" not in macos_tcg_job
macos_tcg_opt_in = '          ANDROID_I_WANT_MY_TCG: "yes"'
macos_tcg_opt_in_pos = macos_tcg_job.index(macos_tcg_opt_in)
macos_tcg_step_start = macos_tcg_job.rfind("      - name: ", 0, macos_tcg_opt_in_pos)
assert macos_tcg_step_start >= 0, "macOS Runtime32 TCG opt-in must belong to a named step"
macos_tcg_next_step = macos_tcg_job.find("      - name: ", macos_tcg_opt_in_pos)
macos_tcg_step_end = macos_tcg_next_step if macos_tcg_next_step >= 0 else len(macos_tcg_job)
macos_tcg_boot = macos_tcg_job[macos_tcg_step_start:macos_tcg_step_end]
assert 'ANDROID_EMULATOR_FEATURES: "-HVF"' in macos_tcg_boot
assert "-accel off" in macos_tcg_boot
assert "runtime32_armv7_native_smoke=PASS" in macos_tcg_job

assert 'timeout-minutes: 300' in e2e_runtime32
assert 'timeout-minutes: 80' in e2e_runtime32
assert 'timeout-minutes: 180' in e2e_runtime32
assert 'DEADLINE=$((SECONDS + 3600))' in e2e_runtime32
assert 'DEADLINE=$((SECONDS + 1800))' not in e2e_runtime32
assert 'export ANDROID_AVD_HOME="${ANDROID_AVD_HOME:-$HOME/.android/avd}"' in e2e_runtime32
assert 'printf \'no\\n\' | "$AVDMANAGER" create avd --force \\' in e2e_runtime32 and '\n            --name runtime32-abi32-sdk-api30 \\' in e2e_runtime32
assert '"$AVDMANAGER" list device > "$RUNNER_TEMP/avdmanager-device-list.txt" 2>&1 || true' in e2e_runtime32
assert 'tee "$RUNNER_TEMP/avdmanager-create.txt"' in e2e_runtime32
assert 'AVDMANAGER_STATUS=${PIPESTATUS[1]}' in e2e_runtime32
assert '"$EMULATOR" -list-avds > "$RUNNER_TEMP/emulator-avd-list.txt" 2>&1 || true' in e2e_runtime32
assert "grep -Fxq 'abi.type=arm64-v8a' \"$AVD_CONFIG\"" in e2e_runtime32
assert '--device "$DEVICE_ID"' not in e2e_runtime32
# The native guest must run ARM64 without a translation layer and also expose
# a real 32-bit ARMv7 process ABI for the isolated Runtime32 companion.
for required in (
    "getprop ro.product.cpu.abi",
    "getprop ro.product.cpu.abilist",
    "getprop ro.product.cpu.abilist32",
    "getprop ro.product.cpu.abilist64",
    "getprop ro.dalvik.vm.native.bridge",
    '[[ "$PRIMARY_ABI" != "arm64-v8a" ]]',
    '[[ ",$ABILIST64," != *",arm64-v8a,"* ]]',
    '[[ -n "$NATIVE_BRIDGE" && "$NATIVE_BRIDGE" != "0" ]]',
    'RUNTIME32_SUPPORTED=false',
    'if [[ ",$ABILIST32," == *",armeabi-v7a,"* ]]',
    'VEYRA_E2E_RUNTIME32_SUPPORTED=$RUNTIME32_SUPPORTED',
    'runtime32_supported = os.environ.get("VEYRA_E2E_RUNTIME32_SUPPORTED", "false").lower() == "true"',
    'no armeabi-v7a 32-bit process ABI',
):
    assert required in e2e_runtime32, required
assert '"ndk;23.2.8568313"' in e2e_runtime32
assert "run: python3 scripts/build_neon_probe.py" in e2e_runtime32
assert e2e_runtime32.index("run: python3 scripts/build_neon_probe.py") < e2e_runtime32.index(
    "./gradlew :app:assembleDebug :app:assembleDebugAndroidTest :runtime32:assembleDebug"
)
assert "Verify legacy NDK host toolchain availability" in e2e_runtime32

# User-controlled installation: no silent install API, no writable FileProvider URI,
# and the installed helper signer is independently checked by Runtime32EngineClient.
assert '"runtime32/companion.apk"' in INSTALLER
assert "Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES" in INSTALLER
assert "Intent.ACTION_INSTALL_PACKAGE" in INSTALLER
assert "Intent.EXTRA_RETURN_RESULT" in INSTALLER
assert "FileProvider.getUriForFile" in INSTALLER
assert "Intent.FLAG_GRANT_READ_URI_PERMISSION" in INSTALLER
assert "Intent.FLAG_GRANT_WRITE_URI_PERMISSION" not in INSTALLER
assert "hasMatchingSignature(context)" in CLIENT
assert "PackageManager.SIGNATURE_MATCH" in CLIENT
assert 'android:authorities="' + chr(36) + '{applicationId}.runtime32-files"' in MANIFEST
provider_start = MANIFEST.index('android:name="androidx.core.content.FileProvider"')
assert 'android:exported="false"' in MANIFEST[provider_start:provider_start + 700]
assert '@xml/runtime32_file_paths' in MANIFEST
assert 'path="runtime32/"' in FILE_PATHS
assert 'android:permission="com.veyravault.space.permission.RUNTIME32_BRIDGE"' in RUNTIME_MANIFEST
# Bcore declares cleartext traffic as true; the standalone companion must retain
# the host's stricter false value and resolve only that manifest merge conflict.
assert 'android:usesCleartextTraffic="false"' in RUNTIME_MANIFEST
assert 'tools:replace="android:usesCleartextTraffic"' in RUNTIME_MANIFEST

print("Runtime32 companion packaging and same-signer installer contract: PASS")
