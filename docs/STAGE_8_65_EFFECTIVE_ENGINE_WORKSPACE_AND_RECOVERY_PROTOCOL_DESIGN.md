# Stage 8.65 — Effective Engine Workspace and Durable Recovery Protocol Design

Date: 2026-12-02

## Status

Read-only reconciliation of the pristine pinned Engine source with VeyraVault's actual preparation pipeline, followed by a recovery-protocol design. No runtime source, preparation script, data, or Clone record was changed in this stage.

Pinned Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

VeyraVault preparation source inspected: `scripts/prepare_workspace.py` at feature branch head before this stage.

## Critical distinction: pristine source versus effective build workspace

Stage 8.64 correctly described behavior in the pristine pinned Engine. However, the production build does not compile that source unchanged: `prepare_workspace.py` applies verified, ephemeral patches before Gradle compilation.

The effective build behavior must therefore be audited as:

`pinned upstream source + deterministic prepare_workspace.py transformations = prepared Engine workspace`

A finding in upstream source is not automatically a defect in the prepared artifact, and a preparation patch is not automatically a complete transaction/recovery solution. Both layers must be inspected independently.

## Finding A — Stage 8.64 uninstall failure behavior is partially hardened in the prepared workspace

The existing `harden_clone_cleanup_semantics(workspace)` transformation changes the pinned source in several relevant ways:

1. `RemoveUserExecutor` validates package/user data paths against expected virtual roots, rejects symlinked roots/directories/ancestors and checks that directories are absent after deletion.
2. `RemoveAppExecutor` checks that the package app directory is absent after deletion.
3. In `BPackageInstallerService.uninstallPackageAsUser`, the prepared workspace orders `RemoveUserExecutor` before `RemoveAppExecutor` when `removeApp` is true. This attempts to remove per-user data before deleting the package binary.
4. The prepared `BPackageManagerService.uninstallPackageAsUser` checks the cleanup result and returns without committing the corresponding in-memory user/package removal when cleanup fails.
5. The batch uninstall path similarly returns on a failed cleanup rather than continuing and discarding the metadata for the failed identity.
6. Clear-data failure is propagated as an exception rather than silently treated as success.

### Corrected interpretation of Stage 8.64

The statement that the empty negative-result branch continues mutating in-memory state applies to the pristine pinned source. It is not the expected behavior after the current preparation patch is applied to that exact source layout.

The prepared workspace has a meaningful fail-closed improvement for these per-user and batch caller paths. Stage 8.64 must not be interpreted as evidence that this existing preparation hardening is absent.

### Remaining limitations

This patch is not a durable uninstall transaction:

- It does not record a persistent operation journal identifying completed executors, the failing step, or the operation generation.
- The executor order is now data-first, binary-second. If data removal succeeds and binary removal fails, the registry/package metadata is retained, but the per-user data may already be gone. A retry can continue cleanup, but the exact partial state is not represented durably.
- A host-process crash between executor steps has no explicit transaction record describing what completed.
- The patch shown in `harden_clone_cleanup_semantics` targets `uninstallPackageAsUser` and batch cleanup call sites. It does not by itself prove the full-package `BPackageManagerService.uninstallPackage(...)` loop is protected against all per-user failures.
- A void early return prevents false in-memory commit at that call site, but does not expose a typed partial result to the UI/caller or durable recovery worker.
- No runtime fault-injection or physical-device evidence is claimed.

Therefore the existing patch is a valuable safety improvement, not a complete all-or-nothing or crash-recoverable uninstall protocol.

## Finding B — appId prune-before-publication remains unpatched by the inspected preparation pipeline

The existing preparation function list includes process-map cleanup, package cleanup semantics, AccountManager token user-scope repair, AccountManager numeric ID inventory, PID-list audit and call-graph audit.

