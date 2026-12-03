#!/usr/bin/env python3
"""Static contract checks for VeyraVault's Engine uninstall postcondition and registry gate."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = (ROOT / "app/src/main/java/com/veyravault/space/core/Engine.java").read_text(encoding="utf-8")
MAIN = (ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
REPOSITORY = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java").read_text(encoding="utf-8")
QUEUE = (ROOT / "app/src/main/java/com/veyravault/space/core/EngineOperationQueue.java").read_text(encoding="utf-8")


def method_body(source, signature, next_signature=None):
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[brace + 1:index]
    raise AssertionError("Unclosed method: " + signature)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


uninstall = method_body(ENGINE, "public static boolean uninstallClone(")
require('getMethod("uninstallPackageAsUser", String.class, int.class)' in uninstall,
        "Uninstall must remain package/user scoped")
require("Boolean.FALSE.equals(queryInstalledAsUser(pkg, userId))" in uninstall,
        "Reflection return alone must not count as uninstall success")
require("areCloneDataDirectoriesAbsent(pkg, userId)" in uninstall,
        "All managed package/user data roots must be confirmed absent")
require("catch (Throwable ignored)" in uninstall and "return false;" in uninstall,
        "Engine/query exceptions must fail closed")

query = method_body(ENGINE, "private static Boolean queryInstalledAsUser(")
require("return null;" in query, "Unknown Engine state must remain indeterminate")
state = method_body(ENGINE, "public static CloneInstallState getCloneInstallState(")
require("areCloneDataDirectoriesAbsent(pkg, userId)" in state,
        "ABSENT classification must include managed data readback")

single_dialog = method_body(MAIN, "private void confirmUninstallClone(")
require("executeCloneUninstall(item)" in single_dialog,
        "Single uninstall confirmation must route to the queued execution path")

single = method_body(MAIN, "private void executeCloneUninstall(")
require("EngineOperationQueue.submit(" in single,
        "Single uninstall must execute off the UI thread")
require("requestExactCloneUninstall(item)" in single,
        "Single uninstall must use the shared exact-identity Engine dispatch")
require("CloneUninstallDispatch.ENGINE_UNKNOWN" in single
        and "CloneUninstallDispatch.ENGINE_FAILED" in single,
        "Unknown or failed Engine outcomes must not reach host cleanup")
single_failure = single.split("if (engineFailure != null || dispatch == null", 1)[1].split(
    "repository.resumeCloneCleanup", 1
)[0]
require("return;" in single_failure,
        "Single failed/unknown outcome must stop before cleanup resume")
require("repository.resumeCloneCleanup(item.packageName, item.userId, result ->" in single,
        "Single uninstall must use independently verified cleanup resume")
require(single.index("requestExactCloneUninstall(item)") <
        single.index("repository.resumeCloneCleanup(item.packageName, item.userId, result ->"),
        "Single cleanup resume must follow the exact Engine dispatch")

batch = method_body(MAIN, "private void runBatchUninstall(")
require("EngineOperationQueue.submit(" in batch,
        "Batch uninstall must execute through the serialized Engine queue")
require("requestExactCloneUninstall(entry)" in batch,
        "Batch uninstall must use the same exact-identity Engine dispatch")
require("CloneUninstallDispatch.ENGINE_UNKNOWN" in batch
        and "CloneUninstallDispatch.ENGINE_FAILED" in batch,
        "Batch must distinguish unknown and failed Engine outcomes")
batch_failure = batch.split("if (engineFailure != null || removed == null", 1)[1].split(
    "repository.resumeCloneCleanup", 1
)[0]
require("runBatchUninstall(all, checked, nextIndex, counts);" in batch_failure,
        "Batch must continue after counting a failed/unknown item")
require("repository.resumeCloneCleanup(entry.packageName, entry.userId, result ->" in batch,
        "Batch must resume cleanup only after accepted dispatch")
require(batch.index("requestExactCloneUninstall(entry)") <
        batch.index("repository.resumeCloneCleanup(entry.packageName, entry.userId, result ->"),
        "Batch cleanup resume must follow the exact Engine dispatch")
require("counts[1]++;" in batch and "counts[2]++;" in batch,
        "Batch must separately count UNKNOWN and Engine uninstall failure")

request_uninstall = method_body(MAIN, "private CloneUninstallDispatch requestExactCloneUninstall(")
require("CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)" in request_uninstall,
        "Exact durable cleanup intent must precede Engine IPC")
require("Engine.getCloneInstallState(item.packageName, item.userId)" in request_uninstall,
        "Engine state must be queried for the exact package/user identity")
require("if (state == Engine.CloneInstallState.UNKNOWN)" in request_uninstall
        and "return CloneUninstallDispatch.ENGINE_UNKNOWN;" in request_uninstall,
        "UNKNOWN must block uninstall dispatch")
require("if (state == Engine.CloneInstallState.ABSENT)" in request_uninstall
        and "return CloneUninstallDispatch.ALREADY_ABSENT;" in request_uninstall,
        "Confirmed ABSENT must avoid a duplicate uninstall")
require("Engine.uninstallClone(item.packageName, item.userId)" in request_uninstall,
        "Installed Clone must be uninstalled for the exact package/user identity")

resume = method_body(REPOSITORY, "public void resumeCloneCleanup(")
engine_proof = "engineAbsenceVerifier.isConfirmedAbsent(packageName, userId)"
require(engine_proof in resume,
        "Repository cleanup must independently confirm exact Engine absence")
first_lock = resume.index("synchronized (CloneStore.class)")
proof_index = resume.index(engine_proof)
last_lock = resume.rindex("synchronized (CloneStore.class)")
require(first_lock < proof_index < last_lock,
        "Engine absence IPC must run outside CloneStore.class lock")
cleanup_steps = (
    "ProfileDocumentStore.removeCloneDocument(appContext, packageName, userId)",
    "ProfileStore.removeCloneOverride(appContext, packageName, userId)",
    "ProfileRuntimeStatusStore.remove(appContext, packageName, userId)",
    "CloneStore.finalizeCloneCleanup(appContext, packageName, userId)",
)
require(all(step in resume for step in cleanup_steps),
        "Typed profile, legacy override, runtime status and exact registry retirement must remain present")
require(list(map(resume.index, cleanup_steps)) == sorted(map(resume.index, cleanup_steps)),
        "Profile/readback cleanup must precede exact registry retirement")

remove_clone = method_body(REPOSITORY, "public void removeClone(")
require("if (!engineAbsenceAcknowledged)" in remove_clone,
        "Legacy compatibility bridge must reject missing acknowledgement")
require("resumeCloneCleanup(packageName, userId, callback)" in remove_clone,
        "Legacy compatibility bridge must delegate to independent Engine verification")
require("Engine absence acknowledgement is required" in remove_clone,
        "Legacy bridge must report invalid acknowledgement without cleanup")

require("veyravault-engine-operations" in QUEUE,
        "Engine queue thread identity changed unexpectedly")

print("PASS: void Engine uninstall return is not treated as success.")
print("PASS: Engine metadata absence AND managed data-directory absence are required.")
print("PASS: single and batch UI flows preserve Clone registry on failed/unknown Engine outcome.")
print("PASS: profile/readback cleanup precedes registry identity release.")
print("PASS: Engine operations remain serialized.")
