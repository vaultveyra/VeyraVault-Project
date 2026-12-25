#!/usr/bin/env python3
"""Static regression checks for Engine install/launch failure semantics."""
from pathlib import Path

source = Path("app/src/main/java/com/veyravault/space/core/Engine.java").read_text(encoding="utf-8")

def method_body(signature):
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[brace + 1:i]
    raise AssertionError("Unclosed method: " + signature)


worker_identity = method_body("public static String getCurrentHostWorkerProcessName(Context hostContext)")
assert "attachInvocationCompleted" in worker_identity
assert "createInvocationCompleted" in worker_identity
assert 'getMethod("isBlackProcess")' in worker_identity
assert 'getMethod("getHostPkg")' in worker_identity
assert 'getMethod("getAppPid")' in worker_identity
assert 'hostContext.getPackageName().equals(hostPackage)' in worker_identity
assert 'return hostPackage + ":p" + ((Integer) slot).intValue();' in worker_identity
assert "ProcessUtils.currentProcessName" not in worker_identity
print("BlackBox worker identity is read from Engine process state, not virtualized ActivityManager: PASS")

# stopClone must use the authenticated virtual ProcessRecord name, not the host :pN slot.
stop_clone = method_body("public static boolean stopClone(")
for token in (
    "previous.exists",
    "previous.processId <= 0",
    "previous.processName == null",
    "previous.processName.trim().isEmpty()",
    "ProfileRuntimeBindingRegistry.matchesLatestForClone(",
    "previous.processBindingToken",
    "readExactWorkerStartTime(",
    "workerStartTime == null",
    "waitForExactWorkerExit(",
):
    assert token in stop_clone, token
assert "previous.processName.startsWith(workerPrefix)" not in stop_clone
assert "workerPrefix" not in stop_clone
assert stop_clone.index("ProfileRuntimeBindingRegistry.matchesLatestForClone(") < stop_clone.index(
    "readExactWorkerStartTime("
)
assert stop_clone.index("readExactWorkerStartTime(") < stop_clone.index("stopPackage")
assert "startTimeTicks" in ENGINE
assert "stat.state == 'Z' || stat.state == 'X'" in ENGINE
assert "!expectedStartTime.equals(stat.startTimeTicks)" in ENGINE
print("Clone stop pins exact PID starttime and verifies exit, zombie/dead state or PID reuse fail-closed: PASS")

# The workspace has not yet been generated at this contract-test stage.
# Verify the deterministic source patch here; the generated Engine contract below
# is asserted by test_engine_split_apk_install_patch.py after prepare_workspace().
prepare_workspace = Path("scripts/prepare_workspace.py").read_text(encoding="utf-8")
passthrough_patch = prepare_workspace.split(
    "def allow_host_profile_runtime_provider_passthrough(workspace):", 1
)[1].split("\ndef post_build():", 1)[0]
assert "VEYRAVAULT_PROFILE_RUNTIME_PROVIDER_PASSTHROUGH" in passthrough_patch
assert 'String hostPackage = BlackBoxCore.getHostPkg();' in passthrough_patch
assert '(hostPackage + ".profile-runtime").equals(msg)' in passthrough_patch
assert "msg.endsWith" not in passthrough_patch
assert "allow_host_profile_runtime_provider_passthrough(WORKSPACE)" in prepare_workspace
worker_auth_patch = prepare_workspace.split(
    "def patch_system_call_provider_worker_identity(workspace):", 1
)[1].split("\ndef post_build():", 1)[0]
assert "VEYRAVAULT_AUTHENTICATE_WORKER_PID_IN_BLACKBOX_SERVICE" in worker_auth_patch
assert "BProcessManagerService.get().findProcessByPid(workerPid)" in worker_auth_patch
assert "isDefaultHostProcessCaller(context, hostCallerPid)" in worker_auth_patch
assert "hostPackage.equals(process.processName)" in worker_auth_patch
assert 'response.putInt("processId", workerPid)' in worker_auth_patch
assert "patch_system_call_provider_worker_identity(WORKSPACE)" in prepare_workspace
print("ProfileRuntimeProvider passthrough and authoritative :black Worker PID patch are wired into workspace preparation: PASS")

bootstrap = method_body("private static boolean coreBootstrapPhaseFailed(")
assert '"COMPLETED_WITH_WARNINGS".equals(state[0])' in bootstrap
assert '"COMPLETED".equals(state[1])' in bootstrap
assert '"NONE".equals(state[2])' in bootstrap
assert 'ESSENTIAL_RESOURCE_MANAGER_FIELD:NoSuchFieldException' in bootstrap
assert 'return !"ESSENTIAL_RESOURCE_MANAGER_FIELD:NoSuchFieldException".equals(failures);' in bootstrap
assert 'if (!"COMPLETED_WITH_WARNINGS".equals(state[0]) || failures == null) return true;' in bootstrap

