# Stage 9.02 — Worker process-instance-bound Runtime readback

## Status
IMPLEMENTED_NOT_VERIFIED; SOURCE_READBACK_PASS; INSTRUMENTATION_ADDED_NOT_RUN; CONTRACT_WIRED_NOT_RUN; NO_BUILD_OR_RUNTIME_VALIDATION.

## Objective
Bind each Runtime readback to the exact authenticated Binder PID and one fresh Clone-to-Worker Application binding instance. A stale callback from an earlier binding must not be accepted after the same Worker PID is reused for another Clone binding or a newer Application creation.

## Baseline findings
- `ProfileRuntimeProvider.isAuthorizedCaller` obtains the actual caller PID through `Binder.getCallingPid()` and checks the pinned Engine ProcessRecord's package, virtual user ID and process name. The caller cannot select its own PID in request extras.
- The status request previously authenticated package/user/process but persisted only `processName`; the actual Binder PID and Application binding instance were not retained.
- Runtime status is keyed by exact Clone identity `packageName#userId`; a single latest readback per Clone is retained. The UI correctly calls it historical evidence and does not claim that the recorded process is still alive.
- Stage 9.00 covers concurrent profile resolution for distinct composite Clone identities; Stage 9.01 explains the lack of live refresh and the Engine Stop non-guarantee.
- The current gap is process binding freshness: processName can repeat, and the same host Worker PID may be reused for a subsequent Clone/Application binding.

## Required changes
1. Add an in-memory `ProfileRuntimeBindingRegistry` in the authoritative host process:
   - one active binding per authenticated Worker PID;
   - each binding contains exact packageName, userId, Engine processName and a fresh UUID binding token;
   - a new binding for the same PID atomically replaces the previous binding, rejecting the previous token;
   - separate PIDs may hold concurrent bindings for different processes of the same Clone;
   - registry is process-local and intentionally resets when the authoritative Provider process restarts.
2. Add a Provider begin-binding method. It must:
   - authenticate the actual Binder PID against Engine ProcessRecord package/user/processName;
   - require the exact Clone to be registered and operational;
   - validate a canonical UUID binding token;
   - register the binding under the same CloneStore synchronization boundary used by cleanup/status writes;
   - never accept a caller-supplied PID.
3. In `CloneProfileLifecycleCallback.beforeCreateApplication`, after deterministic safe defaults and before resolving/applying the profile, generate a fresh UUID and register that exact Clone/Worker binding. A failed registration must keep safe defaults and must not apply or record a profile.
4. Include the same binding token when reporting runtime verification. The Provider status branch must reauthenticate Binder PID / Engine ProcessRecord and require the active registry binding to match exact PID, package, user, processName and token immediately before saving status.
5. Status reads must also require that persisted PID/package/user/processName/token matches the Provider's active in-memory binding. A new bind for the same PID or loss of the Provider registry after process restart makes the older status stale with an empty status map until a fresh verified status is recorded.
6. Persist the actual Binder PID and binding token in the per-Clone historical status metadata. Add these fields additively without changing the existing profile schema/fingerprint or runtime status preference key.
7. Treat older status entries without valid PID + binding token as historical-but-unattributed and fail closed: return no current statuses until a fresh binding completes a verified readback. Do not silently grandfather old name-only status into process-instance verification.
8. Expose the stored PID in the Runtime summary as historical attribution only; continue to state that process liveness is not proven. Do not present the binding token as a secret or as proof of liveness.
9. Add instrumentation for:
   - same PID / same Clone / new token replaces prior binding and rejects old token;
   - same PID reused for a different Clone rejects the prior identity/token;
   - two PIDs can hold independent bindings for two processes of the same Clone;
   - wrong PID, package, user, processName or token fails matching;
   - old name-only persisted status is not current and yields no APPLIED fields;
   - exact status record stores caller PID + process binding token and clone sibling status remains isolated;
   - a new Application binding for the same PID immediately stales the old status until a readback with the new token is saved;
   - clearing the host Provider's in-memory registry (Provider restart simulation) stales prior status until a new binding is established.
10. Add a source contract checking Provider auth/binding order, lifecycle safe-default -> begin-binding -> resolve -> apply -> record order, stale-token rejection, additive status metadata, old-record fail-closed behavior and UI historical PID copy.
11. Wire the contract into `.github/workflows/build-and-audit.yml` after the Stage 9.01 contract and update this spec plus the execution roadmap with evidence.

