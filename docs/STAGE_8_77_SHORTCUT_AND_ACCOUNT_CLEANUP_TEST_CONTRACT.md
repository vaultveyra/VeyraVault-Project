# Stage 8.77 — Exact Clone Shortcut Retirement and Account Cleanup Test Contract

Date: 2026-12-02

## 1. Stage objective

Turn the Stage 8.75–8.76 findings into a safe implementation contract for the ordinary Clone uninstall path.

Non-negotiable identity:
`CloneKey = (packageName, userId)`

A cleanup operation must never use package name alone, numeric user ID alone, display name, space number, or a broad user bucket as its deletion selector.

This stage is design and source-audit only. No app or Engine source implementation was changed.

## 2. Current host uninstall ordering (pinned branch)

Branch before this stage: `e5428956a10a7f57fb70711fd42315cdb3d0b864`.

Current flow:
1. MainActivity asks Engine to uninstall the exact package/user pair.
2. Engine wrapper requires explicit package/user absence and absence of four managed per-user data roots.
3. MainActivity calls `AsyncCloneRepository.removeClone(packageName, userId, true, ...)`.
4. Repository, under the CloneStore class monitor, removes the exact typed profile, exact legacy override, exact runtime readback entry, and the exact CloneStore row last.

The current repository does not yet include Android launcher shortcut retirement or an AccountManager cleanup result in its transaction.

Important transactional concern: do not simply call shortcut cleanup after the CloneStore row has been removed. If shortcut retirement is required for the operation's completion, it must be a staged cleanup step before releasing the numeric Clone identity, or be recorded in a durable pending-cleanup ledger. If Android/launcher APIs cannot confirm retirement, keep the identity reserved or report a typed partial-cleanup state; do not silently claim all Clone-owned metadata is gone.

## 3. Launcher shortcut cleanup contract

### Current source facts

- Android 8+ path uses `ShortcutManager.requestPinShortcut`.
- Its shortcut ID is exactly `packageName + "_" + userId`.
- The shortcut intent contains `shortcut_pkg` and `shortcut_uid` extras.
- Legacy path broadcasts `com.android.launcher.action.INSTALL_SHORTCUT` and does not create a stable app-controlled shortcut ID in the same API model.
- No shortcut-removal or disable call exists in the current helper or ordinary uninstall callback.
- MainActivity launch handler re-validates the package/user identity through the launch repository; a stale shortcut should fail closed if the exact Clone row no longer exists, but that is not equivalent to retiring the launcher shortcut.

### Required implementation

Add an exact-identity helper accepting the immutable CloneKey. For Android ShortcutManager:
- derive only the exact shortcut ID from packageName and userId;
- query dynamic/pinned shortcut state where supported;
- disable or retire only that ID using the platform API whose semantics are verified for the app's supported API levels;
- do not call broad `removeAllDynamicShortcuts`, package-wide cleanup, or any API with an unbounded selector;
- preserve every sibling ID and unrelated app shortcut;
- make repeated retirement idempotent.

Do not claim that a pinned shortcut has been physically removed from every OEM launcher. Android may leave a disabled/stale launcher tile until the launcher refreshes or the user removes it. The implementation must distinguish `DISABLED/RETIRED`, `NOT_FOUND`, `UNSUPPORTED`, and `UNKNOWN`; only claim physical removal if the platform actually confirms it.

For the legacy broadcast path:
- if using `com.android.launcher.action.UNINSTALL_SHORTCUT`, send only an intent/name pair reconstructed from the same packageName/userId and exact label contract;
- treat launcher support as best-effort and unconfirmed;
- never issue a package-wide or label-only removal;
- ensure the stale shortcut cannot launch a different Clone after user-ID reuse. The existing launch handler's exact registry validation is a second safety barrier, not a substitute for launcher retirement.

### Ordering

The safe future transaction is:
1. Engine confirms exact Clone absence.
2. Exact profile/runtime metadata cleanup is staged.
3. Exact shortcut is retired/disabled (or an explicit unsupported/unconfirmed outcome is recorded).
4. Account cleanup returns a typed result (see below).
5. CloneStore row is released only after all required target-owned cleanup steps have durable outcomes.

If a durable cleanup ledger is introduced, key it by exact CloneKey and make it restart-safe. Never reuse the numeric user ID while any cleanup stage is unresolved.

## 4. AccountManager cleanup contract

### Persisted account row

Pinned `BAccount` has:
- account;
- password;
- accountUserData;
- visibility keyed by package name;
- authTokens keyed by token type;
- last-authenticated time.

