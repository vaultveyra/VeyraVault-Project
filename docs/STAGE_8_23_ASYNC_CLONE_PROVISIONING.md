# Stage 8.23 — Serialized asynchronous Clone provisioning

**Implementation status:** changes prepared for feature branch `feat/veyra-vault-product-foundation`; CI and compile verification are pending until the commit is pushed and its workflow runs complete. No physical-device certification is claimed.

## Objective

Remove synchronous virtualization Engine work from Add App and Duplicate Clone UI callbacks, preserve token-bound Clone ID reservations, and serialize Engine operations which can otherwise race one another.

## Architecture

### 1. Process-wide Engine operation queue

Added `EngineOperationQueue`, backed by one process-wide `Executors.newSingleThreadExecutor` worker.

- Synchronous Engine calls submitted through the queue run off the UI thread.
- Result callbacks are posted to the Android main thread.
- The queue is shared by Clone creation, Clone launch orchestration, location-hook synchronization, pending-reservation diagnostics, GMS state operations, Clone stop/clear requests, and single/batch uninstall.
- The executor is application-process scoped and must not be shut down by an Activity or repository.
- This is serialization within a process. It does not create a cross-process mutex for the Engine's separate virtual host processes.

### 2. Application-scoped Clone provision coordinator

Added `AsyncCloneProvisionRepository`, which owns the complete Add App / Duplicate Clone transaction using the application Context:

1. Run read-only Native ABI preflight.
2. Reject denied or unknown package metadata without reserving an ID.
3. Persistently reserve a package-scoped virtual user ID.
4. Submit Engine installation to `EngineOperationQueue`; the Engine wrapper revalidates the APK fingerprint immediately before reflection.
5. On confirmed install success, atomically commit the Clone entry and consume its exact reservation token.
6. On failed install, release the reservation only when the Engine explicitly reports `ABSENT`.
7. On registry commit failure, attempt Engine uninstall on the same shared queue and release the reservation only when uninstall confirms absence.
8. Unknown Engine state, executor rejection, cleanup failure, or persistence failure leaves the reservation blocked for the existing pending-reservation recovery screen.

The coordinator retains only application-scoped Context and does not hold an Activity reference. Closing Add App or MainActivity does not cancel an already-reserved transaction. UI callbacks are used only to display completion.

### 3. UI and existing Engine operations

- `AddAppActivity` delegates single and batch clone creation to the provision coordinator.
- `MainActivity` Duplicate Clone uses the same coordinator; the two creation paths no longer duplicate transaction code.
- Dashboard GMS queries/toggles, Clone stop/clear requests, and single/batch uninstall are submitted to the shared Engine queue.
- A Clone Registry row is still removed only after `Engine.uninstallClone` positively confirms the virtual package is absent.
- Launch and location-hook repositories no longer create separate Engine worker executors; they use the shared queue.
- Pending reservation diagnostics use the shared queue for Engine state reads and no longer own/shut down a separate executor.

## Tests

Added `scripts/test_async_clone_provision_contract.py` and updated the following existing source-contract tests:

- `test_add_app_dashboard_async_persistence_contract.py`
- `test_main_activity_clone_mutations_async_contract.py`
- `test_async_clone_launch_contract.py`
- `test_main_activity_async_spaces_contract.py`
- `test_clone_id_reservation_contract.py`
- `test_engine_contract.py`

The new contract checks the one-worker queue, preflight → reservation → install → atomic commit ordering, explicit-ABSENT-only reservation release, rollback confirmation, absence of direct Engine installation in Activity code, and shared-queue use for the Engine operations moved in this stage.

## Data safety and recovery boundaries

- No Clone package data, app-private data, account, credential, or Session data is cleared or reset by the provisioning coordinator.
- An Engine install that fails or returns an unknown state does not silently free its ID reservation.
- A failed registry commit triggers an uninstall attempt; if uninstall is not positively confirmed, the reservation remains blocked and is visible to pending-reservation diagnostics.
- If the application process dies after reserving an ID, the durable reservation remains. The current recovery screen still requires a fresh Engine state check and explicit user confirmation before release.
- Room remains inactive and opt-in; CloneStore remains the active registry.

