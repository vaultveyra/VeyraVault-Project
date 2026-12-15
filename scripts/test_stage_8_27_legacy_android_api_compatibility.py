#!/usr/bin/env python3
"""Contracts for the Stage 8.27 minimum-API and legacy-signature validation."""
from __future__ import annotations

import importlib.util
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREPARE_PATH = ROOT / "scripts" / "prepare_workspace.py"
SPEC = importlib.util.spec_from_file_location("veyra_prepare_stage_827", PREPARE_PATH)
assert SPEC is not None and SPEC.loader is not None
prepare = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare)

app_gradle = (ROOT / "app" / "build.gradle").read_text(encoding="utf-8")
prepare_source = PREPARE_PATH.read_text(encoding="utf-8")
workflow = (ROOT / ".github" / "workflows" / "build-and-audit.yml").read_text(encoding="utf-8")
preflight = (ROOT / "app/src/main/java/com/veyravault/space/core/NativeAbiPreflight.java").read_text(encoding="utf-8")
date_formatter = (ROOT / "app/src/main/java/com/veyravault/space/core/DashboardDateFormatter.java").read_text(encoding="utf-8")
policy_source = ROOT / "app/src/main/java/com/veyravault/space/core/NativeAbiPolicy.java"
date_source = ROOT / "app/src/main/java/com/veyravault/space/core/DashboardDateFormatter.java"
instrumentation_path = ROOT / "app/src/androidTest/java/com/veyravault/space/core/LegacyApi21CompatibilityInstrumentationTest.java"
docs_path = ROOT / "docs/STAGE_8_27_LEGACY_ANDROID_API21_COMPATIBILITY.md"

assert "minSdkVersion 21" in app_gradle
assert "JavaVersion.VERSION_1_8" in app_gradle
assert 'app_java_ver = detect_app_java_version(os.path.join(ROOT, "app", "build.gradle"))' in prepare_source
assert "sourceCompatibility JavaVersion.{app_java_ver}" in prepare_source
assert "targetCompatibility JavaVersion.{app_java_ver}" in prepare_source
assert "java_ver = m.group(1)" not in prepare_source, (
    "Engine Java 21 must not overwrite VeyraVault app Java 8 source compatibility."
)

# Prove the detector reads the app module's own Gradle file and cannot inherit
# a different Engine module's Java level.
with tempfile.TemporaryDirectory(prefix="veyra-stage-827-") as temp:
    app_fixture = Path(temp) / "app.gradle"
    engine_fixture = Path(temp) / "Bcore.gradle"
    app_fixture.write_text(
        "android { compileOptions { sourceCompatibility JavaVersion.VERSION_1_8 } }",
        encoding="utf-8",
    )
    engine_fixture.write_text(
        "android { compileOptions { sourceCompatibility JavaVersion.VERSION_21 } }",
        encoding="utf-8",
    )
    assert prepare.detect_app_java_version(str(app_fixture)) == "VERSION_1_8"
    assert prepare.detect_app_java_version(str(engine_fixture)) == "VERSION_21"
assert prepare.detect_app_java_version(str(ROOT / "app" / "build.gradle")) == "VERSION_1_8"

# Newer framework API calls must remain behind their introduction-level guards.
assert "if (Build.VERSION.SDK_INT >= 33)" in preflight
assert "if (Build.VERSION.SDK_INT >= 23)" in preflight
assert 'Class.forName("dalvik.system.VMRuntime")' in preflight
assert "Math.floorDiv(" not in date_formatter
assert "Math.floorMod(" not in date_formatter
assert instrumentation_path.is_file()
instrumentation = instrumentation_path.read_text(encoding="utf-8")
for marker in (
    'assertEquals("This test must run on Android API 21", 21, Build.VERSION.SDK_INT)',
    "NativeAbiPreflight.inspectInstalledPackage",
    "InstrumentationRegistry",
    "matchesInstalledPackage",
    "META-INF/services/",
    "AndroidDispatcherFactory",
    "AndroidExceptionPreHandler",
):
    assert marker in instrumentation, f"Missing API-21 runtime coverage: {marker}"

