# Stage 9.02 — Worker process-instance-bound Runtime readback

## Status
SPECIFICATION_ONLY; IMPLEMENTATION_NOT_STARTED; NO_RUNTIME_VALIDATION.

## Objective
Bind each Runtime readback to the exact authenticated Binder PID and one fresh Clone-to-Worker Application binding instance. A stale callback from an earlier binding must not be accepted after the same Worker PID is reused for another Clone binding or a newer Application creation.

## Baseline findings
- `ProfileRuntimeProvider.isAuthorizedCaller` obtains the actual caller PID through `Binder.getCallingPid()` and checks the pinned Engine ProcessRecord's package, virtual user ID and process name. The caller cannot select its own PID in request extras.
- The status request currently authenticates package/user/process but then persists only `processName` in `ProfileRuntimeStatusStore`; the actual Binder PID is not stored.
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
5. Persist the actual Binder PID and binding token in the per-Clone historical status metadata. Add these fields additively without changing the existing profile schema/fingerprint or runtime status preference key.
6. Treat older status entries without valid PID + binding token as historical-but-unattributed and fail closed: return no current statuses until a fresh binding completes a verified readback. Do not silently grandfather old name-only status into process-instance verification.
7. Expose the stored PID in the Runtime summary as historical attribution only; continue to state that process liveness is not proven. Do not present the binding token as a secret or as proof of liveness.
8. Add instrumentation for:
   - same PID / same Clone / new token replaces prior binding and rejects old token;
   - same PID reused for a different Clone rejects the prior identity/token;
   - two PIDs can hold independent bindings for two processes of the same Clone;
   - wrong PID, package, user, processName or token fails matching;
   - old name-only persisted status is not current and yields no APPLIED fields;
   - exact status record stores caller PID + process binding token and clone sibling status remains isolated.
9. Add a source contract checking Provider auth/binding order, lifecycle safe-default -> begin-binding -> resolve -> apply -> record order, stale-token rejection, additive status metadata, old-record fail-closed behavior and UI historical PID copy.
10. Wire the contract into `.github/workflows/build-and-audit.yml` after the Stage 9.01 contract and update this spec plus the execution roadmap with evidence.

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
