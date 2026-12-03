# Stage 9.03 — Latest per-Clone Worker binding wins Runtime status

## Status
IMPLEMENTED_NOT_VERIFIED; SOURCE_READBACK_PASS; INSTRUMENTATION_ADDED_NOT_RUN; CONTRACT_WIRED_NOT_RUN; NO_BUILD_OR_RUNTIME_VALIDATION.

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

## Implementation evidence — 2026-12-03

- Spec-first commit: `448a701cdaad0320a05d8ede6b88ff943440c248`; initial roadmap specification commit: `9a2eff69af10f7206f6d211300ac763a0f2f27b2`.
- Extended `ProfileRuntimeBindingRegistry` with `LATEST_BY_CLONE` while preserving the original per-PID `ACTIVE_BY_PID` meaning (commit `59f2ef813d0322c791b5db72a75e22e38dff96a7`). `matches` still reports whether a PID has its exact current binding; new `matchesLatestForClone` additionally requires that PID/token to be the latest accepted binding for that exact Clone.
- Registry begin is atomic under its monitor. When a PID is rebound away from a Clone, only that PID's latest pointer is removed and no older PID is auto-promoted. A new accepted binding for the target Clone becomes its latest status authority. Different PIDs remain independently active.
- Provider status branch now checks latest per-Clone authority under `CloneStore.class` immediately before persistence (commit `d1ac1d0198327435c287bf026f83c02ca13cf35a`). `ProfileRuntimeStatusStore.record` and `read` independently require the same latest binding; status from an older active Worker is rejected, and an existing snapshot becomes stale as soon as a newer binding begins.
- Unified Runtime Status Store lock order to `CloneStore.class` for record, read and remove (commits `6601c15b4c95fe6412e99572f3772559d56bdb12`, `069a952c8945189e4442249fe0b7e5cd215dc96a`, `400f1a012ac43351139f54b4b68122b998b73431`). This removes the prior StatusStore-class → CloneStore inversion; Provider and UI status paths now use the same CloneStore-first order as Worker begin-binding and cleanup.
- Extended `ProfileRuntimeBindingRegistryInstrumentationTest` (commits `cf78a05977f583b6155b2dfa52fbaf3a8dc76a92`, `5814e2a938e2ada6b665b692c10ad5f47f35fee0`): two PIDs for one Clone remain independently `matches`-valid, only the newer is latest, rebinding the latest PID away does not promote the older PID, and a sibling Clone registration leaves the first Clone's latest pointer intact.
- Added `olderWorkerCannotOverwriteLatestSameCloneReadback` in `ProfileRuntimeStatusStoreInstrumentationTest` (commit `bd9bdf8f7929151ddd5e6e083b720eec9f23c5a9`). It simulates an older Worker reporting after a newer binding: the older record is rejected, the newer record persists with its PID/token, and a third later binding makes that status stale with an empty map. All five StatusStore instrumentation scenarios now seed their exact synthetic Clone rows with `TestCloneStoreFixtures`, snapshot the complete `veyravault_clones_v2` preference map, and restore it with the profile/status maps in `finally` (seed/restore hardening commit `086a74fd3fba1b9e3bdaa110d732858bc4b988c0`; helper formatting commit `6d8d4f824114db0c838ba4d933ac85865fa5fd3e`). The registry resets in test setup/teardown.
- Added `scripts/test_stage_9_03_latest_clone_binding_status.py` (commit `3bba9b6ff3ee395e9ed42530bda6a9e438871ede`; sibling isolation assertion commit `25309a0d54a5e51934c93119a3b347cb1295831a`; fixture restoration assertion commit `f96a2fc7f5874b32be3a924cffae06161cfec9af`). It verifies dual indexes, atomic latest pointer handling, Provider/Store latest-binding checks, CloneStore-first lock order, multi-PID coverage, synthetic Clone fixture seed/restore and rejection of process termination side effects.
- Updated the Stage 9.02 source contract for the stronger latest-binding checks and the consistent StatusStore lock order (commits `b9023fc3c0b6ead81e34bf94ed742e89a8e70619`, `817863a8e1aac7583254a692a60a546941b0cc8d`).
- Wired the Stage 9.03 contract after Stage 9.02 in `.github/workflows/build-and-audit.yml` (commit `1e64a4eec2930c68d3aa0d1af178184f9e69875e`); removed an accidental duplicate step so the final workflow contains exactly one Stage 9.03 execution (commit `b3662a0b9a86e1d5872ba99761694b4a88a1316c`).
- GitHub readback and in-session source assertions were performed for Registry, Provider, StatusStore, both instrumentation classes, Stage 9.02 and 9.03 contracts, Workflow and this document. Python contract files have NOT been executed. No Android instrumentation, Java compilation, Gradle build, GitHub Actions run, APK, emulator or physical-device validation is claimed.
- The latest per-Clone status policy intentionally represents only the newest accepted Worker binding. Older Worker processes are not terminated or assumed dead; they remain independently registered but their delayed status cannot replace the newest one.
- No status preference key/schema, profile revision/fingerprint, Clone identity, Binder authentication, cleanup journal or real Clone/profile/account/session/credential data was changed.
- `main` was not modified; PR #4 remains open, Draft, and unmerged.
