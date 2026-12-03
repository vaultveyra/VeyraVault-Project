# Stage 9.01 — Truthful Runtime profile refresh and active-process status

## Status
IMPLEMENTED_NOT_VERIFIED; SOURCE_READBACK_PASS; CONTRACT_WIRED_NOT_RUN; NO_BUILD_OR_RUNTIME_VALIDATION.

## Objective
Make the profile editor truthful when a user changes process-scoped Locale or Time Zone while a Clone may already be running. Do not imply that saving a profile hot-updates an existing third-party app process, and do not imply that an Engine Stop request proves the process has terminated.

## Baseline findings
- `ProfileRuntimeStatusStore.read` recomputes the exact Clone's effective Locale/Time Zone fingerprint. A changed effective value returns `current=false` and an empty status map; old APPLIED evidence is not displayed as current.
- `ProfileRuntimeStatusStore.record` checks the profile revision and effective fingerprint before persisting new readback evidence. A stale snapshot cannot be recorded as current after a profile change.
- `ProfileDocumentEditorActivity.performMutation` reloads the document and runtime status after a successful save, so the stale fingerprint state is re-evaluated.
- Existing instrumentation `cloneReadbacksRemainScopedAndOnlyEffectiveRuntimeChangesInvalidate` already verifies Clone-only changes stale only that Clone, Global Locale/Time Zone changes stale inheriting Clones, unrelated fields do not invalidate runtime proof, and stale evidence cannot be re-recorded. Do not duplicate this test.
- `CloneProfileLifecycleCallback.beforeCreateApplication` is the current apply point: safe defaults are applied, the current profile is resolved, Locale/Time Zone are applied and read back, then status is recorded.
- `Engine.stopClone` only proves that a supported stop method was invoked. Its own contract explicitly says process termination is not verified. Do not describe Stop as a guaranteed process restart or automatically issue it after profile save.
- The current UI stale/no-record text does not explicitly explain that already-running Clone processes are not hot-refreshed and may retain their prior process values until a fresh Application creation and new readback occur.

## Required changes
1. Add a visible bilingual explanation to the Clone Runtime readback summary for the no-record and stale cases:
   - profile save changes persisted settings but does not hot-apply Locale/Time Zone into an already-running third-party process;
   - an existing process may continue with the values applied when it was created;
   - do not treat the new profile as applied until a newly created target Application performs fresh Locale/Time Zone readback;
   - a historical readback is not proof that the corresponding process is still alive.
2. Add the same concise stale/no-readback explanation to the per-field observed result so users cannot mistake an old result for a live update.
3. Preserve existing status-store semantics, field statuses, profile revision/fingerprint format, callback timing, Clone process lifetime and active third-party sessions.
4. Add a focused Python source-contract check that verifies the truthful bilingual UI copy, status stale behavior, lifecycle safe-default/readback order, and the Engine Stop non-guarantee remains explicit.
5. Wire the contract into `.github/workflows/build-and-audit.yml` after the Stage 9.00 contract.
6. Update this document and the execution roadmap with implementation/readback evidence and precise validation boundaries.

## Constraints / non-goals
- Do not add a broadcast, ContentObserver, polling loop, cross-process signal, new runtime cache, or hot-reload path.
- Do not force-stop, kill, relaunch, or uninstall a real Clone after profile save.
- Do not claim that Engine Stop proves process termination.
- Do not modify session/account/package data, Clone identity, profile storage schema, fingerprint schema, status schema, or Binder authentication.
- Do not convert a stale readback into APPLIED or NOT_TESTED claims into success.
- Keep the existing per-Clone -> Global -> Safe Default precedence.
- Do not modify `main`, merge PR #4, or change its open/Draft/unmerged status.

## Acceptance criteria
- After saving a changed effective Locale/Time Zone, the reloaded UI presents old evidence as STALE / NOT_TESTED and explains that an existing app process may continue with its earlier values.
- No-record/unavailable states never claim the new setting is applied.
- A fresh Application lifecycle readback is the only existing supported path that can record new process-scoped verification.
- Existing instrumentation covers fingerprint invalidation and stale re-record rejection; no redundant replacement test is added.
- The source contract protects both language versions and the existing status/lifecycle invariants.
- GitHub readback confirms source, contract, Workflow and docs. Distinguish source checks from executed Python, Java, Gradle, CI, APK, emulator and physical-device validation.

