# Stage 8.61 — Cross-Service Lock Order and Caller Audit

Date: 2026-12-02

## Status

Read-only cross-service lock-edge audit. No runtime patch.

Pinned Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

Reviewed VeyraVault preparation/audit sources:
- `scripts/prepare_workspace.py`: `audit_process_manager_call_graph`, `audit_worker_stale_record_call_sites`, `harden_worker_process_map_cleanup`.
- Stage 8.52 PID-list source fixture tests.
- Stage 8.53 Process Manager caller/call-graph source fixture tests.
- Stage 8.59 state-container/lifecycle audit.
- Stage 8.60 proposed canonical state-lock contract.

## Findings: known cross-service lock edges

The existing Stage 8.53 call-graph audit explicitly identifies the following lock nesting and call paths. These are source-level edges, not runtime deadlock reproductions.

| Caller path | Locks held before Process Manager call | Process Manager edge |
|---|---|---|
| Package Manager per-user uninstall | `mInstallLock -> mPackages` | `killPackageAsUser -> mProcessLock` |
| Package Manager uninstall | `mInstallLock -> mPackages` | `killAllByPackageName -> mProcessLock` |
| Settings package scan/update | `mPackages` | `updatePackageLP -> killAllByPackageName -> mProcessLock` |
| Package Manager UID lookup | `mPackages` | `findProcessByPid -> proposed mProcessStateLock` |
| Activity Manager service peek | `userSpace.mActiveServices` | `ActiveServices.peekService -> findProcessRecord -> proposed mProcessStateLock` |
| Process Manager lifecycle methods | `mProcessLock` | proposed `mProcessStateLock` |

Consequently, a future canonical state lock would be reached through multiple upstream lock contexts. The proposal's local order `mProcessLock -> mProcessStateLock` is necessary but does not, by itself, prove the complete system lock graph is acyclic.

## Existing source observations

### Package Manager / Settings
- `uninstallPackageAsUser` holds `mInstallLock`, then `mPackages`, before calling `killPackageAsUser`.
- `uninstallPackage` holds the same two locks before calling `killAllByPackageName`.
- `Settings.scanPackage` holds `mPackages` while invoking `updatePackageLP`; the latter has two call sites to `killAllByPackageName`.
- `getPackagesForUid` holds `mPackages` while invoking `findProcessByPid(getCallingPid())`.
- `BPackageManagerService.getAppId(String)` is source-audited as a direct `mPackages.get(packageName)` read without synchronizing on `mPackages`. This is not a monitor-order edge, but it is a separate shared-state consistency concern that must not be silently treated as protected by the proposed Process Manager state lock.

### Activity / Service / Job
- Activity Manager activity callbacks call `findProcessByPid`.
- Broadcast dispatch paths call `findProcessRecord`.
- `BActivityManagerService.peekService` enters the per-user `mActiveServices` monitor and calls into `ActiveServices.peekService`; the latter resolves a ProcessRecord.
- Job scheduling can call `findProcessRecord` and, when absent, call `startProcessLocked`. The current source audit also flags stale ProcessRecord use after lookup as a separate review area.
- Notification APIs and AccountManager caller-package resolution also use PID lookup.

### Lifecycle external-work boundaries
The existing Process Manager audit identifies the following work on lifecycle paths:
- `startProcessLocked` reaches ActivityManager process enumeration, ProviderCall, Binder setup, client ActivityThread access and proc-directory creation.
- `onProcessDie` reaches process termination, proc-directory deletion and notification removal.
- `ProcessRecord.kill()` calls platform `Process.killProcess(pid)`.
- Notification cleanup reaches platform NotificationManager operations and notification-record removal.

These operations must never be moved under the proposed short-held `mProcessStateLock`. The lifecycle lock may still span external work in the compatibility-preserving design proposal; that is a separate latency/reentrancy concern and must be reviewed before claiming a fully safe lock design.

## Cross-service lock-order requirements

Before implementing Stage 8.60:
1. Build one directed lock graph including at least `mInstallLock`, `mPackages`, `mProcessLock`, `mProcessStateLock`, and `userSpace.mActiveServices`, plus any monitor entered by notification or lifecycle callbacks.
2. Enumerate every path that acquires each lock and every call made while it is held. A local method-only audit is insufficient.
3. Prove no path holds `mProcessStateLock` and then reaches `mProcessLock`, `mPackages`, `mInstallLock`, `mActiveServices`, or any other lock that can reach back into process state.
4. Prove no path holds `mProcessLock` and then waits on a lock whose holder can call into `mProcessLock` (including Package Manager / Settings callbacks).
5. Review the unsynchronized `getAppId` read separately; do not casually add `mPackages` synchronization inside Process Manager while holding `mProcessLock`, because that could introduce a reverse edge against existing `mPackages -> mProcessLock` paths.
6. Ensure state-lock-only lookup returns an immutable snapshot and performs no callbacks or service calls while locked.
7. For operations entered under external locks, consider snapshotting the required Process Manager state and releasing the external lock before lifecycle operations where API semantics allow. Any such refactor needs its own behavior tests.
8. Keep the current broad lifecycle lock's external-work duration measurable; do not conflate a short-held state lock with elimination of all lock contention.

## Important design correction to Stage 8.60

Stage 8.60's proposed local order `mProcessLock -> mProcessStateLock` remains a candidate, not an approved global lock order. Stage 8.61 adds the upstream lock graph as a mandatory gate. In particular:
- `mPackages -> mProcessLock` is already present in package removal/update paths.
- `mPackages -> mProcessStateLock` is already present in PID lookup paths after migration.
- `mActiveServices -> mProcessStateLock` is present in service lookup paths after migration.
- A future implementation must not add reverse edges from either Process Manager lock back into those upstream monitors.

The observed `mPackages -> mProcessLock` edge does not automatically constitute a deadlock. A cycle exists only if a reverse path is also present. The complete graph and indirect callbacks still need proof.

## Implementation gate

Not passed. Do not patch Process Manager runtime code until:
- all monitor acquisition/call edges are enumerated across the relevant Engine services;
- the graph is proven acyclic, including indirect callbacks;
- the `getAppId` unsynchronized map-read issue is triaged;
- the lifecycle lock's external-work/reentrancy behavior is understood;
- the linkToDeath-before/after-publication race has a deterministic, tested protocol;
- source-contract tests fail closed on any newly introduced lock edge.

## Validation boundary

- Source/audit-script review only; the upstream Engine source is pinned to the stated commit and VeyraVault preparation transformations remain workspace-only.
- No runtime Engine/ProcessManager/AIDL/AccountManager/CloneStore change.
- No tests, build, CI, APK or physical-device execution.
- No account/session/credential data access.
- No migration, cleanup or data mutation.
- PR #4 remains open and Draft; `main` untouched.
- Status: `CROSS_SERVICE_LOCK_EDGES_IDENTIFIED`; `LOCAL_LOCK_ORDER_NOT_GLOBALLY_PROVEN`; `GET_APP_ID_UNSYNCHRONIZED_READ_REQUIRES_TRIAGE`; `IMPLEMENTATION_GATE_NOT_PASSED`.
