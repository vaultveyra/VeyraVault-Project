# Stage 8.95 — Spaces UI for interrupted Clone cleanup

## Objective

Make interrupted Clone removal visible and safely retryable from the exact Clone tile in Spaces. Do not silently render an in-progress cleanup as an ordinary launchable Clone.

## Changes

- Added `CloneStore.readActiveCloneCleanupStagesStrict`: reads the registry, retirement tombstones and cleanup journal together; verifies every in-progress stage still has its exact packageName/userId registry row and no retirement tombstone, and every retired/complete stage has no exact row and does have its tombstone.
- Contradictory, malformed or unsupported cleanup state fails closed instead of being presented as an empty pending-state map.
- Added asynchronous repository API `loadCloneCleanupStages`, exposing only exact `packageName#userId` active stages.
- Spaces refresh loads the cleanup snapshot before rendering Clone tiles. Each pending tile shows a visible stage label in Persian or English.
- Tapping a pending Clone tile, its name, or its overflow action opens a dedicated confirmation that identifies the exact package and Space and offers Continue uninstall. It does not launch the Clone or open ordinary profile/configuration actions.
- If the cleanup journal cannot be read or validated, every Clone tile blocks launch and Clone actions and offers a Spaces reload. Batch uninstall is also blocked.
- Single and batch uninstall now query `Engine.getCloneInstallState` first. UNKNOWN means no uninstall IPC is dispatched; the exact cleanup intent and registry row remain for later retry. ABSENT resumes cleanup; INSTALLED dispatches uninstall and requires the Engine's post-uninstall absence/data-root check.
- Batch summary distinguishes unknown Engine state (no uninstall dispatched) from actual Engine/journal dispatch failures and host profile/registry cleanup failures.
- Added instrumentation cases for exact identity isolation, omission of COMPLETE records, corrupt-journal preservation, and registry/tombstone contradiction rejection.
- Added and wired `scripts/test_stage_8_95_spaces_cleanup_recovery_ui.py`.

## Safety invariants

- UI state is keyed by exact packageName + userId; same-package sibling users and same-user other packages remain independent.
- In-progress journal rows must match an exact live Clone registry row and must not be tombstoned.
- Retired/complete journal rows must match an absent exact registry row and a present tombstone.
- UNKNOWN Engine state never triggers uninstall IPC and never permits host-side profile cleanup.
- A pending Clone cannot be launched or have its ordinary Clone settings opened from Spaces.
- Retry reuses the existing cleanup journal; it does not create a new cleanup operation.
- No unread-message counts are fabricated; this stage does not change the separate notification badge requirement.

## Verification boundary

- Changed source, tests, static contract and workflow wiring are committed and must be read back from the feature branch.
- Tests are added/wired, not claimed executed unless a current-head workflow run confirms them.
- No Java compile, Gradle build, CI, APK, emulator or physical-device validation is claimed.
- No real Clone/profile/account/session/credential data was accessed or deleted.
- PR #4 remains open and Draft; no merge or direct main modification.