## Validation limits

- Source-contract tests are not a substitute for Gradle compilation or Android instrumentation.
- No CI result for this Stage 8.23 change is claimed until the new commit's Push and PR runs are inspected.
- Physical-device validation remains outstanding, including the Huawei DUB-LX1 / API 27 reference device and representative ARMv7/ARM64 devices.
- Engine calls originating from separate virtual host processes remain separate process contexts; this queue does not claim cross-process mutual exclusion.

## Repository invariants

- Work only on `feat/veyra-vault-product-foundation`.
- PR #4 remains Open and Draft; do not merge.
- Do not modify `main` directly.
- Preserve existing Clone data and account/Session state.


## 2026-12-03 — queued uninstall helper call-graph contract

### Observed failure
Push CI run 47157885978 passed the safe CloneStore mutation contract, then scripts/test_async_clone_provision_contract.py failed because its lexical scan required Engine.uninstallClone() to appear textually between EngineOperationQueue.submit() and the submit callback close in MainActivity.

### Current call graph
- MainActivity.executeCloneUninstall(item) submits requestExactCloneUninstall(item) to EngineOperationQueue.
- MainActivity.runBatchUninstall(...) submits requestExactCloneUninstall(entry) to the same EngineOperationQueue for each selected exact Clone.
- The private requestExactCloneUninstall helper persists CloneStore.requestCloneCleanup for the exact packageName + userId before querying Engine.getCloneInstallState for that same identity.
- UNKNOWN returns without uninstall; ABSENT is idempotently accepted without a duplicate uninstall; otherwise Engine.uninstallClone is invoked from the helper.
- The helper has no other call sites. Both call sites invoke it from the serialized queue worker. The Engine uninstall call is therefore transitively queued even though it is not lexically nested inside either lambda.
- MainActivity no longer calls Engine.isCloneConfirmedAbsent directly. AsyncCloneRepository.resumeCloneCleanup performs the independent Engine absence and managed-data-root verification outside CloneStore.class before resuming the journaled cleanup (see Stage 8.70 and Stage 8.94).

### Bounded contract correction
- Replace the purely lexical queue scan for Engine.uninstallClone with an explicit call-graph check:
  1. Engine.uninstallClone occurs only once, inside requestExactCloneUninstall.
  2. Engine.getCloneInstallState is also inside that exact helper.
  3. The helper validates the durable cleanup intent, exact identity and UNKNOWN/ABSENT outcomes before uninstall.
  4. The only two helper call sites are executeCloneUninstall and runBatchUninstall, and each invokes the helper inside EngineOperationQueue.submit.
- Do not require a direct MainActivity Engine.isCloneConfirmedAbsent call; assert it is absent from MainActivity and that accepted uninstall outcomes proceed to repository.resumeCloneCleanup, whose independent verifier is separately tested by Stage 8.94.
- Continue the existing lexical queue check for direct Engine.stopClone, Engine.clearCloneData, Engine.isGmsInstalled and Engine.setGmsEnabled calls that remain inside queue lambdas.
- Keep the process-wide single-thread executor, provisioning preflight/reservation/install/commit ordering, fail-closed rollback and all data-preservation requirements unchanged.
- Do not move Engine calls back into dialog/Activity callbacks or weaken the shared queue.

### Acceptance and safety
- Read back this amendment before editing scripts/test_async_clone_provision_contract.py.
- Read back the contract and confirm all uninstall helper call sites are queued, direct-call operations remain lexically queued, and Stage 8.94 independently verifies cleanup.
- Run the async provisioning source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — MainActivity Clone mutation contract follows resource-backed actions and journal cleanup

