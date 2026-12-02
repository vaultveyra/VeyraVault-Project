# Stage 8.80 — Durable Clone Retirement Journal and Non-Reusable Identity Design

Date: 2026-12-02

## 1. Non-negotiable cleanup selector

The only valid Clone cleanup identity is the exact composite key:

`CloneKey = (packageName, userId)`

The numeric userId is package-scoped in the current CloneStore allocator. Thus packageA#7 and packageB#7 are distinct identities. Every journal entry, tombstone, shortcut ID, profile deletion and registry mutation must preserve both fields. Never key a cleanup/tombstone by userId alone or packageName alone.

The required invariant is stronger than “do not delete siblings”: after a CloneKey has been retired, the exact same key must not be allocated again while an old launcher shortcut or external Engine residue could still refer to it.

## 2. Live source facts inspected

Feature branch at audit start: `78f85d07886a335f833e0597eb376fb132799f17`.

Files inspected:
- `app/src/main/java/com/veyravault/space/core/CloneStore.java` — blob `dd4650010c55b0ccd1ae4fe0cdc123e4ff443dc9`
- `app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java` — blob `dd4650010c55b0ccd1ae4fe0cdc123e4ff443dc9`
- `app/src/main/java/com/veyravault/space/core/ShortcutHelper.java` — current source blob fetched during audit
- `app/src/main/java/com/veyravault/space/core/AsyncCloneLaunchRepository.java`
- `app/src/androidTest/java/com/veyravault/space/core/AsyncCloneRepositoryInstrumentationTest.java`

### 2.1 Existing reservation mechanism

CloneStore already persists `pending_clone_reservations_json` inside the existing `veyravault_clones_v2` SharedPreferences namespace:
- schema version 1;
- UUID token + package + userId;
- strict parsing and duplicate token/identity checks;
- synchronized reserve/commit/release methods;
- commitReservedClone atomically writes Clone registry and consumes the matching reservation in one Editor commit;
- pending reservations block package-scoped allocation.

This is a useful design precedent, but pending creation reservations are not retirement tombstones and are removed after creation succeeds.

### 2.2 Current ID reuse defect

`reserveNextUserId` and `nextFreeUserIdForPackage` calculate the first unused integer from only:
- currently registered Clone rows for that package;
- pending creation reservations for that package.

There is no retired-identity set. After `removeClone(packageName, userId)` removes the registry row, the same package-scoped userId becomes eligible again. This can let a surviving pinned shortcut for the deleted Clone resolve to a newly created Clone under the same exact package/user identity.

This is a concrete source-level reuse path, not a device-reproduced stale-launch exploit.

### 2.3 Current deletion transaction

`AsyncCloneRepository.removeClone` holds `synchronized(CloneStore.class)`, validates the exact registry row, then performs three separate persistence operations:
1. `ProfileDocumentStore.removeCloneDocument(packageName,userId)`
2. `ProfileStore.removeCloneOverride(packageName,userId)`
3. `ProfileRuntimeStatusStore.remove(packageName,userId)`
4. `CloneStore.removeClone(packageName,userId)` last

If a later stage fails, earlier exact-key cleanup may already be committed. CloneStore row remains until final stage, but there is no durable per-stage operation journal. The lock only serializes CloneStore class callers in this process; it does not make the four preference stores one atomic transaction and does not provide process-death recovery.

### 2.4 Shortcut creation

API 26+ shortcut ID is `packageName + "_" + userId`; pinning uses `requestPinShortcut`. API 21–25 uses the legacy INSTALL_SHORTCUT broadcast. No lifecycle record or exact-ID retirement currently exists. The launch path validates exact package AND userId against CloneStore before launch.

## 3. Proposed durable state model

Add a separate versioned key in the same existing CloneStore preference file; do not rename, rewrite or remove any existing key:

`clone_cleanup_journal_v1`

Each journal record contains only:
- schema version;
- opaque operation UUID;
- exact packageName;
- exact userId;
- lifecycle state;
- per-stage typed outcome;
- creation/update timestamps;
- non-sensitive error/result codes.

Never store account names, passwords, auth tokens, session payloads, app data, message content or other secrets in this journal.

Suggested states:
- `REQUESTED`
- `ENGINE_ABSENCE_CONFIRMED`
- `SHORTCUT_RETIREMENT_CONFIRMED`
- `HOST_PROFILE_CLEANUP_COMPLETE`
- `REGISTRY_RETIRED`
- `COMPLETE_WITH_LAUNCH_GUARD`
- `RETRY_REQUIRED`
- `OWNERSHIP_UNCONFIRMED`

Keep a separate permanent `retiredCloneIdentities` tombstone set, keyed by an unambiguous canonical encoding of packageName and userId. A tombstone is not an instruction to delete more data; it is a prohibition on recreating the same identity.

## 4. Required ordering and fail-closed behavior

