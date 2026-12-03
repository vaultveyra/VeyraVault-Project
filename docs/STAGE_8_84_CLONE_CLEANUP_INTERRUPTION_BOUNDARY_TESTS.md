# Stage 8.84 — Clone Cleanup Interruption-Boundary Tests

Date: 2026-12-03

## 1. Starting point

Stage 8.83 implemented a per-exact-identity cleanup journal and retry-driven recovery. This stage does not add automatic startup recovery. It adds focused instrumentation coverage around the points where separate SharedPreferences files commit independently.

## 2. Failure/interruption boundaries covered

Added Android instrumentation cases in `AsyncCloneRepositoryInstrumentationTest.java`:

1. **Typed profile store failure** — malformed typed document root stops at `ENGINE_ABSENCE_CONFIRMED`; legacy settings, runtime readback and Clone registry remain. Repairing the isolated typed root allows a later repository attempt to finish.
2. **Crash after typed store commit, before journal stage commit** — test performs the exact typed-key removal while the journal remains at `ENGINE_ABSENCE_CONFIRMED`, then creates a fresh repository worker. Retry repeats the idempotent exact-key removal and completes.
3. **Legacy profile store failure** — existing failure test now explicitly asserts the journal remains at `TYPED_PROFILE_REMOVED`; typed removal is already committed, but registry and later runtime state remain reserved until repair/retry.
4. **Runtime readback store failure** — malformed runtime root stops at `LEGACY_PROFILE_REMOVED`; typed and legacy exact entries may already be absent, but the Clone registry row remains. Recreating the repository worker and repairing the runtime root allows retry.
5. **Atomic final retirement failure** — malformed retired-identity metadata prevents the finalizer from committing. The exact Clone registry row and `RUNTIME_STATUS_REMOVED` journal stage remain unchanged. After repairing only the malformed tombstone key, finalization and completion succeed.

The existing Stage 8.83 tests continue to cover exact sibling isolation, corrupt cleanup journal fail-closed behavior, UUID validation, monotonic stage order, active-launch marker isolation, and retry after callback-loss completion.

## 3. Static contract and workflow

Added `scripts/test_stage_8_84_clone_cleanup_interruption_contract.py`. It verifies:
- repository wiring across all cleanup stages;
- the final registry/tombstone/journal values are present in one Editor commit;
- Stage 8.83 regression cases remain in the CloneStore suite;
- all Stage 8.84 interruption tests are present in the repository instrumentation suite.

The new static contract is wired into `.github/workflows/build-and-audit.yml` after the Stage 8.83 contract.

A source-level correction was also made to keep the Stage 8.83 static script scoped to its own instrumentation file; Stage 8.84 test names are checked by the new Stage 8.84 script against the correct repository instrumentation file.

## 4. What is not claimed

- Android instrumentation tests have been added but not executed.
- Static contract scripts have been wired but not run as Python scripts locally or in CI during this stage. Their required source assertions were separately cross-checked in memory against the fetched branch files; all checked tokens were present.
- The current workflow Gradle command assembles the debug APK and AndroidTest APK; it does not invoke connectedAndroidTest or execute instrumentation cases. No Java compilation, Gradle build, GitHub Actions run, APK, emulator or physical-device validation is claimed.
- Recreating an `AsyncCloneRepository` worker exercises persisted preference recovery across repository instances; it is not a literal Android process-kill/restart test.
- SharedPreferences commit failure itself is not deterministically injected; tests exercise corrupt-root rejection and retry boundaries instead.
- No automatic startup recovery worker is implemented.
- No real Clone/profile/account/session/credential/shortcut data was accessed or deleted.

## 5. Isolation and safety

All new repository instrumentation uses the existing test-only `IsolatedPreferencesContext` and dedicated test preference namespaces. No production preference namespace is cleared by these tests.

The exact `packageName + userId` identity remains the only deletion selector. Global settings, same-package sibling Clones, other-package Clones, and unrelated runtime records are not selected.

No change to `main`; no PR merge. PR #4 is intended to remain open and Draft.

## 6. Status

- TYPED_PROFILE_FAILURE_BOUNDARY_TEST_ADDED
- TYPED_COMMIT_BEFORE_JOURNAL_COMMIT_RETRY_TEST_ADDED
- LEGACY_PROFILE_FAILURE_STAGE_ASSERTION_ADDED
- RUNTIME_STATUS_FAILURE_AND_REPOSITORY_RECREATION_TEST_ADDED
- ATOMIC_FINAL_RETIREMENT_FAILURE_TEST_ADDED
- STAGE_8_84_STATIC_CONTRACT_ADDED_AND_WIRED_NOT_RUN
- ANDROID_INSTRUMENTATION_NOT_RUN
- BUILD_CI_APK_DEVICE_VALIDATION_NOT_PERFORMED
- AUTOMATIC_STARTUP_RECOVERY_NOT_IMPLEMENTED

Next: run the static contracts and Android instrumentation in an authorized CI/device environment; if they pass, consider an explicit startup recovery design that never guesses Engine absence and never deletes a Clone solely because a journal entry exists.


## 2026-12-03 — Atomic finalizer post-commit memory-retirement assertion

### Observed mismatch
Run `47123125862` passed Stage 8.70 and the Stage 8.83 exact cleanup journal static contract, then Stage 8.84 failed because the test expected the finalizer to contain `return editor.commit();`.

### Current finalizer behavior
`CloneStore.finalizeCloneCleanup` builds one SharedPreferences Editor containing:
- the exact Clone registry without the target `packageName + userId` row;
- the retired-identity tombstone;
- the cleanup journal advanced to `REGISTRY_RETIRED`;
- removal of the active-launch marker only if it matches the exact target identity.

It then uses `if (!editor.commit()) return false;`. Only after the durable commit succeeds does it call `ProfileRuntimeBindingRegistry.retireClone(packageName, userId)` to prune process-local bindings, and finally returns true. This prevents memory retirement from preceding durable registry/tombstone/journal persistence.

### Bounded contract correction
Replace only the stale `return editor.commit();` token with assertions that:
1. all three durable keys are written by the same editor;
2. failed commit returns false;
3. exact in-memory retirement is strictly after the successful commit guard;
4. true is returned only after retirement.
Keep the existing interruption/failure-boundary instrumentation coverage unchanged. No production source change.

### Acceptance
The finalizer contract proves one atomic durable commit followed by exact Clone memory retirement, and the complete Stage 8.84 static contract passes. PR #4 remains open and Draft; `main` unchanged.
