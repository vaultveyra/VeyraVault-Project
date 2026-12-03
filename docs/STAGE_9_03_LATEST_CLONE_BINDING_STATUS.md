# Stage 9.03 — Latest per-Clone Worker binding wins Runtime status

## Status
SPECIFICATION_ONLY; IMPLEMENTATION_NOT_STARTED; NO_RUNTIME_VALIDATION.

## Objective
Prevent a delayed Runtime readback from an older Worker process from overwriting the status record of a newer process binding for the same exact Clone, while allowing multiple Worker PIDs to remain independently bound to that Clone.

## Baseline findings
- Stage 9.02 `ProfileRuntimeBindingRegistry` stores the latest binding for each authenticated Binder PID in `ACTIVE_BY_PID`.
- Its current `matches(pid, package, user, processName, token)` only answers whether that PID still has that exact binding. Two different PIDs can both match for the same Clone.
- `ProfileRuntimeStatusStore` intentionally stores one latest status record per exact Clone key `packageName#userId`.
- Provider status writes are serialized under `CloneStore.class`, but serialization alone does not impose begin-binding order: an older Worker may complete readback after a newer Worker has begun and then overwrite the single per-Clone record.
- Stage 9.02 tests deliberately proved multiple PIDs may independently bind the same Clone; this behavior must remain. The new rule applies only to which binding may authoritatively write/read the one per-Clone status record.

## Required changes
1. Keep `ACTIVE_BY_PID` unchanged in meaning: it holds each currently registered PID binding, and `matches` continues to mean exact per-PID binding match.
2. Add `LATEST_BY_CLONE`, keyed by the exact composite Clone identity, storing the latest accepted binding reference (PID + token + processName) for that Clone.
3. On `begin(pid, packageName, userId, processName, token)` under the registry monitor:
   - if this PID previously represented another Clone and was that Clone's latest binding, retire only that exact latest pointer;
   - replace the PID's active binding as today;
   - atomically mark the new binding as latest for the requested Clone;
   - do not remove or mutate any other PID binding for that Clone or sibling Clone.
4. Add `matchesLatestForClone(pid, packageName, userId, processName, token)`. It must require both:
   - the exact current per-PID binding still matches;
   - `LATEST_BY_CLONE` for `packageName#userId` points to that same PID and token.
5. Provider status branch must require `matchesLatestForClone` under the existing `CloneStore.class` cleanup boundary immediately before record.
6. `ProfileRuntimeStatusStore.record` must independently enforce `matchesLatestForClone` so non-Provider callers/tests cannot persist a superseded binding. Its write remains synchronized and preserves the existing status schema/key.
7. `ProfileRuntimeStatusStore.read` must return `exists=true,current=false,empty statuses` when the persisted PID/token is no longer the latest binding for that Clone. An older status must not appear current merely because its PID still has a registered binding and profile fingerprint is unchanged.
8. Keep multiple PID bindings independently active and matchable. A newer begin does not claim that older app process is stopped or dead; it only supersedes that process as the source of the single per-Clone summary/readback record.
9. Add instrumentation:
   - register PID-A for Clone X, then PID-B for the same Clone X;
   - assert both PIDs still `matches` their own exact binding;
   - assert only PID-B `matchesLatestForClone`;
   - attempt late status record from PID-A and require rejection;
   - record from PID-B and require the Snapshot to attribute PID-B/token-B;
   - verify beginning a Worker for Clone Y does not affect Clone X or sibling identities;
   - verify rebinding the current latest PID away from Clone X invalidates Clone X's prior status rather than silently promoting an older binding.
10. Add a Stage 9.03 source-contract script verifying registry dual indexes, atomic latest pointer update/retirement, Provider and StatusStore latest-binding checks, preserved per-PID multi-process matching, test coverage and no process termination side effects.
11. Wire the contract after Stage 9.02 in `.github/workflows/build-and-audit.yml`; update this document and roadmap with readback evidence.

## Constraints / non-goals
- Do not kill, stop, restart, pause, or uninstall any Worker or Clone.
- Do not remove the older PID from `ACTIVE_BY_PID` merely because a different PID becomes latest for that Clone.
- Do not convert one per-Clone status entry into a process inventory or change the preference schema/key.
- Do not change Clone identity, profile precedence, ProfileRuntimeFingerprint, Provider Binder authentication, cleanup journal, or lifecycle safe-default order.
- Do not add a process-liveness claim or infer that a superseded Worker has exited.
- Do not change per-PID token semantics introduced in Stage 9.02.
- Tests use synthetic package/user/PID/token values and restore the whole touched preference maps; clear in-memory registry state in setup/teardown.
- No real Clone/profile/account/session/credential data may be modified.
- Do not modify `main`, merge PR #4, or change its open/Draft/unmerged status.

## Acceptance criteria
- Two PIDs can remain independently registered for the same exact Clone.
- Only the most recently accepted begin-binding for that Clone can write or yield a current per-Clone status.
- A delayed older-Worker status is rejected even when its PID/token remains a valid per-PID binding and the profile fingerprint has not changed.
- A persisted prior Snapshot becomes stale immediately after a newer binding begins for that Clone.
- Sibling Clone status and active bindings remain isolated.
- Source/Workflow readback succeeds. Tests added/wired are not described as passing until actually executed.

## Regression / rollback
- If latest-pointer integrity is uncertain, fail closed: reject status writes and return stale/empty status rather than promote older process evidence.
- If a PID is rebound away from a Clone and was that Clone's latest pointer, remove only that pointer; do not silently select a different older PID as latest.
- Roll back only the Stage 9.03 latest-per-Clone pointer logic/tests/contract/docs if incorrect. Preserve Stage 9.02 per-PID bindings and all earlier changes.

## Validation boundary at specification time
- Feature branch HEAD: `4273ac4f651eebd95a46f4b70507f9d334c9d60b`.
- main SHA: `891f34d6aef19843aa80f0b89826a1755345d958`.
- PR #4: open, Draft, unmerged.
- No tests, build, CI, APK, emulator or physical-device checks are claimed by this specification.
