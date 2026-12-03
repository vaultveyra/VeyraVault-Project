# Stage 8.24 — Destructive-operation safeguards and serialized Engine diagnostics

## Scope

This stage hardens the existing Clone action sheet and routes diagnostic Engine reads through the
same process-wide queue used by clone provisioning, launch, GMS, stop, clear, uninstall, and
pending-reservation inspection.

## Destructive Clone actions

- Clear Data now requires an explicit confirmation dialog that explains the exact scope:
  private app data, databases, preferences, app-specific files, and the package/user-scoped
  Android/data and potential Android/obb directories. It warns that saved sign-ins, sessions,
  and expansion files may be lost.
- Single Clone uninstall now requires a separate confirmation with a data-loss warning.
- Batch uninstall has a second final confirmation after selection and lists the selected Clone
  names and Space numbers before any Engine operation is queued.
- Canceling any confirmation queues no Engine operation and performs no CloneStore mutation.
- The confirmation text explicitly states that the pinned Engine API cannot independently prove
  that every underlying data-file deletion completed. Users are advised to keep independent
  backups of important information.

## Engine result semantics

- `Engine.stopClone` and `Engine.clearCloneData` now return false for invalid identities,
  unavailable Engine core, missing supported method, or reflection failure.
- A true result means only that the Engine method was invoked without a reflection error.
  The pinned upstream stop/clear APIs do not expose a verified process-termination or complete
  file-cleanup result. The UI must not describe dispatch as verified completion.
- Uninstall remains fail-closed for registry removal: the app removes the CloneStore record only
  after the Engine explicitly reports the package absent and the package/user data roots absent.
  This is not a forensic secure-erasure guarantee.

## Serialized diagnostic reads

- Per-Clone compatibility reports execute through `EngineOperationQueue`.
- Host compatibility reports execute through `EngineOperationQueue`.
- Dashboard security, device-admin and Engine status reads execute through `EngineOperationQueue`.
- The diagnostic Activities no longer create private worker executors for Engine calls.
- Engine startup/lifecycle initialization in `VaultApp` remains a separate lifecycle path and is
  intentionally not moved into the runtime operation queue.

## Validation

- Added `scripts/test_stage_8_24_destructive_safety_engine_queue.py` and wired it into CI.
- CI must still validate Java compilation, Android instrumentation, source audit, unsigned APK
  packaging/audit and the isolated signing job.
- No Clear Data, Clone uninstall, app-data removal, Room migration, account/session reset or
  startup mutation is executed by this stage.
- No physical-device certification is claimed. Stage 8.25 adds build-time checks for the
  pinned Engine's data-directory deletion and reset-directory recreation; neither stage promises
  forensic secure erasure.
- Room remains inactive and opt-in only. CloneStore remains the active runtime source of truth.
- Work remains confined to `feat/veyra-vault-product-foundation`; PR #4 stays Open and Draft.


## 2026-12-03 — Clear Data queue lambda source-contract alignment

### Observed failure
Push CI run 47158407519 passed the serialized asynchronous Clone provisioning contract, then scripts/test_stage_8_24_destructive_safety_engine_queue.py failed because it expected a compact same-line Engine.clearCloneData call-plus-callback spelling.

### Current source behavior
- confirmClearCloneData displays the explicit destructive-data warning and submits work through EngineOperationQueue.
- Its queue worker is a block lambda, not a single expression. Before Engine dispatch it calls CloneStore.requireCloneOperational with the exact selected item.packageName and item.userId.
- The worker then returns Engine.clearCloneData(item.packageName, item.userId) to the queue callback.
- The callback treats only failure == null && Boolean.TRUE.equals(dispatched) as accepted dispatch and explicitly says forensic erasure is not independently verified. False/exception outcomes remain non-success.
- The queue and exact Clone operational guard are present; only the source-contract string layout expectation is stale.

### Bounded test-contract correction
- Replace the compact call-plus-callback text assertion with source checks that the confirmClearCloneData method contains EngineOperationQueue.submit.
- Assert that the queue worker performs CloneStore.requireCloneOperational(getApplicationContext(), item.packageName, item.userId) before Engine.clearCloneData(item.packageName, item.userId).
- Assert that the queue callback receives (dispatched, failure) and accepts only failure == null && Boolean.TRUE.equals(dispatched).
- Keep the destructive confirmation wording, Engine dispatch-only semantics, stop behavior, uninstall confirmations, and diagnostics queue checks unchanged.
- Do not move Clear Data outside the queue, remove the exact Clone operational guard, or change production behavior.

### Acceptance and safety
- Read back this amendment before editing the source-contract script.
- Read back the contract and confirm queue submission, exact Clone guard-before-clear ordering, and conservative callback handling.
- Run the Stage 8.24 source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — Dashboard network observation executor boundary

