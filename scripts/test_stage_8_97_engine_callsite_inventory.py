from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
JAVA_ROOT = ROOT / "app/src/main/java"
JAVA_FILES = sorted(JAVA_ROOT.rglob("*.java"))
ENGINE_CALL = re.compile(r"\bEngine\s*\.\s*([A-Za-z_$][\w$]*)\s*\(")

assert len(JAVA_FILES) == 89, f"Expected the audited 89 Java files, found {len(JAVA_FILES)}"

calls = {}
sources = {}
for path in JAVA_FILES:
    source = path.read_text(encoding="utf-8")
    relative = path.relative_to(JAVA_ROOT).as_posix()
    sources[relative] = source
    methods = sorted(set(ENGINE_CALL.findall(source)))
    if methods:
        calls[relative] = set(methods)

# Stage 9.02 added this Runtime binding registry after the original 88-file inventory.
# It remains inside the whole-tree scan and must not introduce direct Engine API calls.
binding_registry = "com/veyravault/space/core/ProfileRuntimeBindingRegistry.java"
assert binding_registry in sources, "Runtime binding registry missing from whole-tree scan"
assert binding_registry not in calls, "Runtime binding registry unexpectedly adds a direct Engine call site"
assert not ENGINE_CALL.search(sources[binding_registry]), "Runtime binding registry contains a direct Engine invocation"

# Exact direct Engine API surface found by the Stage 8.97 whole-tree inventory.
expected = {
    "com/veyravault/space/VaultApp.java": {
        "doAttachBaseContext", "doOnCreate",
        "registerCloneProfileLifecycleCallback", "getProfileLifecycleDiagnostic", "getBootstrapDiagnostic",
    },
    "com/veyravault/space/core/AsyncCloneLaunchRepository.java": {
        "launchCloneDetailed",
    },
    "com/veyravault/space/core/AsyncCloneProvisionRepository.java": {
        "installPackageAsUser", "getLastInstallDiagnostic",
        "getCloneInstallState", "uninstallClone",
    },
    "com/veyravault/space/core/CloneProfileLifecycleCallback.java": {
        "getCurrentHostWorkerProcessName",
    },
    "com/veyravault/space/core/CompatibilityManager.java": {
        "getCore", "getCloneInstallState",
    },
    "com/veyravault/space/core/GmsSupportManager.java": {
        "getCore",
    },
    "com/veyravault/space/ui/CloneIdentityDiagnosticsActivity.java": {
        "getKnownVirtualUserIds", "getKnownAccountUserIds",
    },
    "com/veyravault/space/ui/DashboardActivity.java": {
        "getCore", "getProfileLifecycleDiagnostic",
    },
    "com/veyravault/space/ui/MainActivity.java": {
        "isGmsInstalled", "setGmsEnabled", "stopClone",
        "getCloneInstallState", "uninstallClone", "clearCloneData",
        "getCloneNotificationCounts",
    },
    "com/veyravault/space/ui/PendingReservationsActivity.java": {
        "getCloneInstallState",
    },
}
assert calls == expected, (
    "Direct Engine call-site inventory changed. Review every added/removed call before "
    f"updating the allowlist. Actual={{{', '.join(f'{k}: {sorted(v)}' for k, v in calls.items())}}}"
)

provision = sources["com/veyravault/space/core/AsyncCloneProvisionRepository.java"]
launch = sources["com/veyravault/space/core/AsyncCloneLaunchRepository.java"]
main = sources["com/veyravault/space/ui/MainActivity.java"]
pending = sources["com/veyravault/space/ui/PendingReservationsActivity.java"]
store = sources["com/veyravault/space/core/CloneStore.java"]
repository = sources["com/veyravault/space/core/AsyncCloneRepository.java"]

# Provisioning install and rollback are serialized and tied to the exact unconsumed reservation.
install_start = provision.index("EngineOperationQueue.submit(() -> {")
install_task = provision[install_start:provision.index("}, (attempt, engineFailure)", install_start)]
assert "CloneStore.requirePendingReservationForEngineOperation(appContext, reservation)" in install_task
assert install_task.index("requirePendingReservationForEngineOperation") < install_task.index("Engine.installPackageAsUser")

