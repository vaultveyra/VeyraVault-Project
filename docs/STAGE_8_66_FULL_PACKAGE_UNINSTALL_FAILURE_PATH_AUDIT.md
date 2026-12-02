# Stage 8.66 — Full-Package Uninstall Failure Path Audit

Date: 2026-12-02

## Status

Read-only audit of the exact pinned Engine implementation and VeyraVault's preparation transformation. No source, preparation script, data, or Clone record was changed.

Pinned Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

Files inspected:
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageManagerService.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageInstallerService.java`
- VeyraVault `scripts/prepare_workspace.py`, especially `harden_clone_cleanup_semantics(workspace)`.

## Finding — Full-package uninstall still commits package removal after per-user failures

The pristine pinned `BPackageManagerService.uninstallPackage(String packageName)` does the following under `mInstallLock` and `mPackages`:

1. Finds the package settings.
2. Kills package processes.
3. Iterates `ps.getUserIds()`.
4. Calls `BPackageInstallerService.uninstallPackageAsUser(ps, true, userId)` for each user.
5. If a user executor returns a negative result, it executes `continue` and proceeds to the next user.
6. After the loop, it unconditionally calls `mSettings.removePackage(packageName)` and `mComponentResolver.removeAllComponents(ps.pkg)`.

Thus, even if one or more user cleanup operations fail, the package-level in-memory identity and components are removed after the loop. This is directly confirmed in the pinned source.

## Preparation-pipeline coverage gap

The VeyraVault `harden_clone_cleanup_semantics(workspace)` transformation currently patches:
- the per-user `uninstallPackageAsUser` caller branch from empty negative-result handling to early return;
- the batch per-user cleanup caller branch from continue-on-failure to early return;
- executor path validation and post-delete verification;
- executor order to remove per-user data before package binary.

The transformation does not patch the separate full-package `uninstallPackage(String packageName)` loop described above. No marker or transformation was found that prevents the unconditional package map/component removal after one or more per-user executor failures.

This means the effective prepared workspace has improved per-user and batch fail-closed behavior, but the full-package uninstall route remains a distinct unresolved path.

## Failure sequence examples

### Example A — First user's data cleanup fails
- The per-user executor returns a failure.
- The full-package loop continues.
- Other users may be processed.
- After the loop, package settings and components are removed anyway.
- The failed user's filesystem state may remain, but the package identity has been removed from the package manager.

### Example B — One user's cleanup partially succeeds
- RemoveUserExecutor can delete earlier directories before a later directory fails.
- The executor returns failure.
- Full-package loop continues to another user.
- Package-level settings and components are still removed after the loop.
- There is no durable journal identifying which paths were deleted or which user needs recovery.

### Example C — Process interruption
- A host/Engine process interruption during the user loop has no dedicated durable full-uninstall progress record.
- On restart, the system cannot infer solely from the current package map whether every user cleanup step completed.
- The preparation patch does not add a full-package operation journal.

These are source-derived failure scenarios; no runtime fault injection was performed.

## Required behavior

A full-package uninstall must not remove package metadata/components or invalidate the package generation until every required per-user cleanup is confirmed complete.

Recommended control flow (design only):
1. Persist a package-level uninstall intent and immutable list of target user IDs/generation.
2. Run each per-user cleanup as an idempotent step, recording its completion under the same operation token.
3. On any failure/unknown result, stop and retain package identity plus a RECOVERY_REQUIRED state; do not continue as though all users were removed.
4. Retry only verified incomplete steps. Do not treat unknown filesystem state as absent.
5. After all user steps are confirmed complete, retire package processes and commit package-level metadata/component removal.
6. Invalidate package generation only at this final commit.
7. Return a typed result to the caller/UI: COMMITTED, PARTIAL_RECOVERY_REQUIRED, FAILED_NO_CHANGE, or UNKNOWN.
8. Keep the operation journal until package absence and all required filesystem cleanup have been verified.

Do not simply replace `continue` with `return`: earlier users may already have been deleted, so that would preserve package metadata but still leave partial destructive work unrepresented. The durable per-user progress journal designed in Stage 8.65 is needed.

## Lock-order and transaction interaction

The current full-package method holds `mInstallLock` and `mPackages` while it kills processes and invokes filesystem cleanup. This is a separate lock-duration/reentrancy concern already relevant to the Process Manager lock audit.

Any future refactor must:
- snapshot package generation and target user IDs under the appropriate metadata lock;
- persist operation intent before destructive work;
- avoid holding short-lived package/process-state locks across filesystem I/O, Binder, process kills or callbacks;
- revalidate generation and operation token before final package-map removal;
- respect the global lock order established by the cross-service audit.

No lock refactor is made in this stage.

## Required deterministic tests

1. All users clean successfully: package metadata removed only after every step commits.
2. First user fails before deletion: package identity remains and operation becomes recovery-required.
3. Later user fails after earlier users succeeded: earlier completions are recorded, package identity remains.
4. One user's deletion partially succeeds before failure: exact completed steps are persisted and safely retried.
5. Process death after every per-user executor and journal boundary.
6. Repeated recovery is idempotent.
7. A stale operation token cannot remove a newer package generation.
8. Package reinstall is blocked while previous full uninstall is recovery-required.
9. No user-wide delete is invoked as a substitute for package/user-scoped cleanup.
10. Preparation fixture proves the full-package path is patched and rejects regression to unconditional package removal.
11. All failure cases preserve other packages and users.
12. Android ARM/device tests verify actual directory cleanup and restart recovery.

## Implementation gate

NOT PASSED.

No runtime patch until:
- a durable full-uninstall progress journal is designed and versioned;
- package-level and per-user commit boundaries are explicit;
- the full-package path is covered by preparation fixture tests;
- crash/retry idempotency is demonstrated;
- Process Manager/package lock order is revalidated;
- CI and supported ARM/device tests are available.

## Validation boundary

- Direct read-only source inspection of the pinned Engine and preparation script.
- No tests, build, CI, APK, emulator or physical-device execution.
- No runtime or preparation-script change.
- No CloneStore, app-private, account, credential, token or session data access.
- No migration, deletion or cleanup.
- PR #4 remains open and Draft; `main` is unchanged.

Status: `FULL_PACKAGE_UNINSTALL_UNCONDITIONAL_METADATA_REMOVAL_CONFIRMED_IN_PINNED_SOURCE`; `CURRENT_PREPARATION_PATCH_DOES_NOT_COVER_FULL_PACKAGE_LOOP`; `DURABLE_PROGRESS_JOURNAL_REQUIRED`; `IMPLEMENTATION_GATE_NOT_PASSED`.


---

## Stage 8.67 correction — preparation transformation DOES cover the full-package loop

Date: 2026-12-02

The original Stage 8.66 conclusion that `harden_clone_cleanup_semantics(workspace)` does not patch the full-package uninstall loop was incorrect.

Re-inspection of the exact transformation in VeyraVault `scripts/prepare_workspace.py` shows that the second manager patch:

- marker: `VEYRAVAULT_KEEP_ALL_CLONE_METADATA_ON_BULK_CLEANUP_FAILURE`;
- source pattern: the full-package loop calling `uninstallPackageAsUser(ps, true, userId)`, followed by `if (i < 0) { continue; }`;
- replacement: checks `cleanupResult != 0` and returns before the subsequent package metadata/component removal.

The pinned source method `BPackageManagerService.uninstallPackage(String)` contains this exact source pattern. Therefore the preparation transformation is designed to replace the problematic `continue` with a fail-closed `return` in the full-package method too.

The preparation pipeline's `main()` calls `harden_clone_cleanup_semantics(WORKSPACE)` before Gradle compilation, so this transformation is part of the effective build preparation path.

### Corrected conclusion

- Pristine pinned Engine source: full-package uninstall continues after a per-user cleanup failure and removes package metadata/components after the loop.
- Effective prepared workspace: the existing preparation transformation targets this full-package loop and returns before package metadata/component removal when a per-user cleanup result is non-zero.
- The Stage 8.66 statement that the preparation patch does not cover the full-package loop is withdrawn.
- This remains a source/transformation-level conclusion. The prepared transformation has not been executed in a disposable fixture or verified by build/test in this stage.
- A simple early return still does not provide durable partial-progress tracking: earlier users may already have completed destructive cleanup before a later user fails, and no persistent operation journal records that progress.

### Remaining validation gap

The next required work is a disposable fixture test that feeds the exact pinned manager source through `harden_clone_cleanup_semantics` and verifies:
1. the full-package loop contains the expected marker exactly once;
2. non-zero cleanup result returns before `mSettings.removePackage` and `removeAllComponents`;
3. zero results preserve the normal successful finalization path;
4. the per-user uninstall branch remains fail-closed;
5. preparation is idempotent and fails on unexpected source drift.

No runtime patch or test execution is claimed here.

Correction status: `STAGE_8_66_PREPARATION_COVERAGE_CONCLUSION_CORRECTED`; `FULL_PACKAGE_UNINSTALL_FAIL_CLOSED_TRANSFORMATION_PRESENT_IN_PREPARATION_SOURCE`; `DURABLE_PROGRESS_JOURNAL_STILL_ABSENT`; `FIXTURE_EXECUTION_PENDING`.
