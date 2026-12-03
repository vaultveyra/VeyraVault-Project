# Stage 8.99 — Profile Provider resolution lock scope and exact cleanup isolation

## Status
SPEC_RECORDED; IMPLEMENTATION_NOT_STARTED; NO_RUNTIME_VALIDATION.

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