### Observed failure
Push CI run 47164384156 passed through Stage 8.24, Location, Global/Clone environment, Spaces persistence and the Spaces destructive-dialog polish contract, then step 65 failed in scripts/test_main_activity_clone_mutations_async_contract.py.

### Current source behavior
- The Clone Options sheet now creates Duplicate using the resource-backed action makeSheetActionBtn(item, R.drawable.ic_vv_action_duplicate, getString(R.string.duplicate), ...). The old text/emoji selector makeSheetActionBtn("⊞+") is no longer present.
- The Duplicate action still delegates to duplicateCloneWithPreflight(item), which delegates to the application-scoped provisionRepository.createClone(item.packageName, item.displayName, fa, ...). It does not call Engine.installPackageAsUser or uninstall directly.
- Rename and per-Clone device-profile metadata edits remain commit-aware through repository.upsertClone; the in-memory values are restored on persistence failure. Profile edits do not trigger immediate Engine hook synchronization.
- confirmUninstallClone is only a confirmation boundary and delegates to executeCloneUninstall(item).
- Single uninstall submits requestExactCloneUninstall(item) to EngineOperationQueue and, only for accepted UNINSTALLED/ALREADY_ABSENT outcomes, resumes repository.resumeCloneCleanup for the exact packageName + userId. Failure/UNKNOWN outcomes retain the record and reserved ID.
- Batch selection reads the registry through repository.loadClones, then runBatchUninstall processes selected rows sequentially through the same Engine queue/helper and resumes journal cleanup per exact package/user.
- requestExactCloneUninstall is the only MainActivity call site for Engine.uninstallClone. It persists exact cleanup intent first, rejects UNKNOWN, handles ABSENT idempotently and otherwise dispatches only the exact identity.
- MainActivity no longer calls Engine.isCloneConfirmedAbsent or the legacy repository.removeClone path directly; the repository resume operation independently verifies Engine absence/data-root absence before retirement.

### Bounded test-contract correction
- Replace the old Duplicate selector based on the visible text symbol with the current resource-backed drawable action call; continue to assert its listener delegates to duplicateCloneWithPreflight(item).
- Keep provisioning coordinator, native ABI preflight/reservation/install/commit ordering, and absence of direct Activity Engine install/uninstall calls in the creation path.
- Keep commit-aware rename and per-Clone device identity upsert/revert assertions unchanged.
- Replace direct single-uninstall assertions in confirmUninstallClone with a confirmation-boundary assertion; test executeCloneUninstall and requestExactCloneUninstall separately for queue, exact cleanup intent, UNKNOWN/ABSENT gates, exact Engine call and exact resumeCloneCleanup ordering.
- Replace batch direct Engine and legacy removeClone assertions with the current runBatchUninstall queue/helper/resume sequence while retaining selected-only processing, per-outcome counters, and refresh after completion.
- Keep lexical queue checks for direct Engine.stopClone, Engine.clearCloneData, Engine.isGmsInstalled and Engine.setGmsEnabled calls. Do not treat the helper's exact Engine.uninstallClone call as lexically nested inside a queue lambda; prove both callers are queue workers instead.
- Assert MainActivity does not call Engine.isCloneConfirmedAbsent or repository.removeClone directly.
- Do not change production MainActivity, the action-sheet visuals, profile persistence, CloneStore, Engine, or data behavior.

### Acceptance and safety
- Read back this amendment before editing scripts/test_main_activity_clone_mutations_async_contract.py.
- Read back the contract and confirm resource-backed Duplicate, application-scoped provisioning, commit-aware rename/profile edits, and single/batch journal-driven uninstall all remain protected.
- Run the MainActivity clone mutation contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — confirmation dialog and queued execution method boundaries

### Observed follow-up failure
Push CI run 47165084316 reached the updated MainActivity Clone mutation contract and failed at the assertion that confirmUninstallClone must not contain EngineOperationQueue.submit.

