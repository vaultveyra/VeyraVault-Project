from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
JAVA_ROOT = ROOT / "app/src/main/java"
JAVA_FILES = sorted(JAVA_ROOT.rglob("*.java"))
ENGINE_CALL = re.compile(r"\bEngine\s*\.\s*([A-Za-z_$][\w$]*)\s*\(")

assert len(JAVA_FILES) == 92, f"Expected the audited 92 Java files, found {len(JAVA_FILES)}"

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
    "com/veyravault/space/core/Runtime32BridgeProvider.java": {
        "getCore", "isCreateInvocationCompleted", "getBootstrapDiagnostic",
        "installPackageAsUser", "getCloneInstallState", "getLastInstallDiagnostic",
        "launchCloneDetailed", "stopClone", "clearCloneData",
        "uninstallClone", "isCloneConfirmedAbsent",
    },
    "com/veyravault/space/core/Runtime32EngineClient.java": {
        "getCloneInstallState",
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
    "supplied.engineAbi.equals(reservation.engineAbi)",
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

# The companion bridge is a separate Engine process, not another alias for the host Core.
runtime_provider = sources["com/veyravault/space/core/Runtime32BridgeProvider.java"]
runtime_client = sources["com/veyravault/space/core/Runtime32EngineClient.java"]
provider_call = runtime_provider[
    runtime_provider.index("public Bundle call("):
    runtime_provider.index("private boolean isTrustedMainAppCaller(")
]
assert provider_call.index("isTrustedMainAppCaller(context)") < provider_call.index("METHOD_INSTALL.equals(method)")
assert provider_call.index("isTrustedMainAppCaller(context)") < provider_call.index("METHOD_SYNC_CLONE.equals(method)")
assert '!"com.veyravault.space.runtime32".equals(context.getPackageName())' in provider_call
assert "!ProcessUtils.isMainProcess(context)" in provider_call

trusted_caller = runtime_provider[
    runtime_provider.index("private boolean isTrustedMainAppCaller("):
    runtime_provider.index("private Bundle ping(")
]
assert '"com.veyravault.space".equals(packageName)' in trusted_caller
assert '"com.veyravault.space.instrumentation".equals(packageName)' in trusted_caller
assert "PackageManager.SIGNATURE_MATCH" in trusted_caller
assert "getApplicationInfo(packageName, 0).uid != callingUid" in trusted_caller

# Every mutating/query Engine operation is dispatched through the companion's FIFO.
for method_name in (
    "METHOD_INSTALL", "METHOD_QUERY", "METHOD_LAUNCH", "METHOD_STOP",
    "METHOD_CLEAR", "METHOD_UNINSTALL", "METHOD_ROLLBACK", "METHOD_SYNC_HOOKS",
):
    assert f"if ({method_name}.equals(method))" in provider_call, method_name
    branch_start = provider_call.index(f"if ({method_name}.equals(method))")
    branch_end = provider_call.find("if (METHOD_", branch_start + len(f"if ({method_name}.equals(method))"))
    if branch_end < 0:
        branch_end = len(provider_call)
    assert "runEngine(" in provider_call[branch_start:branch_end], method_name

run_engine = runtime_provider[
    runtime_provider.index("private static <T> Bundle runEngine("):
    runtime_provider.index("@Override public Cursor query(")
]
assert "EngineOperationQueue.execute(() -> {" in run_engine
assert "EngineOperationQueue.submit(operation" not in run_engine
assert "latch.countDown()" in run_engine
assert "RUNTIME32_ENGINE_QUEUE_REJECTED" in run_engine
assert "latch.await(180, TimeUnit.SECONDS)" in run_engine
assert "RUNTIME32_ENGINE_TIMEOUT" in run_engine
assert "RUNTIME32_ENGINE_OPERATION_FAILED" in run_engine
assert "RUNTIME32_ENGINE_OPERATION_INTERRUPTED" in run_engine

# The on-demand installer is consent-based and never performs a silent package install.
installer = sources["com/veyravault/space/core/Runtime32Installer.java"]
assert '"runtime32/companion.apk"' in installer
assert "getPackageArchiveInfo" in installer
assert "Runtime32EngineClient.COMPANION_PACKAGE.equals(archive.packageName)" in installer
assert "Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES" in installer
assert "canRequestPackageInstalls()" in installer
assert "Intent.ACTION_INSTALL_PACKAGE" in installer
assert "Intent.EXTRA_RETURN_RESULT" in installer
assert "FileProvider.getUriForFile" in installer
assert "Intent.FLAG_GRANT_READ_URI_PERMISSION" in installer
assert "FileUtils.isSymlink" in installer
assert "MAX_COMPANION_BYTES" in installer
installer_manifest = (ROOT / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
installer_paths = (ROOT / "app/src/main/res/xml/runtime32_file_paths.xml").read_text(encoding="utf-8")
assert "androidx.core.content.FileProvider" in installer_manifest
assert 'android:authorities="${applicationId}.runtime32-files"' in installer_manifest
assert '@xml/runtime32_file_paths' in installer_manifest
assert 'path="runtime32/"' in installer_paths
assert "android.permission.REQUEST_INSTALL_PACKAGES" in installer_manifest

# The host client checks the installed companion's signer before every Binder call.
client_call = runtime_client[
    runtime_client.index("private static Bundle call("):
    runtime_client.index("public static boolean isReady(")
]
assert "hasMatchingSignature(context)" in client_call
signature_check = runtime_client[
    runtime_client.index("private static boolean hasMatchingSignature("):
    runtime_client.index("private static Bundle call(")
]
assert "PackageManager.SIGNATURE_MATCH" in signature_check
assert 'context.getPackageName(), COMPANION_PACKAGE' in signature_check

reserved_install = runtime_client[
    runtime_client.index("public static InstallReply installReservedClone("):
    runtime_client.index("public static boolean synchronizeClone(")
]
assert '"armeabi-v7a".equals(entry.engineAbi)' in reserved_install
assert "reservation.getPackageName()" in reserved_install
assert "reservation.getUserId()" in reserved_install
assert "isReady(context)" in reserved_install
assert "synchronizePendingClone(context, entry, reservation)" in reserved_install
assert "METHOD_INSTALL" in reserved_install

# A helper rejection or unknown state must not be interpreted as confirmed absence.
assert "if (!installed && state == Engine.CloneInstallState.ABSENT)" in reserved_install
assert "rollbackPendingClone(context, entry.packageName, entry.userId)" in reserved_install
assert "RUNTIME32_CLONE_SNAPSHOT_SYNC_FAILED" in reserved_install

print(f"Stage 8.97 whole-tree Engine call-site inventory: PASS ({len(JAVA_FILES)} Java files; {sum(len(v) for v in calls.values())} distinct Engine methods across {len(calls)} source files)")
for source_path in sorted(calls):
    print(f"- {source_path}: {', '.join(sorted(calls[source_path]))}")
