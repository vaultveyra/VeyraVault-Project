# Stage 8.96 — Clone cleanup entry-point and queued-operation race audit

## Objective

Audit all visible and externally reachable Clone actions after Stage 8.95. A stale tile snapshot or an already-open options sheet must never authorize an Engine operation after cleanup has been requested for the exact Clone identity.

The canonical identity remains the pair `packageName + userId`. Cleanup of one pair must not retire or mutate a same-package/different-user Clone, a different-package/same-user Clone, Global profile data, or any uncertain record.

## Findings and changes

### 1. Queued Stop App bypass — fixed

A Stop App action could be selected from an options sheet that had been opened before cleanup began. The action was already submitted to `EngineOperationQueue`, but its task called `Engine.stopClone(packageName, userId)` without rechecking the cleanup journal.

The queued task now calls `CloneStore.requireCloneOperational` for the exact package/user identity immediately before `Engine.stopClone`. Because Stop and cleanup share the process FIFO, a Stop queued after REQUESTED is rejected before Engine IPC. A Stop already ahead of cleanup in the FIFO may complete first; operations are not preempted.

### 3. Direct runtime profile resolver bypass — fixed

A deeper audit found that `ProfileRuntimeProvider.resolveMergedProfile` was called directly by `VirtualHookManager`, outside the guarded ContentProvider `call()` path. The helper itself did not check the cleanup journal, so startup or manual location-hook reconciliation could read a Clone profile after REQUESTED.

The helper now checks `CloneStore.requireActiveCloneForProfileWrite` and holds `CloneStore.class` across the complete legacy/typed profile read and resolution. This preserves the canonical CloneStore → profile-store lock order and linearizes direct resolution against cleanup intent. The location-hook fail-closed fallback remains package/user scoped.

### 2. Exported shortcut-intent identity fallback — fixed

`MainActivity` is exported for launcher compatibility. Previously, when an intent supplied `shortcut_pkg` but omitted `shortcut_uid`, parsing defaulted the UID to `0`. That could silently select Space 1 for that package.

The handler now requires both extras and defaults the UID to `-1`. Missing or invalid identity fails closed. A valid pair is still passed to `AsyncCloneLaunchRepository`, which strictly reads the registry and checks the exact operational identity inside `EngineOperationQueue` before launch.

### 4. Other Clone action paths audited

- Tile launch: cleanup-state UI check plus strict asynchronous launch repository guard.
- Shortcut creation: same FIFO as launch/uninstall; exact operational guard runs before launcher IPC.
- Clear Clone Data: exact operational guard runs inside the queued task immediately before Engine mutation.
- Uninstall/retry: exact REQUESTED journal is persisted before Engine state query or uninstall; UNKNOWN dispatches no uninstall IPC; resume independently rechecks Engine absence and managed data-root absence.
- Rename and legacy device metadata: repository upsert rejects identities with a cleanup journal or retired tombstone.
- Clone profile reads/writes and location editor: repository operations validate the exact active Clone; mutation/read operations keep the CloneStore lock through the corresponding profile-store operation.
- Runtime profile resolution and runtime status writes: exact cleanup state is checked under CloneStore synchronization; resolution holds the lock through its complete read.
- Startup location-hook reconciliation: `AsyncLocationHookRepository` uses the shared Engine FIFO and strict registry snapshot. If a journaled Clone is still present in the registry, `ProfileRuntimeProvider` rejects active-profile resolution; the existing fail-closed path disables only that exact package/user location hook. It does not clear a sibling or whole virtual user.
- Virtual process lifecycle callback: resolves through the same guarded runtime provider and records readback metadata; it does not authorize an externally supplied identity or bypass the host-side cleanup gate.
- Permissions: read-only report requires one exact package/user registry match and does not substitute host permissions when Clone identity is invalid or missing.
- Duplicate: creates a new Clone from the package name and does not mutate the source Clone's data or identity; no existing source record is deleted or rewritten by this action.
- GMS chip: this is a Space/virtual-user-level Engine control keyed by `userId = spaceNumber - 1`, not a package-scoped Clone action. It remains distinct from package-scoped cleanup. This stage does not convert it into a per-package control and does not invoke whole-user deletion.
- Provisioning rollback: `AsyncCloneProvisionRepository` may call Engine uninstall only after a new Clone's reservation was committed but its registry write failed. This is a rollback of the exact newly reserved package/user identity, submitted to EngineOperationQueue; it is not a cleanup action against an existing sibling Clone.

