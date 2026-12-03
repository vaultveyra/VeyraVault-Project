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


## 2026-12-03 — Shared exact-uninstall helper caller contract

### Current implementation boundary
- Single UI confirmation delegates to `executeCloneUninstall(item)`; it does not call Engine directly.
- Batch UI path delegates each selected entry to `runBatchUninstall`; it does not call Engine directly.
- Both paths submit `requestExactCloneUninstall(item)` to `EngineOperationQueue`.
- The shared helper durably records the exact `packageName + userId` cleanup intent before Engine IPC, obtains `Engine.getCloneInstallState` for that identity, stops on UNKNOWN, treats confirmed ABSENT as already absent, and otherwise calls `Engine.uninstallClone` for that exact identity.
- `Engine.uninstallClone` returns true only when the Engine query explicitly reports package absence and all managed package/user data directories are absent. Unknown/query/inspection errors return false.
- Only a successful uninstall or confirmed-already-absent result proceeds to `repository.resumeCloneCleanup`; the latter performs its independent Engine absence verification and host-side ordered cleanup. Failed/unknown dispatch never reaches resume.
- The deprecated `removeClone` path is not used by these current MainActivity UI flows.

### Contract update
The older `scripts/test_engine_contract.py` still searches for direct `Engine.uninstallClone` and `repository.removeClone` calls inside `confirmUninstallClone`, which is now only the confirmation-dialog builder. Replace only this obsolete caller block with assertions over:
- dialog → `executeCloneUninstall` routing;
- single and batch queue submission through the shared helper;
- helper's exact durable intent, install-state UNKNOWN/ABSENT gates and exact Engine uninstall identity;
- failed/unknown dispatch returning before `resumeCloneCleanup`;
- successful/already-absent dispatch proceeding to exact-identity `resumeCloneCleanup`;
- Engine uninstall's explicit absent postcondition and managed-data-directory postcondition.
Keep existing install/launch preflight, create transaction, queue, and active-launch marker assertions unchanged.

### Acceptance
- No Engine uninstall or profile/registry cleanup runs for UNKNOWN or failed dispatch.
- Confirmed ABSENT is handled idempotently without a second uninstall.
- Single and batch use identical exact identity logic on EngineOperationQueue.
- Cleanup resume remains separate and independently Engine-verified.
- No production source changes. PR #4 remains open and Draft; `main` unchanged.


### 2026-12-03 — Stage 8.91 static caller assertion migration
The dedicated `test_stage_8_91_cleanup_intent_launch_gate.py` must assert the same current implementation boundary as the shared uninstall specification:
- `confirmUninstallClone` routes to `executeCloneUninstall`;
- `executeCloneUninstall` and `runBatchUninstall` both queue `requestExactCloneUninstall`;
- the helper writes `CloneStore.requestCloneCleanup` before querying install state or calling Engine;
- UNKNOWN returns without uninstall; ABSENT returns idempotently; installed identity calls `Engine.uninstallClone`;
- only accepted dispatch continues to `resumeCloneCleanup`;
- keep existing launch guard, clear-data operational guard, provider lock scope and instrumentation assertions.
Do not require the durable intent call to be textually duplicated in the single and batch caller methods.
