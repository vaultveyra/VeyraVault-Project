# Stage 8.60 — Process State Lock Contract Design

Date: 2026-12-02

## Status

Design-only stage. No runtime patch is authorized or included here.

Pinned Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

Inputs:
- Stage 8.58: PID-list mutual-exclusion gap.
- Stage 8.59: process-map monitor gap, publication/lifecycle analysis and preparation-pipeline distinction.
- `scripts/prepare_workspace.py`: Stage 8.52/8.53 audits and `harden_worker_process_map_cleanup()`.
- `scripts/test_stage_8_52_process_manager_pid_lock_audit.py`.
- `scripts/test_stage_8_53_process_manager_call_graph_audit.py`.

## Decision proposal

Use two distinct locks with sharply separated responsibilities:

1. `mProcessLock` remains the lifecycle serialization lock for operations that coordinate process creation, restart and teardown. It may remain held across existing long-running lifecycle operations in the first compatibility-preserving patch, but that is a known contention risk and must be measured/reviewed separately.
2. Introduce `mProcessStateLock` as the single canonical, short-held monitor protecting all access to:
   - `mPidsSelfLocked`
   - `mProcessMap`
   - every nested per-virtual-UID process map and its process-name entries
   - ProcessRecord publication/removal and the fields used for PID identity lookup.

No other monitor (including `mPidsSelfLocked` or `mProcessMap`) may be used as an independent guard for these containers after migration.

## Global lock order

The only permitted nested order is:

`mProcessLock -> mProcessStateLock`

Rules:
- Code holding only `mProcessStateLock` must never acquire `mProcessLock`.
- No callback, listener, Binder/Provider IPC, ActivityManager query, process kill, filesystem operation, notification operation or external service call may execute while `mProcessStateLock` is held.
- State-only readers may acquire `mProcessStateLock` without `mProcessLock`, copy immutable values, and release it.
- Lifecycle code that needs a state transition may acquire lifecycle lock first, then state lock, perform a bounded in-memory update, release state lock, and only then perform external work.
- Reacquire state lock for finalization and remove/update only if object identity and incarnation still match.
- No reverse-order acquisition is permitted, including indirect calls.

This order is a proposal to validate against the complete call graph before implementation, not a claim that every existing caller has already been proven compatible.

## State ownership and atomicity

### PID list
Every add/remove/clear/addAll/copy/iteration/lookup must occur under `mProcessStateLock`. Remove the independent `synchronized(mPidsSelfLocked)` regime.

### Process map
Every outer-map get/put/remove/iteration and every nested-map get/put/remove/iteration/copy must occur under `mProcessStateLock`. Remove the independent `synchronized(mProcessMap)` regime.

### Atomic publication
A ProcessRecord must not become eligible for authenticated PID lookup until all identity fields are ready:
- package name (from the trusted ApplicationInfo associated with the launched virtual app)
- virtual userId
- process name
- host PID
- process-incarnation token
- lifecycle state `READY`

If the existing startup sequence needs an early reservation, represent it as `STARTING` and make all caller-identity APIs reject it. Do not expose a partially initialized record as an authenticated caller.

### Removal and late callbacks
Each ProcessRecord receives an immutable, monotonically unique incarnation token at construction. The token must not be derived from PID, package or userId.

A death/failure callback may remove the record only if:
- the map/list entry is still the exact same ProcessRecord object;
- the incarnation token matches the captured token;
- the record is still the active entry for that package/process/virtual-user key.

A late callback from an older process must not remove a replacement process that reused the same PID or logical key.

## API boundary

Do not return a mutable ProcessRecord for security-sensitive caller identity decisions. Add a narrow immutable snapshot type, conceptually:

`ProcessIdentitySnapshot(packageName, processName, virtualUserId, hostPid, incarnation, lifecycleState)`

The actual Java type/API name is intentionally not fixed until source compatibility and Java/Android language-level constraints are checked.

The trusted resolver must:
- use Binder.getCallingPid() at the Binder entry point;
- resolve that PID only through a READY record under `mProcessStateLock`;
- copy identity and incarnation atomically;
- fail closed for unknown PID, STARTING/STOPPING/DEAD record, dead Binder, missing PID, or stale incarnation;
- never use `getBUidByPidOrPackageName()` package fallback or `getUserIdByCallingPid()` user-0 fallback for authentication.

## Transition protocol proposal

