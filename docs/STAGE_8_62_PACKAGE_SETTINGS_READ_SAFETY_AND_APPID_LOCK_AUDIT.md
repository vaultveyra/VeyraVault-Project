# Stage 8.62 — Package Settings Read Safety and AppId Lock Audit

Date: 2026-12-02

## Status

Design/source-audit stage only. No runtime patch.

Pinned Engine expected by preparation pipeline:
`ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

Evidence inspected in the VeyraVault repository:
- `scripts/prepare_workspace.py`, Process Manager source-audit section.
- `scripts/test_stage_8_53_process_manager_call_graph_audit.py`, including synthetic Process Manager and Package Manager fixtures.
- Stage 8.59, 8.60 and 8.61 design/audit documents.

Important evidence boundary:
- The Engine source file `BPackageManagerService.java` is fetched into the ephemeral build workspace by the preparation pipeline; it is not present at that path in the VeyraVault repository branch. A direct GitHub content fetch for that upstream Engine path returned 404 because it is not a VeyraVault repository file.
- Therefore this stage verifies the repository's pinned-source audit contract and its synthetic fixtures; it does not claim a fresh direct inspection of the full upstream Java file or runtime behavior.
- The current Stage 8.53 fixture is synthetic and intentionally small. It proves that the audit expects certain source fragments and caller contexts, not that those fixture methods reproduce all upstream semantics.

## Confirmed audit contract

The current preparation audit extracts `BPackageManagerService.getAppId(String packageName)` and requires:
- direct lookup `mPackages.get(packageName)`;
- return of `bPackageSettings.appId` when found;
- `-1` when absent;
- no `synchronized (mPackages)` block inside this method.

The audit also expects exactly seven Process Manager call sites to `BPackageManagerService.get().getAppId(`, with these contexts:

| Context | Current expected location |
|---|---|
| Start process before `mProcessLock` | One call |
| Start process inside `mProcessLock` | One call |
| Find ProcessRecord inside `mProcessMap` monitor | One call |
| Bulk package kill inside process/PID locks | One call |
| Per-user package kill inside `mProcessLock` | One call |
| Get package processes inside `mProcessMap` monitor | One call |
| PID-to-package fallback helper | One call |

This inventory is valuable because it makes lock context explicit. It also shows why simply adding a monitor to `getAppId()` is unsafe without refactoring callers.

## Lock-order analysis

Already-audited Package Manager paths include:
- `mInstallLock -> mPackages -> killPackageAsUser/killAllByPackageName -> mProcessLock`.
- `mPackages -> findProcessByPid`.

Already-audited Process Manager contexts include:
- `mProcessLock -> getAppId()`.
- `mProcessMap` monitor -> `getAppId()`.
- `mProcessLock -> mPidsSelfLocked` monitor -> `getAppId()`.

If `getAppId()` is changed to acquire `mPackages`, the Process Manager contexts can create reverse edges such as:
- `mProcessLock -> mPackages`, opposing existing `mPackages -> mProcessLock`;
- `mProcessMap -> mPackages`, whose full interaction with lifecycle and package operations must be proven;
- `mPidsSelfLocked -> mPackages`, whose interaction with callbacks and lifecycle operations must be proven.

Therefore the existing lock-free `getAppId()` must not be "fixed" by adding `synchronized(mPackages)` in place without moving every call out of incompatible lock contexts or changing the data-access design.

## Candidate remediation strategies

### Preferred first candidate: resolve immutable appId before Process Manager locks

For every Process Manager operation that needs a package appId:
1. Resolve the package setting/appId before entering `mProcessLock`, `mProcessMap`, or PID-list/state locks.
2. Use a package-manager API that returns an immutable scalar snapshot while holding the package settings lock only for the lookup, then release it.
3. Pass the captured appId into private locked helpers; do not call back into Package Manager while Process Manager locks are held.
4. Before committing a destructive action, revalidate that the package/user/process target still matches the operation's captured generation/version, without acquiring `mPackages` under Process Manager locks.
5. Define behavior if package settings change between snapshot and commit: fail/retry outside locks or use a package-settings generation/version token. Do not silently act on a stale appId.

Required refactor candidates:
- `startProcessLocked`: eliminate its in-lock `getAppId()` call and pass a pre-resolved appId into the locked phase.
- `findProcessRecord`: resolve appId before acquiring the process-state lock, then perform map lookup using the captured composite UID.
- `killAllByPackageName`: resolve target appId before acquiring lifecycle/state locks; snapshot matching records under state lock, then release before kill/cleanup.
- `killPackageAsUser`: resolve appId before lifecycle/state locks; ensure only the specified virtual user is affected.
- `getPackageProcessAsUser`: resolve appId before state lock; return immutable/copy snapshots.
- `getBUidByPidOrPackageName`: caller fallback must not consult Package Manager while a process lock is held. Prefer to remove this fallback from security-sensitive identity resolution entirely.
- Any call made before `mProcessLock` should still use a synchronized/snapshot-safe Package Manager read rather than assuming an unsynchronized HashMap is safe.

### Alternative: immutable/concurrent package-settings index

A dedicated concurrent immutable appId index could avoid taking `mPackages` in Process Manager lock contexts, but it requires:
- one authoritative writer path for install/update/uninstall;
- atomic publication of a complete immutable entry;
- correct invalidation/removal semantics;
- versioning to detect stale snapshots;
- memory visibility guarantees supported by the project's Java/Android baseline;
- consistency tests across package replacement, user removal and failed install rollback.

Do not convert `mPackages` itself to a concurrent map without auditing every nested value and every compound operation. A concurrent outer map does not make mutable `BPackageSettings` values or multi-step package lifecycle transactions atomic.

## Required tests before implementation

### Static contract tests
1. Enumerate all `getAppId()` call sites across Process Manager and other Engine services.
2. Reject any `getAppId()` or Package Manager settings lookup inside `mProcessLock`, `mProcessStateLock`, `mProcessMap`, or PID-state lock contexts.
3. Reject any new `mPackages` monitor acquisition from a Process Manager lock context.
4. Verify package appId is resolved before entering Process Manager critical sections and passed into private helpers.
5. Verify package-settings version/generation is checked before destructive commit if snapshot can become stale.
6. Verify missing package, uninstall race and appId reuse fail closed.
7. Verify per-user kill cannot affect another virtual user sharing the same appId.
8. Verify fallback identity lookup never treats package name as proof of Binder caller identity.

### Synthetic behavioral tests
- package removed between appId snapshot and Process Manager commit;
- package reinstalled with a different appId before commit;
- two concurrent installs/replacements;
- per-user clone kill with same package across users;
- bulk package kill racing with process start;
- stale appId snapshot rejected/retried;
- no nested Package Manager callback while Process Manager state lock is held;
- package lookup missing or returning -1 fails safely.

### Runtime validation
Run package install/uninstall/clear/stop and multi-user Clone stress tests on a supported Android runtime before claiming safety. Source fixtures alone are insufficient.

## Required correction to previous stage assumptions

The Stage 8.61 observation that `getAppId()` is an unsynchronized map read remains a source-level consistency concern. It is not yet a demonstrated runtime race. The current preparation audit deliberately rejects adding `synchronized(mPackages)` inside `getAppId()` because caller lock contexts already include Process Manager locks. This guard is a warning against an unsafe local fix, not proof that the current lock-free read is safe.

The preferred remediation is caller refactoring plus a coherent package-settings snapshot/version contract, subject to inspection of the actual pinned upstream writer paths.

## Implementation gate

Not passed. Do not change runtime code until:
- the actual pinned upstream `BPackageManagerService` writer paths and `mPackages` type are inspected in a verified Engine checkout;
- all seven call sites are mapped to exact source methods and lock contexts;
- package-setting mutation/version semantics are known;
- stale snapshot behavior is defined;
- tests cover replacement/uninstall races and virtual-user isolation;
- the full cross-service lock graph remains acyclic.

## Validation boundary

- Repository audit scripts and synthetic fixture review only.
- Direct fetch of upstream Engine source from the VeyraVault repository path returned 404; the source is expected to exist only in the ephemeral prepared Engine workspace.
- No fresh upstream Engine checkout, runtime source change, tests, build, CI, APK or physical-device execution.
- No account/session/credential data access.
- No migration, cleanup or data mutation.
- PR #4 remains open and Draft; `main` untouched.
- Status: `GET_APP_ID_CALL_CONTEXTS_INVENTORIED`; `SYNCHRONIZED_GET_APP_ID_REJECTED_AS_UNSAFE_LOCAL_FIX`; `IMMUTABLE_APPID_SNAPSHOT_CANDIDATE`; `UPSTREAM_WRITER_PATHS_NOT_REINSPECTED`; `IMPLEMENTATION_GATE_NOT_PASSED`.
