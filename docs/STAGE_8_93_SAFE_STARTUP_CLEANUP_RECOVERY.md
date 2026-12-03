# Stage 8.93 — Safe startup recovery for retired Clone cleanup

## Objective

Recover a cleanup journal that was interrupted after the exact Clone registry row and tombstone were atomically committed, but before the journal's final COMPLETE marker was committed.

## Recovery boundary

The cleanup journal has ordered stages:
REQUESTED -> ENGINE_ABSENCE_CONFIRMED -> TYPED_PROFILE_REMOVED -> LEGACY_PROFILE_REMOVED -> RUNTIME_STATUS_REMOVED -> REGISTRY_RETIRED -> COMPLETE.

Only REGISTRY_RETIRED is eligible for automatic startup recovery. At this point the destructive/profile cleanup stages have already completed, and CloneStore.finalizeCloneCleanup has atomically removed the exact registry row, persisted its exact retired-identity tombstone, and advanced the journal.

Stages before REGISTRY_RETIRED are deliberately not replayed at startup. They require a fresh, independent confirmation that the exact package/user is absent from Engine and that its managed data roots satisfy the required absence checks. A journal stage alone is not deletion authority.

## Changes

- Added CloneStore.recoverRetiredCloneCleanupCompletions(Context).
- The method runs only in the default host process and uses the strict cleanup journal reader. Corrupt, unsupported, or ambiguous journal state throws and is preserved.
- It selects only REGISTRY_RETIRED entries and calls completeCloneCleanup for each exact packageName/userId. That method rechecks exact registry absence and exact tombstone presence before committing COMPLETE.
- VaultApp invokes this narrow recovery during main-process startup, after app-lock initialization and before legacy profile migration. Failure is logged and startup continues without mutating uncertain cleanup state.
- No Engine IPC, profile deletion, account/session deletion, shortcut operation, or registry mutation is performed by this recovery path.
- Added instrumentation coverage for a REGISTRY_RETIRED entry beside a REQUESTED entry, same-package sibling, and same-user/different-package neighbor. Repeated recovery must be idempotent.
- Added corrupt-journal preservation coverage and a static source contract wired into CI.

## Safety invariants

- Exact composite identity is always packageName + userId.
- REQUESTED and all intermediate stages remain untouched during startup recovery.
- Retired tombstones remain permanent; no identity reuse is introduced.
- Same-package siblings and same-user/different-package neighbors remain registered.
- Unknown/corrupt journal bytes are not cleared or treated as an empty journal.
- No automatic Engine absence assumption is made.

## Verification boundary

- Source files and tests are committed and must be read back from the feature branch.
- Static and instrumentation tests are added/wired, but are not claimed executed unless a current-head workflow run confirms it.
- No Java compilation, Gradle build, CI, APK, emulator, or physical-device validation is claimed.
- No real Clone/profile/account/session/credential data was accessed or deleted.
- PR #4 remains open and Draft; no merge or direct main modification.
