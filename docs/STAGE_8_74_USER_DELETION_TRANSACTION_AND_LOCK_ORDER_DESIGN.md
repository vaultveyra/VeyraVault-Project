# Stage 8.74 — Virtual User Deletion Transaction and Lock-Order Design

Date: 2026-12-02

## 1. Scope and source baseline

This is a design-only stage. It reconciles the Stage 8.73 source findings with the actual VeyraVault host Clone-removal path.

Pinned Engine: ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820.

Relevant pinned source facts:
- BUserStatus currently contains ENABLE, DISABLE.
- BUserInfo.writeToParcel/readFromParcel persists the enum by ordinal.
- BUserManagerService.exists reads mUsers under the mUsers monitor.
- BUserManagerService.createUser holds mUserLock and calls exists.
- BUserManagerService.deleteUser holds mUserLock and mUsers while invoking Package Manager, then removes user metadata and recursively deletes internal/external user roots.
- BPackageManagerService.deleteUser holds mPackages while iterating and invoking uninstallPackageAsUser.
- Normal uninstallPackageAsUser acquires mInstallLock then mPackages, and calls isInstalled, which reaches User Manager exists.
- The pinned AIDL method IBUserManagerService.deleteUser(int) is void; the fake-framework wrapper is also void and catches/logs exceptions.

The source-level lock inversion is therefore:
- User-delete path: mUserLock -> mUsers -> mPackages -> mInstallLock.
- Normal uninstall path: mInstallLock -> mPackages -> mUsers (via isInstalled/exists).
At minimum, mPackages -> mInstallLock is inverted against the normal mInstallLock -> mPackages order. The additional User Manager lock acquisition widens the cycle. This is a lock-cycle candidate established by source order, not a reproduced deadlock.

## 2. Important VeyraVault scope distinction

The audited VeyraVault host UI removes one Clone through:
MainActivity.confirmUninstallClone / runBatchUninstall -> EngineOperationQueue -> Engine.uninstallClone -> AsyncCloneRepository.removeClone.

The host wrapper verifies Engine-reported package absence and absence of the four managed per-user data roots before the repository removes profile data and the CloneStore row. It does not call the whole virtual-user AIDL deleteUser method in this audited UI path.

Consequently, Stage 8.73's whole-user deletion issue must not be described as a confirmed defect in every ordinary VeyraVault Clone uninstall. It is an Engine user-lifecycle defect candidate and remains relevant to any future whole-Space/user deletion, cleanup, rollback, or internal Engine caller that invokes BUserManager.deleteUser.

## 3. Required state machine

The current ENABLE/DISABLE model has no durable in-progress deletion state. Proposed additive state:

ENABLE -> DELETING -> (removed)

- Append DELETING to the end of BUserStatus; do not reorder or renumber existing enum values because parcel serialization stores ordinals.
- Persist the DELETING tombstone before any package or filesystem cleanup.
- Make normal user-facing/package-creation operations reject DELETING users.
- Keep the tombstone visible to recovery and administrative cleanup code.
- If cleanup fails or the process crashes, retain DELETING and retry idempotently; never silently convert a partial cleanup into a missing user.

exists() semantics must be decided deliberately. A simple change to return false for DELETING would cause the existing uninstallPackageAsUser path to short-circuit via isInstalled -> exists, skipping the very cleanup needed to finish deletion. Therefore deletion requires a private/internal package-cleanup path that can operate on a DELETING user while ordinary install/launch paths reject it. Do not overload the current boolean existence API without auditing all call sites.

## 4. Proposed transaction coordinator

A future implementation should use a single coordinator with explicit phases:

1. Begin / tombstone
   - Under the user lifecycle lock, validate the exact user identity and reject reserved/system users.
   - Change the record to DELETING and persist it atomically.
   - If persistence fails, stop before destructive work.
   - Release all User Manager locks before calling Package Manager or filesystem code.

2. Freeze new work
   - Normal package install, launch, clear-data, and new Clone allocation for this user must reject DELETING.
   - Audit every call site of exists, getUserInfo, createUser, and package installation to ensure no new package state can enter after the tombstone.
   - The cleanup coordinator receives a narrowly scoped internal authorization to finish uninstalling packages for this DELETING user.

3. Package cleanup
   - Acquire mInstallLock first, then mPackages; do not acquire either while holding mUserLock or mUsers.
   - Snapshot package identities under the package lock and perform per-user cleanup using an internal helper that does not reject the DELETING state.
   - Return a typed result for every package: REMOVED, NOT_INSTALLED, RETRYABLE_FAILURE, or INDETERMINATE.
   - On any failure/unknown result, stop or record partial progress, release package locks, and retain the DELETING tombstone plus both user roots.
   - Do not remove package metadata/components or report success unless the underlying cleanup outcome is confirmed.
   - Ensure the per-package operation remains idempotent so retries can safely process packages already removed.

4. User-root cleanup
   - Only after all package outcomes are confirmed, validate the internal and external user roots independently against their exact trusted parent roots.
   - Reject symlinked root/target/ancestors and path escapes; perform post-delete absence checks.
   - If one root deletion succeeds and the other fails, keep DELETING; retry must tolerate the already-absent root.
   - Do not hold user/package state monitors during recursive filesystem deletion.

