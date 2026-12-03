import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = (root / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")

# No direct CloneStore persistence reads/writes remain in MainActivity mutation flows.
for forbidden in (
    "CloneStore.getClone(",
    "CloneStore.getAll(",
    "CloneStore.nextFreeUserIdForPackage(",
    "CloneStore.upsertClone(",
    "CloneStore.removeClone(",
):
    assert forbidden not in source, f"Direct persistence call remains: {forbidden}"

# Shortcut launch uses a strict repository snapshot and never launches from a fallback read.
shortcut_start = source.index("private void handleShortcutLaunch")
shortcut_end = source.index("@Override", shortcut_start)
shortcut = source[shortcut_start:shortcut_end]
assert "launchRepository.launchClone(pkg, uid" in shortcut
assert "Engine.launchClone(this, entry)" not in shortcut

# Duplication delegates to the app-scoped transaction coordinator.
duplicate_start = source.index("makeSheetActionBtn(item, R.drawable.ic_vv_action_duplicate,")
duplicate_end = source.index("addSheetActionSection(root, R.string.clone_options_profile_access", duplicate_start)
duplicate = source[duplicate_start:duplicate_end]
assert "duplicateCloneWithPreflight(item);" in duplicate
clone_creation = source[source.index("private void duplicateCloneWithPreflight("):
                        source.index("private void showRenameDialog(")]
assert "provisionRepository.createClone(item.packageName, item.displayName, fa" in clone_creation
assert "Engine.installPackageAsUser(" not in clone_creation
assert "Engine.uninstallClone(" not in clone_creation
assert "repository.allocateNextUserId" not in source

# Rename and per-clone profile writes are commit-aware; in-memory values are reverted on failure.
rename_start = source.index("private void showRenameDialog")
rename_end = source.index("private void showPerCloneDeviceIdentityDialog", rename_start)
rename = source[rename_start:rename_end]
assert "repository.upsertClone(item" in rename
assert "item.displayName = previousName" in rename
profile_start = source.index("private void showPerCloneDeviceIdentityDialog")
profile_end = source.index("private void showBatchUninstallDialog", profile_start)
profile = source[profile_start:profile_end]
assert profile.count("repository.upsertClone(item") == 2
assert "item.deviceBrand = previousBrand" in profile
assert "item.deviceModel = previousModel" in profile
assert "VirtualHookManager.syncCloneHooks" not in profile

# The uninstall dialog is a confirmation boundary; the serialized transaction is separate.
single_start = source.index("private void confirmUninstallClone(")
single_end = source.index("private void executeCloneUninstall(", single_start)
single = source[single_start:single_end]
assert "executeCloneUninstall(item)" in single
assert "EngineOperationQueue.submit(" not in single
assert "Engine.uninstallClone(" not in single
assert "repository.removeClone(" not in single

execute_start = source.index("private void executeCloneUninstall(")
execute_end = source.index("private void confirmBatchUninstall(", execute_start)
execute_single = source[execute_start:execute_end]
assert "EngineOperationQueue.submit(" in execute_single
assert "requestExactCloneUninstall(item)" in execute_single
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in execute_single
assert "CloneUninstallDispatch.ENGINE_FAILED" in execute_single
assert "engineFailure != null || dispatch == null" in execute_single
assert "repository.resumeCloneCleanup(item.packageName, item.userId" in execute_single
assert execute_single.index("EngineOperationQueue.submit(") < execute_single.index(
    "requestExactCloneUninstall(item)"
) < execute_single.index("repository.resumeCloneCleanup(item.packageName, item.userId")
assert "the Clone record was preserved." in execute_single
assert "the Clone record and ID were preserved." in execute_single
assert "the Clone record remains reserved to prevent ID reuse." in execute_single

# Intent, state check, UNKNOWN/ABSENT gates and exact Engine dispatch live in one helper.
request_start = source.index("private CloneUninstallDispatch requestExactCloneUninstall(")
request_end = source.index("private String formatCloneTargetIdentity(", request_start)
request_uninstall = source[request_start:request_end]
assert "CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)" in request_uninstall
assert "Engine.getCloneInstallState(item.packageName, item.userId)" in request_uninstall
assert "if (state == Engine.CloneInstallState.UNKNOWN) return CloneUninstallDispatch.ENGINE_UNKNOWN;" in request_uninstall
assert "if (state == Engine.CloneInstallState.ABSENT) return CloneUninstallDispatch.ALREADY_ABSENT;" in request_uninstall
assert "Engine.uninstallClone(item.packageName, item.userId)" in request_uninstall
assert request_uninstall.index("CloneStore.requestCloneCleanup(") < request_uninstall.index(
    "Engine.getCloneInstallState("
) < request_uninstall.index("Engine.uninstallClone(")
assert "Engine.isCloneConfirmedAbsent(" not in source
assert source.count("Engine.uninstallClone(") == 1

# Batch selection is loaded strictly and each Engine removal is followed by an async registry commit.
batch_start = source.index("private void showBatchUninstallDialog")
batch_end = source.index("private void runBatchUninstall(", batch_start)
batch = source[batch_start:batch_end]
assert "repository.loadClones" in batch
assert "CloneStore.getAll" not in batch
assert "if (selected == 0) return;" in batch
assert "confirmBatchUninstall(all, checked, selected)" in batch

batch_runner_start = source.index("private void runBatchUninstall(", batch_start)
batch_runner_end = source.index("private CloneUninstallDispatch requestExactCloneUninstall(", batch_runner_start)
batch_runner = source[batch_runner_start:batch_runner_end]
assert "EngineOperationQueue.submit(" in batch_runner
assert "requestExactCloneUninstall(entry)" in batch_runner
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in batch_runner
assert "CloneUninstallDispatch.ENGINE_FAILED" in batch_runner
assert "repository.resumeCloneCleanup(entry.packageName, entry.userId" in batch_runner
assert batch_runner.index("EngineOperationQueue.submit(") < batch_runner.index(
    "requestExactCloneUninstall(entry)"
) < batch_runner.index("repository.resumeCloneCleanup(entry.packageName, entry.userId")
assert "while (next < all.size() && !checked[next]) next++" in batch_runner
assert "runBatchUninstall(all, checked, nextIndex, counts)" in batch_runner
assert "profile/registry cleanup failures" in batch_runner
assert "counts[2]++" in batch_runner
assert "counts[2]" in batch_runner
assert "refreshSpaces();" in batch_runner
assert source.count("requestExactCloneUninstall(") == 3

assert "Engine.installPackageAsUser(" not in source
# Direct Engine calls still present in Activity lambdas must remain in the shared queue.
for call in ("Engine.stopClone(", "Engine.clearCloneData(",
             "Engine.isGmsInstalled(", "Engine.setGmsEnabled("):
    positions = [m.start() for m in re.finditer(re.escape(call), source)]
    assert positions, f"Expected queued Engine operation missing: {call}"
    for pos in positions:
        start = source.rfind("EngineOperationQueue.submit(", 0, pos)
        close = source.find("});", start)
        assert start >= 0 and close > pos, f"Engine call is not queued: {call}"
assert "EngineOperationQueue.submit(" in source
for call in ("Engine.stopClone(item.packageName, item.userId)",
             "Engine.clearCloneData(item.packageName, item.userId)"):
    pos = source.find(call)
    assert pos >= 0
    assert source.rfind("EngineOperationQueue.submit(", 0, pos) > source.rfind("});", 0, pos)
assert "Engine.uninstallClone(entry.packageName, entry.userId)" not in source
assert "repository.removeClone(" not in source

print("PASS: MainActivity delegates Clone provisioning and serializes synchronous Engine operations.")
print("PASS: Single and batch uninstall remain Engine-first and Registry-commit-aware.")
