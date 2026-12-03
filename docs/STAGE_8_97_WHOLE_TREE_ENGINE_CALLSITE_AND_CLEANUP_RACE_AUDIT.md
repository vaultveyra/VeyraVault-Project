# Stage 8.97 — Whole-tree Engine call-site and cleanup race audit

## Objective
Complete a whole-tree source inventory of every Java source under app/src/main/java and classify every direct Engine interaction that can affect Clone, Space, account, profile, location, launch, installation, or runtime state. Then inspect queue serialization, process-death boundaries, exported entry points, and recovery semantics.

## Required audit
- Enumerate every direct Engine method invocation and every Engine API wrapper use across the complete app Java tree; classify as read-only, package+user Clone mutation, Space/user-scoped mutation, provisioning rollback, diagnostics, or unrelated.
- For every Clone-scoped Engine mutation, prove that it is submitted through EngineOperationQueue and checks exact packageName + userId operational state inside the queued task immediately before Engine IPC.
- Provisioning rollback is a separate reserved-identity case: before its queued Engine uninstall, revalidate the exact reservation token and confirm that the identity is not committed in the Clone registry, not retired, and not present in the cleanup journal. If the reservation was released/consumed or state is ambiguous, do not uninstall; preserve state for manual recovery.
- For Space/user-scoped operations (for example GMS), explicitly preserve their Space scope; do not broaden them into package cleanup or whole-user deletion.
- Inspect all direct Engine read paths that may run during cleanup. Reads must not authorize later mutations without revalidation inside the queued mutation.
- Inspect every external/implicit intent, receiver, exported activity/provider/service, shortcut, notification/deep-link entry point, and stale UI callback that can trigger Clone actions.
- Audit all CloneStore cleanup journal stages for process death/restart. Only REGISTRY_RETIRED may auto-complete under the existing strict startup recovery; REQUESTED and intermediate stages must remain durable and must not auto-advance without independent Engine ABSENT and exact managed-root absence proof.
- Audit lock order and deadlock risks: CloneStore -> profile stores; never hold CloneStore.class across Engine/Binder IPC; Engine queue task must not wait on work that needs the same queue.
- Add targeted tests/source-contract checks for any confirmed bypass or ambiguity. Do not invent runtime guarantees from static inspection.

## Acceptance
- Whole-tree Java file count and scanned file inventory are recorded.
- Every direct Engine invocation is listed/classified; all package-scoped mutators are guarded or explicitly documented as an unresolved defect.
- No broad user-ID cleanup; exact packageName + userId isolation preserved.
- Any changes are small, source-backed, and accompanied by tests and docs.
- Stage status distinguishes audited source from tests actually executed. No build/test/CI/APK/device success claim without execution evidence.

## Constraints
- Do not access or delete real Clone, account, session, credential, or user profile data.
- Do not modify main, merge PR #4, or change its Draft/open state.
- Preserve AIDL/API compatibility, cleanup journal schema/stages, and existing behavior unrelated to verified defects.
- If the full inventory cannot be completed, document exact remaining files/categories rather than claiming completion.

## Initial status
SPEC_RECORDED; WHOLE_TREE_SCAN_NOT_STARTED; NO_RUNTIME_VALIDATION.

## Whole-tree source inventory result

- Enumerated and fetched all **88** Java source files under `app/src/main/java`.
- Direct `Engine.method(...)` invocations were found in 9 source files, covering 23 distinct Engine methods:
  - `VaultApp`: Engine process initialization and lifecycle callback registration/diagnostics.
  - `AsyncCloneLaunchRepository`: queued Clone launch through strict registry + operational guard.
  - `AsyncCloneProvisionRepository`: queued install and rollback; exact reservation guard added before both Engine calls.
  - `CompatibilityManager`: read-only Engine availability and package/user install-state diagnostics.
  - `GmsSupportManager`: read-only core lookup; GMS operations are virtual-user/Space scoped and are invoked by MainActivity through the shared FIFO.
  - `CloneIdentityDiagnosticsActivity`: queued, read-only numeric virtual-user and AccountManager ID inventories.
  - `DashboardActivity`: queued, read-only Engine availability/lifecycle diagnostic.
  - `MainActivity`: queued GMS state/change (Space-scoped), exact Clone Stop, cleanup uninstall, and clear-data.
  - `PendingReservationsActivity`: queued, read-only package/user install-state inspection.
