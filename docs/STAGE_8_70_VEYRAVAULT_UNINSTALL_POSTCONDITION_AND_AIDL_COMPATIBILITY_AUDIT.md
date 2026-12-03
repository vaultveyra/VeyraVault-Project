# Stage 8.70 — VeyraVault Uninstall Postcondition and AIDL Compatibility Audit

Date: 2026-12-02

## 1. Scope and source identity

Audited VeyraVault branch `feat/veyra-vault-product-foundation` at commit `f06926d34f81c4f1ca5d3fffced68b9f13460fcf` and the immutable Engine source `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`.

The VeyraVault repository does not track the Engine's `Bcore` source or its AIDL file as ordinary app source. `scripts/prepare_workspace.py` pins and checks out the Engine at the immutable commit, applies verified transformations to an ephemeral build workspace, then builds the app with that Engine library. Therefore AIDL/Engine source changes belong in the build-preparation integration and must not be confused with ordinary app-module source changes.

## 2. Important correction to Stage 8.69

The upstream Engine repository contains its own sample UI class `app/.../AppsRepository.kt`. That sample method calls the void uninstall API and then unconditionally updates its sort list and posts success.

VeyraVault does **not** use that upstream sample UI path. Its actual app flow is:
- `MainActivity.confirmUninstallClone`
- `EngineOperationQueue.submit`
- `Engine.uninstallClone(packageName, userId)`
- `AsyncCloneRepository.removeClone(..., engineAbsenceConfirmed=true)`

The Stage 8.69 finding about the upstream sample UI is valid only for that sample app. It is not evidence that VeyraVault itself currently displays false uninstall success. Stage 8.69 was amended to withdraw that overbroad implication.

## 3. VeyraVault's actual postcondition guard

`Engine.uninstallClone` invokes the per-user Engine API by reflection, but does not equate a normal reflection return with success. It requires both:

1. `queryInstalledAsUser(packageName, userId)` to return the explicit Boolean `false`; null, exception, missing service or any indeterminate result is not accepted.
2. `areCloneDataDirectoriesAbsent(packageName, userId)` to confirm all managed per-user roots absent:
   - internal data directory;
   - Device-Encrypted data directory;
   - external Android/data directory;
   - external Android/obb directory.

The directory check requires readable expected roots, canonical containment, and rejects symlinked roots, target directories and ancestors. Filesystem inspection failures remain UNKNOWN, not ABSENT. The shared APK directory is intentionally excluded from the per-user absence check because another Clone user for the same package may still use the shared binary.

Thus the prepared Engine's silent early return on cleanup failure leaves package metadata installed and/or leaves one or more managed data directories present; the VeyraVault wrapper then returns false. If the Engine state or filesystem cannot be verified, it also returns false.

## 4. Single and batch UI behavior

### Single uninstall

`MainActivity.confirmUninstallClone`:
- runs through the serialized `EngineOperationQueue`;
- accepts an already-confirmed ABSENT state or requires `Engine.uninstallClone` to return true;
- on exception, false, or unknown result, displays an Engine-unconfirmed failure and returns before calling `repository.removeClone`;
- therefore preserves the Clone registry row on Engine failure/unknown state.

Only after Engine absence is confirmed does the repository clean profile/readback data and release the Clone registry identity.

### Batch uninstall

`runBatchUninstall` processes selected Clone entries sequentially through the same Engine queue. A false/unknown result increments the Engine failure count and continues to the next selected Clone; it does not call `repository.removeClone` for that failed entry. Successful Engine absence is required before each registry cleanup transaction.

The batch summary distinguishes Engine failures from profile/registry cleanup failures. It does not report failed entries as removed.

### Registry cleanup

`AsyncCloneRepository.removeClone` rejects invalid identity or an unconfirmed Engine absence. Under the CloneStore class monitor it:
1. verifies the exact registry identity exists;
2. strictly reads pending reservations;
3. removes the typed Clone profile;
4. removes the legacy Clone override;
5. removes runtime readback status;
6. removes the CloneStore identity last.

If a profile/readback step fails, the registry identity is retained so the numeric user identity cannot be reused prematurely. Existing instrumentation source includes successful isolation and retry-after-partial-profile-cleanup scenarios; those tests were inspected, not executed in this stage.