### Exact source/test boundary mismatch
- Production MainActivity order is confirmUninstallClone -> executeCloneUninstall -> confirmBatchUninstall.
- The test extracted a text slice from confirmUninstallClone up to confirmBatchUninstall, unintentionally including the entire executeCloneUninstall method located between those declarations.
- Consequently the dialog-only slice contained EngineOperationQueue.submit even though the confirmUninstallClone method itself only configures the warning and delegates the positive button to executeCloneUninstall(item).
- This is a source-contract method-boundary bug, not an unwanted queue call in the confirmation method.

### Bounded test correction
- End the confirmUninstallClone source slice at the next method declaration, executeCloneUninstall.
- Extract executeCloneUninstall separately, ending at confirmBatchUninstall.
- Keep the confirmation assertion limited to exact target, Cancel/Uninstall buttons, and the executeCloneUninstall(item) delegate; assert no Engine, repository cleanup, or queue call is performed inside the dialog method.
- Keep the separate executeCloneUninstall assertions for EngineOperationQueue, exact helper, UNKNOWN/FAILED handling, and exact resumeCloneCleanup.
- Keep requestExactCloneUninstall and runBatchUninstall independently extracted and all their exact identity/order assertions unchanged.
- Do not change production MainActivity or move queue work.

### Acceptance
The source contract proves the confirmation boundary is UI-only while execution is separately queued. Rename/profile commit-aware updates, resource-backed Duplicate and exact single/batch cleanup journal behavior remain covered. PR #4 remains open and Draft; main unchanged.


## 2026-12-03 — batch selection dialog source boundary

### Observed follow-up failure
After the single-uninstall dialog/execution method slices were separated, Push CI run 47165642177 advanced to the batch mutation assertions and raised ValueError because the contract still tried to end showBatchUninstallDialog at a removed private Drawable loadAppIcon declaration.

### Current source structure
- showBatchUninstallDialog is the selection/confirmation boundary. It loads Clone rows through the repository, builds the selected labels, and its positive action calls confirmBatchUninstall.
- runBatchUninstall is a separate method immediately after the selection/confirmation method and owns sequential Engine queue/helper/resume work.
- requestExactCloneUninstall and the remaining Clone action methods follow the batch runner. MainActivity no longer owns the old loadAppIcon method because icon loading was delegated to AppIconLoader.

### Bounded test correction
- End the showBatchUninstallDialog source slice at the declaration of private void runBatchUninstall(, not at the removed loadAppIcon helper.
- Keep the separate runBatchUninstall slice ending at requestExactCloneUninstall and preserve all current selected-only, queue/helper/resume ordering assertions.
- Keep the resource-backed Duplicate selector and its transaction coordinator assertions unchanged.
- Do not restore loadAppIcon or modify production MainActivity/AppIconLoader.

### Acceptance
The mutation contract independently verifies the batch selection dialog and the sequential batch runner using actual current method boundaries. PR #4 remains open and Draft; main unchanged.


## 2026-12-03 — batch selection assertions stay separate from runner outcome assertions

### Source/test scope clarification
The Clone mutation source contract now extracts showBatchUninstallDialog only up to the following runBatchUninstall declaration. Therefore selection-only assertions (repository.loadClones, selected labels, and starting the runner after non-empty selection) belong to the dialog slice. The five outcome counters, partial Engine/profile failure categories, sequential selected-only cursor and final refresh belong to the separate runBatchUninstall slice.

### Bounded test correction
- Assert the dialog passes only after a non-empty selection and starts runBatchUninstall with the five-element counter vector.
- Assert in the runner slice that the summary retains the profile/registry cleanup category, Engine failure counter increments, and refreshSpaces runs on terminal completion.
- Keep the separate helper invocation and exact journal resume ordering assertions unchanged.
- Do not move runner logic back into the selection dialog or change production behavior.

### Acceptance
The source contract assigns each assertion to the method that actually owns the behavior. PR #4 remains open and Draft; main unchanged.