5. Commit
   - Remove the DELETING record from the persisted user-info snapshot only after both roots are confirmed absent.
   - Make persistence ordering explicit: write the candidate user-info state atomically first; only then publish the matching in-memory map mutation, or otherwise restore the tombstone on failure.
   - If final metadata commit fails, retain/restore DELETING in memory and on disk; do not allow numeric user ID reuse.

6. Recovery
   - At service startup, discover DELETING tombstones after required services and storage roots are ready.
   - Queue idempotent recovery; do not execute package IPC, recursive deletion, or callbacks while holding User Manager map locks.
   - Preserve tombstones when recovery cannot establish a definite result.

## 5. Lock-order contract proposal

The only proposed nested order for the package-cleanup phase is:

mInstallLock -> mPackages

User metadata reads needed for package decisions must either:
- be taken before entering this package-lock section and passed as immutable snapshots, or
- be accessed through a lock-free/immutable state snapshot, or
- use a carefully documented mInstallLock -> mPackages -> mUsers order only after every reverse edge has been eliminated by call-graph audit.

The preferred design is to avoid taking mUsers while holding mPackages at all. No User Manager lock may be held while entering Package Manager. No filesystem recursion, Binder IPC, callback, or long-running process kill should occur while holding the short-lived user-map lock. This contract is provisional until all lock call sites and callbacks are audited.

## 6. Result API and compatibility

Do not change existing AIDL method return types in place.

Proposed additive API:
- Keep void deleteUser(int userId) for existing binary/source compatibility, delegating to the new coordinator and logging a structured failure.
- Append a new result-bearing AIDL method, e.g. DeleteUserResult deleteUserWithResult(int userId), and append its transaction declaration after existing methods.
- Result should include a stable status enum, user ID, failed package (when safe to expose), completed package count, pending package count, internal-root state, external-root state, and retryability.
- Add a typed internal Package Manager result method; do not rely on a void per-user uninstall call to infer success.
- Update the fake-framework wrapper with an additive result-bearing method. Existing void wrapper must not report success merely because the Binder call returned normally.
- Confirm generated AIDL transaction compatibility and serialization on the project's minimum Android/API level before implementation.

## 7. Persistence and partial-progress rules

- saveUserInfoLocked() currently logs write failures rather than returning a result. The deletion transaction must use a result-bearing persistence helper and must not proceed after an unconfirmed tombstone write.
- Appending a status enum value is ordinal-compatible only if existing values remain in their exact order and the new value is appended.
- A persisted DELETING tombstone is the durable retry marker. Per-package package-manager state plus idempotent cleanup may provide progress recovery; if that is insufficient, add an atomic progress journal keyed by exact user identity and package identity.
- Never release/reuse the user ID while any package metadata, user root, or uncertain cleanup outcome remains.
- A crash after internal-root deletion but before external-root deletion must leave a retryable tombstone.

## 8. Required tests before implementation can be considered complete

1. Lock-order stress: user deletion concurrent with install, per-user uninstall, clear-data, create-user and user lookup; assert bounded completion/no deadlock.
2. Fail package cleanup at first, middle and last package; assert DELETING tombstone and both user roots remain.
3. Restart after tombstone persisted but before package cleanup; recovery resumes.
4. Restart after some packages removed; retry skips confirmed absent packages and preserves remaining state.
5. Internal-root deletion succeeds while external-root deletion fails; tombstone remains and retry succeeds.
6. Symlinked internal root, external root, target and ancestor; cleanup fails closed without touching outside paths.
7. User-info AtomicFile write failure when setting DELETING and when committing removal; no destructive work before tombstone persistence and no ID reuse on commit failure.
8. Existing ENABLE/DISABLE parcel ordinal compatibility and old AIDL method compatibility.
9. Existing VeyraVault per-Clone uninstall path remains unchanged and continues to require exact Engine absence postconditions.

## 9. Implementation decision for Stage 8.74

Design only; no Engine transformation or Java source patch was applied. A narrow patch to merely move one synchronized block or change exists() would be unsafe because it could either retain the lock inversion or make the cleanup path skip packages for a DELETING user.

Next implementation stage must first inventory every lock acquisition and every user-state predicate in the pinned Engine call graph, then implement the typed package cleanup coordinator and tombstone in a disposable fixture before wiring the transformation into prepare_workspace.py.

No Java compilation, fixture execution, Build, CI, APK, emulator or device execution is claimed. No user Clone data, profiles, accounts, credentials, tokens or sessions were accessed or deleted. Upstream Engine source/pin was not modified. PR #4 remains open and Draft; main remains unchanged.

Status: WHOLE_USER_DELETE_STATE_MACHINE_DESIGNED; LOCK_ORDER_CONTRACT_PROPOSED_NOT_FULLY_AUDITED; TYPED_OUTCOME_AND_RETRY_PROTOCOL_DESIGNED; NO_ENGINE_CODE_PATCH_APPLIED; IMPLEMENTATION_REQUIRES_CALL_GRAPH_AND_FIXTURE_STAGE.