### 5. Queue and process-death boundaries

`EngineOperationQueue` is a process-local single-thread FIFO. It orders submitted Engine actions in the host process; it cannot preempt an action already executing and does not provide cross-process global serialization.

Startup recovery remains deliberately narrow: only `REGISTRY_RETIRED` can advance to `COMPLETE` after exact registry-absence and tombstone rechecks. `REQUESTED` and intermediate cleanup stages are not automatically replayed at startup. Manual resume must independently verify Engine ABSENT and exact managed data-root absence before continuing the persisted journal.

## Audit scope limitation

This stage completed a targeted source audit of the high-risk user-visible and runtime paths listed above, including the direct Engine calls in MainActivity, the strict launch repository, shortcut publisher, provisioning rollback, and location-hook repository. It did **not** complete an exhaustive search of every Java source file in the 88-file app source tree. The remaining whole-tree direct-Engine-call inventory is explicitly deferred to the next audit stage; this document does not claim that every possible caller has been proven safe.

## Tests added

- Instrumentation: `operationalGuardRejectsOnlyExactCloneAfterCleanupIntent` and `runtimeProfileResolutionRejectsOnlyExactCloneAfterCleanupIntent`
  - The exact journaled identity is rejected.
  - Same package/different user remains operational.
  - Different package/same user remains operational.
  - The exact cleanup journal remains at REQUESTED; sibling registry rows remain present.
- Static contract: `scripts/test_stage_8_96_clone_cleanup_entrypoint_race_audit.py`
  - Checks the Stop guard is inside the queued task and precedes Engine IPC.
  - Checks clear-data and uninstall guards/order.
  - Checks shortcut publication/launch FIFO guards and mandatory package + UID extras.
  - Checks profile repository/runtime guards, direct resolver locking, startup location-hook behavior, and exact permission-report behavior.
  - Documents the Space-level GMS scope.
- Workflow: static contract is wired into `.github/workflows/build-and-audit.yml`.

## Verification boundary

- Changed source files were committed to the feature branch and will be read back for source-level verification.
- Instrumentation and static contract tests are added/wired, but have not been executed in this session.
- No Java compilation, Gradle build, GitHub Actions run, APK, emulator, or physical-device validation is claimed.
- No real Clone, profile, account, credential, or session data was accessed or deleted.
- `main` is unchanged. PR #4 remains open, Draft, and unmerged.


## 2026-12-03 — Provisioning rollback guard formatting assertion

### Observed failure
Run `47123781828` passed Stage 8.95, then Stage 8.96 failed because the contract searched for a single-line literal:
`CloneStore.requirePendingReservationForEngineOperation(appContext, reservation)`.

### Current source
The rollback Engine FIFO action contains the exact required guard split across two lines:
`CloneStore.requirePendingReservationForEngineOperation(`
then `appContext, reservation);`
The guard executes before `Engine.uninstallClone(entry.packageName, entry.userId)`. Its implementation verifies the exact unconsumed reservation token, packageName and userId, and rejects an identity if a Clone row, retired tombstone or cleanup journal now owns it. This prevents a delayed rollback from uninstalling a package after another operation has consumed/released the reservation.

### Bounded correction
Update only the Stage 8.96 static assertion to use a whitespace-tolerant regular expression for the exact method and arguments, retaining the ordering assertion before Engine uninstall. Do not remove the guard, simplify token checks, or modify provisioning/rollback production logic.
