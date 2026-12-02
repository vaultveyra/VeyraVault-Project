# Stage 8.59 — Process State Locking and Lifecycle Audit

Date: 2026-12-02

## Scope and pinned source

Read-only review of the pinned Engine source and the VeyraVault workspace preparation/audit logic.

Pinned Engine:
- `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

VeyraVault source inspected:
- `scripts/prepare_workspace.py`
  - `audit_process_manager_pid_list_lock_ownership`
  - `audit_process_manager_call_graph`
  - `harden_worker_process_map_cleanup`
- `scripts/test_stage_8_52_process_manager_pid_lock_audit.py`
- `scripts/test_stage_8_53_process_manager_call_graph_audit.py`

Pinned Engine source inspected:
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/ProcessRecord.java`

## Important preparation-pipeline distinction

The pinned upstream Engine source contains legacy appId-only cleanup expressions in `onProcessDie` and `killAllByPackageName`. VeyraVault's `prepare_workspace.py` applies `harden_worker_process_map_cleanup()` to the ephemeral build workspace. That patch inserts `removeProcessRecordFromMapLocked(ProcessRecord)`, computes the composite map key with `BUserHandle.getUid(record.userId, record.buid)`, checks object identity before removing the process-name entry, and synchronizes the map for that helper.

Therefore, the post-preparation source audited by Stage 8.53 is not identical to the pristine pinned Engine file. The patch is applied to the prepared workspace; it does not modify the upstream Engine repository or the pinned source commit.

## State-container access inventory

The service owns two in-memory containers:
- `mPidsSelfLocked`: `ArrayList<ProcessRecord>`
- `mProcessMap`: map keyed by composite virtual UID, then process name.

### PID list

| Path | Access | Existing monitor in pinned source |
|---|---|---|
| `startProcessLocked` | add / rollback remove | `mProcessLock` |
| `onProcessDie` | remove | `mProcessLock` |
| `killAllByPackageName` | copy / iterate / clear / addAll | `mProcessLock` then `mPidsSelfLocked` |
| `killPackageAsUser` | remove | `mProcessLock` |
| `findProcessByPid` | iterate | `mPidsSelfLocked` |

As recorded in Stage 8.58, the distinct monitors do not mutually exclude all readers and writers of the ArrayList.

### Process map

| Path | Access | Existing monitor in pinned source / prepared workspace |
|---|---|---|
| `startProcessLocked` | get existing map entry; insert map bucket | outer `mProcessLock`; insertion additionally under `mProcessMap` |
| `onProcessDie` | remove process entry / empty bucket | outer `mProcessLock`; prepared helper additionally synchronizes `mProcessMap` |
| `killAllByPackageName` | remove process-map bucket(s) | `mProcessLock` and PID-list monitor; prepared helper synchronizes `mProcessMap` |
| `killPackageAsUser` | get bucket / remove bucket | `mProcessLock` only |
| `findProcessRecord` | read map and process-name entry | `mProcessMap` |
| `getPackageProcessAsUser` | read map and copy process values | `mProcessMap` |

This is a second inconsistent monitor regime. In particular, `killPackageAsUser` mutates/removes map state while holding `mProcessLock` only, while map readers use `mProcessMap`. The current composite-key cleanup helper does not address every map access path. The Stage 8.53 checks currently assert selected method fragments and lock contexts; they do not prove that all accesses to both containers share a common exclusion contract.

## ProcessRecord publication and lifecycle observations

- `startProcessLocked` constructs a ProcessRecord, assigns package/user-related fields, inserts it into process state, and then calls `initAppProcessL()` while holding `mProcessLock`.
- `initAppProcessL()` performs a ProviderCall to initialize the client process, obtains the client Binder, attaches a death recipient, and creates the proc entry.
- The record is inserted into `mPidsSelfLocked` before initialization completes and before `app.pid` is assigned from ActivityManager after `initAppProcessL()` returns.
- The death recipient can call `onProcessDie(record)`; process death and startup are therefore lifecycle events that can overlap with publication and PID assignment.
- `findProcessByPid()` returns a mutable ProcessRecord object, not an immutable snapshot. The PID, Binder/client references and lifecycle-related fields are not captured as one atomic identity value.
- `ProcessRecord` extends Binder and is passed as `AppConfig.token`, but the inspected class has no explicit monotonically unique process-incarnation/generation field.
- `killAllByPackageName` and `killPackageAsUser` call `ProcessRecord.kill()` while holding broad state locks. Process termination and Binder death callbacks can re-enter cleanup paths; lock hold time and reentrancy must be considered before changing lock order.
- `startProcessLocked` performs provider/Binder initialization while holding `mProcessLock`. Making every reader acquire this broad lock may increase contention and should not be chosen without measuring and reviewing all call paths.

