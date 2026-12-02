# Stage 8.62 — Package Identity Snapshot and Map Safety Audit

Date: 2026-12-02

## Status

Read-only audit of the pinned Engine source and VeyraVault's existing preparation assertions. No runtime patch.

Pinned Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

Files inspected:
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageManagerService.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/Settings.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageSettings.java`
- VeyraVault `scripts/prepare_workspace.py` Stage 8.53 caller/lock-context assertions.

## Confirmed source facts

### 1. The shared package map is an ArrayMap

In `Settings.java`:
- `mPackages` is declared as `final ArrayMap<String, BPackageSettings>`.
- `BPackageManagerService.mPackages` is an alias to `mSettings.mPackages`.
- The map is guarded by `synchronized (mPackages)` in many Package Manager and Settings paths.
- `Settings.getPackageLPw` mutates package settings while holding the map monitor.
- `Settings.scanPackage()` and `scanPackage(String)` hold the map monitor while scanning/updating package state.
- `updatePackageLP` publishes entries into the same map. Its error path can call `BProcessManagerService.killAllByPackageName(packageName)` while the surrounding `scanPackage(String)` still owns `mPackages`.
- `Settings.removePackage` itself performs `mPackages.remove(packageName)` without acquiring the monitor internally; safety therefore depends on caller context and requires a separate complete call-site audit.

The map is not a ConcurrentHashMap and its direct unsynchronized concurrent reads cannot be assumed safe.

### 2. getAppId is an unsynchronized direct read

Pinned implementation:

```java
public int getAppId(String packageName) {
    BPackageSettings bPackageSettings = mPackages.get(packageName);
    if (bPackageSettings != null)
        return bPackageSettings.appId;
    return -1;
}
```

The method does not synchronize on `mPackages`. The appId field is read from the mutable BPackageSettings object returned by the shared ArrayMap.

### 3. Seven Process Manager call contexts are explicitly asserted

The VeyraVault Stage 8.53 audit currently expects seven calls from `BProcessManagerService` to `BPackageManagerService.getAppId`:

| Process Manager context | Existing lock context |
|---|---|
| `startProcessLocked` — initial appId used to build virtual UID | Before `mProcessLock` |
| `startProcessLocked` — assigning `app.buid` | Inside `mProcessLock` |
| `findProcessRecord` | Inside `mProcessMap` monitor |
| `killAllByPackageName` | Inside `mProcessLock` and PID-list monitor |
| `killPackageAsUser` | Inside `mProcessLock` |
| `getPackageProcessAsUser` | Inside `mProcessMap` monitor |
| `getBUidByPidOrPackageName` fallback | No Process Manager container monitor in this method |

This exact call inventory is currently asserted in `audit_process_manager_call_graph`. It must be updated deliberately if the API contract changes.

### 4. Existing reverse lock paths are real source-level edges

The pinned sources and Stage 8.53 assertions show:
- Package uninstall paths: `mInstallLock -> mPackages -> killPackageAsUser/killAllByPackageName -> mProcessLock`.
- Settings package scan/update: `mPackages -> updatePackageLP -> killAllByPackageName -> mProcessLock`.
- Package UID lookup: `mPackages -> findProcessByPid`.
- After a canonical Process Manager state lock is introduced, PID/map lookups from these paths would enter that state lock while the external monitor is held.

These are source-level lock edges, not reproduced runtime deadlocks.

### 5. Other unsynchronized package-map readers exist

The pinned `BPackageManagerService` also has direct reads outside a local `synchronized(mPackages)` block:
- `getBPackageSetting(String)`
- `getBPackageSettings()`
- `systemReady()` iteration after `scanPackage()`

These methods require their own caller/lifecycle review. Do not silently assume that fixing `getAppId` makes every package-map access safe.

## Why synchronizing getAppId directly is unsafe as a quick fix

Adding `synchronized(mPackages)` inside `getAppId` would create new nested edges in Process Manager call sites that currently hold internal locks:
- `mProcessLock -> mPackages` from start/kill paths;
- `mProcessMap` (or its proposed replacement `mProcessStateLock`) `-> mPackages` from process-record lookup paths.

But existing callers already establish `mPackages -> mProcessLock` and `mPackages -> mProcessStateLock` paths. That would create possible lock cycles:
- `mPackages -> mProcessLock -> mPackages`;
- `mPackages -> mProcessStateLock -> mPackages`.

The direct synchronized-getter change is therefore rejected unless every caller is first moved outside the Process Manager locks and the complete graph is re-proven.

## Design direction for the next stage

Preferred candidate: a versioned immutable package-identity registry, published atomically by Package Manager.

Concept:
- While holding `mPackages` during a successful package-map mutation, publish a new immutable snapshot mapping packageName to immutable `PackageIdentity(packageName, appId, generation)`.
- Readers obtain the current snapshot through an atomic reference without taking `mPackages`.
- Process Manager captures the identity snapshot before taking `mProcessLock` or `mProcessStateLock`.
- ProcessRecord stores the captured appId and package generation; do not reread `mPackages` while holding Process Manager locks.
- Before a new process becomes READY, compare its captured package generation against the current published registry snapshot. If it is stale or absent, abort publication and clean up outside the short-held state lock.
- Uninstall/update increments or replaces the generation as part of the same serialized package-map mutation and kills/retires records associated with the previous generation.
- All registry publication must be centralized so no package-map mutation bypasses generation updates.

This is a design candidate, not an implemented mechanism. The next audit must enumerate every package-map mutation path (including install, update, uninstall, scan failure, removePackage, load and systemReady), determine generation semantics, and prove that the immutable snapshot publication cannot become stale or partially visible.

Alternative candidate: capture appId before entering Process Manager locks and pass it as an explicit immutable argument. This removes nested lock acquisition but alone does not close the race where package uninstall/reinstall occurs between capture and process publication. It is insufficient without a generation/revalidation protocol.

## Additional correctness concern

`BPackageSettings.appId` is mutable state within a settings object. A snapshot must copy the primitive appId and generation under the package-map monitor; it must not expose the mutable BPackageSettings reference as the supposedly immutable identity.

The `mPackages` monitor also protects broader package/component structures and some paths perform filesystem work while holding it. Do not expand its critical sections or introduce additional service callbacks under it.

## Required tests before implementation

1. Concurrent package-map read/write does not expose a partially published package identity.
2. Missing package returns an explicit absent identity; no guessed appId fallback.
3. Install/update increments generation and publishes one atomic new snapshot.
4. Uninstall invalidates the previous generation before stale ProcessRecord can become READY.
5. Process start with old snapshot racing uninstall/reinstall is rejected.
6. Process lookup and kill paths do not acquire `mPackages` while holding `mProcessLock` or `mProcessStateLock`.
7. Static lock-graph test rejects `mPackages -> ProcessManagerLock -> mPackages` cycles.
8. All Settings and Package Manager map mutations are accounted for, including `removePackage` call sites.
9. Existing per-user install state remains distinct from package-level appId identity.
10. Tests cover multiple virtual users sharing the same package appId without cross-user process removal.

## Implementation gate

Not passed. Do not modify `getAppId`, `mPackages`, ProcessRecord or Process Manager runtime code until:
- every package-map writer and unsynchronized reader is inventoried;
- generation semantics are specified for install/update/uninstall/scan recovery;
- the immutable snapshot publication mechanism is selected and compatible with the project's Android/API and Java toolchain;
- the global lock graph remains acyclic;
- stale package-generation start/kill races have deterministic tests.

## Validation boundary

- Pinned source inspection and existing VeyraVault audit-script inspection only.
- No runtime Engine/ProcessManager/PackageManager/Settings/AIDL change.
- No tests, build, CI, APK or physical-device execution.
- No account/session/credential data access.
- No migration, cleanup or data mutation.
- PR #4 remains open and Draft; `main` untouched.
- Status: `MPACKAGES_IS_ARRAYMAP`; `GET_APP_ID_UNSYNCHRONIZED_READ_CONFIRMED`; `LOCKED_GETTER_QUICK_FIX_REJECTED`; `VERSIONED_IMMUTABLE_IDENTITY_SNAPSHOT_PROPOSED`; `IMPLEMENTATION_GATE_NOT_PASSED`.
