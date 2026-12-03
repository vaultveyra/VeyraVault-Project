#!/usr/bin/env python3
"""Static source contract for Stage 8.83 exact Clone cleanup journal."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text(encoding="utf-8")
REPOSITORY = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java").read_text(encoding="utf-8")
INSTRUMENTATION = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/CloneStoreSafetyInstrumentationTest.java").read_text(encoding="utf-8")

required_store = (
    'KEY_CLEANUP_JOURNAL = "clone_cleanup_journal_v1"',
    "CLEANUP_JOURNAL_SCHEMA_VERSION = 1",
    "enum CleanupStage",
    "REQUESTED",
    "ENGINE_ABSENCE_CONFIRMED",
    "TYPED_PROFILE_REMOVED",
    "LEGACY_PROFILE_REMOVED",
    "RUNTIME_STATUS_REMOVED",
    "REGISTRY_RETIRED",
    "COMPLETE",
    "readCleanupJournalStrict",
    "serializeCleanupJournal",
    "beginCloneCleanup",
    "advanceCloneCleanup",
    "finalizeCloneCleanup",
    "completeCloneCleanup",
    "UUID.randomUUID().toString()",
    "UUID.fromString(operationId)",
    "operationIds.add(operationId)",
    "Cleanup journal contains duplicate identity or operation ID",
    ".putString(KEY_CLONES, serializeEntries(kept))",
    ".putString(KEY_RETIRED_IDENTITIES, serializeRetiredIdentities(retired))",
    ".putString(KEY_CLEANUP_JOURNAL, serializeCleanupJournal(journal))",
    "activeLaunchMarkerMatches(c, packageName, userId)",
    "editor.remove(KEY_ACTIVE_LAUNCH)",
)
for token in required_store:
    assert token in STORE, f"CloneStore missing cleanup journal contract: {token}"

required_repository = (
    "CloneStore.beginCloneCleanup",
    "CloneStore.getCloneCleanup",
    "CloneStore.advanceCloneCleanup",
    "ProfileDocumentStore.removeCloneDocument",
    "ProfileStore.removeCloneOverride",
    "ProfileRuntimeStatusStore.remove",
    "CloneStore.finalizeCloneCleanup",
    "CloneStore.completeCloneCleanup",
    "if (stage == CloneStore.CleanupStage.COMPLETE) return Boolean.TRUE;",
)
for token in required_repository:
    assert token in REPOSITORY, f"Repository missing journal recovery step: {token}"

assert "cleanupJournalResumesExactIdentityAndFinalizesAtomically" in INSTRUMENTATION
assert "corruptCleanupJournalBlocksNewOperationWithoutChangingRegistryOrJournalBytes" in INSTRUMENTATION
assert "cleanupJournalRejectsSkippedOrBackwardStageTransitions" in INSTRUMENTATION
assert "cleanupJournalRejectsNonUuidOperationIdsWithoutOverwritingBytes" in INSTRUMENTATION
assert "asyncRepositoryRetryAfterCompletedCleanupReturnsSuccessWithoutTouchingSiblings" in INSTRUMENTATION
assert "typedStoreFailureRetainsAllLaterStoresAndResumesAfterRepair" in INSTRUMENTATION
assert "retryAfterTypedStoreCommitBeforeJournalAdvanceIsIdempotent" in INSTRUMENTATION
assert "runtimeStoreFailureRetainsIdentityAndRetryResumesAtRuntimeStage" in INSTRUMENTATION
assert "failedAtomicRetirementCommitKeepsRegistryAndJournalAtRuntimeStage" in INSTRUMENTATION
assert "CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED" in INSTRUMENTATION
assert "CloneStore.CleanupStage.TYPED_PROFILE_REMOVED" in INSTRUMENTATION
assert "CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED" in INSTRUMENTATION
assert "CloneStore.CleanupStage.RUNTIME_STATUS_REMOVED" in INSTRUMENTATION
assert "A different Clone's active-launch marker must be preserved" in INSTRUMENTATION
assert "The exact target's active-launch marker must be retired with it" in INSTRUMENTATION
print("Stage 8.83 exact Clone cleanup journal static contract: PASS")