### Observed failure
After the Clear Data assertion was aligned with the current queued block lambda, Push CI run 47158804437 reached the next stale assertion in scripts/test_stage_8_24_destructive_safety_engine_queue.py: it expected the entire DashboardActivity source to contain no ExecutorService.

### Current source behavior
- DashboardActivity still owns dashboardNetworkExecutor, a single-thread worker used only by loadHostNetworkSummary -> describeHostNetwork.
- That path reads Android ConnectivityManager / NetworkCapabilities host-network observations and posts a summary back to the UI. It does not call the virtual Engine.
- Security, Device Admin and Engine diagnostic reads in refreshReadOnlyPlatformStatus run through EngineOperationQueue.submit.
- Engine.getCore and Engine.getProfileLifecycleDiagnostic are inside that shared queue worker.
- Therefore banning every ExecutorService from DashboardActivity is broader than the Stage 8.24 Engine-serialization requirement and would incorrectly ban an independent host-network observation worker.

### Bounded test-contract correction
- Replace the blanket assertion that ExecutorService is absent from DashboardActivity.
- Assert the existing dashboardNetworkExecutor is only used by loadHostNetworkSummary and that its worker calls describeHostNetwork, not Engine.
- Assert refreshReadOnlyPlatformStatus submits to EngineOperationQueue and that Engine.getCore plus Engine.getProfileLifecycleDiagnostic are inside that queued method.
- Preserve the assertions that dashboardStatusExecutor is absent and that the shared EngineOperationQueue is process-wide.
- Do not move host-network observation into EngineOperationQueue, remove its generation/lifecycle cancellation, or change Dashboard production behavior.

### Acceptance and safety
- Read back this amendment before editing scripts/test_stage_8_24_destructive_safety_engine_queue.py.
- Read back the contract and confirm all Dashboard Engine status reads are queued while the distinct host-network worker remains scoped to host network observation only.
- Run the Stage 8.24 source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — destructive confirmation identity-label string-boundary contract

### Observed failure
Push CI run 47160211981 passed the location persistence and manual coordinate contracts, then scripts/test_destructive_clone_confirmation_clarity_contract.py failed with "English identity labels missing".

### Current source behavior
- formatCloneTargetIdentity builds the English target label from adjacent source string fragments:
  - "App: " is a standalone string literal;
  - newline plus "Package: " is one string literal written as "\nPackage: ";
  - newline plus "Space: " is one string literal written as "\nSpace: ".
- Persian uses the same intentional layout: standalone "برنامه: ", then "\nشناسه بسته: " and "\nشماره فضا: ".
- The rendered confirmation contains all three labels in both locales, followed by the exact item.packageName and item.getSpaceNumber().
- The contract incorrectly expected Package and Space labels to each be separate standalone string literals including a fresh pair of quotes. That lexical boundary does not match the valid adjacent string construction.

### Bounded test-contract correction
- Keep the display-name fallback checks, exact packageName and Space-number usage, all destructive warnings, explicit Cancel/Confirm actions, serialized dispatch, batch selection/order, and confirmation styling assertions unchanged.
- Replace only the label-string checks with assertions for the actual source fragments:
  - standalone App label;
  - escaped newline + Package label;
  - escaped newline + Space label;
  - the corresponding three Persian fragments.
- Do not change formatCloneTargetIdentity or any production confirmation text.

### Acceptance and safety
- Read back this amendment before editing scripts/test_destructive_clone_confirmation_clarity_contract.py.
- Read back the contract and confirm both locales, exact package identity, and exact Space number remain checked.
- Run the destructive confirmation contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — uninstall confirmation contract follows exact journal helper

### Observed failure
After the destructive identity-label assertions were corrected, Push CI run 47160532540 advanced to the next assertion in scripts/test_destructive_clone_confirmation_clarity_contract.py and failed with "uninstall Engine call changed".

### Current source behavior
- confirmUninstallClone is a confirmation boundary; its positive action delegates to executeCloneUninstall(item).
- executeCloneUninstall submits to EngineOperationQueue, invokes requestExactCloneUninstall(item), rejects null/error/UNKNOWN/FAILED outcomes, and only accepted UNINSTALLED/ALREADY_ABSENT outcomes continue to AsyncCloneRepository.resumeCloneCleanup(item.packageName, item.userId).
- requestExactCloneUninstall persists the exact CloneStore cleanup intent before reading Engine.getCloneInstallState for the same packageName + userId. UNKNOWN returns without uninstall; ABSENT is treated idempotently; otherwise Engine.uninstallClone is invoked for that exact identity.
- resumeCloneCleanup independently rechecks Engine absence and managed data-root absence outside CloneStore.class before exact profile/readback cleanup and final retirement. MainActivity no longer calls Engine.isCloneConfirmedAbsent or the deprecated repository.removeClone path directly.
- The test's direct Engine/legacy repository assertions inside the old confirmation-method slice no longer describe the current durable journal path.

