# Stage 8.89 — Clone Profile Write Guard During Cleanup

Date: 2026-12-03

## Finding

The cleanup saga's shared `CloneStore.class` monitor serialized duplicate cleanup requests, but profile mutation methods in `AsyncCloneRepository` previously used their own repository worker and did not acquire that monitor. Profile stores have their own class monitors. Therefore a profile save could race between cleanup stages or recreate a profile entry after its corresponding cleanup stage had completed.

This was a source-level concurrency gap; no runtime reproduction is claimed.

## Changes

- Added `CloneStore.requireActiveCloneForProfileWrite`: under the shared CloneStore monitor it verifies the exact package/user identity is registered, not retired, and has no cleanup-journal entry. Corrupt journal/registry state fails closed.
- Wrapped Clone profile load/save and Clone-specific reset/clear operations in `synchronized (CloneStore.class)`, and require the active identity before touching typed or legacy profile stores.
- The guard and the complete read/write sequence use the same monitor as `AsyncCloneRepository.removeClone`. Thus a profile write that wins the monitor finishes before cleanup begins; once REQUESTED is committed, later repository profile writes are rejected.
- Hardened `CloneStore.saveAll` and `CloneStore.upsertClone` to reject metadata mutation for identities with any cleanup journal entry, in addition to retired identities.
- Added `profileWritesAreRejectedOnceExactCloneCleanupJournalBegins` instrumentation coverage. It asserts a save after REQUESTED fails, the target's previous value remains, the Global value remains, and the registry identity stays reserved.

## Locking and scope

The lock order for these host repository paths is now CloneStore class monitor -> ProfileDocumentStore/ProfileStore class monitor. Cleanup already uses this order. No path should acquire CloneStore while holding a profile-store class monitor; direct callers of low-level store methods must remain internal/test-only or be routed through the repository guard. This stage does not claim that arbitrary external code or another Android process is serialized by Java monitors.

## Verification boundary

- Source files and new test were committed and read back from GitHub.
- The instrumentation test has not been compiled or run.
- No Gradle build, CI, APK, emulator or physical-device validation is claimed.
- The current GitHub integration still does not expose a new workflow-dispatch action; no current-head CI run exists.
- No real Clone, Global profile, account, credential, session, shortcut or app-private data was accessed or deleted.
- PR #4 remains open and Draft; no merge or main-branch change.

## Status

`PROFILE_WRITE_RACE_IDENTIFIED_SOURCE_LEVEL`; `HOST_REPOSITORY_WRITE_GUARD_ADDED`; `METADATA_MUTATION_GUARD_ADDED`; `INSTRUMENTATION_TEST_ADDED_NOT_RUN`.