It has no durable owner-package field. The account bucket is indexed by userId. Consequently:
- remove only the exact target package's visibility mapping, if present;
- do not delete the whole account row because target package is visible to it;
- do not erase accountUserData/password/authTokens merely because the Clone is removed;
- delete an account row only after a new durable owner field or equivalent reviewed ownership proof identifies the target authenticator package AND no other consumer/owner remains;
- legacy rows with unknown ownership must be preserved and reported as `OWNERSHIP_UNCONFIRMED`.

### TokenCache

Pinned TokenCache includes both `userId` and caller `packageName`. A candidate cleanup selector is exact `(packageName, userId)`; verify every read/write path and synchronization before implementation. Never clear all caches for a user.

### Outstanding Session

Session has a `BUserAccounts` reference and account type, but no direct caller-package field in the inspected base declaration. Cancellation requires proof that:
- its account bucket is the target userId;
- its account type resolves to the authenticator package being removed for that user;
- the session is not servicing another valid consumer.

If any proof is absent, do not cancel the session by broad user or account-type match. Report it as unresolved rather than risking another app's active account operation.

### Persistence

Current `saveAllAccounts()` returns void and logs AtomicFile failures. A new cleanup path must return a typed persistence outcome and use AtomicFile start/finish/fail semantics correctly. It must not report success when the account file could not be durably committed.

## 5. Typed cleanup outcome

The future Engine/host boundary should represent at least:
- `CLEANED`: exact target-owned item cleanup committed;
- `NOT_PRESENT`: exact target item was already absent;
- `PRESERVED_SHARED`: record is shared or still consumed by another package;
- `OWNERSHIP_UNCONFIRMED`: legacy record cannot safely be attributed;
- `UNSUPPORTED`: platform does not expose a reliable retirement operation;
- `RETRYABLE_FAILURE`: persistence or cleanup failed but can be retried;
- `INDETERMINATE`: outcome cannot be proven.

Do not collapse these into a boolean success. The host must preserve the Clone identity for retryable/indeterminate required cleanup. A preserved shared account is not a failure if the target package's visibility/cache/session ownership cleanup is complete and the shared account itself is correctly retained.

## 6. Required disposable fixtures and tests

### Shortcut fixtures
1. Seed shortcut IDs for target `packageA_7`, sibling `packageA_8`, and unrelated `packageB_7`.
2. Retire target; assert only `packageA_7` is disabled/retired and sibling/unrelated entries are unchanged.
3. Repeat retirement; assert idempotent `NOT_FOUND/RETIRED` result without affecting siblings.
4. Simulate API < 26 legacy shortcut path; assert only exact target uninstall broadcast is emitted and result remains unconfirmed/best-effort.
5. Attempt to launch a stale shortcut after Clone row removal and after numeric ID reuse; assert the old package/user identity cannot redirect to a new Clone.
6. Inject shortcut API failure; assert pending cleanup/Clone identity remains reserved.

### Account fixtures
1. Target authenticator-owned account with no other consumer and explicit owner metadata: remove only under reviewed ownership proof.
2. Target authenticator-owned account visible to sibling package: remove target visibility only; preserve account/password/data/tokens for sibling.
3. Other authenticator's account visible to target: remove target visibility only; preserve account.
4. Legacy account without owner metadata: preserve and return `OWNERSHIP_UNCONFIRMED`.
5. Target and sibling TokenCache entries in same user bucket: remove only exact package/user target cache entries.
6. Sessions across users and account types: cancel only provably target-owned session.
7. AtomicFile write/finish failure: typed failure, no false success, retryable state preserved.
8. Restart after partial cleanup: idempotent continuation without broadening selector.

### End-to-end exact-isolation matrix
For every cleanup stage, seed:
- target `packageA#7`;
- same-package sibling `packageA#8`;
- different-package same numeric user `packageB#7`;
- global settings;
- shared APK while sibling remains;
- unrelated account, visibility, token, session and shortcut entries.

After target removal, assert only target-owned records are changed. Assert every sibling/global/shared record remains byte-for-byte or semantically identical as appropriate.

## 7. Decision and implementation gate

No production shortcut or AccountManager cleanup patch is made in this stage. Before code changes:
- verify ShortcutManager API behavior against minSdk 21 and actual target SDK after workspace preparation;
- choose the exact pinned-shortcut disable/retire semantics and document launcher limitations;
- add durable ownership to newly created account rows without silently assigning owners to legacy rows;
- define a result-bearing AtomicFile persistence API;
- audit TokenCache and Session synchronization/callers;
- add disposable fixtures and wire them into CI before enabling cleanup.

The user's exact-isolation rule takes precedence over making the deletion UI appear fully successful. When ownership is ambiguous, preserve the data, reserve the Clone identity as needed, and report the incomplete cleanup.

No Engine/app Java patch, test execution, Build, CI, APK, emulator or physical-device execution was performed. No live Clone data, launcher state, account, password, user-data value, token or session was accessed or deleted. PR #4 remains open and Draft; no merge was performed.
