# Stage 8.88 — Concurrent Clone Cleanup Serialization Audit

Date: 2026-12-03

## Scope

Audit the durable Clone cleanup journal and host repository for duplicate or overlapping uninstall requests. The safety invariant remains exact `(packageName, userId)` ownership: deleting one Clone must not affect a sibling Clone, another package using the same numeric user ID, or Global profile data.

## Source findings

- `AsyncCloneRepository.removeClone` performs no Engine IPC. The caller must provide a positive Engine-absence confirmation obtained by the host uninstall flow before entering the repository.
- Each repository instance has its own single-thread worker, so that executor alone cannot serialize work submitted through multiple repository instances.
- The complete journal/profile/registry sequence is additionally enclosed by `synchronized (CloneStore.class)`. All journal and CloneStore methods are also synchronized static methods on the same class. Therefore duplicate requests within the supported main host process cannot interleave their durable stages, even when submitted through separate repository instances.
- `beginCloneCleanup` returns the existing journal entry for an exact identity only when its registry/tombstone state is consistent. After the first request reaches COMPLETE, a second request sees the same COMPLETE operation and returns success without repeating profile deletion.
- CloneStore mutation methods require the default host process. `VaultApp` also limits bulk reconciliation to the main host process. No multi-process cleanup path is intentionally supported by this repository contract.
- The class monitor serializes cleanup for different Clone identities too. This is conservative and may reduce throughput, but it avoids unsafe cross-store interleaving. Do not narrow the lock without first adding a durable per-identity reservation and proving all registry/profile mutation paths respect it.
- Startup does not replay the journal. This remains intentional: journal state is not independent proof that Engine package state and all managed data roots are absent.

## Change in this stage

Added `concurrentDuplicateCleanupRequestsAreSerializedAndRemainCloneScoped` to `AsyncCloneRepositoryInstrumentationTest`.

The test starts two independent repository instances at a shared start gate and submits duplicate cleanup requests for the same exact Clone. It asserts both callbacks succeed, the exact target registry row is retired, the journal reaches COMPLETE, a same-package/different-user sibling survives, a different-package/same-user Clone survives, and Global plus sibling profile values remain unchanged.

## Verification boundary

- GitHub source readback and structural review are performed for this stage.
- The new Android instrumentation test is added but has not been compiled or executed.
- No Gradle build, connected instrumentation run, CI, APK, emulator or physical-device result is claimed.
- The concurrency guarantee is source-level for the supported single main-host-process architecture; no cross-process or multi-process SharedPreferences transaction guarantee is claimed.
- No real Clone, profile, account, credential, session, shortcut or app-private data was accessed or deleted.
- PR #4 remains open and Draft; no merge or main-branch change.

## Status

`SOURCE_AUDIT_COMPLETE`; `DUPLICATE_REQUEST_CONCURRENCY_TEST_ADDED_NOT_RUN`; `RUNTIME_VALIDATION_PENDING`.
