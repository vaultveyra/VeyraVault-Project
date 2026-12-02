# Stage 8.64 — AppId Persistence and Uninstall Failure Semantics Audit

Date: 2026-12-02

## Status

Read-only audit of the exact pinned Engine source. No runtime patch, no data migration, and no cleanup.

Pinned Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

Directly fetched and inspected at the pin:
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/Settings.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageManagerService.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageInstallerService.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageSettings.java`

## Finding A — New appId mapping is pruned before package publication

The pinned source has this sequence:

1. `Settings.getPackageLPw(name, ...)` enters `synchronized (mPackages)`.
2. If the package is not already in `mPackages`, it calls `registerAppIdLPw(origSettings)` while `origSettings` is still detached and not yet published in `mPackages`.
3. `registerAppIdLPw` calls `acquireAndRegisterNewAppIdLPw`, which increments `mCurrUid` and inserts the package name into `mAppIds`.
4. Before returning, `registerAppIdLPw` calls `saveUidLP()`.
5. `saveUidLP()` builds a set from `mPackages.keySet()` and removes every `mAppIds` entry whose package name is not currently in that set.
6. The newly allocated package is not yet in `mPackages`; therefore its just-added `mAppIds` entry is removed before the serialized map is written.

The detached `BPackageSettings.appId` remains assigned and may later be serialized into package settings, but the separate UID registry map does not retain the new mapping in this call.

### Impact boundary

This is a confirmed source-ordering defect in the pinned implementation, not a reproduced device failure. The immediate result is that `mCurrUid` can advance while the package-name-to-appId retention map omits the new package. Potential effects include loss of stable appId reuse on later reinstall and divergence between package settings and the UID registry. Existing package settings may still carry an appId, so this finding must not be simplified into a claim that every installed package immediately loses its runtime appId.

### Required correction properties (not implemented)

- Do not prune an appId reservation merely because the package has not yet been published in `mPackages`.
- Distinguish an appId reservation for an in-flight package install from a committed package mapping.
- Persist reservation/publication in an order that survives process death between allocation and package publication.
- Preserve sharedUserId semantics and existing appId values.
- On failed install, release or retain the reservation only according to an explicit durable recovery rule; never silently recycle an ID whose ownership is uncertain.
- Keep package settings and UID registry consistency verifiable after restart.

A naive change that simply removes the pruning loop is not approved: stale mappings from truly removed packages could then accumulate or be reused incorrectly. A reservation/commit/recovery protocol is needed.

## Finding B — Uninstall executor failures are ignored by package-state mutation

The pinned `BPackageInstallerService.uninstallPackageAsUser` runs an ordered executor list and returns immediately on the first non-zero result.

For `removeApp == true`, the order is:
1. `RemoveAppExecutor`
2. `RemoveUserExecutor`

For a per-user uninstall where other users remain, only `RemoveUserExecutor` is run.

The caller `BPackageManagerService.uninstallPackageAsUser` receives the result in `i`, but its `if (i < 0)` body is empty. It then proceeds to:
- remove the package map entry and components when this was the last user; or
- remove the user's in-memory state and save package settings when other users remain;
- emit the uninstall callback.

Consequently, a negative executor result does not stop the caller from committing the corresponding in-memory uninstall state.

The full-package `uninstallPackage` path behaves differently but has the same consistency concern:
- it calls the per-user executor for each user;
- skips the callback for a user whose executor returns a negative result;
- after the loop, removes the package map entry and components regardless of whether one or more user filesystem removals failed.

### Partial execution matters

A negative result can occur after an earlier executor has already succeeded. In the last-user path, for example, RemoveApp may have completed before RemoveUser fails. The current integer result does not identify which executor completed or whether rollback is possible.

Therefore, merely changing the empty `if (i < 0)` block to `return` is not a complete safe fix: the filesystem may already be partially modified. Conversely, continuing to remove in-memory state can falsely represent the package as fully uninstalled.

### Required correction properties (not implemented)

- Return a structured operation result that identifies the failing executor and completed steps, not only a single integer.
- Define explicit states for pending, completed, and recovery-required uninstall operations.
- Do not report a package/user as cleanly absent when filesystem deletion is incomplete or unknown.
- Prevent launch/reinstall from treating a partially removed package as READY until reconciliation is complete.
- Preserve enough metadata to recover after host-process death.
- Make repeated uninstall/recovery idempotent.
- Keep per-user uninstall isolated from other virtual users of the same package.
- Keep package-level generation invalidation distinct from per-user state removal.
- Run filesystem work and callbacks outside any future short-held Process Manager state lock.

A persistent recovery journal or equivalent durable transaction record may be required. Its schema, placement, migration compatibility, and crash semantics must be designed separately before implementation.

## Combined state model proposal

The following is a design vocabulary only; it is not present in the pinned Engine and is not implemented:

- `ABSENT`: no committed package/user installation exists.
- `INSTALL_RESERVED`: appId ownership is durably reserved but package publication is not complete.
- `READY`: package metadata and required user installation state are committed and verified.
- `UNINSTALLING`: a durable uninstall intent exists and destructive work may be in progress.
- `RECOVERY_REQUIRED`: one or more steps failed or the result is unknown; block normal launch and ID reuse until reconciled.

Package-level appId ownership and package metadata generation must be modeled separately from each virtual user's installed state. Adding or removing one non-final virtual user must not invalidate another user's package identity.

## Deterministic tests required before a runtime patch

### AppId allocation and persistence
1. New package allocation does not prune its own pending appId mapping.
2. Persist/reload after allocation-before-publication preserves an explicit pending reservation.
3. Process death at each boundary (after reservation, after package file write, before map publication, after publication) yields one deterministic recoverable state.
4. Failed APK parse/install does not silently leak or recycle an uncertain appId.
5. Reinstall after successful full uninstall follows the approved stable-ID policy.
6. SharedUserId allocation and persistence remain unchanged.
7. Multiple packages and multiple virtual users preserve uniqueness and package/user semantics.
8. Corrupt or legacy UID registry input fails closed without silently resetting identity ownership.

### Uninstall partial failure
1. RemoveApp failure leaves a recovery-required state and does not falsely publish clean absence.
2. RemoveApp success followed by RemoveUser failure records the partial completion.
3. Non-final-user RemoveUser failure does not silently remove that user's committed state.
4. Full uninstall with one user failure does not discard the only recovery metadata.
5. Process death after each executor boundary is recoverable and idempotent.
6. A second uninstall/recovery attempt does not damage already-removed users or remaining users.
7. A partially removed package cannot launch or receive a new appId as though it were cleanly absent.
8. Callbacks and package-generation changes reflect committed/recovery state, not merely attempted operations.

### Locking and integration
- No new path acquires Package Manager monitors while holding Process Manager state locks.
- Filesystem work, Binder calls, process kills, and callbacks remain outside short-held state locks.
- Static lock-graph checks reject reverse edges and cycles.
- Android runtime tests on a supported ARM/device environment are required before claiming process or uninstall reliability.

## Implementation gate

NOT PASSED.

Do not modify `Settings`, `BPackageManagerService`, `BPackageInstallerService`, `BPackageSettings`, ProcessRecord, or Process Manager runtime behavior until:
- appId reservation/commit/recovery semantics are approved;
- partial executor progress can be represented without false all-or-nothing claims;
- crash boundaries and idempotent recovery are designed;
- compatibility with existing UID/package settings is demonstrated;
- deterministic source and Android tests are added and executed;
- the complete cross-service lock graph is revalidated.

## Validation boundary

- Direct GitHub source fetch of the exact pinned Engine revision and read-only source inspection only.
- No Engine source modification or VeyraVault runtime modification.
- No tests, build, CI, APK, emulator, or physical-device execution.
- No CloneStore, account, credential, token, or session data access.
- No migration, deletion, or cleanup.
- PR #4 remains open and Draft; `main` is not modified.

Status: `APPID_PRUNE_BEFORE_PACKAGE_PUBLICATION_CONFIRMED_IN_SOURCE`; `UNINSTALL_EXECUTOR_FAILURE_IGNORED_BY_CALLER_CONFIRMED_IN_SOURCE`; `PARTIAL_EXECUTOR_PROGRESS_NOT_REPRESENTED`; `DURABLE_RECOVERY_PROTOCOL_REQUIRED`; `IMPLEMENTATION_GATE_NOT_PASSED`.
