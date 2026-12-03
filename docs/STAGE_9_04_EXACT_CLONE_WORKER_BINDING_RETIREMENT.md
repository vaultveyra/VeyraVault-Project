# Stage 9.04 — Exact Clone Worker-binding retirement and lifecycle safety

## Status
Specification was committed before implementation. The source and test changes below follow this recorded scope.

## Verified baseline
- `ProfileRuntimeBindingRegistry` holds in-memory `ACTIVE_BY_PID` bindings and one `LATEST_BY_CLONE` status-authority pointer per exact `packageName#userId`.
- `begin(pid, packageName, userId, processName, token)` replaces a reused PID and retires only the prior latest pointer when that pointer still references the displaced binding. It does not promote an older PID.
- `ProfileRuntimeStatusStore.remove` removes only the persisted status record. It does not remove any in-memory PID binding.
- The Clone cleanup transaction advances through `RUNTIME_STATUS_REMOVED`, then `CloneStore.finalizeCloneCleanup` atomically removes the exact Clone row, records its tombstone and marks `REGISTRY_RETIRED`. The current code does not retire the matching in-memory Worker bindings at that boundary.
- `AsyncCloneRepository.resumeCloneCleanup` can encounter an already-retired journal stage and continue directly to `completeCloneCleanup`; therefore retry/recovery must also be safe and idempotent.
- Provider authentication reflects the Engine's `BProcessManagerService.findProcessByPid` and fails closed if the exact ProcessRecord cannot be obtained. The app-owned lifecycle callback exposes Application creation callbacks, not a proven Worker-process-death callback.

## Problem
After an exact Clone reaches durable registry retirement, one or more old Worker PID/token entries for that exact Clone can remain in the host Provider's in-memory registry until PID reuse or Provider-process restart. Persisted status is already removed, but the runtime binding map is not. This is a memory/lifecycle cleanup gap, not evidence that a Worker is still alive.

## Required design
1. Add a synchronized, exact-identity registry operation that retires **all** entries in `ACTIVE_BY_PID` whose package and user ID both equal the target Clone, and removes that Clone's `LATEST_BY_CLONE` pointer.
2. Never remove a same-package/different-user binding or a different-package/same-user binding. Never remove another Clone's PID entry. Never promote an older PID after retiring the latest pointer.
3. Invoke exact in-memory retirement only after the durable exact Clone retirement/tombstone commit succeeds. On an already-`REGISTRY_RETIRED` retry/recovery path, repeat the retirement idempotently before completing the journal. If the persistent commit fails, do not report cleanup complete.
4. Preserve lock order: `CloneStore.class` first, then the registry's synchronized monitor. Do not introduce the inverse order.
5. Keep PID reuse safe through the existing fresh-token `begin` replacement rule. Do not rely on PID alone as identity.
6. Provider-process restart continues to invalidate every old binding by resetting process-local memory; no binding tokens are persisted.
7. Do not claim or implement arbitrary Worker-death detection in this stage. No reliable death callback/API is established by the current app-owned lifecycle callback. Do not use a fixed TTL, idle timeout, guessed ProcessRecord collection, polling, or a best-effort Application callback as proof of death.
8. Keep Runtime status explicitly as historical readback, not a guarantee of OS-process liveness.

## Required tests and source contract
- Registry instrumentation seeds at least two PIDs for the target Clone, plus both sibling collision forms: same package with another user ID, and another package with the same numeric user ID.
- After exact retirement, every target PID/token and the target latest pointer must fail matching; both sibling identities must remain fully matchable. A repeated retirement must be harmless and must not promote any old binding.
- Clone cleanup instrumentation must drive only synthetic identities through the existing `RUNTIME_STATUS_REMOVED` → `REGISTRY_RETIRED` boundary and verify in-memory retirement happens only after successful durable retirement. Retry from `REGISTRY_RETIRED` must also retire any remaining synthetic target binding before `COMPLETE`.
- Tests must snapshot and restore all touched SharedPreferences maps in `finally`, and clear the process-local registry in setup/teardown. No real Clone, app-private data, account, credential, token, or session may be read, written, or removed.
- Add a Python source contract and wire it once into `.github/workflows/build-and-audit.yml` after Stage 9.03. Keep all existing contracts and test stages.
- Source assertions, not a successful build or CI run, must be labelled as such unless the corresponding workflow actually executes.

