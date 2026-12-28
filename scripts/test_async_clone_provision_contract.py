from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
core = root / "app/src/main/java/com/veyravault/space/core"
ui = root / "app/src/main/java/com/veyravault/space/ui"

queue = (core / "EngineOperationQueue.java").read_text(encoding="utf-8")
provision = (core / "AsyncCloneProvisionRepository.java").read_text(encoding="utf-8")
add_app = (ui / "AddAppActivity.java").read_text(encoding="utf-8")
main = (ui / "MainActivity.java").read_text(encoding="utf-8")
launch = (core / "AsyncCloneLaunchRepository.java").read_text(encoding="utf-8")
location = (core / "AsyncLocationHookRepository.java").read_text(encoding="utf-8")
pending = (ui / "PendingReservationsActivity.java").read_text(encoding="utf-8")

# One app-process-wide serialization point for synchronous Engine calls.
assert "Executors.newSingleThreadExecutor" in queue
assert "veyravault-engine-operations" in queue
assert "private static final ExecutorService ENGINE" in queue
assert "EngineOperationQueue.execute" in launch
assert "EngineOperationQueue.execute" in location
assert "EngineOperationQueue.execute" in pending
assert "Executors.newSingleThreadExecutor" not in launch
assert "Executors.newSingleThreadExecutor" not in location

# Preflight -> durable reservation -> install -> atomic Registry commit.
assert provision.index("persistence.inspectNativeAbi(packageName") < provision.index("persistence.reserveNextUserId(packageName, selectedEngineAbi")
assert "entry.engineAbi = selectedEngineAbi;" in provision
assert provision.index("persistence.reserveNextUserId(packageName, selectedEngineAbi") < provision.index("Engine.installPackageAsUser(")
assert provision.index("Engine.installPackageAsUser(") < provision.index("persistence.commitReservedClone(entry, reservation")
assert "EngineOperationQueue.submit" in provision

# Failed or unknown Engine results never release an ID; only explicit ABSENT may release.
assert "Engine.getCloneInstallState(entry.packageName, entry.userId)" in provision
assert "state == Engine.CloneInstallState.ABSENT" in provision
assert "attempt.confirmedAbsent" in provision
assert "releaseAfterConfirmedAbsence(reservation" in provision
assert "Engine.uninstallClone(entry.packageName, entry.userId)" in provision
assert "cleanupFailure == null && Boolean.TRUE.equals(cleanupConfirmed)" in provision
assert "reservation remains blocked" in provision

# UI delegates install and never calls the Engine installer itself.
assert "provisionRepository.createClone(app.pkg, app.label, fa" in add_app
assert "Engine.installPackageAsUser(" not in add_app
assert "Engine.uninstallClone(" not in add_app
assert "Engine.isCloneConfirmedAbsent(" not in add_app
assert "provisionRepository.createClone(item.packageName, item.displayName, fa" in main
assert "Engine.installPackageAsUser(" not in main

# Uninstall is deliberately delegated through a private helper. Verify every call site
# is inside the shared queue instead of relying on a false lexical nesting assumption.
request_start = main.index("private CloneUninstallDispatch requestExactCloneUninstall(")
request_end = main.index("private String formatCloneTargetIdentity(", request_start)
request_uninstall = main[request_start:request_end]
assert main.count("Engine.uninstallClone(") == 1
assert main.count("Engine.getCloneInstallState(") == 1
assert "Engine.isCloneConfirmedAbsent(" not in main
assert "CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)" in request_uninstall
assert "Engine.getCloneInstallState(item.packageName, item.userId)" in request_uninstall
assert "if (state == Engine.CloneInstallState.UNKNOWN) return CloneUninstallDispatch.ENGINE_UNKNOWN;" in request_uninstall
assert "if (state == Engine.CloneInstallState.ABSENT) return CloneUninstallDispatch.ALREADY_ABSENT;" in request_uninstall
assert "Engine.uninstallClone(item.packageName, item.userId)" in request_uninstall
assert request_uninstall.index("CloneStore.requestCloneCleanup(") < request_uninstall.index(
    "Engine.getCloneInstallState("
) < request_uninstall.index("Engine.uninstallClone(")

execute_start = main.index("private void executeCloneUninstall(")
execute_end = main.index("private void confirmBatchUninstall(", execute_start)
execute_single = main[execute_start:execute_end]
assert "EngineOperationQueue.submit(" in execute_single
assert "requestExactCloneUninstall(item)" in execute_single
assert "repository.resumeCloneCleanup(item.packageName, item.userId" in execute_single
assert execute_single.index("EngineOperationQueue.submit(") < execute_single.index(
    "requestExactCloneUninstall(item)"
)
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in execute_single
assert "CloneUninstallDispatch.ENGINE_FAILED" in execute_single

