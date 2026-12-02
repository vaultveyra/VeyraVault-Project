# Stage 8.75 — Exact Clone Cleanup Isolation, Account Ownership, and User/Package Lock Call-Graph Audit

Date: 2026-12-02

## 1. Scope and governing invariant

This stage records the user's explicit requirement:

> Removing one Clone must remove only that exact Clone's identity and data. It must not remove another Clone of the same package, a different package that happens to use the same numeric user ID, global settings, or data still shared by another installed Clone.

The only safe host-side Clone identity is the composite pair:

`(packageName, userId)`

Neither package name alone nor numeric user ID alone is a sufficient deletion key.

This is an audit/design stage. No Engine source transformation or Java implementation change was made.

## 2. VeyraVault ordinary Clone-uninstall path

Pinned VeyraVault branch head before this stage: `cacbb9f24f49b350332ad001f3302e86b909dec1`.

The audited ordinary single/batch Clone path remains:

`MainActivity -> EngineOperationQueue -> Engine.uninstallClone(packageName, userId) -> AsyncCloneRepository.removeClone(...)`

The host wrapper does not treat a successful reflection return as proof. It requires:
- an explicit Engine query result of `false` for the exact package/user installation; and
- confirmed absence of the four managed per-user data directories: internal data, Device-Encrypted data, external Android/data, and external Android/obb.

The shared APK/app directory is intentionally excluded from this per-user absence check because another Clone of the same package may still use it.

The audited repository cleanup then runs under the CloneStore class monitor and, in order:
1. validates the exact `(packageName, userId)` row exists;
2. strictly validates pending reservations;
3. removes the exact typed ProfileDocument entry;
4. removes the exact legacy ProfileStore override;
5. removes the exact ProfileRuntimeStatusStore readback entry;
6. removes the exact CloneStore row last.

If any cleanup commit fails, the registry identity is retained. The final row removal is not attempted until the earlier exact-profile cleanup steps report success.

## 3. Exact-isolation evidence already present

The current instrumentation test `removeCloneCleansExactTypedLegacyAndReadbackDataBeforeRegistryRelease` seeds:
- target `com.example.cleanup#7`;
- same-package sibling `com.example.cleanup#8`;
- different-package/same-numeric-user neighbor `com.example.neighbor#7`;
- global typed and legacy profiles;
- typed and legacy per-Clone profiles and runtime readback records for all three Clone identities.

It asserts that deleting the target removes only its registry row, typed profile, legacy override and readback record, while the global profile and both neighboring Clone records/fingerprints survive.

The source implementations use exact composite keys:
- CloneStore removal compares both package name and user ID.
- ProfileDocumentStore and ProfileStore derive the exact `packageName#userId` key and remove only that JSON object.
- ProfileRuntimeStatusStore validates the stored package name and user ID before removing that exact key.

This is good existing host-side isolation coverage. It is not proof that every Engine-owned or Android-launcher-owned datum is already cleaned.

## 4. Important remaining Clone-specific cleanup gaps

### 4.1 Android launcher shortcuts

`ShortcutHelper.addCloneToHome` creates a shortcut with the exact ID `packageName + "_" + userId`. The audited Clone-removal path does not call a corresponding shortcut-removal/retirement operation.

Therefore a pinned Home-screen shortcut can remain after its Clone has been removed. This is a confirmed source-level cleanup gap, not a runtime observation.

Required follow-up:
- add an exact-ID shortcut retirement/removal operation;
- never remove shortcuts by package name alone;
- preserve shortcuts for same-package sibling Clone IDs and all unrelated apps;
- handle Android API-level differences and launcher behavior;
- verify the shortcut is no longer actionable and does not accidentally resolve to another Clone after ID reuse.

Do not claim this is fixed until implementation and Android-version tests exist.

### 4.2 AccountManager records and authenticator-owned data

Pinned Engine `BAccountManagerService` stores a global `mUserAccountsMap` keyed by numeric user ID in `BEnvironment.getAccountsConf()`. Each user bucket contains accounts, visibility mappings, user data and auth-token data.

The pinned `onPackageUninstalled(packageName, isRemove, userId)` callback only reloads the authenticator cache. It does not remove account records or package visibility entries from the persisted account map.