## 5. AIDL decision

The pinned Engine AIDL declares both `uninstallPackageAsUser(String, int)` and `uninstallPackage(String)` as `void`. The fake-framework wrapper and `BlackBoxCore` forwarding methods are also void. This is ambiguous for generic Engine consumers, but VeyraVault's actual per-user app flow obtains a verified postcondition independently.

**Decision: do not change AIDL or Engine method signatures in Stage 8.70.** The current VeyraVault uninstall path already prevents a void early return from being treated as success, and no VeyraVault UI use of the Engine's full-package `uninstallPackage(String)` method was found. Batch UI deletion is implemented as sequential per-user operations, not the Engine full-package loop.

Changing a shared AIDL contract now would add compatibility risk without improving the currently audited VeyraVault path. In particular:
- changing an existing void method's return type changes the generated Binder contract and requires synchronized service, proxy, wrapper and caller updates;
- if a future typed API is needed, prefer additive, explicitly named result methods (for example `uninstallPackageAsUserWithResult`) appended after existing AIDL methods, retaining the old signatures for compatibility;
- migrate every internal caller in one coordinated change and test generated AIDL proxy/stub transport, service restart/unavailable cases, partial multi-user progress, and UI state;
- do not assume an unchecked exception is a substitute for an explicit result.

The additive-method idea is a future design option, not an implemented interface change or a claim of binary compatibility without tests.

## 6. Regression protection added

Added `scripts/test_stage_8_70_uninstall_outcome_contract.py` to assert:
- the Engine reflection call requires explicit Engine absence and all managed data roots absent;
- query/inspection errors remain fail-closed;
- single and batch UI flows reject false/unknown Engine outcomes before registry cleanup;
- repository cleanup requires confirmed absence and releases the registry last;
- Engine operations remain serialized.

Wired the contract test into `.github/workflows/build-and-audit.yml` after the existing Engine install/launch contract step.

## 7. Validation boundary

- Inspected VeyraVault `Engine.java`, `MainActivity.java`, `AsyncCloneRepository.java`, `EngineOperationQueue.java`, relevant instrumentation tests and existing cleanup contract tests.
- Inspected pinned Engine AIDL, service, fake-framework wrapper, `BlackBoxCore`, upstream sample `AppsRepository.kt`, and `prepare_workspace.py` pin/patch flow.
- Added a static contract test and wired it into CI; the new test has not yet been executed.
- No AIDL, Engine, runtime, APK, device, clone data, profile data, account, credential, token or session was changed or accessed.
- No Build, CI run, APK, emulator or physical-device execution is claimed.
- PR #4 remains open and Draft; `main` remains unchanged.

Status: `VEYRA_VAULT_FALSE_SUCCESS_CLAIM_WITHDRAWN`; `PER_USER_UNINSTALL_POSTCONDITION_VERIFIED_IN_SOURCE`; `REGISTRY_RELEASE_GATED_ON_CONFIRMED_ENGINE_ABSENCE`; `AIDL_CHANGE_DEFERRED_AS_UNNECESSARY_FOR_CURRENT_VEYRA_FLOW`; `STATIC_REGRESSION_TEST_ADDED_NOT_RUN`.


## 2026-12-03 — Journal-based uninstall caller migration

### Current implementation
The UI uninstall flow now records a durable exact-identity cleanup intent before Engine IPC and uses one shared helper for single and batch deletion:
- Single confirmation dispatches to `executeCloneUninstall`; batch uses `runBatchUninstall`.
- Both use `EngineOperationQueue` and `requestExactCloneUninstall`.
- The helper calls `CloneStore.requestCloneCleanup` for the exact `packageName + userId` identity before querying Engine.
- UNKNOWN stops without Engine uninstall or profile/registry cleanup.
- ABSENT returns an idempotent `ALREADY_ABSENT` outcome without a duplicate uninstall.
- Other states dispatch `Engine.uninstallClone` for the same exact identity.
- Only UNINSTALLED/ALREADY_ABSENT proceed to `AsyncCloneRepository.resumeCloneCleanup`. Engine failure, exception, null dispatch, or UNKNOWN retain the registry and cleanup journal.
- `Engine.uninstallClone` requires Engine metadata to explicitly report absence AND all managed data roots to be absent.
- `resumeCloneCleanup` independently confirms absence outside `CloneStore.class`, then removes typed profile, legacy Clone override and runtime readback status before final exact registry retirement.
- Deprecated `removeClone(..., engineAbsenceAcknowledged, ...)` is only a compatibility bridge: false is rejected; true is an acknowledgement, not proof, and delegates to the independently verified resume method.