The inspected `prepare_workspace.py` contains no transformation for the `Settings.getPackageLPw → registerAppIdLPw → saveUidLP` ordering found in Stage 8.64. The appId mapping can still be pruned from `mAppIds` before the new package is published in `mPackages`, unless another later transformation is added.

This is still a source/preparation-pipeline finding, not a reproduced install/reinstall failure. Do not patch it by merely deleting the prune loop or by persisting every transient mapping forever.

## Identity scopes — do not conflate IDs

- Engine `appId`: package-level identity used in virtual UID construction and package identity.
- Engine/VeyraVault `userId`: virtual-user / Clone identity.
- CloneStore identity: composite `(packageName, userId)`.
- AccountManager store: keyed by numeric `userId` alone in the pinned Engine.

The existing VeyraVault global virtual-user ID proposal in Stage 8.36 is motivated by AccountManager scope and must remain distinct from Engine package appId persistence. A CloneStore reservation token does not reserve an Engine appId.

## Recovery protocol design

This section is a proposed design only; no journal, schema, API or runtime behavior is added by Stage 8.65.

### 1. Separate durable package identity from per-user uninstall operations

Use two related but independent records:

**Package identity record**
- packageName
- appId
- packageGeneration
- state: `APPID_RESERVED`, `PACKAGE_PUBLISH_PENDING`, `READY`, `RETIRING`, `RECOVERY_REQUIRED`, `ABSENT`
- operation token
- schema/version and monotonic sequence

**Per-user uninstall record**
- packageName
- userId
- packageGeneration
- operation token
- completed executor steps (stable step IDs)
- next step / failure classification
- state: `UNINSTALL_PENDING`, `DATA_REMOVED`, `BINARY_REMOVAL_PENDING`, `RECOVERY_REQUIRED`, `COMMITTED`
- durable sequence and schema/version

Do not store account credentials, tokens, user data, app-private files, or session payloads in these journals.

### 2. AppId reservation and publication

1. Under the package identity serialization boundary, check committed package metadata and pending appId reservations.
2. Allocate an appId without treating a detached, not-yet-published package as absent.
3. Persist an explicit reservation record before making the reservation externally observable.
4. Write package settings to an atomic durable file and verify the write/read-back according to the Engine's supported AtomicFile semantics.
5. Publish the package metadata into `mPackages` only after durable package settings and reservation agree.
6. Commit the reservation to `READY` using the same operation token and monotonic generation.
7. On restart, reconcile each reservation against package settings and package directory metadata. Unknown, malformed, duplicate or contradictory state remains blocked in `RECOVERY_REQUIRED`; never silently recycle the appId.
8. Preserve existing appId/sharedUserId assignments. A migration/reconciliation tool must be read-only first and must report conflicts before any mutation.

The exact lock boundary and durable write ordering must be checked against the Android API level, AtomicFile implementation, and Engine startup scan order before implementation.

### 3. Per-user uninstall and full package removal

1. Persist uninstall intent before the first destructive filesystem operation.
2. Execute one idempotent step at a time, persisting completion after each step.
3. For per-user removal, remove only that package/user's data. Do not invoke user-wide deletion for a single Clone.
4. If per-user data removal succeeds but package binary removal fails, retain package metadata and the recovery record; mark the affected user as recovery-required and prevent it from being reported as fully cleanly uninstalled.
5. If any step returns failure or the host process dies, resume only from a verified state. A missing directory can count as a completed deletion step only after path safety and ownership checks pass.
6. Full package removal is eligible only after all relevant per-user operations are committed and package-level process retirement is complete.
7. Invalidate package generation only at the package-level commit boundary, not when one non-final virtual user is removed.
8. Keep operation tokens and generation checks so stale retries cannot complete or delete a newer install.
9. UI and repository callers receive a typed result: `COMMITTED`, `PARTIAL_RECOVERY_REQUIRED`, `FAILED_NO_CHANGE`, or `UNKNOWN`. Unknown must not be displayed as successful uninstall.

