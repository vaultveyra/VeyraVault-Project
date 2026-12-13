from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
workspace = (ROOT / "scripts/prepare_workspace.py").read_text(encoding="utf-8")
settings = (ROOT / "app/src/main/java/com/veyravault/space/core/ProfileSettings.java").read_text(encoding="utf-8")
registry = (ROOT / "app/src/main/java/com/veyravault/space/core/ProfileFieldRegistry.java").read_text(encoding="utf-8")
resolver = (ROOT / "app/src/main/java/com/veyravault/space/core/ProfileDocumentResolver.java").read_text(encoding="utf-8")
provider = (ROOT / "app/src/main/java/com/veyravault/space/core/ProfileRuntimeProvider.java").read_text(encoding="utf-8")
client = (ROOT / "app/src/main/java/com/veyravault/space/core/ProfileRuntimeClient.java").read_text(encoding="utf-8")
lifecycle = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneProfileLifecycleCallback.java").read_text(encoding="utf-8")
engine = (ROOT / "app/src/main/java/com/veyravault/space/core/Engine.java").read_text(encoding="utf-8")
runtime_applier = (ROOT / "app/src/main/java/com/veyravault/space/core/ProfileRuntimeApplier.java").read_text(encoding="utf-8")
runtime_trace = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneRuntimeTrace.java").read_text(encoding="utf-8")
runtime_tests = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/ProfileRuntimeApplierInstrumentationTest.java").read_text(encoding="utf-8")
process_utils = (ROOT / "app/src/main/java/com/veyravault/space/core/ProcessUtils.java").read_text(encoding="utf-8")
virtual_hooks = (ROOT / "app/src/main/java/com/veyravault/space/core/VirtualHookManager.java").read_text(encoding="utf-8")
audit = (ROOT / "docs/STAGE_8_9_ENGINE_DEVICE_CAPABILITY_AUDIT.md").read_text(encoding="utf-8")
workflow = (ROOT / ".github/workflows/build-and-audit.yml").read_text(encoding="utf-8")

PINNED_ENGINE_COMMIT = "89b59836c66f173756a4ae258cf379a957649820"
match = re.search(r'ENGINE_COMMIT\s*=\s*"([0-9a-f]{40})"', workspace)
assert match and match.group(1) == PINNED_ENGINE_COMMIT, "The audited Engine revision must match the build pin."

profile_fields = (
    "localeTag",
    "timeZoneId",
    "locationEnabled",
    "latitude",
    "longitude",
)
for field in profile_fields:
    assert re.search(r"\b" + re.escape(field) + r"\b", settings), f"ProfileSettings is missing {field}"
    assert f'"{field}"' in provider, f"ProfileRuntimeProvider does not encode {field}"
    assert f'"{field}"' in client, f"ProfileRuntimeClient does not decode {field}"

assert "Binder.getCallingUid() != Process.myUid()" in provider, (
    "Profile runtime IPC must remain restricted to the app UID."
)
assert "ProfileStore.readCloneOverrideStrict(context, packageName, userId)" in provider
assert "ProfileStore.readGlobalStrict(context)" in provider
assert "beforeCreateApplication" in lifecycle
assert "ProfileRuntimeClient.resolveDocument(appContext, packageName, userId)" in lifecycle
assert "document.toRuntimeProfile()" in lifecycle
assert "PROFILE_DOCUMENT_RESOLVED" in lifecycle
assert "class ResolvedDocument" in client
assert "Collections.unmodifiableMap" in client
assert "ProfileRuntimeApplier.applyAndVerify(packageContext, packageName, resolved)" in lifecycle
assert "verification.isFullyVerified()" in lifecycle
assert "PROFILE_READBACK_VERIFIED" in lifecycle
assert "PROFILE_READBACK_FAILED" in lifecycle
assert "expectedPackageName.equals(actualPackageName)" in runtime_applier
assert "Locale.getDefault()" in runtime_applier
assert "readResourceLocaleTag(packageContext)" in runtime_applier
assert "TimeZone.getDefault()" in runtime_applier
assert "ApplyStatus.APPLIED" in runtime_applier

# Device Build identity remains unsupported metadata until a real per-Clone Engine
# adapter and target-process readback exist. Never mutate host android.os.Build.
for field in ("deviceLabel", "manufacturer", "deviceModel", "androidRelease"):
    assert f'add(fields, "{field}", ValueType.STRING, Capability.NOT_IMPLEMENTED,' in registry, (
        f"{field} must remain explicitly NOT_IMPLEMENTED"
    )
