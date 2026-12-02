# Stage 8.58 — Process Manager PID-List Mutual-Exclusion Gap

Date: 2026-12-02

## Scope

Read-only review of the pinned Engine Process Manager and VeyraVault's existing Stage 8.52/8.53 source-audit contracts. This stage does not change Engine/runtime code.

Pinned Engine:
- `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

VeyraVault audit sources:
- `scripts/prepare_workspace.py` — `audit_process_manager_pid_list_lock_ownership` and `audit_process_manager_call_graph`
- `scripts/test_stage_8_52_process_manager_pid_lock_audit.py`
- `scripts/test_stage_8_53_process_manager_call_graph_audit.py`

Pinned Engine source:
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java`

## Direct access inventory

The inspected source has these PID-list operations:

| Operation | Current monitor in source |
|---|---|
| `startProcessLocked`: `add(app)`, rollback `remove(app)` | `mProcessLock` |
| `onProcessDie`: `remove(record)` | `mProcessLock` |
| `killAllByPackageName`: copy/iteration/clear/addAll | `mProcessLock` then `mPidsSelfLocked` |
| `killPackageAsUser`: `remove(value)` | `mProcessLock` |
| `findProcessByPid`: iterate | `mPidsSelfLocked` |

The repository source audit also inventories the expected number of direct writes and rejects untracked writes outside the Process Manager. No additional direct owner was found in the inspected audit path.

## Finding: two unrelated monitors do not provide mutual exclusion

`mPidsSelfLocked` is an `ArrayList<ProcessRecord>`. Most writers mutate it while holding only `mProcessLock`. The reader iterates it while holding only `mPidsSelfLocked`. These are distinct monitor objects.

A Java monitor excludes only code synchronized on the same monitor. Consequently:
- a reader holding `mPidsSelfLocked` does not exclude a writer holding only `mProcessLock`;
- a writer holding `mProcessLock` does not exclude a reader holding only `mPidsSelfLocked`;
- the `killAllByPackageName` path happens to acquire both, but this does not repair the other writers' inconsistent monitor regime.

This is a source-level concurrency defect candidate. It can permit concurrent ArrayList mutation and iteration, stale/inconsistent PID lookup, or iteration failure. No runtime crash or race has been reproduced in this stage.

## Why the existing Stage 8.52/8.53 audit is insufficient

The Stage 8.52 audit currently requires the start/death/package writers to be under `mProcessLock` and explicitly rejects adding `mPidsSelfLocked` there; it separately requires the PID reader to use `mPidsSelfLocked`. The synthetic fixture test mirrors those expectations.

The Stage 8.53 call-graph audit likewise verifies the individual monitor contexts and call edges, but does not assert that every read and write of the same ArrayList participates in one common exclusion regime.

Therefore the existing checks prove that expected source fragments and monitor placements exist. They do not prove mutual exclusion between all list readers and writers, and they must not be interpreted as runtime race/deadlock validation.

## Impact on AccountManager identity

Stage 8.57 traced AccountManager caller identity through Binder PID to `findProcessByPid()`. Until the PID-list synchronization contract is corrected, this lookup cannot be treated as a race-safe foundation for trusted package/user scope capture.

The legacy `getBUidByPidOrPackageName()` fallback to a package-derived app ID when PID lookup fails must remain forbidden for authentication. An unknown or concurrently disappearing process must produce an explicit untrusted/unknown result, not a guessed identity.

## Safe correction direction — design only

Preferred minimal direction for a separately reviewed implementation:
1. Establish one canonical monitor for every read and write of `mPidsSelfLocked`, or replace the list with a data structure whose concurrency contract is explicit.
2. If `mProcessLock` is selected as the canonical monitor, move `findProcessByPid()` iteration under `mProcessLock`; all existing writers already mutate under that monitor. Review every call site for lock reentrancy and lock-order inversion before changing it.
3. Keep the existing `mProcessLock -> mPidsSelfLocked` order only if the secondary monitor remains necessary. Prove there is no path that acquires these locks in reverse order. Prefer removing the redundant second monitor if the audit establishes that it has no independent owner.
4. Return an immutable identity snapshot (package, virtual userId, PID and process-incarnation token), not a mutable ProcessRecord reference for security decisions.
5. Revalidate record membership and liveness at the defined snapshot boundary. Unknown/stale records fail closed.
6. Update Stage 8.52/8.53 source audits and synthetic fixtures to enforce the unified lock regime and reject any read/write path outside it.

## Required tests before accepting a fix

- Every direct PID-list read and write is inventoried and tied to the same canonical monitor.
- Synthetic negative tests remove the canonical monitor from each writer and reader independently and must fail closed.
- Add a concurrent stress test for add/remove/find operations, including rollback and process death; assert no iteration exceptions, duplicate PID result, or record returned after confirmed removal.
- Test nested call paths where `startProcessLocked` calls PID lookup while already holding `mProcessLock`.
- Test lock ordering across `killAllByPackageName`, `killPackageAsUser`, `onProcessDie`, `restartAppProcess`, PackageManager uninstall and AccountManager identity capture.
- Test process-incarnation invalidation and PID reuse with synthetic records.
- Runtime tests must run in a supported Android test environment before claiming concurrency safety.

## Validation boundary

- Read-only source review and inspection of existing audit/test code.
- No Engine/ProcessManager/AIDL/AccountManager/CloneStore runtime change.
- No account/session/credential data access.
- No tests, build, CI workflow, APK or physical-device execution was run.
- No migration, cleanup or data mutation.
- VeyraVault changes for this stage are documentation-only on the feature branch.
- PR #4 remains open and Draft; `main` remains untouched.
- Status: `PID_LIST_MONITOR_REGIME_INCONSISTENT`; `EXISTING_SOURCE_AUDIT_MUTUAL_EXCLUSION_GAP_CONFIRMED`; `RUNTIME_RACE_NOT_REPRODUCED`; `ACCOUNTMANAGER_TRUSTED_PID_SNAPSHOT_BLOCKED`; `FIX_NOT_IMPLEMENTED`.
