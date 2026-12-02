# Stage 8.67 — Cleanup Preparation Fixture and Recovery Test Contract

Date: 2026-12-02

## Status

This stage corrects the Stage 8.66 preparation-coverage conclusion and defines the deterministic test contract for the effective cleanup transformation. It is a source audit and test design only. No test fixture was created or executed in this stage.

Pinned Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

VeyraVault preparation source inspected: `scripts/prepare_workspace.py` at branch head before this stage.

## Stage 8.66 correction

The Stage 8.66 statement that the preparation pipeline does not patch the full-package uninstall loop was incorrect and is withdrawn.

The exact transformation `harden_clone_cleanup_semantics(workspace)` includes marker `VEYRAVAULT_KEEP_ALL_CLONE_METADATA_ON_BULK_CLEANUP_FAILURE`. Its source regex matches the full-package `BPackageManagerService.uninstallPackage(String)` loop in the pinned Engine:

- calls `uninstallPackageAsUser(ps, true, userId)`;
- on negative result, the pristine source executes `continue`;
- after the loop, pristine source removes package settings and components.

The transformation replaces that branch with a non-zero check and early `return`, preventing the subsequent package metadata/component removal when any per-user cleanup fails.

The preparation `main()` calls `harden_clone_cleanup_semantics(WORKSPACE)` before Gradle compilation. Thus this transformation is part of the effective build preparation path.

The Stage 8.66 document now contains an explicit correction section.

## Effective behavior boundary

### Confirmed by source inspection
- The pristine pinned Engine full-package loop continues after a failed per-user cleanup and eventually reaches package metadata/component removal.
- The VeyraVault preparation transformation targets that exact loop and changes failure handling to return before final package metadata/component removal.
- The per-user uninstall branch has its own fail-closed early-return transformation.
- The batch/full-package loop transformation is distinct from the per-user branch and must be tested separately.
- The RemoveUser and RemoveApp executor transformations verify residual paths; RemoveUser precedes RemoveApp in the prepared executor order.

### Not yet verified
- The transformation succeeds on a disposable copy of the exact pinned source.
- The prepared Java source compiles.
- The full-package failure path was exercised with injected executor failures.
- Crash/restart recovery is durable or idempotent.
- No physical-device behavior is claimed.

## Fixture test contract

Create a disposable source fixture by copying only the exact pinned Engine files required by `harden_clone_cleanup_semantics`. Never use the production workspace or a live user's app data.

### A. Source preconditions
1. Confirm the fixture source commit matches the pinned Engine hash.
2. Confirm all expected source fragments occur exactly once.
3. Confirm no VeyraVault patch markers already exist in the pristine fixture.
4. Fail closed if any regex target is absent or ambiguous.
5. Keep a before/after diff for each transformed file.

### B. Full-package uninstall transformation
1. Run `harden_clone_cleanup_semantics(fixture)`.
2. Assert marker `VEYRAVAULT_KEEP_ALL_CLONE_METADATA_ON_BULK_CLEANUP_FAILURE` occurs exactly once in BPackageManagerService.
3. Assert the replacement checks `cleanupResult != 0`.
4. Assert the failure branch returns before `mSettings.removePackage(packageName)`.
5. Assert it returns before `mComponentResolver.removeAllComponents(ps.pkg)`.
6. Assert the successful all-users path still reaches both finalization operations.
7. Assert the old `if (i < 0) { continue; }` pattern is absent from that target method.
8. Simulate two users in a behavioral harness: user 1 success/user 2 failure must prevent final package commit; all success must allow commit.
9. Verify a failure on the first user also prevents final package commit.
10. Verify the operation does not falsely report a completed full uninstall.

### C. Per-user uninstall transformation
1. Assert marker `VEYRAVAULT_KEEP_CLONE_INSTALLED_ON_UNINSTALL_CLEANUP_FAILURE` occurs exactly once.
2. Assert non-zero cleanup result returns before `mSettings.removePackage` for last-user uninstall.
3. Assert non-zero cleanup result returns before `ps.removeUser(userId)` for non-final-user uninstall.
4. Assert successful cleanup preserves the original intended finalization path.
5. Verify removing one virtual user never removes another user's installed state.