## Constraints / non-goals
- Do not use caller-supplied PID; Binder remains the sole PID source.
- Do not weaken existing Binder UID/PID authentication, Engine ProcessRecord package/user/processName checks, Clone registry validation, or cleanup journal guards.
- Do not add a process-liveness claim or attempt to query/kill/restart third-party app processes.
- Do not add broadcast, polling, force-stop, hot-reload, app-data cleanup, or session/account changes.
- Do not claim that one stored latest status represents every process of a Clone; it records the latest successfully verified process binding only.
- Do not store raw profile values, credentials, accounts, sessions, tokens from third-party apps, or device identifiers. The UUID is a short-lived internal binding correlation token, not an app credential.
- Tests use synthetic Clone identifiers and restore all touched preferences. No real Clone records or profile/session data may be modified.
- Preserve SharedPreferences as runtime source of truth; no Room cutover or preference-key migration.
- Do not modify `main`, merge PR #4, or change its open/Draft/unmerged status.

## Acceptance criteria
- A Worker PID can register one active Clone binding at a time; rebinding it invalidates its previous token/identity.
- Different PIDs may be independently bound to separate process instances for the same Clone.
- A status write is accepted only when actual Binder PID, Engine ProcessRecord identity and the latest active binding token all match.
- Persisted history includes PID + binding token; old name-only history is not reported as current.
- Existing Clone profile revision/fingerprint invalidation behavior remains unchanged.
- Source/Workflow readback succeeds. Tests added/wired are not described as passing until actually executed.

## Regression / rollback
- If binding registration or Provider authentication is unavailable, the target stays on deterministic safe defaults; no status is claimed.
- If the binding registry is lost due Provider restart, old Workers cannot submit status until they enter a fresh Application binding lifecycle; this is intentionally fail-closed.
- Roll back only the new binding registry/Provider method/client/lifecycle/status metadata/tests/contract/docs if incorrect. Preserve Stage 8.99 resolution locking and Stages 9.00/9.01 changes.

## Validation boundary at specification time
- Feature branch HEAD: `4e2b90a0e1e462982415b76d143277b6a32f6768`.
- main SHA last recorded by prior stage: `891f34d6aef19843aa80f0b89826a1755345d958`.
- PR #4: open, Draft, unmerged.
- No tests, build, CI, APK, emulator or physical-device checks are claimed by this specification.

## Implementation evidence — 2026-12-03

