# Stage 8.83 — Exact Clone Cleanup Journal Implementation

Date: 2026-12-02

## 1. Scope

Implemented a durable, per-identity cleanup journal in the existing default-host-process CloneStore SharedPreferences file. Integrated the current VeyraVault uninstall repository path with monotonic journal stages and crash/retry continuation.

The operation is always keyed by the exact `packageName + userId`. No package-wide or numeric-user-only cleanup selector was introduced.

## 2. Journal format

Key: `clone_cleanup_journal_v1`

Schema version: 1

Each operation stores only:
- UUID operationId;
- exact package name;
- exact virtual user ID;
- stage name;
- updatedAt timestamp;
- optional non-sensitive errorCode field.

The journal stores no profile values, account names, passwords, auth tokens, sessions, messages, or app-private file contents.

The strict reader rejects malformed JSON, unsupported schema versions, invalid types, negative/non-integral IDs, unknown stages, duplicate Clone identities, and duplicate operation IDs. Corrupt bytes are not silently replaced with an empty journal.

## 3. Implemented state machine

`REQUESTED -> ENGINE_ABSENCE_CONFIRMED -> TYPED_PROFILE_REMOVED -> LEGACY_PROFILE_REMOVED -> RUNTIME_STATUS_REMOVED -> REGISTRY_RETIRED -> COMPLETE`

- `beginCloneCleanup` creates one UUID operation for an exact live Clone or returns its existing operation for retry.
- A retry reuses the same operation ID; it cannot create parallel operations for the same package/user identity.
- Existing journal state is cross-checked against the exact registry row and retirement tombstone. Pre-retirement stages require the row and forbid a tombstone; retired/completed stages require the tombstone and forbid the row.
- Stage advancement accepts only one-step forward transitions. Repeating an already completed transition is idempotent.
- Profile-store stages retain exact package/user selectors and are called in their prior order.
- Finalization writes the filtered Clone registry, exact retirement tombstone, and `REGISTRY_RETIRED` journal state through one SharedPreferences Editor commit.
- The final atomic commit also removes the active-launch marker only when its stored packageName and userId exactly match the retiring Clone; a sibling/other-package marker or malformed marker is preserved.
- `COMPLETE` is committed only after the exact registry row is absent and the exact tombstone is present.
- A retry after final commit but before callback delivery reads the completed operation and returns success without touching sibling Clone records.

## 4. Host uninstall integration

The current MainActivity single and batch uninstall paths first accept `Engine.isCloneConfirmedAbsent` or call `Engine.uninstallClone`, whose postcondition verifies exact package/user absence and managed per-user data-directory absence.

Only after that confirmation do they call `AsyncCloneRepository.removeClone(..., engineAbsenceConfirmed=true)`.

The repository now:
1. creates or resumes the exact journal operation;
2. records Engine absence confirmation;
3. removes the exact typed profile document and advances the journal;
4. removes the exact legacy profile override and advances the journal;
5. removes the exact runtime readback and advances the journal;
6. atomically retires the exact Clone registry row with its tombstone and journal stage;
7. marks the operation COMPLETE.

The entire sequence remains serialized under the existing CloneStore class monitor. No Engine/launcher IPC or UI callback is invoked while the monitor is held.

## 5. Restart/retry behavior and limitation

If the process stops between profile-store commit and journal-stage commit, the next uninstall retry repeats that same exact-key cleanup operation. The profile stores treat an already absent exact entry as successful when their root/schema is valid.

If the process stops after the final registry/tombstone/journal commit but before callback delivery, the next uninstall retry sees `COMPLETE` and returns success.

Recovery is currently retry-driven: the user or batch flow must re-enter the uninstall action for a Clone whose registry row was retained after an interrupted pre-final stage. This stage does not add an automatic startup recovery worker or background Engine scan.

## 6. Added tests and workflow wiring

Instrumentation coverage added for:
- same operation UUID on repeated begin;
- no finalization before required stages;
- exact target removal while same-package sibling and other-package same-user-ID records remain;
- tombstone allocation isolation;
- corrupt journal fail-closed behavior with registry/journal bytes preserved;
- skipped/backward stage rejection;
- repository retry after completion returns success and leaves sibling Clone intact;
- exact active-launch marker is removed while another Clone's marker is preserved.

Added `scripts/test_stage_8_83_clone_cleanup_journal.py` and wired it into `.github/workflows/build-and-audit.yml`.

These tests and the workflow have been added but have NOT been executed in this stage. No claim of passing tests, Java compilation, Gradle build, CI, APK, emulator, or physical-device validation is made.

## 7. Preserved boundaries

- No changes to `main`; no PR merge.
- PR #4 remains open and Draft.
- The tombstone remains permanent; no historical IDs were fabricated and no live Clone was renumbered.
- Global settings, sibling Clones, other-package Clones, shared APK data, AccountManager buckets, credentials, sessions, shortcuts and app-private data outside the existing confirmed Engine deletion path are not selected by this journal.
- No real user Clone/profile/account/session/credential/shortcut data was accessed or deleted during this source change.

## 8. Status

- CLEANUP_JOURNAL_SCHEMA_AND_STRICT_PARSER_IMPLEMENTED
- EXACT_IDENTITY_BEGIN_RESUME_AND_STAGE_ADVANCE_IMPLEMENTED
- ATOMIC_REGISTRY_TOMBSTONE_JOURNAL_FINALIZATION_IMPLEMENTED
- ASYNC_REPOSITORY_RESUMES_JOURNAL_IMPLEMENTED
- INSTRUMENTATION_AND_STATIC_CONTRACT_ADDED_NOT_RUN
- WORKFLOW_STEP_ADDED_NOT_EXECUTED
- AUTOMATIC_STARTUP_RECOVERY_NOT_IMPLEMENTED
- NO_BUILD_CI_APK_OR_DEVICE_VALIDATION

Next: run the wired static contract and Android instrumentation in CI/device environment; add fault-injection tests around each profile-store/journal commit boundary; then decide whether a safe automatic startup recovery worker is warranted.