# A pinned Core diagnostic snapshot must prove that the full virtual hook set
# completed after Application.onCreate, not during the pre-provider attach phase.
assert 'item.startsWith("H=")' in bootstrap
assert '"C".equals(phasePrefix) && hookInitState != null' in bootstrap
assert '"COMPLETED".equals(hookInitState)' in bootstrap
print("Optional ResourcesManager compatibility warning is narrowly allowlisted; other bootstrap failures remain fail-closed: PASS")

install = method_body("public static boolean installPackageAsUser(")
assert "if (core == null) {" in install
assert "if (res == null) {" in install
assert "success.getBoolean(res)" in install
assert "preflight.isAllowed()" in install
assert "preflight.matchesInstalledPackage(context, pkg)" in install
assert install.index("preflight.isAllowed()") < install.index('getMethod("installPackageAsUser", String.class, int.class)')
assert install.index("preflight.matchesInstalledPackage(context, pkg)") < install.index(
    'getMethod("installPackageAsUser", String.class, int.class)'
)
assert "catch (Throwable error)" in install and "return false;" in install

query_installed = method_body("private static Boolean queryInstalledAsUser(")
assert 'getMethod("isInstalled", String.class, int.class)' in query_installed
assert "result instanceof Boolean ? (Boolean) result : null" in query_installed
assert "return null;" in query_installed

launch = method_body("public static CloneLaunchResult launchCloneDetailed(")
assert "CloneInstallState installState = getCloneInstallState(entry.packageName, entry.userId);" in launch
assert "installState == null || installState == CloneInstallState.UNKNOWN" in launch
assert 'new CloneLaunchResult(false, "ENGINE_INSTALL_STATE_UNKNOWN", null)' in launch
assert "installState == CloneInstallState.ABSENT" in launch
assert "NativeAbiPreflight.inspectInstalledPackage(ctx, entry.packageName)" in launch
assert "if (!preflight.isAllowed())" in launch
assert '"NATIVE_ABI_PREFLIGHT_BLOCKED:" + preflight.getDiagnosticCode()' in launch
assert "installPackageAsUser(ctx, entry.packageName, entry.userId, preflight)" in launch
assert "isInstalledAsUser(" not in launch
assert "ENGINE_INSTALL_FAILED" in launch
assert "if (!Boolean.TRUE.equals(value))" in launch
assert launch.index("NativeAbiPreflight.inspectInstalledPackage(ctx, entry.packageName)") < launch.index("installPackageAsUser(ctx, entry.packageName, entry.userId, preflight)")
assert launch.index("installPackageAsUser(ctx, entry.packageName, entry.userId, preflight)") < launch.index("VirtualHookManager.syncCloneHooks(ctx, entry)")
assert launch.index("VirtualHookManager.syncCloneHooks(ctx, entry)") < launch.index('getMethod("launchApk", String.class, int.class)')
# The alternate 32-bit route has its own success guard before its main-registry marker.
alternate_call = launch.index("Runtime32EngineClient.launchClone(ctx, entry)")
alternate_success_guard = launch.index("if (alternate.launched)", alternate_call)
alternate_marker = launch.index("CloneStore.recordActiveLaunch(ctx, entry)", alternate_success_guard)
assert alternate_call < alternate_success_guard < alternate_marker
# The normal Engine route must still reject a false launch result before writing its marker.
assert launch.index("if (!Boolean.TRUE.equals(value))") < launch.rindex(
    "CloneStore.recordActiveLaunch(ctx, entry)"
)
assert "r == null || Boolean.TRUE.equals(r)" not in launch
compat = method_body("public static boolean launchClone(")
assert "return launchCloneDetailed(ctx, entry).launched;" in compat
print("Engine install/launch failure contract: PASS")
print("Active-launch marker is written only after confirmed engine launch: PASS")