1. Under CloneStore's canonical synchronized mutation boundary, validate strict registry, pending reservations, journal and tombstones; ensure the exact target row exists and no conflicting operation token is active.
2. Persist a REQUESTED journal record before any additional destructive host cleanup. If journal persistence fails, stop and preserve all current records.
3. Independently confirm exact Engine package absence and the four managed per-user data roots absent using existing host postconditions. Unknown is failure, not absence.
4. Retire only the exact shortcut ID where the platform supports an exact operation. Perform launcher IPC outside CloneStore locks. Persist the typed result afterward.
5. Remove only exact-key ProfileDocument, legacy ProfileStore and ProfileRuntimeStatusStore entries. Persist progress after each stage. Every step must be idempotent and safe to repeat.
6. Add the exact CloneKey tombstone and remove the exact CloneStore row in one SharedPreferences Editor commit, only after required profile cleanup is complete and policy for shortcut outcome is satisfied.
7. Keep journal/tombstone if shortcut retirement is unsupported or unconfirmed; exact CloneKey must never be reused. A stale launch must continue to fail closed because no active registry row exists.
8. On restart, inspect journal read-only first; resume only operations with validated exact identity and a known safe stage. Corrupt/unsupported journal blocks mutations and ID allocation rather than being interpreted as empty.

A crucial implementation detail: SharedPreferences Editor commit can atomically update keys only within the same preference file. ProfileDocumentStore/ProfileStore/ProfileRuntimeStatusStore may use different preference files. Therefore the journal is a recoverable saga, not a claim of cross-file ACID atomicity. It must record each completed external store commit and retry exact-key operations.

## 5. Allocator integration gate

Both `reserveNextUserId` and `nextFreeUserIdForPackage` must include retired identities in their used-ID calculation. The check must match exact packageName + userId; tombstones for another package with the same numeric userId must not block this package.

Creation commit must reject a supplied reservation if its exact identity is tombstoned. Existing live clones and pending reservations remain unchanged.

A legacy migration decision is required: current devices have no tombstones for previously deleted identities. The app cannot reconstruct all historically deleted keys from the current CloneStore alone. Do not invent tombstones or renumber existing Clones. A safe rollout must either:
- introduce a new globally monotonic identity/generation token and include it in shortcut intents/registry records with a compatibility migration, or
- accept that only deletions occurring after the new tombstone feature are protected from future exact-key reuse, and keep a conservative legacy policy.

The selected approach must be explicit before code implementation.

## 6. Shortcut identity/generation decision

Current shortcut intent includes packageName and userId but no generation token. Permanent tombstones prevent future reuse of that exact key after the feature is installed. A stronger generation token would require a versioned registry/intent compatibility design and a stale shortcut with missing/old generation must fail closed.

API 26+ retirement must target only the one exact shortcut ID. API 21–25 cannot claim reliable exact launcher removal with the current legacy broadcast path. Do not send broad remove broadcasts. Keep exact launch guard and permanent tombstone.

## 7. Exact-isolation and recovery test matrix

Seed:
- target packageA#7;
- sibling packageA#8;
- neighbor packageB#7;
- global profile;
- all three exact typed/legacy/runtime profile records;
- exact and unrelated shortcuts;
- pending reservation for another identity;
- existing journal entry for another identity.

Required assertions:
- deleting packageA#7 never changes packageA#8, packageB#7, global settings, or shared APK;
- tombstone for packageA#7 blocks only packageA#7; it does not block packageB#7;
- allocator chooses packageA#9 if #7 and #8 are retired/live, and packageB can still allocate its own #7 if unused;
- duplicate/retried delete is idempotent and cannot delete a sibling;
- fail each stage before/after its durable commit; restart process; verify journal resumes exact stage and does not broaden selector;
- corrupt/unknown journal fails closed and never becomes empty;
- stale old shortcut cannot launch a recreated target identity;
- API 21–25 reports retirement unsupported/unconfirmed without broad broadcast;
- launcher IPC is not called while holding CloneStore.class monitor;
- journal never contains secrets.

## 8. Scope and status

This is a source audit and design document only. No production code was changed. No instrumentation/unit test, Gradle build, CI workflow, APK, emulator or physical-device test was run in this stage. No live Clone, shortcut, account, token, session or device data was accessed or deleted.

Next stage should resolve the legacy identity compatibility policy and implement only the versioned journal/tombstone persistence primitives plus pure JVM/source-contract tests. ShortcutManager integration and UI result wiring must remain a separate change after API behavior is verified.

Status:
- EXACT_COMPOSITE_IDENTITY_CONFIRMED
- PACKAGE_SCOPED_ID_REUSE_PATH_FOUND
- EXISTING_CREATION_RESERVATION_JOURNAL_REUSED_AS_DESIGN_PRECEDENT
- NO_DURABLE_DELETE_JOURNAL
- NO_RETIRED_ID_TOMBSTONE
- NO_SHORTCUT_RETIREMENT
- CROSS_PREFERENCE_CLEANUP_IS_SAGA_NOT_ATOMIC_TRANSACTION
- NO_PRODUCTION_PATCH_OR_TEST_EXECUTION
