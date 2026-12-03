from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
UI = (ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
LAUNCH = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneLaunchRepository.java").read_text(encoding="utf-8")
PROVISION = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneProvisionRepository.java").read_text(encoding="utf-8")
PENDING = (ROOT / "app/src/main/java/com/veyravault/space/ui/PendingReservationsActivity.java").read_text(encoding="utf-8")
SHORTCUT = (ROOT / "app/src/main/java/com/veyravault/space/core/ShortcutHelper.java").read_text(encoding="utf-8")
STORE = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text(encoding="utf-8")
REPO = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java").read_text(encoding="utf-8")
RUNTIME = (ROOT / "app/src/main/java/com/veyravault/space/core/ProfileRuntimeProvider.java").read_text(encoding="utf-8")
HOOK_REPO = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncLocationHookRepository.java").read_text(encoding="utf-8")
HOOK_MANAGER = (ROOT / "app/src/main/java/com/veyravault/space/core/VirtualHookManager.java").read_text(encoding="utf-8")
LIFECYCLE = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneProfileLifecycleCallback.java").read_text(encoding="utf-8")
VAULT_APP = (ROOT / "app/src/main/java/com/veyravault/space/VaultApp.java").read_text(encoding="utf-8")
PERMISSIONS = (ROOT / "app/src/main/java/com/veyravault/space/ui/PermissionsActivity.java").read_text(encoding="utf-8")
MANIFEST = (ROOT / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
TEST = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/AsyncCloneRepositoryInstrumentationTest.java").read_text(encoding="utf-8")


def method_body(source: str, signature: str) -> str:
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 0
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[opening:index + 1]
    raise AssertionError(f"Unclosed method body: {signature}")


# Stale/open options sheets must not dispatch Stop after exact cleanup REQUESTED.
stop_action_start = UI.index("getString(R.string.stop_app)")
stop_action = UI[UI.index("EngineOperationQueue.submit(", stop_action_start):
                   UI.index("makeSheetActionBtn(item, R.drawable.ic_vv_action_clear", stop_action_start)]
assert "CloneStore.requireCloneOperational(getApplicationContext()" in stop_action
assert stop_action.index("requireCloneOperational") < stop_action.index("Engine.stopClone(item.packageName, item.userId)")
assert "EngineOperationQueue.submit(" in stop_action

# Clear-data is an exact Clone Engine mutation and is guarded inside its queued operation.
clear_action = method_body(UI, "private void confirmClearCloneData(")
assert "EngineOperationQueue.submit(" in clear_action
assert "CloneStore.requireCloneOperational(getApplicationContext()" in clear_action
assert clear_action.index("requireCloneOperational") < clear_action.index("Engine.clearCloneData")

# Uninstall persists the exact REQUESTED intent before querying or mutating Engine state.
uninstall_dispatch = method_body(UI, "private CloneUninstallDispatch requestExactCloneUninstall(")
assert "CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)" in uninstall_dispatch
assert uninstall_dispatch.index("requestCloneCleanup") < uninstall_dispatch.index("Engine.getCloneInstallState")
assert uninstall_dispatch.index("Engine.getCloneInstallState") < uninstall_dispatch.index("Engine.uninstallClone")
assert "Engine.CloneInstallState.UNKNOWN" in uninstall_dispatch

# Provisioning rollback may uninstall only while its exact reservation token is still pending
# and no Clone row/tombstone/cleanup journal owns that identity.
install_task_start = PROVISION.index("EngineOperationQueue.submit(() -> {")
install_task = PROVISION[install_task_start:PROVISION.index("}, (attempt, engineFailure)", install_task_start)]
assert "CloneStore.requirePendingReservationForEngineOperation(appContext, reservation)" in install_task
assert install_task.index("requirePendingReservationForEngineOperation") < install_task.index("Engine.installPackageAsUser")
rollback_start = PROVISION.index("Registry failure must not leave an untracked Engine package.")
rollback_submit = PROVISION.index("EngineOperationQueue.submit(", rollback_start)
rollback_action = PROVISION[rollback_submit:PROVISION.index("});", rollback_submit)]
assert re.search(r"CloneStore\\.requirePendingReservationForEngineOperation\\(\\s*appContext,\\s*reservation\\s*\\)", rollback_action)
assert rollback_action.index("requirePendingReservationForEngineOperation") < rollback_action.index("Engine.uninstallClone(entry.packageName, entry.userId)")
reservation_guard = method_body(STORE, "static synchronized void requirePendingReservationForEngineOperation(")
assert "readPendingReservationsStrict(c)" in reservation_guard
assert "readRetiredIdentitiesStrict(c)" in reservation_guard
assert "readCleanupJournalStrict(c)" in reservation_guard
assert "supplied.token.equals(reservation.token)" in reservation_guard
assert "supplied.packageName.equals(clone.packageName)" in reservation_guard
assert "supplied.userId == clone.userId" in reservation_guard
assert "provisioningEngineMutationRequiresExactUnconsumedReservation" in TEST

# Manual reservation release is committed synchronously inside the same Engine FIFO
# immediately after a fresh ABSENT check, so a queued install cannot race the release.
pending_release = method_body(PENDING, "private void confirmAndRelease(")
assert "EngineOperationQueue.execute(" in pending_release
assert re.search(r"repository\.releaseReservationAfterEngineAbsenceOnEngineQueue\s*\(\s*reservation\s*,\s*true\s*\)", pending_release)
release_on_queue = method_body(REPO, "public boolean releaseReservationAfterEngineAbsenceOnEngineQueue(")
assert "CloneStore.releaseReservationAfterEngineAbsence(appContext, reservation, true)" in release_on_queue

# Shortcut creation and shortcut-triggered launches both revalidate exact identity on the FIFO.
assert "EngineOperationQueue.submit(() -> {" in SHORTCUT
assert "CloneStore.requireCloneOperational(appContext, target.packageName, target.userId)" in SHORTCUT
assert SHORTCUT.index("requireCloneOperational") < SHORTCUT.index("requestPinShortcut")
launch_method = method_body(LAUNCH, "public void launchClone(")
assert "EngineOperationQueue.execute(" in launch_method
assert "CloneStore.requireCloneOperational(appContext, packageName, userId)" in launch_method
assert launch_method.index("requireCloneOperational") < launch_method.index("Engine.launchCloneDetailed")

# Exported MainActivity accepts explicit shortcut extras, but does not authorize them itself.
assert 'android:name=".ui.MainActivity"' in MANIFEST
assert 'android:exported="true"' in MANIFEST[MANIFEST.index('android:name=".ui.MainActivity"'):]
assert 'intent.hasExtra("shortcut_pkg")' in UI
shortcut_handler = method_body(UI, "private void handleShortcutLaunch(")
assert 'intent.hasExtra("shortcut_uid")' in shortcut_handler
assert 'getIntExtra("shortcut_uid", -1)' in shortcut_handler
assert 'getIntExtra("shortcut_uid", 0)' not in shortcut_handler
assert "launchRepository.launchClone(pkg, uid" in UI

# Profile repository read/write entry points retain CloneStore lock across the full operation.
for signature in (
    "public void loadCloneProfile(",
    "public void saveCloneProfile(",
    "public void loadCloneProfileDocument(",
    "public void saveCloneProfileDocument(",
    "public void saveCloneProfileField(",
    "public void saveCloneProfileFields(",
):
    body = method_body(REPO, signature)
    assert "synchronized (CloneStore.class)" in body, signature
    assert "CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId)" in body, signature

# Runtime profile resolution is synchronized with REQUESTED; runtime status writes are guarded.
assert "synchronized (CloneStore.class)" in RUNTIME
assert "CloneStore.requireActiveCloneForProfileWrite(context, packageName, userId)" in RUNTIME
assert "CLONE_CLEANUP_IN_PROGRESS" in RUNTIME
direct_resolver = method_body(RUNTIME, "static ProfileResolver.ResolvedProfile resolveMergedProfile(")
assert "synchronized (CloneStore.class)" in direct_resolver
assert "CloneStore.requireActiveCloneForProfileWrite(context, packageName, userId)" in direct_resolver
assert direct_resolver.index("requireActiveCloneForProfileWrite") < direct_resolver.index("ProfileStore.readCloneOverrideStrict")

# Startup hook reconciliation is serialized with Engine work. A pending Clone cannot
# resolve its active profile; fail-closed disable remains scoped to the same package/user.
assert "EngineOperationQueue.execute(" in HOOK_REPO
assert "CloneStore.readAllStrict(appContext)" in HOOK_REPO
assert "VirtualHookManager.syncCloneHooks(appContext, target)" in HOOK_REPO
assert "ProfileRuntimeProvider.resolveMergedProfile(context, entry.packageName" in HOOK_MANAGER
assert "disableEngineLocationHook(entry.packageName, entry.userId" in HOOK_MANAGER
assert "Engine.registerCloneProfileLifecycleCallback(this)" in VAULT_APP
assert "ProfileRuntimeClient.resolveDocument(appContext, packageName, userId)" in LIFECYCLE
assert "ProfileRuntimeClient.recordRuntimeVerification(" in LIFECYCLE

# Permission report validates the exact package + user pair and never falls back to host data.
assert "requestedPackage.equals(entry.packageName)" in PERMISSIONS
assert "requestedUserId == entry.userId" in PERMISSIONS
assert "host permissions will not be used as a fallback" in PERMISSIONS
assert "loadPermissionRows(requestedPackage, true, savedDenied, status, rows)" in PERMISSIONS

# Space GMS control is intentionally user/Space-scoped (not package-scoped); package cleanup
# must never be expanded into whole-user deletion as a shortcut to disabling that control.
assert "final int uid = spaceNum - 1;" in UI
assert "Engine.setGmsEnabled(uid, next)" in UI
assert "Engine.stopClone(item.packageName, item.userId)" in UI
assert "Engine.uninstallClone(item.packageName, item.userId)" in UI
assert "operationalGuardRejectsOnlyExactCloneAfterCleanupIntent" in TEST
assert "runtimeProfileResolutionRejectsOnlyExactCloneAfterCleanupIntent" in TEST

print("Stage 8.96 Clone cleanup entry-point and queued-operation source contract: PASS")