# Clone creation entry points use the shared transaction coordinator.
main_ui = Path("app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
add_ui = Path("app/src/main/java/com/veyravault/space/ui/AddAppActivity.java").read_text(encoding="utf-8")
provision = Path("app/src/main/java/com/veyravault/space/core/AsyncCloneProvisionRepository.java").read_text(encoding="utf-8")
queue = Path("app/src/main/java/com/veyravault/space/core/EngineOperationQueue.java").read_text(encoding="utf-8")

assert "duplicateCloneWithPreflight(item);" in main_ui
duplicate = main_ui[main_ui.index("private void duplicateCloneWithPreflight("):
                    main_ui.index("private void showRenameDialog(")]
assert "provisionRepository.createClone(item.packageName, item.displayName, fa" in duplicate
assert "Engine.installPackageAsUser(" not in duplicate

add_clone = add_ui[add_ui.index("private void cloneSingleApp("):
                   add_ui.index("private void showCloneError(")]
assert "provisionRepository.createClone(app.pkg, app.label, fa" in add_clone
assert "Engine.installPackageAsUser(" not in add_clone
assert "Engine.uninstallClone(" not in add_clone

assert provision.index("persistence.inspectNativeAbi(packageName") < provision.index("persistence.reserveNextUserId(packageName")
assert provision.index("persistence.reserveNextUserId(packageName") < provision.index("Engine.installPackageAsUser(")
assert provision.index("Engine.installPackageAsUser(") < provision.index("persistence.commitReservedClone(entry, reservation")
assert "Engine.CloneInstallState.ABSENT" in provision
assert "reservation remains blocked" in provision
assert "private static final ExecutorService ENGINE" in queue
assert "veyravault-engine-operations" in queue
assert "repository.allocateNextUserId" not in main_ui + add_ui
assert "launchRepository.launchClone(item.packageName, item.userId" in main_ui
assert "Engine.launchClone(MainActivity.this, item)" not in main_ui
print("Clone creation transaction ordering and shared Engine queue: PASS")

uninstall = method_body("public static boolean uninstallClone(")
assert "queryInstalledAsUser(pkg, userId)" in uninstall
assert "Boolean.FALSE.equals(queryInstalledAsUser(pkg, userId))" in uninstall
assert "return false;" in uninstall
query = method_body("private static Boolean queryInstalledAsUser(")
assert "return null;" in query
assert "result instanceof Boolean ? (Boolean) result : null" in query
assert "Boolean.FALSE.equals(queryInstalledAsUser" in uninstall
single_dialog_start = main_ui.index("private void confirmUninstallClone(")
single_dialog_end = main_ui.index("private void confirmBatchUninstall(", single_dialog_start)
single_dialog = main_ui[single_dialog_start:single_dialog_end]
assert "executeCloneUninstall(item)" in single_dialog

single_start = main_ui.index("private void executeCloneUninstall(")
single_end = main_ui.index("private void confirmBatchUninstall(", single_start)
single = main_ui[single_start:single_end]
assert "EngineOperationQueue.submit(" in single
assert "() -> requestExactCloneUninstall(item)" in single
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in single
assert "CloneUninstallDispatch.ENGINE_FAILED" in single
assert "return;" in single.split("if (engineFailure != null || dispatch == null", 1)[1].split(
    "repository.resumeCloneCleanup", 1
)[0]
assert "repository.resumeCloneCleanup(item.packageName, item.userId, result ->" in single
assert single.index("requestExactCloneUninstall(item)") < single.index(
    "repository.resumeCloneCleanup(item.packageName, item.userId, result ->"
)

batch_start = main_ui.index("private void runBatchUninstall(")
batch_end = main_ui.index("private CloneUninstallDispatch requestExactCloneUninstall(", batch_start)
batch = main_ui[batch_start:batch_end]
assert "EngineOperationQueue.submit(" in batch
assert "() -> requestExactCloneUninstall(entry)" in batch
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in batch
assert "CloneUninstallDispatch.ENGINE_FAILED" in batch
assert "repository.resumeCloneCleanup(entry.packageName, entry.userId, result ->" in batch
assert batch.index("requestExactCloneUninstall(entry)") < batch.index(
    "repository.resumeCloneCleanup(entry.packageName, entry.userId, result ->"
)

request_uninstall = main_ui.split("private CloneUninstallDispatch requestExactCloneUninstall(", 1)[1].split(
    "private String formatCloneTargetIdentity", 1
)[0]
assert "CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)" in request_uninstall
assert "Engine.getCloneInstallState(item.packageName, item.userId)" in request_uninstall
assert "if (state == Engine.CloneInstallState.UNKNOWN)" in request_uninstall
assert "return CloneUninstallDispatch.ENGINE_UNKNOWN;" in request_uninstall
assert "if (state == Engine.CloneInstallState.ABSENT)" in request_uninstall
assert "return CloneUninstallDispatch.ALREADY_ABSENT;" in request_uninstall
assert "Engine.uninstallClone(item.packageName, item.userId)" in request_uninstall
assert "CloneUninstallDispatch.UNINSTALLED" in request_uninstall

assert "Boolean.FALSE.equals(queryInstalledAsUser(pkg, userId))" in uninstall
assert "areCloneDataDirectoriesAbsent(pkg, userId)" in uninstall
assert "return false;" in uninstall
print("Single and batch Clone uninstall use exact queued dispatch and verified cleanup resume: PASS")

settings = Path("app/src/main/java/com/veyravault/space/ui/SettingsHubActivity.java").read_text(encoding="utf-8")
assert "Backup & Restore" in settings
assert "پشتیبان‌گیری و بازیابی داده‌ها" in settings
assert "not active yet" in settings
print("Future Backup & Restore placeholder remains non-operational and non-destructive: PASS")