### Bounded test-contract correction
- Keep the confirmation warning, exact target identity labels, explicit Cancel/Confirm buttons, and batch target list assertions.
- Assert confirmUninstallClone delegates to executeCloneUninstall(item).
- Assert executeCloneUninstall serializes requestExactCloneUninstall(item) through EngineOperationQueue, keeps UNKNOWN/FAILED/error outcomes fail-closed, and routes only accepted outcomes to resumeCloneCleanup for the exact item package/user.
- Assert requestExactCloneUninstall persists exact cleanup intent before Engine state lookup, rejects UNKNOWN without uninstall, treats ABSENT idempotently, and otherwise dispatches only Engine.uninstallClone(item.packageName, item.userId).
- Assert single and batch paths invoke the same helper only from EngineOperationQueue submissions; retain sequential selected-entry handling and exact identity.
- Assert MainActivity does not call Engine.isCloneConfirmedAbsent or repository.removeClone directly; Stage 8.94 remains responsible for the independent verifier and cleanup ordering checks.
- Do not move Engine calls back into dialog methods, bypass the journal, or change production confirmation/uninstall behavior.

### Acceptance and safety
- Read back this amendment before editing scripts/test_destructive_clone_confirmation_clarity_contract.py.
- Read back the contract and confirm confirmation warnings, single/batch queue helper, exact cleanup intent, UNKNOWN/ABSENT handling, independent cleanup resume, and batch selection/order remain protected.
- Run the destructive confirmation contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — batch confirmation counter-vector source contract

### Additional source/test mismatch
The current batch confirmation starts runBatchUninstall with a five-element counter array. The five slots distinguish completed removals, UNKNOWN Engine state, Engine uninstall failure, cleanup-intent/journal failure, and profile/readback/final-registry cleanup failure. The destructive confirmation source contract still expected the earlier three-element array.

### Bounded test correction
- Assert the exact five-element initial counter vector {0, 0, 0, 0, 0}.
- Keep the selected-entry-only while-loop, nextIndex progression, and exact packageName + userId helper/resume calls.
- Do not collapse the five outcome categories or change production counters/UI summary.

### Acceptance
The batch confirmation contract verifies five distinct outcome categories, sequential selected-only processing, queue-mediated exact Clone uninstall, and journal cleanup resume. No production behavior changes; PR #4 remains open and Draft; main unchanged.


## 2026-12-03 — Spaces destructive-dialog polish contract follows journal uninstall path

### Observed failure
Push CI run 47162849816 passed the MainActivity asynchronous Spaces persistence contract after its queued uninstall helper call graph was corrected, then step 64 (scripts/test_spaces_confirmation_dialog_polish_contract.py) failed.

### Current source behavior
- The shared showConfirmationDialog helper still applies the semantic surface, text colors, RTL/LTR direction, and 48dp minimum targets to framework buttons after dialog.show().
- showBatchUninstallDialog still loads Clone rows asynchronously, lists the selected identities, uses a multi-choice selection, ignores an empty selection, and delegates to confirmBatchUninstall.
- confirmClearCloneData still requires an explicit warning/confirmation and submits the exact Clone's guarded Engine.clearCloneData call through EngineOperationQueue.
- confirmUninstallClone is only the dialog boundary. Its affirmative action calls executeCloneUninstall(item); it no longer calls Engine.isCloneConfirmedAbsent, Engine.uninstallClone, or repository.removeClone directly.
- executeCloneUninstall submits requestExactCloneUninstall(item) to EngineOperationQueue, rejects null/error/UNKNOWN/FAILED outcomes, and only accepted UNINSTALLED/ALREADY_ABSENT outcomes resume repository.resumeCloneCleanup for the exact packageName + userId.
- requestExactCloneUninstall persists exact cleanup intent, queries Engine state for that identity, rejects UNKNOWN, handles ABSENT idempotently and otherwise dispatches Engine.uninstallClone for that exact identity. The repository independently re-verifies Engine absence and managed data-root absence before cleanup.
- confirmBatchUninstall now initializes five distinct outcome counters: completed, UNKNOWN, Engine uninstall failure, cleanup-intent/journal failure, and profile/readback/final-registry failure. The old three-counter array is stale.

