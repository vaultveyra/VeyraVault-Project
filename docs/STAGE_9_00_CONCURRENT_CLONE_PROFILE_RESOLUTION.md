# Stage 9.00 — Concurrent Clone profile resolution and Worker identity isolation

## Status
SPECIFICATION_ONLY; IMPLEMENTATION_NOT_STARTED; NO_RUNTIME_VALIDATION.

## Objective
Add an executable regression test for simultaneous runtime-profile requests from multiple synthetic Clone identities. A worker request must resolve the exact composite identity `packageName + userId`; concurrent requests must never exchange Locale/Time Zone values, source metadata, or response identity.

## Baseline review
- Stage 8.99 already holds `CloneStore.class` across the exact active-Clone check, strict Legacy/Typed reads, compatibility merges, profile resolution, and response construction. The direct Engine hook resolver also keeps its own full-read lock.
- `CloneProfileLifecycleCallback.beforeCreateApplication` is the current process-scoped apply boundary. It applies deterministic safe defaults before Provider resolution and reapplies those defaults on failure.
- Existing instrumentation already covers sequential Clone A → safe defaults → Clone B binding (`nextCloneBindStartsFromSafeDefaultsWithoutHostOrPreviousCloneLeakage`).
- Existing runtime-status instrumentation already covers per-Clone status isolation and invalidation when the effective Locale/Time Zone fingerprint changes.
- The current lifecycle does not establish a live profile-refresh channel for an already-running third-party app. This stage must not imply that changing a profile rewrites an active process; applying changed process-scoped settings remains tied to the next valid app-process creation unless a separately reviewed refresh design is implemented.

## Required changes
1. Add `ProfileRuntimeConcurrentCloneResolutionInstrumentationTest` using only synthetic identities:
   - same package with two distinct virtual user IDs;
   - a second package with the first package's numeric user ID;
   - three unique Locale/Time Zone pairs, each stored in its exact Clone profile.
2. Launch all three `ProfileRuntimeClient.resolveDocument` calls from separate worker threads using a shared start gate so requests overlap.
3. Assert for every response:
   - exact package name and user ID;
   - exact Locale and Time Zone values for that Clone;
   - both fields have `CLONE` as their resolution source;
   - no response contains another Clone's profile values.
4. Snapshot and restore the complete contents of every SharedPreferences namespace touched (`veyravault_clones_v2`, `veyravault_profile_documents_v1`, and `veyravault_profiles_v1`) in `finally`. Always shut down the executor and release the start gate on failure.
5. Add a source-contract script verifying:
   - the Provider's exact CloneStore monitor still encloses the guard, strict reads, merges, resolver and response construction;
   - Worker lifecycle resets safe defaults before Provider resolution and again on resolution/apply failure;
   - the Worker process gate and target-context identity check remain fail-closed;
   - the concurrency instrumentation uses all three identity shapes, a start gate, exact field/source assertions, and full preference restoration.
6. Wire the contract script into `.github/workflows/build-and-audit.yml` after the Stage 8.99 contract.
7. Update this document and the execution roadmap with implementation and validation evidence.

## Constraints / non-goals
- Do not change runtime profile precedence, Profile Provider method names, Bundle schema, field registry, profile values, or Clone identity semantics.
- Do not relax Binder UID/PID/package/user/process authentication or the exact active-Clone cleanup guard.
- Do not add a cache, host fallback, or process-wide mutable profile sharing.
- Do not add a live-update broadcast/observer or restart/kill an app process in this stage.
- Do not touch real Clone records, real profile values, app-private data, accounts, credentials, sessions, or notification data.
- Tests use synthetic identifiers only and must restore complete preference maps. No test may uninstall, launch, clear, or mutate an actual virtual app.
- Do not modify `main`, merge PR #4, or change its open/Draft/unmerged status.

## Acceptance criteria
- Three synchronized concurrent Provider requests return the correct exact profile for all three composite identities.
- A same-package/different-user collision and a different-package/same-user collision are both covered.
- The source contract protects Stage 8.99 lock scope and Worker fail-closed setup.
- Contract and instrumentation sources are read back from GitHub after commit; workflow wiring is read back.
- Distinguish source checks from executed Python, Java compilation, Gradle build, GitHub Actions, APK, emulator, and physical-device validation. Added tests are not described as passing until actually executed.

## Regression / rollback
- Existing sequential Worker reset and runtime-status fingerprint invalidation coverage remain unchanged.
- If the new test exposes a real mixed-identity result, stop and repair only the exact identity/snapshot boundary before expanding scope. Never change identity allocation or persisted real Clone/profile data as a test workaround.
- Roll back only the new test/contract/workflow/documentation if the test itself is invalid; preserve the Stage 8.99 Provider lock-scope fix.

## Validation boundary at specification time
- Feature branch HEAD: `940b016962e15a092f70e2bc144410a824089eca`.
- main SHA last recorded by the prior stage: `891f34d6aef19843aa80f0b89826a1755345d958`.
- PR #4: open, Draft, unmerged.
- Current-head GitHub Actions lookup: no push or pull_request run was returned for the Stage 8.99 head.
- No tests, build, CI, APK, emulator, or physical-device checks are claimed by this specification.
