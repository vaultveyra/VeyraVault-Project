# Stage 8.79 — Shortcut Lifecycle, Exact Retirement and Stale-Launch Guard Audit

Date: 2026-12-02

## 1. Governing invariant

A shortcut belongs to exactly one CloneKey:

`CloneKey = (packageName, userId)`

The current API-26+ ID is derived as `packageName + "_" + userId`. Every future retirement operation must target only that exact ID. Never use remove-all, package-wide, label-based, or broad launcher broadcasts. A shortcut for a sibling Clone or another package must remain untouched.

## 2. Live source and repository state

Repository: `vaultveyra/VeyraVault-Project`  
Branch: `feat/veyra-vault-product-foundation`  
Head before this documentation commit: `21f0f98f69f2c68549799c9c0d8cdcfed8aac8f8`  
PR #4: open, Draft, unmerged; head matches the feature branch. PR API base SHA is `12fd8a1c0c1217a1a08157ff7f217e63f3db67d1`.  
The actual `refs/heads/main` previously read as `891f34d6aef19843aa80f0b89826a1755345d958`; the discrepancy remains unresolved and is not changed here.

Inspected live files:
- `app/src/main/java/com/veyravault/space/core/ShortcutHelper.java` (blob `0f6ec87eecc059da1b79148f4e9c34563356c70e`)
- `app/src/main/java/com/veyravault/space/core/AsyncCloneLaunchRepository.java` (blob `7c1a46834ec807eeaf0e8bc84ed559308de78a3f`)
- `app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java` (blob `dd4650010c55b0ccd1ae4fe0cdc123e4ff443dc9`)
- `app/src/main/java/com/veyravault/space/ui/MainActivity.java` (current branch source fetched; source SHA was not retained in the audit output)
- `app/src/main/AndroidManifest.xml` (blob `264a8c357ad1ffbfa42a2db48c59f166a1a62243`)
- `app/build.gradle` (blob `595cfd976e16da9973d401782bcd284c64eaee42`)

## 3. Shortcut creation behavior

`ShortcutHelper.addCloneToHome`:
- constructs a MainActivity intent carrying `shortcut_pkg` and `shortcut_uid`;
- API 26+ uses ShortcutManager and a ShortcutInfo ID `packageName + "_" + userId`;
- invokes `requestPinShortcut` when pinning is supported;
- otherwise sends the legacy `com.android.launcher.action.INSTALL_SHORTCUT` broadcast;
- does not persist an app-owned shortcut lifecycle record;
- does not inspect or report the result of the pin request beyond returning from the method;
- legacy broadcast uses the same Clone identity extras but has no reliable app-managed per-shortcut retirement handle in this implementation.

The app minSdk is 21. Therefore API 26+ and API 21–25 require different lifecycle behavior. The manifest declares the legacy INSTALL_SHORTCUT permission.

## 4. Shortcut launch and stale identity protection

MainActivity receives shortcut extras in both `onCreate` and `onNewIntent`, then calls `AsyncCloneLaunchRepository.launchClone(packageName, userId)`.

The launch repository:
- validates non-empty package name and non-negative userId;
- reads the registry strictly;
- searches for an exact packageName AND userId match;
- refuses launch if that exact Clone row is absent;
- only then calls the Engine launch operation.

This is an important stale-shortcut guard: a stale tile cannot fall back to another Clone merely because it shares a package name or numeric user ID. Keep this exact two-field lookup even after adding shortcut retirement.

One remaining consideration: the shortcut intent does not carry a generation/token, so if the same package/user identity is eventually reused, an old pinned shortcut could point at a newly created Clone with the reused identity. The existing pending-reservation mechanism prevents concurrent reuse but does not by itself prove never-reuse after completed deletion. A durable retired-identity/generation policy must be decided before relying on identity-only stale-tile protection across reuse.

## 5. Removal integration gap

The current `AsyncCloneRepository.removeClone` performs exact-key typed profile removal, exact-key legacy override removal, exact-key runtime readback removal, then exact CloneStore row removal while holding the CloneStore class monitor. It does not call ShortcutManager, does not retire the corresponding launcher shortcut, and does not maintain a persistent shortcut lifecycle record.

