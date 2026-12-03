# Stage 8.91 — Cleanup Intent Before Engine Uninstall and Launch Gate

Date: 2026-12-03

## Problem found

The previous uninstall ordering wrote the durable Clone cleanup journal only after Engine uninstall and postcondition confirmation, when AsyncCloneRepository.removeClone began the host cleanup saga.

That left a race window: after Engine uninstall returned but before the REQUESTED journal was committed, a queued launch could still find the old Clone registry row and call Engine.launchCloneDetailed. That method can reinstall a confirmed-absent package before launching it. The stale shortcut/launch path therefore needed a pre-Engine gate.

## Implementation

1. **Durable intent API**
   - Added public CloneStore.requestCloneCleanup(context, packageName, userId), which persists or resumes the exact package/user REQUESTED journal entry.
   - Existing journal validation remains strict and idempotent. A retry reuses the same operation ID; it does not create a second operation.
   - The Clone registry row is retained until Engine absence is confirmed and the existing profile cleanup saga finalizes it.

2. **FIFO ordering with Engine**
   - Single and batch uninstall now execute the cleanup-intent commit and Engine absence/uninstall check inside the same EngineOperationQueue task.
   - EngineOperationQueue is a single-thread FIFO executor shared by AsyncCloneLaunchRepository and the uninstall UI path.
   - Therefore, a launch already executing/queued before the uninstall task is ordered before the cleanup intent; a launch queued after the intent task cannot pass the cleanup gate.
   - If Engine uninstall fails or is indeterminate, REQUESTED remains durable and blocks new launches and profile/Engine mutations. Retrying uninstall resumes the same journal. The registry row and ID remain retained.

3. **Launch defense in depth**
   - AsyncCloneLaunchRepository checks the exact active Clone identity before invoking Engine.
   - Engine.launchCloneDetailed independently checks the exact active identity before querying install state or attempting install/launch, protecting future direct callers that bypass the repository.
   - Operational validation rejects exact identities with a cleanup journal, a retired tombstone, malformed strict state, or no exact registry row.

4. **Other Engine mutation**
   - Clear Clone Data now requires the exact Clone to remain operational on the same EngineOperationQueue before Engine.clearCloneData is called.
   - This prevents a clear-data action queued after cleanup intent from racing a failed or partial uninstall.

5. **Runtime profile resolution**
   - ProfileRuntimeProvider now holds CloneStore.class through the full profile resolution/read operation, not just the initial active-identity check.
   - This linearizes profile resolution with the durable cleanup intent: the full read is ordered before REQUESTED, or it observes REQUESTED and is rejected.
   - The lock order remains CloneStore -> ProfileStore/ProfileDocumentStore/ProfileRuntimeStatusStore. No Engine IPC is performed while holding CloneStore.class.

## Tests and static contract

- Added cleanupIntentIsDurableIdempotentAndScopedBeforeEngineRemoval:
  - REQUESTED is durable before Engine absence confirmation;
  - duplicate request resumes the same operation ID;
  - target operational state is blocked;
  - same-package sibling and different-package same-user Clone remain operational and receive no cleanup journal.
- Added queuedLaunchIsRejectedAfterEarlierCleanupIntentOnEngineQueue:
  - schedules cleanup intent on EngineOperationQueue;
  - queues launch after it;
  - asserts CLONE_CLEANUP_IN_PROGRESS and no Engine launch result.
- Added scripts/test_stage_8_91_cleanup_intent_launch_gate.py and wired it into build-and-audit.yml.
- Static contract checks verify cleanup intent precedes Engine uninstall in single and batch flows, launch guards precede Engine launch/install, clear-data guard exists, and runtime profile reads are protected by the canonical lock.

## Verification boundary and limitations

- Edited source, test, static contract and workflow files were fetched back from GitHub.
- A structural brace scan reports balanced braces in edited Java files; this is not Java compilation.
- The Python static contract was added and wired but was not executed in this session.
- Android instrumentation tests were added but not compiled or executed.
- No Gradle build, GitHub Actions run, APK, emulator or physical-device validation is claimed.
- EngineOperationQueue orders only operations submitted through that process-local queue. The audit found the app's active launch path uses AsyncCloneLaunchRepository; direct Engine callers receive a second guard. A launch already executing before the cleanup intent is ordered before deletion, not preempted.
- If Engine uninstall fails, the exact Clone intentionally remains blocked by REQUESTED until a later retry confirms Engine absence. No automatic replay is introduced.
- No real Clone, profile, account, credential, session, shortcut or app-private data was accessed or deleted.
- PR #4 remains open and Draft; no merge or main-branch change.

## Status

`CLEANUP_INTENT_PERSISTED_BEFORE_ENGINE_IPC`; `FIFO_LAUNCH_UNINSTALL_ORDERING_ADDED`; `DIRECT_ENGINE_LAUNCH_GUARD_ADDED`; `CLEAR_DATA_GUARD_ADDED`; `RUNTIME_PROFILE_RESOLUTION_LINEARIZED`; `INSTRUMENTATION_AND_STATIC_TESTS_ADDED_NOT_RUN`.