- Spec-first commit: `4f3eaad13d8766d5220147df06001aacd04fd4cf`; initial roadmap specification commit: `a9c80d0f16b01018b2ad171046456ff534396b9b`.
- Added `ProfileRuntimeBindingRegistry` (commit `bb916a6919bcec36a86b6042ad2051ca4bc224d9`). It is a host-Provider-process in-memory map keyed by the actual Binder PID. Every entry binds that PID to exact packageName, userId, Engine processName and a canonical UUID. A new binding replaces the prior binding for that PID; separate PIDs remain independent, including multiple processes for one Clone.
- Provider begin-binding API and status guard added (commits `cde5b28d3b9f96f0cc946d63db07a5ad0a3781a8`, `ffed33c4efe0821df2ec94975dee548a9039d0d7`). Both requests authenticate Binder UID/PID against the pinned Engine ProcessRecord. Begin-binding also requires the exact registered and operational Clone. Status writes recheck the active token under `CloneStore.class` immediately before persistence. PID is always obtained from `Binder.getCallingPid()`; no PID extra is accepted.
- Client and lifecycle integration (commits `890ac4fe84ae799219cfe53aa5586d79e6b91242`, `1402d7202119057709a967144e85a0e98a49300b`). Each target Application callback mints a fresh UUID, applies safe defaults, registers the exact Worker binding, and only then resolves/applies the profile and submits readback with the same token. Client verifies the Provider acknowledgement PID equals its own `Process.myPid()`.
- Status metadata extended additively (commits `6dbc90d199fc4d26b174fd70ede46b62f5d5b499`, `9b76a247163aa4ed91cd34021ebca547585ca27b`, `91c41c745adc8820d7a3af2837f7a74d6bf46ae3`). Persisted status now includes the actual Worker PID and binding UUID; the status store independently requires the matching active in-memory binding. Preference name, key, schema version, profile revision and profile fingerprint are unchanged. Old name-only records without PID/token return `current=false` with an empty status map until a fresh verified binding replaces them.
- Added instrumentation `ProfileRuntimeBindingRegistryInstrumentationTest` (commit `94b5c14ed3def3d4b22b7d038a3aa9a590e1a44f`): same-PID token replacement, same-PID different-Clone replacement, independent PIDs for two processes of one Clone, and invalid PID/identity/token rejection.
- Expanded `ProfileRuntimeStatusStoreInstrumentationTest` (commits `b7ba5858bb6593c8005bc964d6d623160e5fa4f7`, `ead91d3f5ab43032619cc668a1c577de5ee50f52`, `c55850b64cbd8a915d40a0670667638bb449ea9c`, `f062edbe8af16303cf34665a52237afeb7d3c377`) to supply synthetic registered bindings, assert stored PID/token attribution, reject old name-only status, immediately invalidate prior evidence after same-PID rebind, restore it only after a new-token readback, and stale it after simulated Provider registry loss. Test binding state is cleared in setup/teardown; touched preference maps are restored in `finally`.
- Runtime Editor now shows historical Host Worker PID plus the first eight characters of the binding ID, alongside the process name and timestamp. It continues to state that process liveness is not proven. UI commits: `3dbc248e2e5de950de3a8fd430ad3869fb04264d`, `3ccde9ccf7b3f198379591d985068453b28bed8f`.
- Added `scripts/test_stage_9_02_process_instance_bound_runtime_readback.py` (commits `2e52f66354444ea1df6dfc1b1167d0b6223f6e94`, `a2b59464745c74ab28eea066d087079a25b3694a`, `66643ba9c09e878c2f7b06bd1e2a90c02c714ad5`, `280225987e299aec1080c40191b647371855cbd6`, `251bc6cb291441fd9986c6f289a5421b9bb7c73c`) and wired it after Stage 9.01 in Workflow commit `4aaa389acfaf5c8fe0c3fdaf4b300925c121be9a`.
- GitHub readback and in-session source assertions were performed for Provider, Client, lifecycle callback, binding registry, status store, both instrumentation classes, UI, contract script and Workflow. The contract script itself has NOT been executed. An attempt to obtain a local shallow checkout for execution could not resolve `github.com`; no local Python test execution is claimed.
- Android instrumentation has NOT been run. No Java compilation, Gradle build, GitHub Actions run, APK, emulator or physical-device validation is claimed.
- No real Clone/profile/account/session/credential data was accessed or deleted. New tests use only synthetic identities and restore touched preference maps; the binding registry is cleared in test setup/teardown.
- No Room activation, preference-key migration, force-stop, process restart, broadcast/polling or live-refresh mechanism was added. One latest verified status per Clone remains historical attribution for the latest successful process binding; it is not a full inventory of every process and does not prove liveness.
- `main` was not modified; PR #4 remains open, Draft, and unmerged.


## 2026-12-03 — record parameter assertion scope

### Observed failure
Push CI run 47155771041 passed Stages 8.96, 8.97 and 9.01, then Stage 9.02 failed in the source-contract script while checking the persisted Worker PID/token fields.

### Source/test comparison
- ProfileRuntimeStatusStore.record declares processId and processBindingToken as method parameters in its declaration.
- The Stage 9.02 contract extracts only the method body with body_after(...), then incorrectly searches that body for the parameter declarations "int processId" and "String processBindingToken".
- Source readback confirms those values are used in the body for positive-PID validation, canonical token validation, latest-binding matching, and additive JSON persistence under processId/processBindingToken.
- The mismatch is test assertion scope; it does not indicate missing PID/token storage in production source.

### Bounded correction
- Extract the record method header (from the exact method declaration up to its opening brace) and assert that it contains the int processId and String processBindingToken parameters.
- Keep the existing body assertions for validation, active binding match, and persisted PID/token JSON properties.
- Do not change ProfileRuntimeStatusStore production code, Provider authentication, Worker binding lifecycle, or status schema.

### Acceptance and safety
- Read back this amendment before editing the source-contract script.
- Read back the contract and confirm PID/token are checked in the signature header while body checks still require active binding validation and persisted PID/token fields.
- Run the Stage 9.02 source contract in the feature-branch Push workflow.
- No Clone/profile/account/session/credential/token/cookie/app-private/Engine runtime data is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
