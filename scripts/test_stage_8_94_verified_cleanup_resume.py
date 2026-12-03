from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java").read_text(encoding="utf-8")
ACTIVITY = (ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
TEST = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/AsyncCloneRepositoryInstrumentationTest.java").read_text(encoding="utf-8")

assert "this(context, Engine::isCloneConfirmedAbsent)" in REPO
assert "public void resumeCloneCleanup(String packageName, int userId, Callback<Boolean> callback)" in REPO
assert "engineAbsenceVerifier.isConfirmedAbsent(packageName, userId)" in REPO
resume = REPO[REPO.index("public void resumeCloneCleanup"):REPO.index("@Deprecated", REPO.index("public void resumeCloneCleanup"))]
assert resume.index("synchronized (CloneStore.class)") < resume.index("engineAbsenceVerifier.isConfirmedAbsent")
assert resume.index("engineAbsenceVerifier.isConfirmedAbsent") < resume.rindex("synchronized (CloneStore.class)")
assert "initialStage == CloneStore.CleanupStage.REGISTRY_RETIRED" in resume
assert "initialStage == CloneStore.CleanupStage.COMPLETE" in resume
assert "private static final class EngineStateUnconfirmedException" in REPO
assert "if (error instanceof EngineStateUnconfirmedException) return Failure.ENGINE_STATE_UNCONFIRMED;" in REPO
compat_start = REPO.index("@Deprecated", REPO.index("public void resumeCloneCleanup"))
compat = REPO[compat_start:REPO.index("public void loadCollapsedSpaces", compat_start)]
assert "resumeCloneCleanup(packageName, userId, callback)" in compat
assert "repository.resumeCloneCleanup(entry.packageName, entry.userId, result ->" in ACTIVITY
assert "repository.resumeCloneCleanup(item.packageName, item.userId, result ->" in ACTIVITY
assert "Failure.ENGINE_STATE_UNCONFIRMED" in ACTIVITY
assert "cleanupResumeRequiresIndependentEngineAbsenceProofOutsideCloneStoreLock" in TEST
assert "cleanupResumeUsesExactEngineIdentityAndThenResumesFromPersistedStage" in TEST
assert "alreadyRetiredCleanupCompletesWithoutEngineRecheck" in TEST
print("Stage 8.94 independently verified cleanup resume source contract: PASS")