# CI must exercise both the declared minimum API and the API-34 instrumentation image.
# The minimum-API test class is excluded from the API-34 full suite, then run alone
# on the dedicated API-21 emulator. This prevents a false failure on API 34 while
# preserving a real assertion that the smoke test executes on API 21.
api34_start = workflow.index("Run Room Android instrumentation tests")
api21_start = workflow.index("Run Android API 21 legacy compatibility smoke tests")
api27_start = workflow.index("Run Android 8.1 API 27 target-device compatibility instrumentation tests")
audit_start = workflow.index("Test source audit contract", api27_start)
api34 = workflow[api34_start:api21_start]
api21 = workflow[api21_start:api27_start]
api27 = workflow[api27_start:audit_start]
api21_class = "com.veyravault.space.core.LegacyApi21CompatibilityInstrumentationTest"
runtime32_class = "com.veyravault.space.core.Runtime32CompanionInstrumentationTest"
api34_excluded_classes = api21_class + "," + runtime32_class
assert "api-level: 34" in api34
assert "notClass=" + api34_excluded_classes in api34, (
    "API-21-only and separately provisioned Runtime32 tests must be excluded from the generic API-34 suite."
)
api34_connected_commands = [line.strip() for line in api34.splitlines() if line.strip().startswith("./gradlew :app:connectedDebugAndroidTest")]
assert api34_connected_commands == [
    "./gradlew :app:connectedDebugAndroidTest --no-daemon --stacktrace "
    "-Pandroid.testInstrumentationRunnerArguments.notClass=" + api34_excluded_classes
], (
    "API-34 Gradle invocation must keep both exclusions in one shell-safe notClass command."
)
assert "install-runtime32-companion.txt" in (ROOT / ".github/workflows/split-apk-engine-e2e.yml").read_text(encoding="utf-8")
assert "api-level: 21" in api21
assert "arch: x86_64" in api21
assert "-Pandroid.testInstrumentationRunnerArguments.class=" + api21_class in api21, (
    "The API-21 emulator must explicitly execute the minimum-API instrumentation class."
)
assert "api-level: 27" in api27 and "arch: x86_64" in api27
assert "script: bash ../scripts/run_android_api27_compatibility.sh" in api27, (
    "The emulator runner must invoke the API-27 script as one shell command."
)
api27_runner_path = ROOT / "scripts" / "run_android_api27_compatibility.sh"
assert api27_runner_path.is_file(), "The standalone API-27 runner script must exist."
api27_runner = api27_runner_path.read_text(encoding="utf-8")
for marker in (
    "adb -s emulator-5554 wait-for-device",
    "getprop ro.build.version.sdk",
    "getprop sys.boot_completed",
    'if [[ "$SDK_LEVEL" == "27" && "$BOOT_COMPLETED" == "1" ]]; then',
    'if [[ "$SDK_LEVEL" != "27" || "$BOOT_COMPLETED" != "1" ]]; then',
    "for ATTEMPT in $(seq 1 90); do",
    "getprop ro.build.version.release",
    "./gradlew :app:connectedDebugAndroidTest --no-daemon --stacktrace -Pandroid.testInstrumentationRunnerArguments.notClass=" + api21_class + "," + runtime32_class,
):
    assert marker in api27_runner, f"Missing API-27 runner behavior: {marker}"

# Explicit signature policy: V1 for API 21/22 and V2/V3 for newer Android releases.
for marker in (
    "--v1-signing-enabled true",
    "--v2-signing-enabled true",
    "--v3-signing-enabled true",
    "--min-sdk-version 21",
    "Verified using v1 scheme (JAR signing): true",
    "Verified using v2 scheme (APK Signature Scheme v2): true",
    "Verified using v3 scheme (APK Signature Scheme v3): true",
):
    assert marker in workflow, f"Missing release signature assertion: {marker}"

# Do not strip ServiceLoader descriptors; they are runtime resources.
assert "META-INF/services/" not in prepare_source
assert docs_path.is_file()

# Compile production Java-only policy/date logic at the app's configured Java 8 level.
with tempfile.TemporaryDirectory(prefix="veyra-stage-827-javac-") as temp:
    result = subprocess.run(
        ["javac", "--release", "8", "-encoding", "UTF-8", "-d", temp,
         str(policy_source), str(date_source)],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        raise SystemExit(result.stdout + result.stderr)

print("PASS: App Java compatibility is read from app/build.gradle and isolated from Engine Java 21.")
print("PASS: Android API 23/33 calls are guarded; API-21 smoke tests are isolated to the API-21 emulator.")
print("PASS: Generic API-34/API-27 suites exclude API-21-only and separately provisioned Runtime32 instrumentation; API-27 verifies its real SDK level.")
print("PASS: ServiceLoader resources are checked on API 21.")
print("PASS: CI explicitly verifies V1, V2 and V3 signatures for minSdk 21.")
print("PASS: Native ABI policy and date formatter compile under Java 8.")