batch_start = main.index("private void runBatchUninstall(")
batch_end = main.index("private CloneUninstallDispatch requestExactCloneUninstall(", batch_start)
batch = main[batch_start:batch_end]
assert "EngineOperationQueue.submit(" in batch
assert "requestExactCloneUninstall(entry)" in batch
assert "repository.resumeCloneCleanup(entry.packageName, entry.userId" in batch
assert batch.index("EngineOperationQueue.submit(") < batch.index(
    "requestExactCloneUninstall(entry)"
)
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in batch
assert "CloneUninstallDispatch.ENGINE_FAILED" in batch
assert main.count("requestExactCloneUninstall(") == 3  # declaration + exactly two queued callers

# Remaining directly invoked synchronous Engine calls stay lexically inside queue submissions.
for call in ("Engine.stopClone(", "Engine.clearCloneData(",
             "Engine.isGmsInstalled(", "Engine.setGmsEnabled("):
    positions = [m.start() for m in re.finditer(re.escape(call), main)]
    assert positions, f"Expected queued Engine operation missing: {call}"
    for pos in positions:
        start = main.rfind("EngineOperationQueue.submit(", 0, pos)
        close = main.find("});", start)
        assert start >= 0 and close > pos, f"Engine call is not queued: {call}"

assert "mainHandler.post(() -> callback.onComplete(outcome))" in provision

# Provisioning diagnostics must never forward Throwable messages or paths into Add App UI.
safe_error_start = provision.index("private static String safeError(Throwable error)")
safe_error_end = provision.index("\n}", safe_error_start)
safe_error = provision[safe_error_start:safe_error_end]
assert ".getMessage()" not in safe_error
assert "error.getClass().getSimpleName()" in safe_error
assert "cause.getClass().getSimpleName()" not in safe_error
assert "safeErrorType(error)" in safe_error
assert "safeErrorType(cause)" in safe_error
assert "safeErrorType(Throwable error)" in provision
assert "safe.length() < 64" in provision
assert "error.getMessage()" not in provision[safe_error_start:safe_error_end]

print("PASS: provisioning engine diagnostics expose bounded exception class tokens only, never raw exception messages or paths.")

assert "private static volatile AsyncCloneProvisionRepository instance" in provision
assert "context.getApplicationContext()" in provision
assert "private final Context appContext" in provision
assert "isFinishing()" not in provision
assert "isDestroyed()" not in provision

print("PASS: Clone provisioning and Engine calls share one serialized process-wide queue.")
print("PASS: Preflight/reservation/install/commit ordering and fail-closed rollback are enforced.")
print("PASS: Add App and Duplicate Clone no longer run synchronous Engine install work on the UI thread.")


# P0-01: Runtime32 handoff is a typed preflight outcome, never message parsing.
assert "public enum FailureReason" in provision
assert "NEEDS_RUNTIME32" in provision
assert "public final FailureReason failureReason;" in provision
assert "failureReason == null ? FailureReason.OTHER : failureReason" in provision
assert "FailureReason.NONE" in provision
preflight_start = provision.index("final NativeAbiPreflight.Result preflight")
preflight_end = provision.index("// The reservation is durable and token-bound before Engine installation begins.", preflight_start)
preflight_block = provision[preflight_start:preflight_end]
armv7_start = preflight_block.index('} else if (preflight.requiresAlternateEngine()')
armv7_end = preflight_block.index('} else {', armv7_start)
armv7_branch = preflight_block[armv7_start:armv7_end]
assert '"armeabi-v7a".equals(preflight.getRequiredEngineAbi())' in armv7_branch
assert "EngineOperationQueue.submit(" in armv7_branch
assert "Runtime32EngineClient.isReady(appContext)" in armv7_branch
assert "readinessFailure != null || !Boolean.TRUE.equals(runtime32Ready)" in armv7_branch
assert "FailureReason.NEEDS_RUNTIME32" in armv7_branch
assert "reserveAndInstall(packageName, displayName, persian, callback," in armv7_branch
assert "reserveNextUserId" not in armv7_branch
assert provision.index("EngineOperationQueue.submit(") < provision.index("private void reserveAndInstall(")
reserve_helper_start = provision.index("private void reserveAndInstall(")
reserve_helper_end = provision.index("private void releaseAfterConfirmedAbsence(", reserve_helper_start)
reserve_helper = provision[reserve_helper_start:reserve_helper_end]
assert reserve_helper.index("persistence.reserveNextUserId(") < reserve_helper.index("EngineOperationQueue.submit(")
assert "Runtime32EngineClient.isReady(appContext)" not in add_app
assert "Runtime32EngineClient" not in add_app
retry_start = add_app.index("private void retryPendingRuntime32CloneAfterInstall()")
retry_end = add_app.index("private void completePendingRuntime32Install(", retry_start)
retry_block = add_app[retry_start:retry_end]
assert "cloneSingleApp(app, callback, true);" in retry_block
assert "isReady(" not in retry_block
assert "FailureReason.NEEDS_RUNTIME32" not in preflight_block[:armv7_start]
assert "FailureReason.NEEDS_RUNTIME32" not in preflight_block[armv7_end:]
assert "new Outcome(true, entry" in provision and "FailureReason.NONE" in provision
print("PASS: P0-01 returns NEEDS_RUNTIME32 only after a queued ARMv7 companion probe fails, before any reservation.")