rollback_start = provision.index("Registry failure must not leave an untracked Engine package.")
rollback_submit = provision.index("EngineOperationQueue.submit(", rollback_start)
rollback_task = provision[rollback_submit:provision.index("});", rollback_submit)]
assert re.search(r"CloneStore\.requirePendingReservationForEngineOperation\(\s*appContext,\s*reservation\s*\)", rollback_task)
assert rollback_task.index("requirePendingReservationForEngineOperation") < rollback_task.index("Engine.uninstallClone")

reservation_guard_start = store.index("static synchronized void requirePendingReservationForEngineOperation(")
reservation_guard = store[reservation_guard_start:store.index("\n    }", reservation_guard_start) + 6]
for required in (
    "readPendingReservationsStrict(c)", "readRetiredIdentitiesStrict(c)",
    "readCleanupJournalStrict(c)", "supplied.token.equals(reservation.token)",
    "supplied.packageName.equals(clone.packageName)", "supplied.userId == clone.userId",
):
    assert required in reservation_guard, required

# Clone launch and package-scoped Stop/Clear mutations use the FIFO and exact active identity.
launch_start = launch.index("EngineOperationQueue.execute(() -> {")
launch_task = launch[launch_start:launch.index("});", launch_start)]
assert "CloneStore.requireCloneOperational(appContext, packageName, userId)" in launch_task
assert "Engine.launchCloneDetailed(appContext, target)" in launch_task

stop_start = main.index("getString(R.string.stop_app)")
stop_task_start = main.index("EngineOperationQueue.submit(", stop_start)
stop_task = main[stop_task_start:main.index("makeSheetActionBtn(item, R.drawable.ic_vv_action_clear", stop_task_start)]
assert "CloneStore.requireCloneOperational(getApplicationContext()" in stop_task
assert stop_task.index("requireCloneOperational") < stop_task.index("Engine.stopClone(item.packageName, item.userId)")

clear_start = main.index("private void confirmClearCloneData(")
clear_body = main[clear_start:main.index("\n    }", clear_start) + 6]
assert "CloneStore.requireCloneOperational(getApplicationContext()" in clear_body
assert clear_body.index("requireCloneOperational") < clear_body.index("Engine.clearCloneData")

# Uninstall intentionally follows durable REQUESTED; UNKNOWN never dispatches uninstall.
uninstall_start = main.index("private CloneUninstallDispatch requestExactCloneUninstall(")
uninstall_body = main[uninstall_start:main.index("\n    }", uninstall_start) + 6]
assert uninstall_body.index("CloneStore.requestCloneCleanup") < uninstall_body.index("Engine.getCloneInstallState")
assert uninstall_body.index("Engine.getCloneInstallState") < uninstall_body.index("Engine.uninstallClone")
assert "Engine.CloneInstallState.UNKNOWN" in uninstall_body

# Space GMS mutation is serialized but intentionally user/Space-scoped, not package-scoped.
gms_start = main.index("final int uid = spaceNum - 1;")
gms_body = main[gms_start:main.index("private void", gms_start)]
assert "EngineOperationQueue.submit(" in gms_body
assert "Engine.setGmsEnabled(uid, next)" in gms_body
assert "CloneStore.requireCloneOperational" not in gms_body

# Manual reservation release is performed in the same FIFO task as the fresh absence query.
release_start = pending.index("private void confirmAndRelease(")
release_body = pending[release_start:pending.index("\n    }", release_start) + 6]
assert "EngineOperationQueue.execute(" in release_body
assert re.search(r"repository\.releaseReservationAfterEngineAbsenceOnEngineQueue\s*\(\s*reservation\s*,\s*true\s*\)", release_body)
release_method = repository[repository.index("public boolean releaseReservationAfterEngineAbsenceOnEngineQueue("):]
assert "CloneStore.releaseReservationAfterEngineAbsence(appContext, reservation, true)" in release_method

# Recovery is intentionally non-destructive for every stage before REGISTRY_RETIRED.
cleanup = store[store.index("public static synchronized int recoverRetiredCloneCleanupCompletions("):]
assert "if (entry.getStage() != CleanupStage.REGISTRY_RETIRED) continue;" in cleanup
assert "completeCloneCleanup(c, entry.getPackageName(), entry.getUserId())" in cleanup

print(f"Stage 8.97 whole-tree Engine call-site inventory: PASS ({len(JAVA_FILES)} Java files; {sum(len(v) for v in calls.values())} distinct Engine methods across {len(calls)} source files)")
for source_path in sorted(calls):
    print(f"- {source_path}: {', '.join(sorted(calls[source_path]))}")
