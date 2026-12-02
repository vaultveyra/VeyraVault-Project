# Stage 8.82 — Clone Cleanup Saga Recovery Audit and Journal Contract

Date: 2026-12-02

## 1. Stage 8.81 verification review

Re-read the live feature-branch source after Stage 8.81.

- CloneStore's existing composite identity helper uses the literal separator `\\u0000` between package name and decimal userId.
- Tombstone serialization, parser, allocator prefix and identity comparison use the same separator and the same exact package/user tuple. The initial concern about separator mismatch was checked against source and is not a defect.
- The tombstone JSON stores typed `pkg` and `uid` fields, so no separator parsing is needed when reading persisted JSON.
- `removeClone` commits the filtered Clone registry and updated tombstone JSON through one SharedPreferences Editor commit.
- `reserveNextUserId` and `nextFreeUserIdForPackage` both apply the tombstone only to matching package names.
- `commitReservedClone`, `upsertClone`, and `saveAll` reject exact identities already tombstoned.

This is source inspection only. The Stage 8.81 instrumentation and static contract remain unexecuted.

## 2. Current host deletion path

The audited VeyraVault host path remains:

`MainActivity confirmation -> EngineOperationQueue -> Engine.uninstallClone -> AsyncCloneRepository.removeClone`

The repository requires an explicit `engineAbsenceConfirmed=true` input and then checks the exact registry identity. It serially removes:
1. the exact typed ProfileDocument entry;
2. the exact legacy ProfileStore override;
3. the exact ProfileRuntimeStatusStore readback;
4. the exact CloneStore registry row last.

The repository holds `synchronized(CloneStore.class)` across these separate store commits, preventing same-process CloneStore allocation/mutation from interleaving within this operation. This is not a cross-file transaction and does not provide crash recovery.

## 3. Idempotency and restart observations

The three profile deletion operations have compatible retry behavior for the exact identity:
- ProfileDocumentStore returns success when the clone document is already absent.
- ProfileStore returns success when the exact legacy override is already absent, provided its root/schema remains valid.
- ProfileRuntimeStatusStore returns success when the exact profile is already absent, provided its root/schema remains valid; a malformed or unsupported root fails closed.

Therefore retrying an exact stage after a crash can be safe, but only if the journal records progress and never broadens the selector.

The critical crash windows today:
- after typed profile commit but before legacy cleanup;
- after legacy cleanup but before runtime readback cleanup;
- after all profile stores but before CloneStore row/tombstone commit;
- after final CloneStore commit but before the host callback reports success.

Today there is no durable operation record to distinguish these states. If the process dies after the final CloneStore commit but before callback delivery, a retry sees the Clone row missing and returns failure even though the exact identity is already tombstoned and profile cleanup may have completed.

## 4. Required journal schema

Use a separate key in the existing CloneStore SharedPreferences file:

`clone_cleanup_journal_v1`

Schema version 1; each entry contains only:
- operation UUID;
- exact packageName;
- exact userId;
- stage enum;
- updatedAt timestamp;
- optional non-sensitive error code.

No account, credential, auth token, session, message, app-private data, or profile values belong in this journal.

Stages and monotonic order:
1. `REQUESTED`
2. `ENGINE_ABSENCE_CONFIRMED`
3. `TYPED_PROFILE_REMOVED`
4. `LEGACY_PROFILE_REMOVED`
5. `RUNTIME_STATUS_REMOVED`
6. `REGISTRY_RETIRED`
7. `COMPLETE`

A record is keyed by the exact composite Clone identity. A duplicate request for the same identity resumes the same operation UUID; it must not create parallel journal entries. Different package/user identities remain independent.

Unknown schema, duplicate identities, invalid types, negative IDs, unknown stage strings, or malformed JSON must fail closed. Never interpret corrupt journal bytes as an empty journal and never overwrite them during recovery.

## 5. Atomic boundary and crash-safe ordering

