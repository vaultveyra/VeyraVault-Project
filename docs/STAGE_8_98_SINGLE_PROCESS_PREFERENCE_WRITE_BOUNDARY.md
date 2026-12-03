# Stage 8.98 — Single-process SharedPreferences write boundary

## Status
IMPLEMENTED_NOT_VERIFIED; SOURCE_READBACK_PASS; STATIC_CONTRACT_ADDED_AND_WIRED_NOT_RUN; NO_RUNTIME_VALIDATION.

## Objective
Make the default host process the explicit sole writer for every CloneStore SharedPreferences mutation. The Android virtual workers use separate process-local class monitors and Engine queues; neither `static synchronized` nor EngineOperationQueue is a cross-process mutex. The app already routes Clone-registry, reservation and cleanup-journal writes through the default host process. This stage closes the remaining public global/Space preference mutation entry points that did not enforce that boundary themselves.

## Source-backed finding
At the current feature-branch HEAD, these three methods write the same CloneStore SharedPreferences file without first enforcing `requireDefaultHostProcess(c)`:
- `CloneStore.setSpaceCollapsed`
- `CloneStore.setMasterMockGpsEnabled`
- `CloneStore.saveGlobalEnv`

The UI callers are in the default host process, but the methods are public static APIs. A future or accidental call from a BlackBox `:pN` worker could write concurrently with the host and invalidate the single-writer assumption. Clone registry/reservation/cleanup writers already apply the process guard. `recordActiveLaunch` delegates to `requireCloneOperational`, which also enforces the default-process guard.

## Required changes
1. Add `requireDefaultHostProcess(c)` inside each of the three methods above, before reading/modifying the stored value.
2. Preserve their current public signatures, return semantics, preference names, JSON schema, and successful default-process behavior.
3. On non-default/unknown process identity, catch the guard failure through the existing fail-closed path and return `false`; do not write any preference.
4. Add a focused Python source-contract script that verifies:
   - the three methods enforce the process guard before any preference write;
   - Clone registry, reservation and cleanup-journal mutation APIs retain their guards;
   - active-launch writes remain routed through the exact Clone operational guard;
   - `ProcessUtils.isMainProcess` rejects unknown names and only accepts the exact host package process;
   - virtual Clone lifecycle callbacks use the ProfileRuntimeClient/provider boundary rather than direct CloneStore mutation;
   - the test does not claim that EngineOperationQueue or Java static locks serialize different OS processes.
5. Wire the contract script into `.github/workflows/build-and-audit.yml` after the Stage 8.97 inventory check.
6. Record implementation/readback evidence and precise validation limits in this document and the authoritative execution roadmap.

## Constraints / non-goals
- Do not change Clone identities, allocation order, reservation tokens, cleanup stages, preference keys, schemas, or stored values.
- Do not change Engine launch/install/uninstall behavior or queue ordering.
- Do not turn this into a claim of multi-process SharedPreferences support. The design is single-writer: only the default host process may mutate CloneStore preferences; BlackBox workers resolve runtime profile data through the non-exported provider in the default process.
- Do not hold CloneStore.class across Engine/Binder IPC.
- Do not modify real Clone records, package data, account/session/credential data, or any user's profile.
- Do not change Room activation, migrations, backup behavior, manifest process assignments, permissions, or dependencies.
- Do not modify main, merge PR #4, or change its open/Draft/unmerged state.

## Acceptance criteria
- All three public mutation methods call `requireDefaultHostProcess(c)` before their first read/write that could lead to a commit.
- Existing CloneStore identity/reservation/cleanup mutation guards remain intact.
- Focused contract test covers the exact three methods and the single-writer architecture boundary.
- Workflow contains the new contract step after Stage 8.97.
- Changed files are fetched back from GitHub and inspected.
- Report source-level validation separately from executed Python tests, instrumentation, Java compilation, Gradle build, CI, APK and device validation. Never mark runtime validation complete without actual evidence.

## Regression / rollback
- Regression scope: default-process Space collapse persistence, Master Mock GPS toggle persistence, and Global Environment metadata save.
- Expected behavior in default host process is unchanged.
- Calls from BlackBox worker or an unknown process fail closed without modifying CloneStore preferences.
- Rollback, only if a verified regression is found: revert only the three added guard calls and the associated focused contract/documentation in a separate reviewed commit; do not revert unrelated CloneStore safety guards or touch persisted data.

## Validation boundary at specification time
- Current feature branch HEAD: `1f86948314cede3229c1c6f404ca4e65106aa892`.
- Current main SHA: `891f34d6aef19843aa80f0b89826a1755345d958`.
- PR #4: open, Draft, unmerged.
- No tests, build, CI, APK, emulator or physical-device checks are claimed by this specification.

## Implementation evidence — 2026-12-03

- Source change commit: `1dbea6da3624037b432af9fa391b2617d6c8abbb`; added `requireDefaultHostProcess(c)` inside `setSpaceCollapsed`, `setMasterMockGpsEnabled`, and `saveGlobalEnv`, before their preference reads/writes. Public signatures, preference keys, schemas, and default-process success path are unchanged.
- Contract commit: `a7c06a44d91909e8eb65a366a153b4113a7107df`; added `scripts/test_stage_8_98_single_process_preference_write_boundary.py`. The contract checks the three new gates, existing registry/reservation/cleanup writers, active-launch delegation, process-name fail-closed behavior, provider-mediated runtime profile reads, and the explicit process-local (not cross-process) queue/lock boundary.
- Workflow commit: `9e9f9bbf9bc0125ea3f9425fd416eb02265031ec`; contract step wired immediately after Stage 8.97.
- GitHub readback: CloneStore, test script, workflow, this document, and roadmap were fetched again. Source-level checks confirmed all three guards precede preference writes; existing critical mutation guards remain present; workflow reference exists; roadmap/spec records exist.
- The Python contract itself has NOT been executed. No Android instrumentation, Java compilation, Gradle build, GitHub Actions run, APK, emulator, or physical-device validation is claimed. Current source evidence is readback and in-session assertions only.
- No persisted preference values, Clone registry rows, reservations, app data, account/session/credential data, or user profile data were read for mutation or changed by this patch. No migration or schema/key change.
- `main` remains unchanged; PR #4 remains open, Draft, and unmerged.

## Status

IMPLEMENTED_NOT_VERIFIED; SOURCE_READBACK_PASS; CONTRACT_WIRED_NOT_RUN; NO_BUILD_OR_RUNTIME_VALIDATION.