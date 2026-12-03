# Stage 8.92 — Active-launch marker and shortcut lifecycle

## Scope

Audit and harden the active-launch marker and app-owned shortcut creation against the exact Clone cleanup journal introduced in Stage 8.83 and the pre-Engine cleanup intent introduced in Stage 8.91.

Identity remains the exact composite `packageName + userId`. No package-wide, user-wide, or sibling cleanup is permitted.

## Findings

1. The active-launch marker writer previously checked only that a registry row existed. After cleanup entered `REQUESTED`, it could still overwrite the marker with the retiring Clone.
2. The strict active-launch reader previously returned the registry row while the cleanup journal was already `REQUESTED`, so a retiring Clone could still appear as the last active Clone until final registry retirement.
3. Shortcut creation previously ran directly from the UI path without joining the FIFO lifecycle queue. It could race a queued uninstall and publish a stale shortcut after cleanup intent.
4. API 26+ shortcut IDs are exact `packageName_userId`; shortcut intents carry the same package and user ID. Legacy API 21–25 uses the install-shortcut broadcast and does not provide a reliable exact app-owned removal contract.
5. The Stage 8.91 launch gate already blocks stale shortcuts from launching/installing a Clone whose exact identity is journaled, retired, malformed, or absent from the strict registry.

## Changes

- Make `CloneStore.recordActiveLaunch` synchronized on the shared CloneStore monitor and require the exact Clone to remain operational before writing.
- Make strict active-launch reads synchronized and return no active Clone when the exact identity has a cleanup journal or retired tombstone. Corrupt journal/tombstone state remains a strict failure; unknown state is not treated as an empty journal.
- Queue shortcut creation through `EngineOperationQueue`, the same process-local FIFO used by Clone launch and uninstall.
- Recheck exact operational status inside the queued shortcut operation before any launcher IPC. The launcher IPC is not performed while holding the CloneStore monitor.
- Preserve exact shortcut ID and package/user intent extras. Do not send broad launcher uninstall broadcasts.
- Add an instrumentation case proving a target marker cannot be rewritten/read after exact cleanup intent while a same-package sibling can still become active.
- Add and wire a static source-contract script.

## Shortcut retirement boundary

This stage does **not** claim that a pinned launcher tile can be physically removed on every Android version or OEM launcher. API 26+ pinned shortcut ownership/removal behavior is launcher-controlled; API 21–25 legacy shortcuts have no reliable exact removal contract. No broad uninstall broadcast is used. A stale tile is made non-operational by the strict launch gate and cannot redirect to a sibling because the shortcut carries the exact package/user identity and retired IDs are tombstoned.

If a future stage adds platform shortcut disabling/removal, it must target only the exact shortcut ID, run platform IPC outside CloneStore locks, preserve sibling shortcuts, and report unsupported/unknown launcher outcomes without claiming physical removal.

## Verification boundary

- Source changes are committed and must be read back from the feature branch.
- Instrumentation and static contract tests are added/wired but are not claimed executed unless a current-head CI run reports completion.
- No Java compilation, Gradle build, CI, APK, emulator, or physical-device result is claimed by this document.
- No real Clone, profile, account, credential, session, or launcher data was accessed or deleted during this source change.
- PR #4 remains open and Draft; no merge or direct `main` modification.
