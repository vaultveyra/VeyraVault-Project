#!/usr/bin/env python3
"""Regression checks that clone hooks stay inside the virtualization engine scope."""
from pathlib import Path

hooks = Path("app/src/main/java/com/veyravault/space/core/VirtualHookManager.java").read_text(encoding="utf-8")
store = Path("app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text(encoding="utf-8")
global_ui = Path("app/src/main/java/com/veyravault/space/ui/GlobalEnvironmentActivity.java").read_text(encoding="utf-8")
main_ui = Path("app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")

# Host-process global mutation is not a valid per-clone hook channel.
for forbidden in (
    "android.os.Build",
    "import android.location.LocationManager;",
    "LocationManager.class",
    "mService",
    "activeMockGps",
    "activeLat",
    "activeLng",
    "BDeviceManager",
    "BDeviceConfig",
    "setStaticField",
):
    assert forbidden not in hooks, "Unexpected host/global hook remains: " + forbidden

# The pinned engine exposes a package/user-scoped service. The adapter calls
# the service proxy directly so RemoteException is not swallowed by BLocationManager's
# convenience wrappers, then verifies the stored pattern and coordinates.
assert "top.niunaijun.blackbox.fake.frameworks.BLocationManager" in hooks
assert 'managerClass.getMethod("getService")' in hooks
location_method = hooks.split("private static LocationApplyResult applyEngineLocationHook", 1)[1]
set_location = location_method.index('invoke(service, "setLocation"')
set_pattern = location_method.index('invoke(service, "setPattern"')
assert set_location < set_pattern
assert '"getPattern"' in location_method
assert '"getLocation"' in location_method
assert '"getLatitude"' in location_method
assert '"getLongitude"' in location_method
assert "failClosedAfterEnableFailure" in location_method
assert "catch (Throwable ignored)" not in hooks

# Process-global locale/time-zone changes are permitted only in a BlackBox host:pN worker,
# never in the VeyraVault main host process.
lifecycle = Path("app/src/main/java/com/veyravault/space/core/CloneProfileLifecycleCallback.java").read_text(encoding="utf-8")
process_utils = Path("app/src/main/java/com/veyravault/space/core/ProcessUtils.java").read_text(encoding="utf-8")
assert "Engine.getCurrentHostWorkerProcessName(appContext)" in lifecycle
assert "ProcessUtils.currentProcessName(appContext)" not in lifecycle
assert "ProcessUtils.isBlackBoxWorkerProcess(hostProcessName, appContext.getPackageName())" in lifecycle
assert "isBlackBoxWorkerProcess" in process_utils
assert 'String slotPrefix = hostPackageName + ":p"' in process_utils
assert "value < '0' || value > '9'" in process_utils
worker_gate = "ProcessUtils.isBlackBoxWorkerProcess(hostProcessName, appContext.getPackageName())"
safe_defaults_call = 'applySafeDefaultsOrFail(packageContext, packageName, userId, "before_profile_resolution")'
assert lifecycle.index(worker_gate) < lifecycle.index(safe_defaults_call)
safe_defaults_helper = lifecycle.split("private void applySafeDefaultsOrFail(", 1)[1].split(
    "private boolean isTargetProcess(", 1
)[0]
assert "ProfileRuntimeApplier.applySafeDefaults(packageContext)" in safe_defaults_helper
assert "PROFILE_DEFAULTS_APPLY_FAILED" in safe_defaults_helper
assert "VEYRAVAULT_PROFILE_SAFE_DEFAULTS_FAILED" in safe_defaults_helper
assert "PROFILE_PROCESS_BOUNDARY_REJECTED" in lifecycle

# Startup synchronization must not attempt to apply unsupported device-profile APIs.
sync_method = store.split("syncAllHooks(Context c)", 1)[1]
assert "VirtualHookManager.syncAllClones(c)" in sync_method
assert "CloneStore.readAllStrict(context)" in hooks
assert "SyncSummary" in hooks
assert "registryReadable" in hooks
assert "applyDeviceProperties" not in store

# UI must not claim that the unsupported device/SIM metadata is applied to clones.
assert "Metadata Only" in global_ui
assert "not applied" in global_ui
assert "Profile metadata saved" in main_ui
assert "Profile metadata saved; the current engine does not apply it to this clone." in main_ui
assert "اطلاعات پروفایل ذخیره شد؛ موتور فعلی آن را روی کلون اعمال نمی‌کند." in main_ui

print("Host-global hook isolation contract: PASS")
print("Package/user-scoped engine location contract: PASS")
print("Device/SIM profile metadata disclosure contract: PASS")
print("Process-global Locale/Time Zone changes are gated to BlackBox host:pN workers: PASS")
