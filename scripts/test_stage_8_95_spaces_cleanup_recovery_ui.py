from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text(encoding="utf-8")
REPO = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java").read_text(encoding="utf-8")
UI = (ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
TEST = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/AsyncCloneRepositoryInstrumentationTest.java").read_text(encoding="utf-8")

strict_snapshot = STORE[STORE.index("readActiveCloneCleanupStagesStrict"):STORE.index("requireCloneOperational", STORE.index("readActiveCloneCleanupStagesStrict"))]
assert "readAllStrict(c)" in strict_snapshot
assert "readRetiredIdentitiesStrict(c)" in strict_snapshot
assert "readCleanupJournalStrict(c)" in strict_snapshot
assert "entry.stage.ordinal() < CleanupStage.REGISTRY_RETIRED.ordinal()" in strict_snapshot
assert "if (!found || isRetired)" in strict_snapshot
assert "else if (found || !isRetired)" in strict_snapshot
assert "active.put(identity, entry.stage)" in strict_snapshot

assert "CloneStore.readActiveCloneCleanupStagesStrict(appContext)" in REPO
assert "repository.loadCloneCleanupStages(cleanupResult ->" in UI
assert "cleanupJournalUnavailable = !cleanupResult.isSuccess()" in UI
assert "Cleanup state unknown; actions blocked" in UI
assert "showPendingCleanupDialog(item, currentCleanupStage)" in UI
assert "executeCloneUninstall(item)" in UI
assert "private CloneUninstallDispatch requestExactCloneUninstall" in UI
dispatch = UI[UI.index("private CloneUninstallDispatch requestExactCloneUninstall"):UI.index("private String formatCloneTargetIdentity")]
assert "Engine.getCloneInstallState(item.packageName, item.userId)" in dispatch
assert "if (state == Engine.CloneInstallState.UNKNOWN) return CloneUninstallDispatch.ENGINE_UNKNOWN;" in dispatch
assert dispatch.index("ENGINE_UNKNOWN") < dispatch.index("Engine.uninstallClone")
assert "repository.resumeCloneCleanup(item.packageName, item.userId, result ->" in UI
assert "Cleanup journal state is unavailable; batch uninstall is blocked." in UI
assert "unknown Engine state (no uninstall dispatched)" in UI

assert "cleanupStageSnapshotIsExactPerPackageAndUserIdentity" in TEST
assert "corruptCleanupJournalCannotBeRenderedAsNoPendingCleanup" in TEST
assert "cleanupSnapshotRejectsRegistryTombstoneContradictions" in TEST
print("Stage 8.95 Spaces cleanup recovery UI source contract: PASS")