### Start
1. Under `mProcessLock`, allocate lifecycle reservation/incarnation.
2. Perform external process/provider initialization without `mProcessStateLock`.
3. Obtain and validate client Binder and host PID.
4. Under `mProcessLock -> mProcessStateLock`, atomically publish READY record into both map and PID list.
5. Register/confirm death handling with a race-safe protocol. If death can occur before READY publication, record the death signal and abort publication or immediately transition to DEAD. The exact linkToDeath ordering must be proven with tests.

Important: the current Engine inserts a ProcessRecord into the PID list before initialization and assigns `pid` after `initAppProcessL()`. The proposed design must remove that partially initialized record from authenticated lookup.

### Failed start
- Do not expose STARTING record to PID resolver.
- Remove any reservation only if its incarnation is still current.
- Cleanup external process resources outside the short-held state lock.
- A failed attempt must not remove a newer process record.

### Death / stop
1. Capture the target record and incarnation.
2. Under lifecycle lock, transition it to STOPPING only if still current.
3. Release state lock before killing process or performing filesystem/notification work.
4. On death/finalization, reacquire lifecycle then state lock and remove only if object + incarnation still match.
5. Make the record unresolvable as soon as STOPPING is committed.

### Lookup
- Acquire only `mProcessStateLock`.
- Find exact host PID.
- Require READY, positive PID, alive client Binder and valid incarnation.
- Return immutable snapshot, never a mutable record reference.
- Release lock before downstream work.

## Existing compatibility constraints

- Preserve composite map key semantics: outer key is `BUserHandle.getUid(record.userId, record.buid)`; `record.buid` is appId in the pinned Engine and is not the complete virtual UID.
- Preserve process-name key semantics.
- Preserve existing package/user-specific kill behavior and avoid broadening a single-user removal to every Clone.
- Keep the workspace-only composite-key hardening patch. It is not an upstream Engine change and must be verified in the prepared workspace.
- No account bucket, password, token, authenticator, session or legacy `accounts.conf` migration is in scope.

## Required test plan

### Static/source contract tests
1. Enumerate every direct and indirect access to both containers and nested maps.
2. Fail if any access occurs outside `mProcessStateLock`.
3. Fail if old `synchronized(mPidsSelfLocked)` or `synchronized(mProcessMap)` regimes remain.
4. Fail if any code holding state lock can reach lifecycle lock (directly or through a known call edge).
5. Fail if Binder/ProviderCall, ActivityManager, killProcess, filesystem, notification or callback boundaries occur while state lock is held.
6. Verify all map removals use composite virtual UID and object/incarnation identity.
7. Verify identity resolver has no package-name or user-0 fallback.
8. Verify ProcessRecord cannot be returned as READY before PID, Binder and incarnation are initialized.

### Synthetic behavioral tests
1. STARTING record is not returned by PID lookup.
2. READY record returns exactly one immutable identity snapshot.
3. Unknown PID returns an explicit untrusted result.
4. STOPPING/DEAD record is immediately rejected.
5. Failed initialization removes only its own reservation.
6. Old death callback cannot remove a new ProcessRecord with same package/process/user.
7. PID reuse does not make an old incarnation valid.
8. Same package in different virtual users remains isolated.
9. Same virtual user with multiple process names remains correct.
10. Single-user kill does not remove other users' entries.
11. Bulk package kill removes all and only intended records.
12. Concurrent start/find/kill/death stress produces no collection mutation exceptions, duplicate PID ownership or stale READY result.

### Runtime validation
- Run supported Android instrumentation/stress tests on representative devices/emulators.
- Capture lock wait/hold durations and startup/teardown latency.
- Do not claim concurrency safety based only on synthetic source fixtures.

## Implementation gate

Do not implement until:
- the complete Process Manager call graph and all map/list access sites are enumerated;
- the proposed lock order is proven free of reverse acquisition;
- lifecycle external-work boundaries are identified;
- the start/death race around `linkToDeath` and PID assignment has a testable protocol;
- the source audit can reject every forbidden access pattern.

## Validation boundary

- Design based on source inspection only.
- No Engine/ProcessManager/AIDL/AccountManager/CloneStore runtime change.
- No tests, build, CI, APK or physical-device execution was run.
- No account/session/credential data access.
- No migration, cleanup or data mutation.
- VeyraVault changes for this stage are documentation-only on the feature branch.
- PR #4 remains open and Draft; `main` remains untouched.
- Status: `CANONICAL_STATE_LOCK_PROPOSED`; `LOCK_ORDER_LIFECYCLE_THEN_STATE_PROPOSED`; `ATOMIC_READY_PUBLICATION_REQUIRED`; `PROCESS_INCARNATION_REQUIRED`; `TEST_PLAN_DEFINED`; `IMPLEMENTATION_GATE_NOT_PASSED`.