assert 'add(fields, "countryCode", ValueType.STRING, Capability.LOCAL_PREFERENCE_ONLY,' in registry
# SDK_INT is permitted for API-level compatibility branches; host device identity is not.
assert "Build.MODEL" not in runtime_applier
assert "Build.MANUFACTURER" not in runtime_applier
assert "ProfileFieldRegistry.createSafeDefaults()" in resolver
assert "Source.SAFE_DEFAULT" in resolver
assert "Source.SYSTEM" not in resolver, "Host/system values must never be selected as target profile source"
assert "PROFILE_READBACK_VERIFIED" in runtime_trace
assert "PROFILE_READBACK_FAILED" in runtime_trace
assert "PROFILE_PROCESS_BOUNDARY_REJECTED" in runtime_trace
# The callback must use BlackBoxCore process state for the real host Worker identity.
# ActivityManager's process list is virtualized inside a BlackBox Worker and may report
# the target package instead of hostPackage:pN; it is not an authorization source here.
assert "Engine.getCurrentHostWorkerProcessName(appContext)" in lifecycle
assert "ProcessUtils.currentProcessName(appContext)" not in lifecycle
assert "ProcessUtils.isBlackBoxWorkerProcess(hostProcessName, appContext.getPackageName())" in lifecycle
assert "public static boolean isBlackBoxWorkerProcess(String currentProcessName, String hostPackageName)" in process_utils
worker_identity = engine.split(
    "public static String getCurrentHostWorkerProcessName(Context hostContext)", 1
)[1].split("public static List<Integer> getKnownVirtualUserIds()", 1)[0]
assert 'getMethod("isBlackProcess")' in worker_identity
assert 'getMethod("getHostPkg")' in worker_identity
assert 'getMethod("getAppPid")' in worker_identity
assert 'hostContext.getPackageName().equals(hostPackage)' in worker_identity
assert 'return hostPackage + ":p" + ((Integer) slot).intValue();' in worker_identity
worker_gate = "ProcessUtils.isBlackBoxWorkerProcess(hostProcessName, appContext.getPackageName())"
safe_defaults_call = 'applySafeDefaultsOrFail(packageContext, packageName, userId, "before_profile_resolution")'
assert lifecycle.index("Engine.getCurrentHostWorkerProcessName(appContext)") < lifecycle.index(worker_gate)
assert lifecycle.index(worker_gate) < lifecycle.index(safe_defaults_call)
safe_defaults_helper = lifecycle.split("private void applySafeDefaultsOrFail(", 1)[1].split(
    "private boolean isTargetProcess(", 1
)[0]
assert "ProfileRuntimeApplier.applySafeDefaults(packageContext)" in safe_defaults_helper
assert "PROFILE_DEFAULTS_APPLY_FAILED" in safe_defaults_helper
assert "VEYRAVAULT_PROFILE_SAFE_DEFAULTS_FAILED" in safe_defaults_helper
assert "blackBoxWorkerGateRejectsMainHostAndForeignProcesses" in runtime_tests

for marker in (
    '"setPattern"',
    '"setLocation"',
    '"getPattern"',
    '"getLocation"',
    "userId, packageName, location",
    "OWN_MODE_AND_COORDINATES_READ_BACK",
):
    assert marker in virtual_hooks, f"Missing package/user-scoped location behavior: {marker}"

for unsupported_field in (
    "imei",
    "meid",
    "imsi",
    "serialNumber",
    "androidId",
    "wifiMac",
    "bssid",
    "deviceModel",
    "manufacturer",
    "buildFingerprint",
):
    assert unsupported_field.lower() not in settings.lower(), (
        f"Unsupported device identity must not silently enter ProfileSettings: {unsupported_field}"
    )

for evidence in (
    PINNED_ENGINE_COMMIT,
    "BDeviceManager",
    "BDeviceConfig",
    "ITelephonyManagerProxy",
    "IDeviceIdentifiersPolicyProxy",
    "IWifiManagerProxy",
    "AndroidIdProxy",
    "MD5(BlackBoxCore.getHostPkg())",
    "BlackBox_Wifi",
    "getAllCellInfo",
    "getCellLocation",
    "getNeighboringCellInfo",
    "SparseArray<HashMap<String, BLocationConfig>>",
    "package/user-scoped",
):
    assert evidence in audit, f"Stage 8.9 audit is missing a required source finding: {evidence}"

