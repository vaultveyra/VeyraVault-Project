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

single = method_body(MAIN, "private void confirmUninstallClone(")
require("EngineOperationQueue.submit(" in single,
        "Single uninstall must execute off the UI thread")
require("Engine.isCloneConfirmedAbsent(item.packageName, item.userId)" in single
        and "Engine.uninstallClone(item.packageName, item.userId)" in single,
        "Single uninstall must verify existing absence or execute guarded uninstall")
failure_gate = "if (engineFailure != null || !Boolean.TRUE.equals(removed))"
require(failure_gate in single, "Single uninstall must reject failed/unknown outcome")
require(single.index(failure_gate) < single.index("repository.removeClone(item.packageName, item.userId"),
        "Registry cleanup must occur only after Engine absence is confirmed")
require("Engine uninstall was not confirmed; the Space record was preserved." in single,
        "Single uninstall failure must retain the Clone registry")

batch = method_body(MAIN, "private void runBatchUninstall(")
require("EngineOperationQueue.submit(" in batch,
        "Batch uninstall must execute through the serialized Engine queue")
require("Engine.isCloneConfirmedAbsent(entry.packageName, entry.userId)" in batch
        and "Engine.uninstallClone(entry.packageName, entry.userId)" in batch,
        "Batch uninstall must use the same verified Engine postcondition")
require(failure_gate in batch, "Batch uninstall must reject failed/unknown outcome")
require(batch.index(failure_gate) < batch.index("repository.removeClone(entry.packageName, entry.userId"),
        "Batch registry cleanup must occur only after Engine absence is confirmed")
require("counts[1]++;" in batch and "runBatchUninstall(all, checked, nextIndex, counts);" in batch,
        "Batch must count failures and continue without treating them as successes")

remove_clone = method_body(REPOSITORY, "public void removeClone(")
require("!engineAbsenceConfirmed" in remove_clone,
        "Clone profile/registry cleanup must require confirmed Engine absence")
require(remove_clone.index("ProfileDocumentStore.removeCloneDocument")
        < remove_clone.index("CloneStore.removeClone"),
        "Clone registry identity must be released after profile/readback cleanup")
require("Clone registry identity was retained" in remove_clone,
        "Profile cleanup failure must retain Clone identity")

require("Executors.newSingleThreadExecutor" in QUEUE,
        "Engine operations must remain serialized")
require("veyravault-engine-operations" in QUEUE,
        "Engine queue thread identity changed unexpectedly")

print("PASS: void Engine uninstall return is not treated as success.")
print("PASS: Engine metadata absence AND managed data-directory absence are required.")
print("PASS: single and batch UI flows preserve Clone registry on failed/unknown Engine outcome.")
print("PASS: profile/readback cleanup precedes registry identity release.")
print("PASS: Engine operations remain serialized.")