## Explicit non-goals and safety constraints
- No stopping, killing, force-stopping, restarting, polling, or broadcasting to Worker processes.
- No guessed process-liveness inference, fixed expiry, or automatic promotion of stale PIDs.
- No profile/status schema or preference-key migration; no Clone ID allocation changes; no Engine ABI or reflection changes.
- No Room cutover, backup/restore work, VPN changes, UI beautification, or notification badge wiring.
- No changes to `main`; PR #4 remains open, Draft, and unmerged.
- No changes to Global profile/settings or sibling Clone records.
- No access to real app accounts, sessions, credentials, or app-private data.

## Acceptance criteria
- Exact target Clone bindings are retired at the durable Clone cleanup boundary and on a safe `REGISTRY_RETIRED` retry.
- Same-package/different-user and different-package/same-user siblings remain untouched and matchable.
- No older PID is promoted; new PID reuse still requires a fresh UUID token.
- Lock order remains CloneStore-first.
- Existing cleanup journal, persisted status removal, tombstone, and registry-row ordering remain intact.
- Test and workflow wiring are present and read back from the feature branch.
- Final status clearly separates implemented source, source-readback, tests added, tests run, CI/build, and runtime validation. No unperformed verification is claimed.

## Implementation evidence

- Added `ProfileRuntimeBindingRegistry.retireClone(packageName, userId)`: synchronized exact composite-identity eviction across every matching PID binding, plus removal of only that Clone's latest-authority pointer. It never promotes an older PID.
- Updated `CloneStore.finalizeCloneCleanup`: in-memory eviction occurs only after the combined exact Clone row/tombstone/`REGISTRY_RETIRED` SharedPreferences commit succeeds. A failed commit leaves the PID bindings untouched. Repeated finalization at an already-retired stage reconciles the exact in-memory identity.
- Updated `CloneStore.completeCloneCleanup`: both a `REGISTRY_RETIRED` retry and an already-`COMPLETE` retry idempotently clear the exact Clone's process-local bindings after exact row-absence and tombstone checks.
- Lock order remains CloneStore monitor first, then the registry monitor; no inverse call path was added.
- Extended `ProfileRuntimeBindingRegistryInstrumentationTest` to cover two PIDs for one target, both sibling collision forms, latest-authority behavior, idempotent retirement, and no sibling mutation.
- Added `ProfileRuntimeBindingCleanupInstrumentationTest` using synthetic identities only. It proves corrupt tombstone state prevents retirement and preserves the target binding; successful durable retirement removes the target bindings; a synthetic leftover at `REGISTRY_RETIRED` is removed on retry before `COMPLETE`; both sibling identities remain intact. The touched CloneStore preference map is snapshotted/restored in `finally` and teardown.
- Added `scripts/test_stage_9_04_exact_clone_worker_binding_retirement.py` and wired it once after the Stage 9.03 source contract in `.github/workflows/build-and-audit.yml`.
- GitHub readback was performed for the changed Java source, instrumentation, Python contract, workflow, this specification, and the project roadmap. In-session source assertions passed for the exact eviction, commit-before-retire ordering, retry cleanup, sibling isolation test presence, and one-time workflow wiring.
- The Python contract has NOT been executed. Android instrumentation, Java compilation, Gradle build, GitHub Actions, APK, emulator, and physical-device validation have NOT been run/verified in this stage. No runtime process-death behavior is claimed.
- No real Clone/profile/app-private/account/credential/token/session data was accessed or deleted. No Global settings, sibling Clone data, Engine API, status schema, preference key, or main-branch content was changed.

## Current status
`IMPLEMENTED_NOT_VERIFIED; SOURCE_READBACK_PASS; INSTRUMENTATION_ADDED_NOT_RUN; CONTRACT_WIRED_NOT_RUN; NO_BUILD_OR_RUNTIME_VALIDATION.`
