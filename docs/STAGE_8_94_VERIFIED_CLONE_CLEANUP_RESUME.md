# Stage 8.94 — Independently verified resume of interrupted Clone cleanup

## Objective

Provide an explicit retry path for cleanup journals left in REQUESTED or an intermediate stage after app/process interruption, without trusting a caller-supplied boolean as proof that Engine removal completed.

## Source-level finding

AsyncCloneRepository.removeClone previously accepted `engineAbsenceConfirmed=true` and proceeded directly into profile cleanup. The caller-side boolean was not itself a fresh proof and could be stale or incorrectly supplied. This was an authorization gap in the cleanup boundary.

## Changes

- Added `EngineAbsenceVerifier` and made the production repository use `Engine.isCloneConfirmedAbsent` by default.
- Added public `resumeCloneCleanup(packageName, userId, callback)`. It first persists/loads the exact cleanup intent under the CloneStore monitor, then releases the monitor and independently checks Engine ABSENT plus all managed package/user data roots absent.
- Engine verification is performed outside `synchronized(CloneStore.class)` to avoid holding the CloneStore monitor over Binder/reflection/filesystem checks.
- Only after a positive exact Engine check does the repository reacquire CloneStore and resume the existing journal from its persisted stage. Profile cleanup operations remain exact-key and ordered.
- A failed/unknown Engine result returns `ENGINE_STATE_UNCONFIRMED`, preserves the journal and Clone registry row, and performs no profile cleanup.
- `REGISTRY_RETIRED` and `COMPLETE` do not require another Engine check: destructive/profile cleanup is already complete and only the final journal transition remains.
- Kept the old boolean `removeClone` signature as a deprecated compatibility bridge. False is rejected; true is only an acknowledgement and delegates to the new independently verified method. The boolean is never treated as proof.
- Updated MainActivity single and batch uninstall flows to use `resumeCloneCleanup`. The existing retained Clone row remains the retry entry: invoking Uninstall again rechecks Engine, uninstalls if still present, then resumes the same journal.
- Updated the failure message so an unconfirmed Engine/data-root state is not misreported as successful Engine absence.
- Added instrumentation cases for failed Engine proof, exact identity passed to the verifier, verifier execution outside the CloneStore lock, successful continuation, and final REGISTRY_RETIRED completion without unnecessary Engine re-query.
- Added and wired `scripts/test_stage_8_94_verified_cleanup_resume.py`.

## Safety invariants

- Identity is always the exact `packageName + userId`.
- Engine absence must be freshly verified by production code; caller flags cannot authorize profile deletion.
- Engine verification never runs while holding CloneStore.class.
- REQUESTED/intermediate stages are not advanced when Engine state or any managed data-root absence is unknown.
- The Clone registry row and reservation remain until the final exact registry retirement transaction succeeds.
- The existing per-Clone cleanup journal remains the source of truth; retries do not create a new operation ID.
- Global profile, sibling Clone records, same-user/different-package records, account/session stores, and APK data are not targeted by this host-side cleanup path.

## Verification boundary

- Source changes are committed and must be read back from the feature branch.
- Instrumentation and static contract tests are added/wired, but are not claimed executed unless a current-head workflow run confirms it.
- No Java compilation, Gradle build, CI, APK, emulator, or physical-device validation is claimed.
- No real Clone/profile/account/session/credential data was accessed or deleted.
- PR #4 remains open and Draft; no merge or direct main modification.


## 2026-12-03 — Legacy Profile Editor contract alignment

### Observed stale assertion
The current feature-branch CI reached `scripts/test_profile_document_editor_contract.py` and failed its legacy cleanup section, which still expects the deprecated `removeClone(..., engineAbsenceConfirmed, ...)` method itself to perform CloneStore-locking and profile-store deletion. That cleanup body has been moved into the journal-driven `resumeCloneCleanup(packageName, userId, callback)` path. The current deprecated `removeClone` overload only rejects a false caller acknowledgement and delegates to that verified retry path.

### Current safety contract to assert
- Production defaults the verifier to `Engine::isCloneConfirmedAbsent`.
- `resumeCloneCleanup` persists/loads the exact cleanup journal intent under `CloneStore.class`, releases the monitor for `engineAbsenceVerifier.isConfirmedAbsent(packageName, userId)`, and reacquires the monitor only after a positive result.
- `REGISTRY_RETIRED` and `COMPLETE` short-circuit without unnecessary Engine re-query.
- Exact cleanup order is typed profile document, legacy Clone override, per-Clone runtime readback status, then `CloneStore.finalizeCloneCleanup` (which performs exact registry retirement/tombstone/journal commit).
- Deprecated `removeClone` accepts only an acknowledgement flag; false is rejected and true delegates to `resumeCloneCleanup`. The acknowledgement is not proof.
- Retry instrumentation uses `resumeCloneCleanup` for the first attempt and retry, preserving the exact identity until all stores succeed.

### Bounded contract correction
Update only the cleanup assertions in `scripts/test_profile_document_editor_contract.py` to target the current resume method and compatibility bridge. Keep checks for exact per-Clone key removal, ordering, Engine proof outside the lock, retained registry identity until final retirement, unchanged Global/sibling records, and successful retry. Do not modify production cleanup code or weaken the guards.

### Acceptance
The profile editor contract and Stage 8.94 source/instrumentation contracts must both remain aligned with the same cleanup journal semantics. No real Clone or user account/session data is touched. PR #4 remains open and Draft; `main` and upstream Engine remain unchanged.


## 2026-12-03 — MainActivity uninstall caller contract alignment

### Current caller boundary
- Single uninstall UI delegates dispatch to `executeCloneUninstall(item)`, which persists exact cleanup intent and calls `requestExactCloneUninstall(item)` on the Engine operation queue.
- Batch uninstall calls the same `requestExactCloneUninstall(entry)` helper for each selected identity.
- `requestExactCloneUninstall` checks `Engine.getCloneInstallState(packageName, userId)`: UNKNOWN stops without uninstall; ABSENT is treated as already absent; otherwise it dispatches `Engine.uninstallClone` for that exact identity.
- Only a successful/known-absent dispatch proceeds to `repository.resumeCloneCleanup(packageName, userId, callback)`. That repository path performs the independent `Engine.isCloneConfirmedAbsent` proof outside `CloneStore.class` before host profile/status cleanup.
- MainActivity must not duplicate the verifier or move it back under an Activity caller/CloneStore lock. The dedicated Stage 8.94 contract already validates the exact repository caller and proof boundary.

### Bounded caller-test correction
The older `scripts/test_profile_document_editor_contract.py` assertions still expect MainActivity to call `Engine.isCloneConfirmedAbsent` and directly combine it with `Engine.uninstallClone`. Update only these caller assertions to verify the shared exact helper, UNKNOWN/ABSENT handling, single/batch dispatch and subsequent `resumeCloneCleanup` call. Keep exact `packageName + userId` identity assertions and leave production source unchanged.

### Acceptance
Single and batch UI paths both dispatch the exact Clone identity through the shared Engine helper, then route successful/already-absent outcomes to the independently verified cleanup resume. Unknown or failed dispatch never reaches profile cleanup. The Stage 8.94 contract remains the source-level check for the verifier-outside-lock invariant.
