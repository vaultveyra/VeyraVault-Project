# Stage 8.78 — Exact Clone Cleanup Transaction Gap and Safe Host Integration Plan

Date: 2026-12-02

## 1. Governing requirement

The user's requirement is absolute: removing one Clone must remove only data and metadata provably owned by that exact Clone. The selector is the immutable composite identity:

`CloneKey = (packageName, userId)`

Never broaden deletion to package-only, numeric-user-only, whole-user, whole AccountManager bucket, global profile, or shared package data.

If ownership or completion cannot be proven, preserve the ambiguous data, retain a retryable identity/reservation where required, and report a typed incomplete result. Do not claim successful full cleanup.

## 2. Live repository state checked before this audit

- Repository: `vaultveyra/VeyraVault-Project`
- Working branch: `feat/veyra-vault-product-foundation`
- PR #4 head at audit start: `73d7694cdfcaf3e95fca10cf17758281fb4c3a37`
- PR #4: open, Draft, unmerged; base branch `main`; PR API base SHA `12fd8a1c0c1217a1a08157ff7f217e63f3db67d1`.
- Actual `refs/heads/main` endpoint: `891f34d6aef19843aa80f0b89826a1755345d958`.

The main ref and PR's recorded base SHA differ. This is a pre-existing ref/base discrepancy; this stage does not update the PR base, merge, rebase, or modify main.

At audit start, no push or pull_request workflow runs and no combined status entries were returned for head `73d7694cdfcaf3e95fca10cf17758281fb4c3a37`. This is not a CI pass.

## 3. Exact host-side cleanup currently present

Source inspected at the feature branch head:

- `app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java`
- `app/src/main/java/com/veyravault/space/core/ShortcutHelper.java`
- `app/src/main/java/com/veyravault/space/ui/MainActivity.java`
- `app/src/androidTest/java/com/veyravault/space/core/AsyncCloneRepositoryInstrumentationTest.java`

The current `AsyncCloneRepository.removeClone(packageName, userId, engineAbsenceConfirmed, ...)`:

1. Rejects invalid identity or missing Engine-absence confirmation.
2. Runs on the repository's serialized worker.
3. Holds `synchronized (CloneStore.class)` across its CloneStore cleanup sequence.
4. Strictly reads the registry and requires the exact `packageName + userId` row.
5. Strictly validates pending reservations.
6. Removes the exact typed ProfileDocument entry.
7. Removes the exact legacy ProfileStore override.
8. Removes the exact ProfileRuntimeStatusStore readback entry.
9. Removes the exact CloneStore row last.

The existing exact-isolation instrumentation contract seeds target `packageA#7`, sibling `packageA#8`, and different-package neighbor `packageB#7`, plus global and per-Clone profiles/readbacks. It asserts only the target's records are removed and neighbor/global records survive.

This is strong host profile/registry isolation coverage, but it does not cover every Engine/Android-owned record and does not establish that the current test suite was executed on this head.

## 4. Transaction gap found in the current host flow

The current repository cleanup is a sequence of separate durable preference commits, not a single transaction and not a restart-persistent cleanup journal.

If a later cleanup step fails:
- earlier exact profile entries may already have been removed;
- the CloneStore row remains, which correctly prevents immediate identity release;
- retry can repeat those exact-key profile removals, but there is no durable stage ledger to report which stages completed;
- shortcut retirement and AccountManager cleanup are not included in the repository operation.

Do not solve this by moving CloneStore row removal earlier. Do not add broad cleanup calls to make the UI appear successful.

Before a future integration, define a durable cleanup record keyed by exact CloneKey, with typed stage outcomes and idempotent retry. The record must not contain credentials, tokens, account values, or session payloads.

## 5. Shortcut source facts and safe boundary

Pinned helper source confirms:
- Android 8+ shortcut ID is `packageName + "_" + userId`.
- The shortcut launch intent carries `shortcut_pkg` and `shortcut_uid`.
- The legacy path broadcasts `com.android.launcher.action.INSTALL_SHORTCUT` and has no equivalent stable app-managed shortcut ID in the current implementation.
- No exact shortcut retirement/disable operation is currently called by ordinary Clone uninstall.

Safe future contract:
- derive the exact ID only from the immutable CloneKey;
- use only a platform API that targets that one ID;
- never call remove-all, package-wide, or label-only operations;
- preserve same-package sibling and unrelated shortcut IDs;
- distinguish disabled/retired, not-found, unsupported, and unknown;
- do not claim a pinned tile physically disappeared from every OEM launcher;
- keep the existing exact registry validation in the launch path so a stale shortcut cannot redirect to a different Clone after ID reuse.

For API levels or launchers without reliable exact retirement, report unsupported/unconfirmed and preserve a safe stale-launch rejection barrier. Do not send broad legacy uninstall broadcasts.

## 6. AccountManager boundary

The prior pinned Engine audits remain controlling:
- persisted account buckets are indexed by numeric userId, not CloneKey;
- BAccount has no durable owner-package field;
- package visibility is not ownership;
- persisted authTokens are not caller-package-specific;
- TokenCache has userId and packageName;
- Session lacks a directly inspected caller-package field;
- the current uninstall callback reloads authenticator metadata but does not perform exact Clone account cleanup.

Therefore ordinary Clone uninstall must not delete the whole user bucket, whole account row based only on visibility, password/user-data/authTokens, or all sessions for a numeric user.

Future work must first prove ownership and sharing semantics, add compatibility-safe durable ownership only for newly attributable records, return typed AtomicFile persistence outcomes, and preserve legacy unknown-owner rows as `OWNERSHIP_UNCONFIRMED`.

## 7. Required exact-isolation acceptance matrix

For every cleanup stage, seed all of these concurrently:

- target `packageA#7`;
- same-package sibling `packageA#8`;
- different-package same-numeric-user neighbor `packageB#7`;
- Global profile/settings;
- shared APK while sibling remains;
- exact target shortcut plus sibling and unrelated shortcuts;
- target-owned, sibling-owned, shared, other-owned, and legacy unknown-owner account fixtures;
- target/sibling TokenCache entries and sessions;
- pending reservations and Clone registry entries.

After deleting target:
- only target-owned records with proven ownership may be removed;
- `packageA#8`, `packageB#7`, Global settings and shared APK must remain unchanged;
- account rows with uncertain/shared ownership must remain;
- only the exact shortcut ID may be retired;
- failures at every stage must preserve a retryable identity and never permit premature user-ID reuse;
- process restart and retry must not broaden the deletion selector.

## 8. Implementation gate and next bounded stage

No production Java/Engine patch was made in this audit. No test, build, CI, APK, emulator, or physical-device execution was performed.

Next stage should inspect the complete shortcut creation/launch and Engine uninstall call graph, confirm Android minSdk/targetSdk and platform API behavior, then write a separately committed implementation specification for an exact-ID shortcut retirement adapter plus a cleanup journal. AccountManager mutation remains blocked until durable owner proof and AtomicFile failure semantics are implemented and tested.

No live Clone data, launcher state, account names, passwords, user-data values, tokens, sessions, or device data were accessed or deleted.