This is a confirmed source-level gap in package-uninstall cleanup. However, deleting the entire numeric user bucket is unsafe: the bucket is user-scoped and can contain account data/visibility used by more than one app. The account map is not keyed by the Clone composite identity.

Required follow-up:
- audit `BAccount`, account authenticator ownership, per-package visibility, auth-token caches and outstanding sessions;
- identify account rows that are provably owned by the removed package, separately from accounts merely visible to or consumed by it;
- remove only records with proven target-package ownership;
- invalidate only related package/user token-cache and session entries;
- preserve accounts and visibility used by other packages;
- if ownership cannot be proven, retain the record and report cleanup as incomplete/indeterminate rather than deleting the whole user bucket.

No account names, passwords, user data or tokens were read from a live user installation in this audit.

### 4.3 Shared package APK

The pinned Engine per-user uninstall computes whether to remove the shared app directory from the package's remaining user-state count. The preparation patch also guards shared APK deletion paths.

Required invariant:
- if another Clone of the same package remains installed, preserve the shared APK/app directory;
- remove the shared APK only after the last installed user for that package is confirmed absent;
- never use a same numeric user ID belonging to another package as a reason to retain or delete the wrong package binary.

A dedicated fixture must cover both the sibling-remains and last-Clone-removed cases.

### 4.4 Global and neighboring settings

Global profile/settings are not part of Clone cleanup and must remain unchanged. The current exact-key profile cleanup and existing test cover global preservation plus both neighboring identity shapes. Future per-Clone settings stores must join the cleanup inventory before any registry identity can be released.

## 5. Whole-user deletion is a separate operation

Do not use `IBUserManagerService.deleteUser(userId)` as the implementation of the ordinary “remove this app Clone” action. Whole-user deletion iterates package state and deletes user roots; its scope is materially broader than one package/user Clone cleanup.

The Stage 8.74 whole-user deletion transaction design remains separate. It must not be used to justify deleting unrelated app data during an ordinary Clone uninstall.

## 6. Pinned Engine user-state and lock call-site audit