### 4. Journal placement and durability

The journal must be app-private, versioned, bounded, and protected by atomic replacement and explicit validation. It must not be mixed into CloneStore clone rows or the Engine's appId map without a reviewed migration plan.

Before choosing a storage format, inspect:
- existing Engine settings/AtomicFile conventions;
- whether the Engine process and host process can concurrently mutate the journal;
- startup order relative to package scan and Process Manager readiness;
- disk-full, permission, corrupted-file and interrupted-rename behavior;
- backward compatibility with already-installed packages and existing UID configuration.

A journal write failure before destructive work must abort. A journal write failure after a destructive step must preserve a recoverable, blocked state; it must never be treated as a successful uninstall.

## Deterministic validation required before implementation

### Preparation-pipeline parity
1. Run the exact preparation function on a disposable pinned-source fixture.
2. Assert the uninstall caller checks non-zero cleanup results before mutating in-memory state.
3. Assert RemoveUser executes before RemoveApp for full package removal.
4. Assert the batch path stops and preserves metadata on failure.
5. Assert the full-package uninstall loop is explicitly covered; no assumption based on the per-user patch.
6. Assert the appId reservation/publication path is still flagged as unpatched until a dedicated transformation and tests exist.
7. Verify idempotence: running preparation twice produces no duplicate patch or silent drift.

### AppId crash matrix
- crash before reservation persistence;
- crash after reservation persistence but before package settings;
- crash after package settings but before map publication;
- crash after map publication but before reservation commit;
- malformed/duplicate reservation;
- existing package/sharedUserId and upgrade path;
- failed APK parse and failed package copy;
- restart scan reconciliation.

### Uninstall crash/failure matrix
- data deletion fails before any directory is removed;
- one data directory is removed and a later one fails;
- all per-user data removed, package binary removal fails;
- crash after each executor and after each journal update;
- full uninstall with one user failing while others remain;
- retry after each partial state;
- concurrent retry with stale operation token;
- package reinstall while prior uninstall is recovery-required;
- no cross-user deletion and no account/session payload access.

### Device validation
Run instrumentation on a supported ARM environment and physical Android devices for:
- install/reinstall appId stability;
- multi-user Clone isolation;
- partial uninstall recovery after process kill;
- repeated uninstall idempotency;
- package launch blocked during recovery-required state;
- compatibility with the oldest supported Android version.

## Implementation gate

NOT PASSED.

Do not modify Engine Settings/appId allocation, package uninstall runtime, AIDL, CloneStore schema, or migration behavior until:
- prepared-workspace behavior has dedicated fixture tests;
- full-package uninstall path is traced separately from per-user uninstall;
- journal storage and crash semantics are approved;
- appId reservation is compatible with legacy UID configuration and sharedUserId;
- every recovery transition has deterministic tests;
- cross-service lock order is revalidated;
- CI and supported ARM/device tests are available.

## Validation boundary

- Read-only GitHub source inspection and design only.
- Compared pristine pinned Engine with current VeyraVault `prepare_workspace.py`.
- No code, workflow, runtime or Engine patch changed in this stage.
- No tests, build, CI, APK, emulator or physical-device execution.
- No CloneStore records, app-private data, accounts, credentials, tokens or sessions accessed or modified.
- No migration, deletion or cleanup.
- PR #4 remains open and Draft; `main` is unchanged.

Status: `PREPARED_UNINSTALL_FAIL_CLOSED_PATCH_CONFIRMED`; `UNINSTALL_DURABLE_JOURNAL_ABSENT`; `FULL_PACKAGE_UNINSTALL_PATH_REQUIRES_SEPARATE_AUDIT`; `APPID_PRUNE_PATCH_NOT_FOUND_IN_PREPARATION_PIPELINE`; `RECOVERY_PROTOCOL_DESIGNED_ONLY`; `IMPLEMENTATION_GATE_NOT_PASSED`.
