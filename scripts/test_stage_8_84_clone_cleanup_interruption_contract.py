#!/usr/bin/env python3
"""Static source contract for Stage 8.84 Clone cleanup interruption boundaries."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text(encoding="utf-8")
REPOSITORY = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java").read_text(encoding="utf-8")
STORE_TESTS = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/CloneStoreSafetyInstrumentationTest.java").read_text(encoding="utf-8")
REPOSITORY_TESTS = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/AsyncCloneRepositoryInstrumentationTest.java").read_text(encoding="utf-8")

# The repository must make each external preference commit a retryable boundary.
for token in (
    "CloneStore.beginCloneCleanup",
    "CloneStore.getCloneCleanup",
    "ProfileDocumentStore.removeCloneDocument",
    "ProfileStore.removeCloneOverride",
    "ProfileRuntimeStatusStore.remove",
    "CloneStore.finalizeCloneCleanup",
    "CloneStore.completeCloneCleanup",
):
    assert token in REPOSITORY, f"Repository is missing retry boundary: {token}"

# The final Clone row, tombstone, and journal stage must share one Editor commit.
start = STORE.index("static synchronized boolean finalizeCloneCleanup")
end = STORE.index("static synchronized boolean completeCloneCleanup", start)
finalizer = STORE[start:end]
for token in (
    ".putString(KEY_CLONES, serializeEntries(kept))",
    ".putString(KEY_RETIRED_IDENTITIES, serializeRetiredIdentities(retired))",
    ".putString(KEY_CLEANUP_JOURNAL, serializeCleanupJournal(journal))",
):
    assert token in finalizer, f"Atomic finalization is missing: {token}"

# A failed durable commit must stop before process-local bindings are retired.
# After a successful commit, retire the exact identity and only then return success.
commit_guard = "if (!editor.commit()) return false;"
retirement = "ProfileRuntimeBindingRegistry.retireClone(packageName, userId);"
assert commit_guard in finalizer, "Atomic finalization must reject a failed Editor commit"
assert finalizer.count(retirement) == 2, "Retry reconciliation and post-commit retirement must both remain present"
first_retirement = finalizer.index(retirement)
post_commit_retirement = finalizer.index(retirement, finalizer.index(commit_guard))
assert first_retirement < finalizer.index(commit_guard) < post_commit_retirement
assert post_commit_retirement < finalizer.rindex("return true;")
assert "return editor.commit();" not in finalizer

# Stage 8.83 identity, corruption, ordering and callback-loss coverage remains present.
for token in (
    "cleanupJournalResumesExactIdentityAndFinalizesAtomically",
    "corruptCleanupJournalBlocksNewOperationWithoutChangingRegistryOrJournalBytes",
    "cleanupJournalRejectsSkippedOrBackwardStageTransitions",
    "cleanupJournalRejectsNonUuidOperationIdsWithoutOverwritingBytes",
    "asyncRepositoryRetryAfterCompletedCleanupReturnsSuccessWithoutTouchingSiblings",
    "A different Clone's active-launch marker must be preserved",
    "The exact target's active-launch marker must be retired with it",
):
    assert token in STORE_TESTS, f"Stage 8.83 regression coverage missing: {token}"

# Fault boundaries: first profile store, commit-before-stage crash, runtime store,
# and the final atomic registry/tombstone/journal commit.
for token in (
    "typedStoreFailureRetainsAllLaterStoresAndResumesAfterRepair",
    "retryAfterTypedStoreCommitBeforeJournalAdvanceIsIdempotent",
    "runtimeStoreFailureRetainsIdentityAndRetryResumesAtRuntimeStage",
    "failedAtomicRetirementCommitKeepsRegistryAndJournalAtRuntimeStage",
    "CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED",
    "CloneStore.CleanupStage.TYPED_PROFILE_REMOVED",
    "CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED",
    "CloneStore.CleanupStage.RUNTIME_STATUS_REMOVED",
):
    assert token in REPOSITORY_TESTS, f"Stage 8.84 interruption coverage missing: {token}"

print("Stage 8.84 Clone cleanup interruption static contract: PASS")