Pinned upstream: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`.

Source files and blob IDs inspected:
- `BUserManagerService.java`: `4a256a18fb7ef21a39ea2833e37c6aefd6d32552`
- `BPackageManagerService.java`: `d5d0a05f8ce3348ed18b7f46ca98127cbb11ab12`
- `BPackageInstallerService.java`: `2454921d840270824f58cfa71ab4ac90d011b26c`
- `BAccountManagerService.java`: `ed08606ac8405f2a4ae3f6c842c4fe17bf88bafb`

### User Manager lock usage

- `getUserInfo` takes `mUserLock`.
- `createUser` takes `mUserLock`, then calls `exists` (which takes `mUsers`), and may call `getUserInfo`.
- `exists`, `getUsers`, and `getAllUsers` take `mUsers`.
- `deleteUser` takes `mUserLock` and `mUsers`, then enters Package Manager before removing user metadata and deleting internal/external user roots.
- `scanUserL` takes `mUserLock` and later `mUsers`.
- `createUserLocked` publishes with `mUsers.put` while the caller owns `mUserLock`; the map mutation itself occurs before its nested `synchronized(mUsers)` used for persistence. Readers of `exists` synchronize on `mUsers`, so the two-monitor publication model is not a single consistent map-lock regime.

### Package Manager lock and user-state call sites

- `installPackageAsUser` takes `mInstallLock`; its locked implementation calls `sUserManager.exists(userId)` and may call `createUser(userId)`.
- `uninstallPackageAsUser` takes `mInstallLock` then `mPackages`; while both are held it calls `isInstalled`, which calls `exists` and then takes `mPackages`.
- `uninstallPackage` takes `mInstallLock` then `mPackages`.
- `BPackageManagerService.deleteUser` takes `mPackages` and calls `uninstallPackageAsUser` from inside that monitor.
- Several query methods call `exists` before entering `mPackages`; `isInstalled` does the same.
- `clearPackage` calls `isInstalled` before process termination and package-data cleanup; it does not use the same explicit `mInstallLock -> mPackages` wrapper as uninstall.
- The package-manager file contains many `exists` checks; changing `exists` to return false for a DELETING user would cause install logic to attempt `createUser` unless every create/install/cleanup caller is separately designed.

### Lock-cycle candidate

A source-level cycle remains:
- user deletion owns `mUserLock/mUsers`, enters Package Manager and owns `mPackages`, then calls per-user uninstall which needs `mInstallLock`;
- a concurrent install/uninstall can own `mInstallLock` and call `exists`, which needs `mUsers`.

This gives a possible `mUsers -> mPackages -> mInstallLock -> mUsers` cycle (and a direct `mPackages -> mInstallLock` versus `mInstallLock -> mPackages` inversion). This is a source-level lock-order candidate only; no deadlock was reproduced at runtime.

### User-state predicate decision

A DELETING tombstone cannot safely be implemented by changing `exists(userId)` to false. The pinned install path automatically creates a missing user under `mInstallLock`; it could recreate the same numeric user while deletion is incomplete.

Before implementation, all operations need explicit semantics:
- normal launch/install/clear-data and new package provisioning reject DELETING;
- internal deletion cleanup can still address the tombstoned user;
- reads distinguish ACTIVE, DELETING, ABSENT and UNKNOWN as appropriate;
- no user ID is reused while deletion is partial or indeterminate;
- package cleanup owns the canonical package-lock order and never re-enters User Manager while holding a conflicting lock.

## 7. Required tests before calling exact Clone deletion complete

1. Delete `packageA#user7`; prove `packageA#user8`, `packageB#user7`, global settings and all unrelated records remain unchanged.
2. Remove one Clone while a same-package sibling remains; shared APK remains present and sibling launches.
3. Remove the last Clone for a package; shared APK removal is confirmed only after the last user-state is absent.
4. Retire only the exact shortcut ID; sibling and unrelated shortcuts remain.
5. Seed accounts owned by the target authenticator package, accounts merely visible to it, and accounts used by another app; prove only provably target-owned records are removed.
6. Verify auth-token cache and outstanding account sessions for the removed package are invalidated without clearing other user/account buckets.
7. Inject failure after each cleanup stage; the Clone registry identity remains reserved until every required target-owned cleanup stage has a confirmed outcome.
8. Retry after process restart; completed steps are idempotent and unrelated Clone records remain intact.
9. Preserve existing exact-profile isolation instrumentation and ordinary Clone-uninstall postcondition checks.
10. Lock stress for whole-user deletion concurrent with install, uninstall, clear-data, create-user and user lookups.

## 8. Stage 8.75 decision

- Exact composite Clone identity is mandatory for every host-side cleanup key.
- Existing host cleanup correctly isolates typed profile, legacy profile, runtime readback and CloneStore row.
- Shared APK must be retained while any same-package Clone remains.
- Two additional Engine/OS cleanup gaps are now explicitly recorded: package-owned AccountManager data is not cleaned by the uninstall callback, and pinned Home-screen shortcuts are not retired by the host removal path.
- Do not broaden cleanup to the entire virtual user account bucket or all shortcuts for a package.
- Keep ordinary Clone uninstall separate from whole-user deletion.
- Do not patch lock ordering or DELETING behavior until a disposable full call-graph fixture and typed cleanup outcomes are ready.

No Engine source transformation, Java source patch, tests, Build, CI, APK, emulator or physical-device execution was performed in this stage. No live user Clone data, profiles, accounts, credentials, tokens or sessions were accessed or deleted. No write to main was made by this stage. At final verification the main branch endpoint reported head 891f34d6aef19843aa80f0b89826a1755345d958, while the PR #4 API base object still reported 12fd8a1c0c1217a1a08157ff7f217e63f3db67d1; this base-ref discrepancy is recorded rather than treated as synchronized. PR #4 remains open and Draft.

Status: EXACT_CLONE_IDENTITY_RULE_RECORDED; HOST_PROFILE_CLEANUP_ISOLATION_CONFIRMED_IN_SOURCE_AND_EXISTING_TEST; PINNED_SHORTCUT_CLEANUP_GAP_IDENTIFIED; ACCOUNTMANAGER_PACKAGE_OWNERSHIP_CLEANUP_GAP_IDENTIFIED; SHARED_APK_SIBLING_RETENTION_REQUIRED; USER_LOCK_CALL_GRAPH_EXPANDED; NO_RISKY_ENGINE_PATCH_APPLIED.
