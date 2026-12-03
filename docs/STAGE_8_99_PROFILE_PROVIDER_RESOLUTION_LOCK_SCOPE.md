# Stage 8.99 — Profile Provider resolution lock scope and exact cleanup isolation

## Status
IMPLEMENTED_NOT_VERIFIED; SOURCE_READBACK_PASS; INSTRUMENTATION_ADDED_NOT_RUN; CONTRACT_WIRED_NOT_RUN; NO_RUNTIME_VALIDATION.

## Objective
Ensure a profile-resolution request from a virtual Clone is linearized with the exact Clone cleanup journal. The Provider must either finish reading/merging/building the response while the exact Clone is still active, or reject the request after cleanup intent has won the CloneStore monitor. It must not continue profile reads after REQUESTED is committed.

## Source-backed finding at baseline
In `ProfileRuntimeProvider.call`, non-status resolve requests authenticate the Binder caller and requested package/user identity, then enter `synchronized (CloneStore.class)` and call `CloneStore.requireActiveCloneForProfileWrite`. The synchronized block currently closes immediately after this guard. The subsequent strict reads from ProfileStore/ProfileDocumentStore, legacy bridge merge, field resolution, and response Bundle construction happen outside the monitor, despite the code comment promising that the full resolution is protected.

Cleanup intent and finalization use synchronized CloneStore methods / the same class monitor. Releasing the monitor after only the guard creates a check-then-read window: cleanup can commit REQUESTED after the active check but before profile resolution finishes.

The status-write request path already holds CloneStore.class through the active-identity recheck and status store write; it is not part of the confirmed gap.

## Required changes
1. Keep the existing `CloneStore.class` monitor held from `requireActiveCloneForProfileWrite` through:
   - strict Clone/Global legacy ProfileStore reads;
   - strict Clone/Global typed ProfileDocumentStore reads;
   - legacy environment bridge merge;
   - `ProfileDocumentResolver.resolveAll` and field validation/Bundle construction for document requests;
   - legacy payload merge and response Bundle construction for legacy requests.
2. Do not hold the monitor across external Binder/Engine IPC. The authenticated PID lookup remains before the monitor; all protected work is local storage/resolution and response construction.
3. Preserve the status-request branch behavior and its existing exact identity/process authentication.
4. Add an instrumentation regression using only synthetic Clone identities:
   - seed a target Clone, a same-package/different-user sibling, and a different-package/same-user sibling;
   - verify all can resolve before cleanup;
   - persist REQUESTED for the exact target;
   - verify the exact target fails with cleanup-in-progress;
   - verify both sibling identities continue resolving;
   - restore every preference namespace touched by the test in finally.
5. Add a source-contract script that verifies the CloneStore monitor encloses the guard, every profile read/merge and response construction; verifies the helper `resolveMergedProfile` keeps its own full-read lock; and protects exact Binder UID/PID/package/user/process authorization and client fail-closed behavior.
6. Wire the contract script into `.github/workflows/build-and-audit.yml` after the Stage 8.98 test. Update this document and the execution roadmap with implementation and verification evidence.

## Constraints / non-goals
- Do not change Provider method names, Bundle key names, public IPC contract, manifest authority/export status, profile precedence, field schemas, revision/fingerprint semantics, or process assignments.
- Do not weaken Binder UID/PID authentication, exact packageName + userId mapping, process-name check for runtime status writes, or registered-Clone validation.
- Do not add host fallback, stale local SharedPreferences reads, automatic repair, or a cache in ProfileRuntimeClient.
- Do not change Engine/Clone launch, uninstall, cleanup stage progression, queue ordering, or Clone identity allocation.
- Do not hold CloneStore.class while making Binder/Engine IPC calls.
- Tests must use synthetic fixtures and restore complete preference maps. No real Clone/profile/account/session/credential data access or deletion.
- Do not modify main, merge PR #4, or change its open/Draft/unmerged state.

