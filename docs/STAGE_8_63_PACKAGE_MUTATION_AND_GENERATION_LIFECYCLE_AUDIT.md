# Stage 8.63 — Package Mutation and Generation Lifecycle Audit

Date: 2026-12-02

## Status

Read-only lifecycle audit. No runtime patch.

Pinned Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

Files inspected:
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/Settings.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageManagerService.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageInstallerService.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageSettings.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java`
- VeyraVault `scripts/prepare_workspace.py` Stage 8.53 assertions.

## Complete mutation paths found in the pinned source

### A. Package map writers

The direct package map writer sites found in the inspected Settings/Package Manager source are:

1. `Settings.updatePackageLP(File)`: `mPackages.put(packageName, bPackageSettings)` after deserializing package settings and optionally refreshing a system package.
2. `Settings.removePackage(String)`: `mPackages.remove(packageName)`.
3. `Settings.getPackageLPw(...)`: does not insert into `mPackages`; it reads an existing record or creates/assigns an appId to a new detached `BPackageSettings` and returns it.
4. `BPackageManagerService.installPackageAsUserLocked(...)`: mutates per-user `userState` on the detached/existing settings object, persists it, then calls `mSettings.scanPackage(packageName)`, which reloads and publishes the package settings through writer #1.
5. `BPackageManagerService.uninstallPackageAsUser(...)`: on last-user removal, calls writer #2; otherwise mutates `userState` and saves the package settings without removing the package-level map entry.
6. `BPackageManagerService.uninstallPackage(...)`: removes the package-level map entry through writer #2 after iterating user uninstall operations.
7. `Settings.scanPackage()`: scans directories and delegates to writer #1; it does not explicitly remove every map entry whose directory is absent.
8. `Settings.updatePackageLP` error recovery: deletes the package directory, calls `removePackage`, kills package processes and sends uninstall notification. This is a package-map removal path as well as a filesystem recovery path.
9. `Settings.getPackageLPw` / `registerAppIdLPw`: mutate the separate `mAppIds` and `mCurrUid` identity-allocation state, but do not publish a package-map entry at that point.

No other direct `mPackages.put/remove/clear` site was found in the complete inspected `Settings.java` and `BPackageManagerService.java` files. This is bounded to the pinned source files and must be rechecked if the Engine revision changes.

### B. Package identity versus per-user install state

`BPackageSettings` contains:
- package-level `pkg` metadata;
- package-level `appId`;
- `installOption`;
- mutable per-user `userState` map.

The package identity used by Process Manager is packageName + appId, while installed/stopped/hidden flags are per virtual user.

Therefore:
- Installing the same package for another virtual user must not create a new package-level generation solely because that user's installed bit changes.
- Uninstalling one user while other user states remain must not invalidate other users' process identity.
- Full package removal, package metadata replacement, appId reassignment, or a failed/corrupt package recovery that removes the package entry must invalidate the previous package generation.
- A per-user stop/clear operation is not a package-identity replacement. It still needs per-user process retirement, but must not invalidate the package identity shared by other virtual users.

## Detailed lifecycle observations

### Install / update
1. `installPackageAsUser` serializes installation with `mInstallLock`.
2. `getPackageLPw` reads an existing package under `mPackages`, copying appId and sharing the userState reference into a new detached settings object; for a new package it allocates an appId.
3. The method kills the target user's existing process before invoking installer executors.
4. Installer executors create user/package directories and copy package files.
5. On successful executor result, installed user state is set and saved under `mPackages`.
6. `scanPackage(packageName)` reloads package settings from disk and publishes them into `mPackages`.
7. Package monitor callback is then emitted.

Generation consequence:
- Do not publish a new READY identity merely when `getPackageLPw` allocates an appId or when installer work starts.
- The package identity snapshot should be published only after successful package settings reload and successful map publication.
- For an update of an already-installed package, the old generation must be marked RETIRING before old processes can be considered valid for the replacement; the new generation becomes READY only after the new package metadata is durably installed and published.
- The current flow kills the target user's process before installer completion. A failed install returns an error before `scanPackage`, so the prior package map entry may remain while its old user process has already been killed. This is a behavior to preserve or explicitly redesign; do not silently publish a new generation on a failed install.

### Per-user uninstall
- The method holds `mInstallLock` and `mPackages`.
- It calls `killPackageAsUser(packageName, userId)`.
- It invokes installer removal executors.
- If last user, it removes the package map entry; otherwise it removes only that user's state and saves.
- It emits `onPackageUninstalled`.

Generation consequence:
- Non-last-user uninstall: keep package-level generation unchanged; retire only that virtual user's process records.
- Last-user uninstall: invalidate the package-level generation so no stale ProcessRecord can become READY.
- The existing code checks installer result `i < 0` but the branch is empty and continues with map/user-state mutation. This is a source-level error-handling defect candidate: the in-memory package state can be removed even when the filesystem executor reports failure. A future generation protocol must follow the actual committed map state and separately report/repair filesystem inconsistency; do not claim filesystem success from map removal alone.

### Full uninstall
- Holds `mInstallLock` and `mPackages`.
- Kills all package processes.
- Iterates user IDs and invokes per-user uninstall executors.
- It skips callback for a user when executor result is negative, but after the loop removes the package map entry and components regardless.
- Thus package-map removal can occur even if one or more per-user filesystem removal operations failed.

Generation consequence:
- Package-level generation becomes unavailable when the map entry is removed, regardless of partial filesystem cleanup outcome.
- The state should record a cleanup-pending/error condition separately if the architecture later supports it; do not leave a READY identity because files may remain.
- This is not permission to delete more files or run cleanup during this audit.

### Scan / recovery
- `scanPackage()` holds `mPackages` while iterating app directories and calling `scanPackage(packageName)`.
- `scanPackage(packageName)` also synchronizes on `mPackages`; Java monitor reentrancy makes this nested acquisition reentrant, not a second independent lock.
- `updatePackageLP` loads a serialized `BPackageSettings`, may refresh a system package if source path changed, then saves and puts it into `mPackages`.
- System package refresh calls `killAllByPackageName` while the package-map monitor is held, then reparses/rebuilds package metadata and returns to map publication.
- On any Throwable, recovery deletes the app directory, removes the package map entry, kills all package processes, and notifies uninstall while still inside the scan monitor path.
- `scanPackage()` does not itself reconcile map entries against missing directories. A removed directory not encountered in the scan loop can leave a stale map entry unless another path explicitly removes it.

Generation consequence:
- Successful metadata replacement must publish a new package generation.
- A scan of unchanged metadata should preserve generation; otherwise every process scan/reconciliation would spuriously invalidate all running Clone processes.
- Corrupt package removal must invalidate the generation before any subsequent process can become READY.
- Directory absence reconciliation is currently not implemented by this scan loop; do not infer it exists.

## Separate appId persistence concern

`Settings.getPackageLPw` calls `registerAppIdLPw` for a new package while holding `mPackages`. `registerAppIdLPw` updates `mAppIds` and calls `saveUidLP()`. `saveUidLP()` builds `pkgName` from current `mPackages.keySet()` and removes any `mAppIds` key not present in that map.

Because a newly allocated package has not yet been inserted into `mPackages` at this point, the just-created `mAppIds` mapping can be removed from the in-memory `mAppIds` map during this save. The detached `BPackageSettings.appId` remains assigned, but the UID persistence map may no longer contain the new package mapping. This is a source-level persistence consistency defect candidate and needs a dedicated test/review; it must not be silently mixed into the Process Manager lock patch.

Also, `mAppIds` has its own synchronization in load paths, while register/save access it under the `mPackages` monitor. Its full lock and persistence contract has not been audited in this stage.

## Generation protocol proposal

Use a package-level generation plus availability state, separate from per-user installed state:

`PackageIdentity(packageName, appId, generation, state)`

States:
- `ABSENT`: no published package identity.
- `READY`: package metadata is committed and may be used for process creation.
- `RETIRING`: old generation is no longer eligible for new process publication; old process records are being retired.
- `ERROR/RECOVERY_REQUIRED`: package map/filesystem state is inconsistent; fail closed for new process starts until reconciliation succeeds.

Rules:
1. Generation is monotonic for each package name and must not be reused after uninstall/reinstall, even if appId is reused.
2. A new package install publishes READY only after installer success, package settings reload, and map insertion all succeed.
3. Existing package update transitions old generation to RETIRING before replacing metadata; new generation is published only after successful durable update and map publication.
4. If update fails and old package metadata/map remains valid, a controlled rollback may restore old generation only after verifying the old package files/settings remain intact. Otherwise remain ERROR/ABSENT and fail closed.
5. Last-user/full uninstall transitions to RETIRING before process retirement and to ABSENT after map removal. Filesystem cleanup failure is tracked separately and cannot restore old READY identity.
6. Non-last-user uninstall changes only per-user installed state and retires only that user's processes; package generation remains unchanged.
7. Corrupt scan recovery invalidates old generation before map removal and keeps the package unavailable until a later successful scan/reinstall publishes a new generation.
8. Unchanged scan must not increment generation.
9. ProcessRecord captures appId + package generation + virtual userId + unique process incarnation. READY publication revalidates both package generation and per-user installed state without acquiring `mPackages` while Process Manager locks are held.
10. No process may become READY from a stale snapshot after uninstall/update. Use an atomic registry read/revalidation or a transaction/epoch protocol; the final implementation mechanism remains undecided.

## Important lock-order constraint

Current package install/uninstall/scan paths call Process Manager while holding `mPackages` (and often `mInstallLock`). The immutable package-identity registry must not require Process Manager to acquire `mPackages` in reverse order. Registry publication must be a short in-memory operation while the package mutation is serialized; Process Manager reads the atomic snapshot without taking the package monitor.

However, the current lifecycle sequence calls `killPackageAsUser` / `killAllByPackageName` before some package map mutations. A future design must explicitly coordinate RETIRING publication and process termination without adding a reverse lock edge or holding the short Process Manager state lock across process kill/Binder/notification/filesystem operations.

## Required tests before implementation

1. New install does not publish READY before installer success and map insertion.
2. Failed install does not publish a new package generation.
3. Existing package update invalidates old generation before replacement and publishes exactly one new READY generation after commit.
4. Same package installed for another virtual user does not increment package-level generation.
5. Non-last-user uninstall preserves package generation and other users' process identity.
6. Last-user uninstall invalidates package generation and blocks stale process publication.
7. Full uninstall with partial filesystem executor failure leaves package identity unavailable and records/returns failure state.
8. Corrupt scan recovery invalidates generation before stale process can be published.
9. Unchanged scan preserves generation.
10. Missing-directory reconciliation behavior is explicitly tested or documented as unsupported.
11. Old ProcessRecord generation cannot be accepted after uninstall/reinstall even if packageName/appId/PID are reused.
12. New install after uninstall receives a strictly newer generation even if appId is reused.
13. AppId allocation/persistence test proves a newly allocated mapping survives `saveUidLP`.
14. Multi-user and sharedUserId cases preserve current appId semantics without cross-user invalidation.

## Implementation gate

Not passed. Do not patch runtime code until:
- package writer and mutation call-site inventory is reviewed against every supported install/uninstall path;
- per-user versus package-level generation semantics are approved;
- installer partial-failure semantics are specified;
- appId persistence candidate is separately triaged;
- a lock-free/atomic package identity publication mechanism compatible with the Android/API and Java toolchain is selected;
- the race between RETIRING, process kill and new process READY publication has deterministic tests.

## Validation boundary

- Pinned source inspection only; no source files changed.
- No Engine/ProcessManager/PackageManager/Settings/AIDL runtime change.
- No tests, build, CI, APK or physical-device execution.
- No account/session/credential data access.
- No migration, cleanup or data mutation.
- PR #4 remains open and Draft; `main` untouched.
- Status: `PACKAGE_WRITER_PATHS_INVENTORIED`; `PER_USER_VS_PACKAGE_IDENTITY_SEPARATED`; `GENERATION_PROTOCOL_PROPOSED`; `APP_ID_PERSISTENCE_DEFECT_CANDIDATE_FOUND`; `IMPLEMENTATION_GATE_NOT_PASSED`.