- Additional queue-only wrappers with no direct Engine method syntax include `AsyncLocationHookRepository` and `ShortcutHelper`; both delegate to guarded exact-identity operations.
- Manifest inspection: MainActivity and launcher aliases are exported; MainActivity's external shortcut entry requires both package and virtual-user extras and delegates authorization to the strict launch repository. Internal settings/diagnostic activities and ProfileRuntimeProvider are not exported. The DeviceAdmin receiver is protected by Android's `BIND_DEVICE_ADMIN` permission and is not a Clone mutation entry point. No notification/deep-link receiver or exported service was found in the manifest.

## Confirmed race found and closed: provisioning reservation release vs queued install

The whole-tree pass found a concurrency boundary not covered by the earlier Clone cleanup journal audit. A pending reservation can be manually released after a fresh Engine ABSENT check. Previously the release was handed to the persistence worker asynchronously while the Engine FIFO task returned. A queued install could therefore race that release: it might observe the reservation before release, start installation, and then lose its reservation before registry commit.

The fix makes the reservation itself an authorization token for both install and rollback:
- `CloneStore.requirePendingReservationForEngineOperation` verifies the exact token + packageName + userId is still pending, and that no matching Clone row, retired tombstone or cleanup journal owns the identity.
- `AsyncCloneProvisionRepository` performs this check inside the Engine FIFO immediately before both `Engine.installPackageAsUser` and rollback `Engine.uninstallClone`.
- `PendingReservationsActivity` now performs the synchronous durable reservation release inside the same Engine FIFO task immediately after the fresh Engine ABSENT/data-root check. The next queued install cannot begin between the absence check and token release.
- The check is fail-closed. If the reservation was released/consumed, the registry conflicts, or journal/tombstone state is corrupt/ambiguous, no rollback uninstall is dispatched. Sibling package/user reservations remain unaffected.
- Instrumentation `provisioningEngineMutationRequiresExactUnconsumedReservation` verifies a released token cannot authorize an Engine operation, a committed Clone cannot be uninstalled by stale rollback, and same-package/different-user plus different-package/same-user reservations remain valid.

## Process-death and cleanup-stage audit

| Durable stage | Restart behavior |
|---|---|
| `REQUESTED` | Remains pending and blocks exact Clone operations. Manual retry must independently prove Engine ABSENT and exact managed data-root absence before advancing. |
| `ENGINE_ABSENCE_CONFIRMED` | Rechecks Engine absence on every resume; typed profile removal is retried idempotently if the process died before the next stage commit. |
| `TYPED_PROFILE_REMOVED` | Rechecks absence; legacy profile removal is retried idempotently. |
| `LEGACY_PROFILE_REMOVED` | Rechecks absence; exact runtime status removal is retried idempotently. |
| `RUNTIME_STATUS_REMOVED` | Rechecks absence; exact registry row, tombstone and `REGISTRY_RETIRED` journal transition are committed atomically. |
| `REGISTRY_RETIRED` | Startup recovery may only complete the non-destructive transition to `COMPLETE`, after exact row absence and tombstone rechecks. |
| `COMPLETE` | Terminal record; not rendered as an active pending cleanup. |

- No startup code automatically advances `REQUESTED` or any intermediate destructive stage.
- Engine/Binder IPC is not performed while holding `CloneStore.class`. Profile lock order remains CloneStore → typed/legacy profile stores.
- The Engine FIFO is process-local, single-threaded and non-preemptive. It serializes queued operations in the host process but does not cancel an Engine call already executing and is not a cross-process mutex.
- Diagnostics that query Engine state are read-only and are queued. Their results are not used as authorization for a later mutation; every mutation revalidates its own exact identity/token inside its queued task.

