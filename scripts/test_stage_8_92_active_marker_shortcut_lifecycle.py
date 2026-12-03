from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
clone_store = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text()
shortcut = (ROOT / "app/src/main/java/com/veyravault/space/core/ShortcutHelper.java").read_text()
launch = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneLaunchRepository.java").read_text()
test = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/CloneStoreSafetyInstrumentationTest.java").read_text()

assert "static synchronized CloneEntry readLastActiveLaunchStrict" in clone_store
assert "public static synchronized boolean recordActiveLaunch" in clone_store
assert "requireCloneOperational(c, entry.packageName, entry.userId)" in clone_store
assert "readCleanupJournalStrict(c).containsKey(identity)" in clone_store
assert "EngineOperationQueue.submit(() ->" in shortcut
assert "CloneStore.requireCloneOperational(appContext, target.packageName, target.userId)" in shortcut
assert 'target.packageName + "_" + target.userId' in shortcut
assert 'putExtra("shortcut_pkg", target.packageName)' in shortcut
assert 'putExtra("shortcut_uid", target.userId)' in shortcut
assert "CloneStore.requireCloneOperational(appContext, packageName, userId)" in launch
assert "activeLaunchMarkerCannotBeWrittenOrReadForExactCloneAfterCleanupIntent" in test
print("Stage 8.92 active-marker and shortcut lifecycle source contract: PASS")