- Persist `REQUESTED` before the first profile-store mutation.
- Persist each stage only after that exact store commit reports success.
- Each profile cleanup is idempotent and always receives the same packageName + userId.
- Final registry removal must atomically write the tombstone, remove the exact registry row, and advance the journal to `REGISTRY_RETIRED` in the same CloneStore SharedPreferences Editor commit.
- Only after that commit may the operation advance to `COMPLETE`.
- If a retry finds no registry row but finds a valid journal at `REGISTRY_RETIRED` (and the exact tombstone is present), it may finish `COMPLETE` and return success. If those proofs are missing or inconsistent, it must return an indeterminate failure without deleting anything else.
- A failure to persist any journal stage stops the operation. Already-completed exact-key cleanup may remain, but the journal stays at the last durable stage and the next retry repeats only idempotent exact-key steps.
- Keep completed tombstones permanently to prevent exact ID reuse. Completed journal records may later be compacted only after a separately designed retention/migration policy; tombstones must not be compacted away.

SharedPreferences atomicity applies only to keys in the CloneStore file. The profile stores remain separate commits; the journal makes this a recoverable saga, not cross-file ACID.

## 6. Locking and process constraints

- Keep CloneStore's current default-host-process write restriction.
- Serialize journal and CloneStore state mutations under the same canonical CloneStore monitor.
- Keep launcher IPC, Engine IPC, file deletion, and callbacks outside the CloneStore monitor.
- Current repository method performs profile preference commits while holding CloneStore.class. This avoids same-process allocation races but increases lock hold time. A future refactor must preserve a durable in-progress identity reservation before moving external store commits outside the monitor; do not simply remove the lock.
- The journal must be validated before any destructive cleanup, and a pending operation must not be replaced by a new operation token.

## 7. Exact isolation tests required before release

Seed:
- target packageA#7;
- sibling packageA#8;
- neighbor packageB#7;
- Global profile;
- exact typed, legacy and runtime profile records;
- a pending create reservation for an unrelated identity.

Required fault-injection points:
- fail before REQUESTED commit;
- fail after REQUESTED;
- fail after each of the three profile-store commits but before the matching journal advance;
- fail after each journal advance;
- fail final tombstone/registry/journal atomic commit;
- simulate process restart and retry from each durable stage;
- simulate callback loss after final commit;
- corrupt journal and unsupported future schema;
- duplicate remove request for same CloneKey;
- concurrent remove and allocator requests.

Assertions:
- only packageA#7 records change;
- packageA#8, packageB#7, Global settings and shared APK remain unchanged;
- packageA#7 never becomes allocatable after retirement;
- packageB#7 remains independently allocatable;
- no stage retries a broader selector;
- no external IPC/callback executes while CloneStore.class is held;
- journal contains no sensitive profile or account data.

## 8. Scope and status

This stage is a source audit and implementation contract only. No production code changed. No test, build, CI, APK, emulator, or physical-device execution occurred. No real Clone, profile, account, credential, session, shortcut, or app data was accessed or deleted.

Stage 8.81 tombstone behavior was checked for internal separator consistency at source level, but not compiled or executed.

Status:
- STAGE_8_81_TOMBSTONE_SOURCE_REVIEWED
- EXACT_MULTI_STORE_CLEANUP_STAGES_CONFIRMED
- RETRY_IDEMPOTENCY_BOUNDARIES_DOCUMENTED
- FINAL_CALLBACK_LOSS_RECOVERY_GAP_IDENTIFIED
- JOURNAL_SCHEMA_AND_ATOMIC_FINALIZATION_CONTRACT_DEFINED
- NO_PRODUCTION_PATCH_OR_TEST_EXECUTION
- NEXT: IMPLEMENT JOURNAL PRIMITIVES, REPOSITORY STAGE ADVANCEMENT, AND CRASH-RECOVERY TESTS