The MainActivity single and batch uninstall flows call Engine uninstall/absence verification and then the repository cleanup. They do not currently invoke exact shortcut retirement. A shortcut-retirement failure therefore cannot currently be represented in the uninstall result.

Do not insert a shortcut API call casually inside the existing preference cleanup critical section. Launcher service calls are external IPC and must not run while holding CloneStore's class monitor or a preference mutation lock.

## 6. Safe retirement design

For API 26+:
- compute the one exact shortcut ID from the immutable CloneKey;
- use only a documented per-ID disable/retire operation (for example, ShortcutManager.disableShortcuts with a singleton ID list) after confirming platform semantics for pinned shortcuts;
- optionally remove that same ID from dynamic shortcuts only if the implementation actually publishes dynamic shortcuts; current source uses requestPinShortcut and does not establish such publication;
- never call removeAllDynamicShortcuts, disable all shortcuts, or pass package/label wildcards;
- classify outcomes as RETIRED_OR_DISABLED, NOT_FOUND, UNSUPPORTED, and UNKNOWN/IPC_FAILURE;
- do not claim the launcher physically removed every OEM copy. Disabling an exact pinned shortcut and deleting a launcher-owned pinned tile are not necessarily equivalent.

For API 21–25:
- there is no equivalent reliable app-managed per-ID pinned-shortcut retirement API in the current implementation;
- do not broadcast broad uninstall/remove requests;
- retain a stale-launch rejection mechanism and report shortcut retirement as UNSUPPORTED/UNCONFIRMED;
- a future app-owned shortcut registry may track what was requested, but it cannot prove the launcher honored or removed a legacy broadcast shortcut.

## 7. Required transaction ordering

Do not make launcher IPC part of the CloneStore synchronized section.

Proposed future coordinator:
1. Persist a cleanup journal row keyed by exact CloneKey and a unique operation token; retain the CloneStore identity/reservation.
2. Confirm Engine package absence and exact managed per-user data-root absence as the existing host flow requires.
3. Invoke exact-ID shortcut retirement outside CloneStore locks; persist its typed outcome.
4. Remove only exact-key host profile/readback data; persist each stage result.
5. Remove the CloneStore row only after required cleanup stages have reached an explicitly accepted terminal state; keep a tombstone/generation guard if old pinned shortcuts could survive.
6. If shortcut retirement is unsupported or unconfirmed, do not broaden cleanup. Preserve the stale-launch guard and retain an identity tombstone so a stale tile cannot launch a later Clone under the same key.
7. Make every stage idempotent and recoverable after process death. The journal stores identity, operation token, stage enum, timestamps and non-sensitive result codes only—never credentials, tokens, account values or session payloads.

Product decision required: whether an uninstall may complete while a launcher tile is merely disabled/unconfirmed, provided the old identity remains permanently blocked from reuse. The safe default is retain a retired-identity tombstone and never reuse that exact CloneKey.

## 8. Exact-isolation tests required

Create fake ShortcutManager/adapter tests with:
- target ID for `packageA#7`;
- sibling ID for `packageA#8`;
- neighbor ID for `packageB#7`;
- unrelated shortcut IDs.

Assert the retirement adapter receives exactly one ID and leaves all others unchanged. Cover API 26+ pinned/dynamic behavior separately, unsupported legacy API 21–25, service unavailable, not found, duplicate retry, process death between journal and IPC, and stale tile launch after CloneStore row removal.

Launch tests must prove:
- exact target row launches before deletion;
- absent target never falls back to same-package sibling;
- absent target never falls back to same-user different-package neighbor;
- old shortcut cannot launch a new Clone if a deleted CloneKey is ever recreated.

Also retain the three-way host cleanup isolation fixture and global settings/shared APK preservation assertions from Stage 8.78.

## 9. Implementation boundary

This stage is source audit and design only. No production code was changed. No instrumentation or unit test was run, no Android build/CI/APK was produced, and no launcher or physical-device behavior was exercised. The API 26+ pinned-shortcut behavior and OEM launcher response still require Android API documentation review plus emulator/device tests before implementation is accepted.

No real Clone, shortcut, account, token, session, or device data was read or deleted.