### Regression contract correction
The original Stage 8.70 static test still expected direct Engine calls in `confirmUninstallClone` / `runBatchUninstall` and direct cleanup in `removeClone`. Those expectations predate the durable Stage 8.91/8.94 cleanup journal. Update the test to check the current UI → queue → exact helper → Engine outcome → independently verified cleanup resume chain. Keep checks for exact per-user Engine absence, managed-data absence, failure closed, ordered profile cleanup, and registry-last retirement. Do not move Engine calls back into dialog methods or restore the legacy direct cleanup body.

### Acceptance
- Stage 8.70 contract passes against current code.
- Stage 8.91/8.94 contracts remain independently wired and continue to validate durable intent, lock boundaries, journal stages, and exact Clone identity isolation.
- Failed/UNKNOWN outcomes do not resume profile cleanup or release registry identity.
- No production source, Engine/AIDL signature, real Clone data or account/session data changes.
- PR #4 remains open and Draft; `main` unchanged.


## 2026-12-03 — safe-mutation contract follows journal-driven uninstall callers

### Observed failure
In Push CI run 47157506383, the updated atomic CloneStore registry/tombstone assertions passed, then scripts/test_clone_store_safe_mutations.py failed because it still expected confirmUninstallClone itself to call Engine.uninstallClone and repository.removeClone.

### Current source behavior
- confirmUninstallClone is a confirmation/UI boundary only; on confirmation it calls executeCloneUninstall(item).
- executeCloneUninstall submits to EngineOperationQueue, invokes requestExactCloneUninstall(item), rejects unknown/failed/error outcomes, and only accepted UNINSTALLED/ALREADY_ABSENT outcomes proceed to repository.resumeCloneCleanup(packageName, userId).
- requestExactCloneUninstall first writes the durable cleanup intent for the exact packageName + userId. It then reads Engine.getCloneInstallState for that exact identity. UNKNOWN returns ENGINE_UNKNOWN without dispatching uninstall; ABSENT returns ALREADY_ABSENT without a duplicate uninstall; otherwise it calls Engine.uninstallClone for that exact package/user.
- AsyncCloneRepository.resumeCloneCleanup independently re-verifies Engine absence and all managed data-root absence outside CloneStore.class before performing exact profile/readback cleanup and final retirement.
- runBatchUninstall submits the same requestExactCloneUninstall helper for each selected Clone, then routes accepted outcomes through resumeCloneCleanup for that exact identity.
- Therefore direct Engine calls in confirmUninstallClone and direct repository.removeClone calls are stale assumptions; moving them back into the dialog method would bypass the current durable journal boundary.

### Bounded test-contract correction
- Keep the Engine.uninstallClone source postcondition assertions unchanged.
- Replace only the obsolete single-uninstall caller assertions with:
  1. confirmUninstallClone delegates to executeCloneUninstall(item) and performs no Engine or repository removal itself;
  2. executeCloneUninstall serializes through EngineOperationQueue, calls requestExactCloneUninstall(item), preserves UNKNOWN/FAILED/error outcomes, and calls resumeCloneCleanup only for accepted dispatch outcomes;
  3. requestExactCloneUninstall writes the exact cleanup intent before Engine state lookup, returns UNKNOWN without uninstall, treats confirmed ABSENT idempotently, and otherwise uninstalls only the exact packageName + userId;
  4. runBatchUninstall uses the same queue/helper/resume sequence for the selected exact entry.
- Keep the existing identity isolation, provisioning order, reservation, failure-closed, and Android instrumentation assertions unchanged.
- Do not restore direct Engine or legacy removeClone calls to Activity dialog methods. Do not modify production uninstall or cleanup logic.

### Acceptance and safety
- Read back this amendment before editing scripts/test_clone_store_safe_mutations.py.
- Read back the contract and confirm single and batch deletion preserve the exact journal -> Engine check -> independently verified resume chain.
- Run the safe-mutation contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
