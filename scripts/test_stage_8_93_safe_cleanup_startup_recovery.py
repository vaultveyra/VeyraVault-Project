from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text(encoding="utf-8")
APP = (ROOT / "app/src/main/java/com/veyravault/space/VaultApp.java").read_text(encoding="utf-8")
TEST = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/CloneStoreSafetyInstrumentationTest.java").read_text(encoding="utf-8")

assert "public static synchronized int recoverRetiredCloneCleanupCompletions(Context c)" in STORE
assert "requireDefaultHostProcess(c);" in STORE[STORE.index("public static synchronized int recoverRetiredCloneCleanupCompletions"):STORE.index("static synchronized List<CloneReservation>", STORE.index("public static synchronized int recoverRetiredCloneCleanupCompletions"))]
assert "entry.getStage() != CleanupStage.REGISTRY_RETIRED" in STORE
assert "completeCloneCleanup(c, entry.getPackageName(), entry.getUserId())" in STORE
assert "CloneStore.recoverRetiredCloneCleanupCompletions(this)" in APP
assert "ProcessUtils.isMainProcess(this)" in APP
startup = APP[APP.index("CloneStore.recoverRetiredCloneCleanupCompletions"):APP.index("ProfileStore.migrateLegacyLocationSettings")]
assert "catch (Exception recoveryFailure)" in startup
assert "Earlier stages need an explicit Engine absence check" in startup or "earlier stages need an explicit Engine absence check" in startup
assert "startupRecoveryCompletesOnlyAlreadyRetiredCleanupJournals" in TEST
assert "startupRecoveryPreservesCorruptCleanupJournalBytes" in TEST
print("Stage 8.93 safe startup cleanup recovery source contract: PASS")
print("Stage 8.93 safe startup recovery source contract: PASS")
