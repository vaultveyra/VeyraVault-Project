# Stage 8.86 — Clone Cleanup Test Compile Review and Recovery Boundary

## Scope

Review the Stage 8.83–8.84 exact-Clone cleanup journal implementation and interruption instrumentation coverage. Preserve the invariant that deleting one Clone may remove only records owned by that exact `(packageName, userId)`; sibling Clones and Global profile values remain untouched.

## Findings and correction

- Reviewed `CloneStore` strict cleanup-journal parsing, monotonic stage transitions, exact registry/tombstone/journal finalization, and `AsyncCloneRepository.removeClone` stage ordering.
- Reviewed the Stage 8.83/8.84 instrumentation cases for corrupt stores, interrupted store commits, retry, exact sibling isolation, and atomic final retirement.
- Found a Java compile blocker in `runtimeStoreFailureRetainsIdentityAndRetryResumesAtRuntimeStage`: the local `repository` variable was reassigned and then captured by a lambda, so it was not effectively final.
- Corrected the test by closing the first repository worker and creating a distinct `retryRepository` local for the retry lambda; it is closed in its own `finally` block.
- The correction is a test-only source change. No production deletion behavior, Clone registry record, profile, Global settings, account, credential, session, app-private data, or shortcut data was changed.

## Recovery boundary

- `VaultApp.onCreate` does not automatically replay cleanup-journal entries.
- This is intentionally not changed in this stage: a journal stage alone is not sufficient authorization to delete anything. Safe replay must re-query the exact Engine package/user state and confirm all managed per-user data roots are absent; unavailable or indeterminate Engine state must retain the Clone identity and journal unchanged.
- The existing user-initiated uninstall and batch-uninstall paths first call `Engine.isCloneConfirmedAbsent(packageName, userId)` or `Engine.uninstallClone(packageName, userId)`. Only a positive result is passed to `AsyncCloneRepository.removeClone`, which resumes the exact persisted journal. A failed host cleanup retains the registry row, so the Clone remains available for a later explicit retry.
- Do not add a background worker that treats `ENGINE_ABSENCE_CONFIRMED` as permanent authorization. The next recovery enhancement must define service-unavailable handling, startup ordering, retry visibility, and a fresh exact Engine postcondition check before resuming destructive host cleanup.

## Validation boundary

- Source files and test contracts were inspected from the current branch.
- The Stage 8.83 and 8.84 Python static-contract scripts are wired into `.github/workflows/build-and-audit.yml`.
- The workflow also contains `:app:connectedDebugAndroidTest` instrumentation execution steps; however, no workflow run is associated with the current branch head at this stage.
- The Java instrumentation tests, Python static scripts, Gradle build, emulator suite, APK generation, and physical-device behavior have **not** been executed for this change. The source correction is not a claim of compilation or test success.
- No real Clone or user data was accessed or deleted.

## Status

- `TEST_LAMBDA_CAPTURE_COMPILE_BLOCKER`: corrected in source; compilation pending.
- `EXACT_CLONE_CLEANUP_STAGE_ORDER`: source-inspected.
- `STARTUP_AUTOMATIC_CLEANUP_RECOVERY`: intentionally not implemented; safe recovery boundary documented.
- `CI_CURRENT_HEAD`: no run found; validation pending.
- PR #4 remains open, Draft, and unmerged. `main` is unchanged.