## Required lock contract

Do not solve the issue by adding an unrelated synchronized block around one reader. A correct contract must cover every read and write of both containers and ProcessRecord publication/lifecycle.

Preferred design direction for a future implementation review:
1. Introduce or formally designate one short-held process-state monitor protecting both `mPidsSelfLocked` and `mProcessMap`, including all bucket contents and publication/removal operations.
2. Keep the existing broad lifecycle/startup serialization lock separate if needed. If both locks exist, document one global order (for example lifecycle lock before state lock) and prohibit every reverse acquisition. No state-lock-held code may call into paths that acquire the lifecycle lock.
3. Do not hold the state monitor while performing ProviderCall, Binder IPC, ActivityManager queries, process termination, notification work, filesystem operations, or callbacks. Capture a stable work list/snapshot under the state monitor, release it, then perform external work; revalidate before committing lifecycle changes.
4. Define when a ProcessRecord becomes visible to PID/map readers. Avoid publishing a record with an unassigned PID as an authenticated caller. If early publication is needed for startup/death handling, represent lifecycle state explicitly and make identity resolution reject non-ready records.
5. Assign a unique process-incarnation token at record creation. Capture it with package, virtual userId and PID in an immutable identity snapshot. A callback must carry the captured incarnation and must not re-resolve the caller from a later Binder transaction.
6. On death, remove a record only if the current map/list entry is the same object and incarnation; a late death callback must not remove a replacement process.
7. Keep composite virtual UID map-key semantics consistent. `ProcessRecord.buid` is appId in the pinned Engine; map keys include virtual userId. Never use `record.buid` alone as the outer map key.
8. Treat unknown PID, startup-not-ready record, dead Binder, stale generation and package/user mismatch as unauthenticated. Do not fall back to package-derived appId or virtual user 0 for security-sensitive decisions.

This is a design direction, not an approved implementation patch. The exact data structure and lock split require call-graph review and tests before coding.

## Required source-audit improvements

Update the audit after the implementation design is approved so it:
- inventories every direct read/write of `mPidsSelfLocked`, `mProcessMap`, and each nested per-UID process map;
- proves every access is inside the canonical state monitor;
- checks lock ordering across lifecycle/state locks and rejects reverse-order acquisitions;
- checks that external IPC, process kill, filesystem and notification calls do not occur while the short-held state monitor is held;
- verifies publication happens only after required identity fields are ready, or verifies a non-ready state is rejected;
- verifies identity-safe removal and process-incarnation validation;
- fails closed when any new reader, writer, or call path appears.

## Required tests before implementation acceptance

- Synthetic negative tests for each individual reader and writer when the canonical state monitor is removed.
- Negative tests for a reverse lock-order edge and external IPC while holding the state monitor.
- Concurrent add/remove/find stress test, including failed initialization, Binder death during startup, repeated package kill, and PID reuse.
- Lifecycle tests proving a record is not authenticated before PID assignment and readiness.
- Stale death callback test proving an old ProcessRecord cannot remove a new record for the same package/process/user.
- Composite-key tests for same package across multiple virtual users and multiple processes in one virtual user.
- Runtime tests on a supported Android environment before any concurrency-safety claim.

## Validation boundary

- Read-only source review and inspection of existing workspace patch/audit/test code.
- No Engine/ProcessManager/AIDL/AccountManager/CloneStore runtime change.
- No account/session/credential data access.
- No tests, build, CI workflow, APK or physical-device execution was run.
- No migration, cleanup or data mutation.
- VeyraVault changes for this stage are documentation-only on the feature branch.
- PR #4 remains open and Draft; `main` remains untouched.
- Status: `PID_LIST_MONITOR_REGIME_INCONSISTENT`; `PROCESS_MAP_MONITOR_REGIME_INCONSISTENT`; `PROCESS_RECORD_PUBLICATION_NOT_ATOMIC`; `INCARNATION_TOKEN_MISSING`; `IMPLEMENTATION_NOT_APPROVED`; `RUNTIME_VALIDATION_NOT_RUN`.