### D. Executor safety and order
1. Assert RemoveUser executes before RemoveApp when `removeApp` is true.
2. Assert all four user-data targets are checked beneath their expected roots.
3. Assert symlinked root, package/user ancestor, and final directory are rejected.
4. Assert filesystem inspection exceptions fail closed.
5. Assert each delete is followed by a residual-existence check.
6. Assert RemoveApp checks the app directory after deletion.
7. Assert no executor reports success while a target directory remains.

### E. Preparation determinism and idempotence
1. Run transformation once and capture output.
2. Run transformation a second time on the same fixture.
3. Expected behavior must be explicit: either idempotent no-op with markers validated, or a clear safe failure. It must not duplicate imports, methods, markers, or helpers.
4. Run on a deliberately drifted source fixture and require a clear failure before any partial writes.
5. Verify all source fragments are transformed in memory before the first file write, preserving the current all-fragments-verified-before-write design.
6. Confirm the main preparation sequence invokes this transformation before Gradle compilation.

## Crash and partial-progress recovery contract

The fail-closed early return preserves package metadata on a reported cleanup failure, but it does not persist which earlier user cleanup steps succeeded.

A separate durable journal is still required before claiming crash recovery.

Minimum package-level journal fields:
- schemaVersion
- packageName
- packageGeneration
- operationToken
- operationType = FULL_UNINSTALL
- immutable targetUserIds
- per-user step state and result
- package binary removal state
- package metadata commit state
- monotonically increasing sequence
- timestamps for diagnostics only

Minimum per-user state vocabulary:
- PENDING
- DATA_REMOVAL_STARTED
- DATA_REMOVED
- APP_BINARY_REMOVAL_STARTED
- APP_BINARY_REMOVED
- RECOVERY_REQUIRED
- COMMITTED

Recovery requirements:
- Persist intent before destructive work.
- Persist completion after each idempotent step.
- A failed journal write before deletion aborts before deletion.
- A failed journal write after deletion leaves the operation blocked for reconciliation.
- A stale operation token cannot affect a newer package generation.
- Retry must verify filesystem ownership/path safety before treating absence as completed.
- Do not release/recycle appId while package identity or cleanup state is uncertain.
- Do not invalidate package generation until all required users and package-level cleanup commit.

This journal is design-only and must not be added to CloneStore or existing UID settings without a separate schema and migration review.

## Negative tests that must fail the build

- Full-package cleanup failure still reaches package metadata/component removal.
- Per-user cleanup failure removes that user's installed state.
- Any failure path continues to the next user as if cleanup succeeded.
- RemoveApp runs before RemoveUser for full package removal.
- A symlink or path outside the expected root is accepted.
- Preparation silently succeeds after source regex drift.
- Running preparation twice duplicates patches.
- AppId reservation is pruned before package publication without a pending reservation protocol.
- A stale recovery token mutates a newer package generation.
- A single-user removal invalidates other virtual users.

## Implementation gate

NOT PASSED.

Stage 8.67 does not authorize runtime changes. Before implementing:
- add and execute the disposable fixture tests above;
- verify prepared-source diff against the pinned source;
- compile the prepared Engine;
- implement and test durable recovery semantics separately;
- revalidate package/Process Manager lock ordering;
- run Android ARM/device fault-injection tests;
- verify compatibility with existing package settings, sharedUserId and multi-user installs.

## Validation boundary

- Read-only GitHub source inspection and correction of the prior audit statement.
- No test fixture creation or execution.
- No Build, CI, APK, emulator or physical-device execution.
- No Engine source, runtime, preparation-script, CloneStore, workflow or migration change.
- No app-private, account, credential, token or session data access.
- No deletion or cleanup.
- PR #4 remains open and Draft; `main` is unchanged.

Status: `STAGE_8_66_COVERAGE_CONCLUSION_CORRECTED`; `FULL_PACKAGE_UNINSTALL_FAIL_CLOSED_TRANSFORMATION_PRESENT_IN_PREPARATION_SOURCE`; `FIXTURE_TESTS_DESIGNED_NOT_EXECUTED`; `DURABLE_PROGRESS_JOURNAL_ABSENT`; `IMPLEMENTATION_GATE_NOT_PASSED`.