## Regression / rollback
- UI copy only clarifies existing behavior. No session or app process is stopped.
- If the message claims too much, revise copy rather than weakening status-store validation.
- Roll back only UI copy, contract, workflow and Stage 9.01 docs if incorrect. Preserve Stage 8.99 provider locking and Stage 9.00 concurrency coverage.

## Validation boundary at specification time
- Feature branch HEAD: `5fafaaa16dfaaba9390e6d34999caac7e207b272`.
- main SHA last recorded by prior stage: `891f34d6aef19843aa80f0b89826a1755345d958`.
- PR #4: open, Draft, unmerged.
- No tests, build, CI, APK, emulator or physical-device checks are claimed by this specification.

## Implementation evidence — 2026-12-03

- Spec-first commit: `1ff6c1ce1b650ebe536aae0e0b3262597b3a617e`; the specification was committed before the UI and contract changes. Initial roadmap specification commit: `97c7d3cb22e4ab24e199e0f25db7a9a145dfc6de`.
- UI clarification commit: `02525cb8513792fdebcb124dbb4190cefc2f17e2`; added one bilingual `runtimeRefreshLimitation()` explanation and applied it to per-field UNAVAILABLE / NOT_TESTED / STALE messages and the Runtime summary's unavailable / no-record / stale branches.
- The explanation states that saving a profile does not hot-apply Locale/Time Zone into an already-running app, that the current process may retain prior values, that a new target Application lifecycle and fresh readback are needed to verify the new values, and that an Engine Stop request does not prove process termination.
- No Runtime status schema, fingerprint, Provider authentication, Clone identity, process lifetime, or session data was changed. The existing `cloneReadbacksRemainScopedAndOnlyEffectiveRuntimeChangesInvalidate` instrumentation already covers Clone/Global effective changes, stale status and stale re-record rejection, so it was inspected and intentionally not duplicated.
- Added `scripts/test_stage_9_01_runtime_refresh_truthfulness.py` in commit `eb8fa2e59e49b59ddbd3f544b644fc23726bf783`. It protects the bilingual explanation, current fingerprint checks, stale-status behavior, lifecycle safe-default / resolve / apply / readback ordering, successful-save reload behavior and the Engine Stop non-guarantee.
- Wired the Stage 9.01 source contract after Stage 9.00 in `.github/workflows/build-and-audit.yml`, commit `7e7838ea7c094941ce150a8fa2f9e2c9061f6b72`.
- GitHub readback confirmed the updated Profile Document Editor, source contract, Workflow, Engine stop contract, ProfileRuntimeStatusStore and existing status instrumentation. In-session source assertions passed for the Persian/English text, all stale/no-record UI branches, status read/record fingerprint guards and lifecycle order.
- The Stage 9.01 Python contract has NOT been executed. Existing Android instrumentation has NOT been executed during this stage. No Java compilation, Gradle build, GitHub Actions run, APK, emulator or physical-device validation is claimed.
- No automatic Engine Stop, force-stop, process restart, broadcast/observer, polling, or live-refresh mechanism was added. No real Clone/profile/account/session/credential data was accessed or deleted.
- `main` was not modified; PR #4 remains open, Draft, and unmerged.


## 2026-12-03 — status-store source-contract method signature correction

### Observed failure
Push CI run 47155483006 passed Stage 9.00 and then Stage 9.01 failed while locating the ProfileRuntimeStatusStore.record method. The source contract expected the signature to include the synchronized method modifier, but the current Java source declares record and read as public static methods and performs synchronization inside each method body with synchronized (CloneStore.class).

### Bounded correction
- Update the record signature used by the source-contract body extractor to the exact source declaration: public static boolean record(.
- Update the read signature to the exact source declaration: public static Snapshot read(.
- Add explicit assertions that both extracted method bodies contain synchronized (CloneStore.class), preserving the actual locking invariant.
- Keep the revision/fingerprint checks, stale snapshot behavior, status schema, Clone identity and lifecycle ordering assertions unchanged.
- Do not change ProfileRuntimeStatusStore production code or move/remove synchronization.

### Acceptance and safety
- Read back this amendment before editing the source-contract script.
- Read back the contract and confirm exact method signatures plus in-body CloneStore.class synchronization checks for both methods.
- Run the Stage 9.01 source contract in the feature-branch Push workflow.
- No Clone/profile/account/session/credential/token/cookie/app-private/Engine runtime data is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