# Keep the living engineering audit synchronized with the exact canonical source.
# Do not let a field-count or Safe Default drift remain hidden in documentation.
field_declarations = re.findall(
    r'^\s*add\(fields,\s*"([^"]+)",\s*ValueType\.\w+,\s*Capability\.(\w+),',
    registry,
    re.MULTILINE,
)
field_keys = [key for key, _ in field_declarations]
assert len(field_keys) == len(set(field_keys)), "ProfileFieldRegistry contains duplicate field keys."
capability_counts = {}
for _, capability in field_declarations:
    capability_counts[capability] = capability_counts.get(capability, 0) + 1
expected_capability_counts = {
    "PROCESS_SCOPED": 2,
    "ENGINE_SCOPED": 3,
    "LOCAL_PREFERENCE_ONLY": 15,
    "NOT_IMPLEMENTED": 40,
    "NETWORK_PROVIDER_REQUIRED": 3,
    "OBSERVED_ONLY": 21,
    "PLATFORM_RESTRICTED": 11,
    "SERVICE_OWNED": 10,
}
assert len(field_declarations) == 105, (
    f"Expected 105 canonical profile fields, found {len(field_declarations)}."
)
assert capability_counts == expected_capability_counts, (
    f"Profile capability distribution drifted: {capability_counts!r}"
)
assert sum(capability_counts.values()) == len(field_declarations)

assert 'SAFE_DEFAULT_LOCALE_TAG = "en-US"' in runtime_applier
assert 'SAFE_DEFAULT_TIME_ZONE_ID = "America/New_York"' in runtime_applier
for safe_default in (
    "fallback.locationEnabled = Boolean.TRUE;",
    "fallback.latitude = Double.valueOf(40.7128d);",
    "fallback.longitude = Double.valueOf(-74.0060d);",
):
    assert safe_default in runtime_applier, (
        f"Live New York Safe Default is missing or changed: {safe_default}"
    )

assert "Authoritative dated correction — 2026-11-29" in audit
for row in (
    "| PROCESS_SCOPED | 2 |",
    "| ENGINE_SCOPED | 3 |",
    "| LOCAL_PREFERENCE_ONLY | 15 |",
    "| NOT_IMPLEMENTED | 40 |",
    "| NETWORK_PROVIDER_REQUIRED | 3 |",
    "| OBSERVED_ONLY | 21 |",
    "| PLATFORM_RESTRICTED | 11 |",
    "| SERVICE_OWNED | 10 |",
    "| **Total** | **105** |",
):
    assert row in audit, f"Stage 8.9 current capability table is stale: {row}"
assert "Historical 104-field capability snapshot — superseded 2026-11-29" in audit
assert "America/New_York" in audit and "en-US" in audit
assert "89b59836c66f173756a4ae258cf379a957649820" in audit

assert "test_stage_8_9_engine_device_capability_audit.py" in workflow, (
    "CI must run the Stage 8.9 Engine capability audit contract."
)

# ProfileRuntimeProvider is a host-owned IPC endpoint. The pinned BlackBox
# ActivityManager hook must pass through only this exact host authority rather
# than looking it up in the virtual Clone PackageManager.
assert "allow_host_profile_runtime_provider_passthrough(WORKSPACE)" in workspace
assert "VEYRAVAULT_PROFILE_RUNTIME_PROVIDER_PASSTHROUGH" in workspace
assert '(hostPackage + ".profile-runtime").equals(msg)' in workspace
assert 'msg.endsWith(".profile-runtime")' not in workspace

print("PASS: Live 105-field registry count and exact capability distribution match the authoritative Stage 8.9 audit table.")
print("PASS: en-US / America/New_York / New York location Safe Defaults match the live RuntimeApplier source and dated audit correction.")
print("PASS: The Engine source audit is tied to the exact immutable build pin.")
print("PASS: The provider transports an immutable, typed per-field profile snapshot; only verified Locale/Time Zone adapters are applied in this lifecycle.")
print("PASS: Profile runtime IPC remains same-UID and exposes Clone/Global/Safe Default source, capability and status metadata for every registry field.")
print("PASS: Location hooks use package/user-scoped Engine calls with pattern/coordinate readback.")
print("PASS: Device Build metadata remains NOT_IMPLEMENTED; no host android.os.Build mutation is used.")
print("PASS: Target resolver uses registry-owned safe defaults and never returns a host/system source.")
print("PASS: Restricted device identifiers and unsupported Build/Wi-Fi fields are not silently represented as configurable ProfileSettings.")
print("PASS: The audit documents active Engine proxies separately from genuine per-Clone profile APIs.")
print("PASS: CI is wired to prevent the capability audit from silently disappearing.")
