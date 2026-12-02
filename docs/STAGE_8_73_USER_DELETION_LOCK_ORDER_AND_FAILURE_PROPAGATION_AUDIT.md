# Stage 8.73 — User Deletion Lock Order and Failure Propagation Audit

Date: 2026-12-02

## 1. Scope and pinned source

Audited immutable Engine source `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`:
- `BUserManagerService.deleteUser(int)`
- `BPackageManagerService.deleteUser(int)`
- `BPackageManagerService.uninstallPackageAsUser(String,int)`
- `BUserManagerManager` fake-framework forwarding wrapper
- `IBUserManagerService.aidl`

No runtime reproduction was performed.

## 2. Failure propagation gap in prepared cleanup behavior

VeyraVault's preparation patch makes `BPackageManagerService.uninstallPackageAsUser` return early when the lower-level cleanup executor returns a non-zero result. This protects that package's in-memory package metadata from being removed after a failed cleanup.

However, `BPackageManagerService.deleteUser(userId)` calls this void method in a loop and cannot distinguish:
- successful per-user uninstall;
- package not installed for that user;
- fail-closed early return caused by cleanup failure.

The loop continues to later packages. After the method returns, `BUserManagerService.deleteUser(userId)` unconditionally removes the user from `mUsers`, saves user metadata, and recursively deletes the internal and external user directories.

Therefore the lower-level fail-closed behavior is not propagated through the whole user-deletion workflow. A failed package cleanup can be followed by user metadata removal and broader user-root deletion. This is a source-level control-flow finding, not a runtime-reproduced failure.

## 3. Lock-order cycle candidate

The current call/lock order is:

**User deletion thread**
1. `BUserManagerService.deleteUser` acquires `mUserLock`.
2. It acquires `mUsers`.
3. It calls `BPackageManagerService.deleteUser`.
4. That method acquires `mPackages`.
5. It calls `uninstallPackageAsUser`, which acquires `mInstallLock` before re-entering `mPackages`.

**Concurrent package uninstall/install thread**
1. `uninstallPackageAsUser` acquires `mInstallLock`.
2. It acquires `mPackages`.
3. It calls `isInstalled`.
4. `isInstalled` calls `sUserManager.exists(userId)`, which acquires `mUsers`.

This creates a lock cycle candidate:
- Thread A holds `mUsers` and waits for `mInstallLock`.
- Thread B holds `mInstallLock` and waits for `mUsers`.

The exact scheduling and reentrancy context need a bounded concurrency fixture, but the lock acquisition order is visible in the pinned source. A quick patch that merely adds another synchronized block or changes the package loop would not resolve this cycle safely.

## 4. Void API boundary

`IBUserManagerService.aidl` declares `void deleteUser(int userId)`. The fake-framework `BUserManager.deleteUser` wrapper also returns void and catches/logs Binder and general exceptions. Thus a server-side failure can be swallowed at the wrapper boundary; the current caller receives no typed outcome.

The package-manager per-user uninstall method is also void. The earlier Stage 8.70 decision not to change AIDL for VeyraVault's app-level Clone deletion remains valid for that separate path, but it does not resolve this whole-user deletion flow.

## 5. Safe remediation direction — design only

Do not patch this by simply adding a package-installed check while retaining the current lock nesting. That would leave the lock cycle intact and could create additional state inconsistencies.

Required design sequence:
1. Establish one documented lock order for user, install and package state; do not hold `mUsers` while invoking package-manager work that can acquire `mInstallLock`.
2. Snapshot the target user's identity/state under the user lock, release that lock, then perform package cleanup under the canonical install/package lock order.
3. Make per-user cleanup outcome observable to the user-deletion coordinator. Prefer an additive typed internal result or a new result-bearing method rather than changing existing AIDL return types in place.
4. Preserve user metadata and both user data roots if any package cleanup is failed or indeterminate.
5. Account for partial progress: packages already removed before a later failure must be represented explicitly so retry is safe and the user identity is not silently released.
6. Only after every package cleanup is confirmed should the user record be retired and internal/external user roots be removed with canonical-root and symlink validation.
7. Update the fake-framework wrapper and UI caller to surface failure rather than swallowing it as success.
8. Add tests for two-thread lock inversion, cleanup failure at first/middle/last package, partial retry, user metadata retention, and symlinked internal/external user roots.

No AIDL, user deletion, lock, or runtime patch was made in this stage because a local change without the full lock-order and partial-progress design would be unsafe.

## 6. Validation boundary

- Inspected pinned source for both user and package manager services, per-user uninstall path, AIDL and fake-framework wrapper.
- Confirmed the source-level lock sequence and void-return failure-propagation gap.
- No lock fixture, filesystem fixture, Java compilation, Build, CI, APK, emulator or device execution is claimed.
- No user records, Clone data, profiles, accounts, credentials, tokens or sessions were accessed or deleted.
- PR #4 remains open and Draft; `main` remains unchanged.

Status: `USER_DELETE_CLEANUP_FAILURE_NOT_PROPAGATED`; `USER_AND_INSTALL_LOCK_CYCLE_CANDIDATE_IDENTIFIED`; `VOID_AIDL_RESULT_LIMITATION_CONFIRMED`; `NO_RISKY_PATCH_APPLIED`; `LOCK_ORDER_AND_PARTIAL_PROGRESS_DESIGN_REQUIRED`.