## Acceptance criteria
- A source-level brace-aware check proves the resolve synchronized block includes all ProfileStore/ProfileDocumentStore reads, legacy bridge merges, resolver work and response payload creation.
- Instrumentation proves the exact journaled identity is denied while both sibling identity forms remain readable.
- Existing status-request authentication and status-write lock remain intact.
- Workflow wiring and changed-file GitHub readback succeed.
- Report source checks separately from executed Python, Android tests, Java compile, Gradle build, CI, APK, emulator and physical-device validation.

## Regression / rollback
- Default profile reads for active Clones retain Clone -> Global -> System precedence and current output Bundle schema.
- Reads for a Clone with REQUESTED or a retired tombstone return the existing fail-closed Provider error; no sibling identity is blocked.
- If an issue is found, revert only the synchronized-scope expansion and the associated focused contract/test/documentation. Never clear or rewrite persisted Clone/profile data during rollback.

## Validation boundary at specification time
- Feature branch HEAD: `bb112559bb994d75e1c9287c274eedf1271b0896`.
- main SHA: `891f34d6aef19843aa80f0b89826a1755345d958`.
- PR #4: open, Draft, unmerged.
- No tests, build, CI, APK, emulator or device checks are claimed by this specification.

## Implementation evidence — 2026-12-03

- Spec-first commit: `529215eb0f8d18b836f431502576aa24e27c95d4`; specification was read back before the source change.
- Provider fix commit: `4a2da837f335f4450c582417c68fd2df6e50aeff`; moved the end of the exact `CloneStore.class` critical section so it now includes strict legacy/typed Clone and Global reads, legacy environment merges, field resolver work, and both typed/legacy response Bundle construction. Formatting-only follow-up: `1b27ca515b41f31f57d59468bdf43d3dca22d25c`.
- Instrumentation commit: `3b96cb383365477d43207d8e5c1519174427d5d3`; added `ProfileRuntimeProviderCleanupInstrumentationTest` with synthetic target, same-package/different-user sibling, and different-package/same-user sibling. It verifies active resolution, exact cleanup rejection, sibling resolution, and restores complete CloneStore/typed-profile/legacy-profile preference maps in `finally`. Compatibility follow-up replaced JUnit `assertThrows` with a JUnit4-compatible try/catch: `1e3b7c54b19aab2b012330e3212e13aed999cac0`.
- Source-contract commit: `32dc775959cc1363365b65e36cd73a0968eb6dac`; added `scripts/test_stage_8_99_profile_provider_resolution_lock_scope.py` with 26 source assertions and brace-aware lock-scope parsing. Contract alignment commit: `bee79ca7eb61ad6ca71d501f12425de542414558`.
- Workflow commit: `74bc33763f7e8003329738e0deaeebe9d1fd9ade`; Stage 8.99 contract wired immediately after Stage 8.98.
- GitHub readback: Provider, ProfileRuntimeClient, lifecycle callback, instrumentation test, contract script, Workflow, stage document and roadmap fetched. In-session source checks confirmed the Provider resolve monitor encloses all strict reads/merges/resolver/response work; direct `resolveMergedProfile` retains its independent full-read monitor; caller UID/PID/package/user/process checks remain; client failures remain fail-closed; test fixtures cover both sibling forms and restore all touched preference maps; Workflow wiring exists. Changed Java method/test brace structure was checked.
- The Python contract has NOT been executed. The Android instrumentation test has NOT been executed. No Java compilation, Gradle build, GitHub Actions run, APK, emulator, or physical-device validation is claimed.
- No real Clone/profile/account/session/credential data was accessed or deleted. Instrumentation is synthetic and designed to restore the complete preference maps it touches; since the test has not run, no claim of runtime cleanup is made.
- `main` remains unchanged; PR #4 remains open, Draft, and unmerged.

## Status

IMPLEMENTED_NOT_VERIFIED; SOURCE_READBACK_PASS; INSTRUMENTATION_ADDED_NOT_RUN; CONTRACT_WIRED_NOT_RUN; NO_BUILD_OR_RUNTIME_VALIDATION.