## Tests and verification boundary

- Added `scripts/test_stage_8_97_engine_callsite_inventory.py`: whole-tree file count, exact direct Engine call-site allowlist, package-scoped mutation guards, reservation token guard, Space-level GMS scope, and restricted startup recovery.
- Updated Stage 8.96 source-contract script for the new reservation guard and FIFO release.
- Added instrumentation `provisioningEngineMutationRequiresExactUnconsumedReservation`.
- Wired Stage 8.97 inventory script into `.github/workflows/build-and-audit.yml`.
- GitHub readback/source inspection is the only validation performed here. The Python scripts and instrumentation tests have not been executed; no Java compile, Gradle build, CI run, APK, emulator or physical-device validation is claimed.
- No real Clone, profile, account, credential, or session data was accessed or deleted.
- `main` remains unchanged; PR #4 remains open, Draft and unmerged.


## 2026-12-03 — post-inventory Java source addition accounted for

### Observed failure
Push CI run 47154605671 passed Stage 8.96 after its whitespace-tolerant rollback-guard assertion correction, then Stage 8.97 failed at the initial inventory-count assertion: the script expected 88 Java files but the current app source tree contained 89. This is an inventory baseline mismatch; it does not by itself indicate a new Engine call site.

### Additional source identified
- The source-tree comparison from the Stage 8.97 inventory checkpoint to the current feature head identifies the added file app/src/main/java/com/veyravault/space/core/ProfileRuntimeBindingRegistry.java.
- Current source readback confirms that this class owns process-local Worker PID / exact package-user / process-name / binding-token associations and the latest-per-Clone status pointer.
- A direct scan of the complete file finds no Engine.<method>(...) invocation and no Engine token. It does not add a direct Engine call site to the existing nine-file / 23-method allowlist.
- The current app/src/main/java tree contains 89 Java files. The audit must continue scanning every file; the new class must not be excluded to preserve the old count.

### Bounded test-contract correction
- Change the whole-tree inventory count from 88 to 89.
- Add an explicit assertion that com/veyravault/space/core/ProfileRuntimeBindingRegistry.java is included in the scanned sources map and is absent from direct Engine calls.
- Retain the exact 9-file / 23-method direct Engine allowlist and every existing Clone FIFO, exact-reservation, Space-GMS-scope, and cleanup-recovery assertion.
- Do not change production Java code, remove the new source file from the scan, widen the Engine allowlist, or weaken any cleanup guard.

### Acceptance and safety
- Read back the amended specification before changing the test.
- Read back the updated test and verify the 89-file count plus explicit no-direct-Engine-call assertion.
- Run the Stage 8.97 contract and full push workflow; report every later failure separately rather than marking skipped checks as passed.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, or Engine runtime state may be accessed or changed by this correction.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — Stage 8.97 rollback guard line-wrap assertion

### Source/test comparison
- Current AsyncCloneProvisionRepository source contains two exact reservation guard calls.
- The install guard is single-line and the existing install assertion is correct.
- The rollback guard passes the same appContext and reservation arguments across multiple source lines before Engine.uninstallClone.
- The Stage 8.97 rollback assertion currently searches for the one-line spelling, so it remains a stale source-format expectation even after the 89-file inventory correction.

### Bounded correction
- Keep the install assertion unchanged.
- Change only the rollback-task assertion to a whitespace-tolerant regular expression matching the exact method name and the exact appContext, reservation arguments.
- Retain the ordering check that the reservation guard occurs before Engine.uninstallClone.
- Do not change AsyncCloneProvisionRepository, reservation validation, CloneStore, Engine FIFO ordering, or the direct Engine allowlist.

### Acceptance
- Read back this amendment before editing the source-contract script.
- Read back the corrected test and confirm the install assertion remains exact, rollback matching accepts line breaks, and rollback guard ordering remains asserted.
- Run the Stage 8.97 contract in the feature-branch push workflow.