### Bounded test-contract correction
- Keep the shared dialog style assertions unchanged: show-before-style, semantic surface/text/error/accent colors, locale layout direction, and 48dp targets.
- Keep the batch selection assertions unchanged: multi-choice rows, selected-only count, empty selection does nothing, and delegation to the final confirmation.
- Keep all Clear Data warning, exact Clone identity, Engine queue, guarded clear operation and dispatch-only feedback assertions unchanged.
- Replace only the outdated single-uninstall assertions:
  1. confirmUninstallClone must identify the exact target, retain Cancel and Uninstall actions, and delegate its positive action to executeCloneUninstall(item).
  2. executeCloneUninstall must submit to EngineOperationQueue, call requestExactCloneUninstall(item), reject error/null/UNKNOWN/FAILED and route accepted outcomes to repository.resumeCloneCleanup(item.packageName, item.userId).
  3. requestExactCloneUninstall must persist exact cleanup intent before Engine state lookup; UNKNOWN blocks dispatch, ABSENT is idempotent, and otherwise only the exact item package/user is uninstalled.
  4. MainActivity must not call Engine.isCloneConfirmedAbsent or legacy repository.removeClone directly; Stage 8.94 continues to own independent Engine proof and ordered cleanup checks.
- Change the batch final confirmation counter expectation to the current five-element array {0, 0, 0, 0, 0}; preserve the separate exact selected-entry order assertions in the Spaces and cleanup contracts.
- Replace any dialog-local direct registry-removal expectation with current journal/resume behavior; preserve the real failure feedback that the Clone record and ID remain reserved if deletion is not confirmed or cleanup is incomplete.
- Do not move Engine or repository cleanup back into the dialog method, remove warning text, or modify production UI/Engine behavior.

### Acceptance and safety
- Read back this amendment before editing scripts/test_spaces_confirmation_dialog_polish_contract.py.
- Read back the contract and confirm shared visual styling, batch selection, Clear Data safeguards, exact single-uninstall helper call graph and five batch outcome counters remain checked.
- Run the Spaces destructive-dialog polish contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — Spaces uninstall feedback fragment casing

### Observed follow-up failure
Push CI run 47163341789 passed the MainActivity Spaces async persistence contract and advanced through the revised Spaces destructive-dialog contract until its first failure-feedback fragment assertion.

### Source/test comparison
- executeCloneUninstall preserves the Clone registry row and reserved ID on cleanup-intent, UNKNOWN, and Engine failure paths.
- The English messages contain these lower-case fragments after the preceding sentence clause: "the Clone record was preserved.", "the Clone record and ID were preserved.", and "the Clone record remains reserved to prevent ID reuse."
- The contract incorrectly asserted the same fragments with an uppercase initial "The", which is not the literal source substring at those mid-sentence positions.
- No failure-message behavior or safety semantics are missing; this is only an exact-case expectation mismatch.

### Bounded test correction
Change only those three expected substrings to their exact lower-case source spelling. Keep the tests for durable cleanup intent, UNKNOWN/ABSENT gating, queue/helper/resume order, five batch counters, explicit destructive warnings, and pending-reservation fail-closed behavior unchanged. No production text or behavior changes.

### Acceptance
The Spaces destructive-dialog polish contract passes on exact-head Push CI, with all current failure feedback and registry/ID preservation checks intact. PR #4 remains open and Draft; main unchanged.


## 2026-12-03 — pending-reservation release stays inside Engine FIFO

### Additional stale assertion
After the exact Clone failure-feedback fragments were aligned, the Spaces destructive-dialog contract still contains a final pending-reservation safety assertion that expects the old method call releaseReservationAfterEngineAbsence(reservation, true).

### Current source behavior
- PendingReservationsActivity.confirmAndRelease submits one worker task through EngineOperationQueue.execute.
- Inside that same FIFO task it obtains a fresh Engine.getCloneInstallState for the exact reservation packageName and userId.
- Any result other than explicit Engine.CloneInstallState.ABSENT posts retained-state feedback and returns without releasing the token.
- Only after the explicit ABSENT check, still inside the same queue task, does it call AsyncCloneRepository.releaseReservationAfterEngineAbsenceOnEngineQueue(reservation, true).
- The method name was intentionally specialized to communicate that the operation must execute inside the Engine queue immediately after the fresh absence result; a separate asynchronous repository queue would reopen a race with a queued install.

### Bounded test correction
- Replace the obsolete method-name assertion with the current releaseReservationAfterEngineAbsenceOnEngineQueue(reservation, true) call.
- Extract confirmAndRelease and assert EngineOperationQueue.execute contains the fresh getCloneInstallState call, the explicit latest != Engine.CloneInstallState.ABSENT fail-closed return, and then the OnEngineQueue reservation release in that order.
- Keep the confirmation warning, exact reservation arguments, retained-state feedback and all destructive dialog style / Clone cleanup checks unchanged.
- Do not move release outside the Engine FIFO or weaken the explicit ABSENT requirement.

### Acceptance and safety
- Read back this amendment before editing scripts/test_spaces_confirmation_dialog_polish_contract.py.
- Read back the contract and confirm fresh ABSENT -> exact token release is atomic with respect to the shared Engine queue.
- Run the Spaces destructive-dialog polish contract in exact-head Push CI.
- No reservation, Clone, account, credential, session, token, cookie, app-private data, profile document or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
