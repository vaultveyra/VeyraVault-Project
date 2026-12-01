# Stage 8.46 — Profile Settings UX and Session Source-of-Truth Contract

Status: design contract only. No runtime code, profile values, CloneStore records, sessions, accounts, tokens, cookies, app data, or Engine state are changed by this stage.

## 1. Goals

Deliver a consistent, phone-Settings-style experience for both:
- Global Environment Profile
- Per-Clone Environment Profile

Make the profile editor, effective-value resolver, runtime application evidence, and per-Clone session diagnostics describe the same profile snapshot for the exact Clone identity.

This stage does not promise that every Android API, hardware property, network identity, or third-party service value can be overridden. A field is represented as applied only after a supported adapter performs a scoped operation and a trustworthy readback confirms the expected value.

## 2. UI contract

### 2.1 Settings-style layout

- Use a clear page title, short description, and search field.
- Group fields into expandable/collapsible settings categories with a leading category icon, category title, and optional field count.
- Render each field as a compact settings row: field icon where available, localized title, one-line current/effective value, inheritance/source hint, status indicator, and a trailing help affordance.
- Keep touch targets accessible and support Persian RTL and English LTR.
- Preserve existing five-item bottom navigation and existing Settings/Clone entry points.
- Avoid displaying long implementation metadata permanently in every row. Show technical details inside the field's help sheet/dialog.
- Use existing app theme colors and support light, dark, and system appearance without changing profile persistence.

### 2.2 Per-field help

Every registry field must have a contextual help view opened by a visible question-mark/help icon. It must be generated from reviewed field metadata and localized labels, not generic repeated copy.

The help view should show:
1. What the field means.
2. Which virtual-app/runtime surface may consume it.
3. Effective value and source: Clone override, Global fallback, or Safe Default.
4. Capability and honest state: APPLIED, STORED_ONLY, NOT_TESTED, FAILED, UNSUPPORTED, or NOT_APPLICABLE.
5. Adapter ID, Android/API support, privacy class, and readback method where relevant.
6. A clear limitation/explanation and safe configuration guidance.
7. Whether the field is editable. Read-only, observed-only, platform-restricted, and service-owned fields must not display an editable control.

Do not imply that city/country metadata changes GPS or IP geolocation; a configured IP string changes network egress; device metadata changes Android Build; or a saved value is consumed by a third-party app.

### 2.3 Field defaults and reset actions

Preserve and clarify the existing per-field operations:
- Global profile: “Use Safe Default” marks only the selected field as Safe Default.
- Clone profile: “Use Global” clears only the selected Clone override and marks it as inherited.
- Clone profile: “Use Safe Default” marks only the selected Clone field as Safe Default.
- Editable fields may expose a clearly labeled “Use default value” action only when the registry defines a validated, non-null safe default.
- If no safe default exists, do not invent one or silently substitute the host phone's value. Show “No safe default — configure manually” or the equivalent localized explanation.
- Boolean fields use a switch; enumerated values use a selection control; numeric and text values use validated inputs.
- Resetting one field must not alter neighboring fields. Coordinate-pair invariants remain enforced; disabling/resetting location must not leave an enabled location profile with incomplete coordinates.
- All mutations remain asynchronous, commit-aware, and followed by a fresh read. UI must not show success before persistence reports success.

## 3. Effective profile source-of-truth

### 3.1 Identity

The profile scope is the composite tuple:

`CloneIdentity = (packageName, virtualUserId)`

Never key profile snapshots, caches, runtime evidence, or session summaries by numeric userId alone. Two package names may legitimately share a numeric virtual userId and must remain isolated.

### 3.2 Per-field precedence

For each field independently:

1. Valid explicit Clone override.
2. Valid Global profile value.
3. Registry Safe Default, only if a reviewed safe default exists.
4. Otherwise explicit UNCONFIGURED / UNKNOWN state.

An explicit Clone INHERIT_GLOBAL state blocks legacy Clone fallback. An explicit SAFE_DEFAULT state blocks legacy fallback. Invalid values fail closed and must not resurrect stale legacy data.

### 3.3 Immutable effective snapshot

Introduce/retain one immutable effective profile snapshot per composite Clone identity and revision. It must include:
- packageName and virtualUserId;
- Clone document revision and Global document revision;
- schema version;
- per-field resolved value, source, validation result, capability and apply status;
- deterministic fingerprint over the effective values relevant to runtime;
- creation/read time and stale/current state.

The editor, runtime provider, runtime applier, and session diagnostics should consume the same resolved snapshot contract. Do not create a second independently editable “session identity” document.

A settings mutation increments the relevant revision/fingerprint and invalidates older runtime evidence. A stale readback must be shown as NOT_TESTED/STALE, not APPLIED.

## 4. Session and runtime evidence contract

The per-Clone session/environment screen must display three distinct layers:
- Configured: value stored in Clone or Global profile.
- Resolved: effective value selected by precedence for this exact Clone.
- Observed: value read back from the actual target runtime/API.

A field can be APPLIED only when:
- the runtime operation is supported and completed;
- the observed process/package identity matches the expected Clone scope;
- readback is from the relevant target runtime, not the host app's UI;
- observed value matches the resolved value;
- evidence revision/fingerprint matches the current effective profile.

Otherwise use truthful states such as STORED_ONLY, NOT_TESTED, FAILED, UNSUPPORTED, or OBSERVED_ONLY. Historical evidence must be labeled with its timestamp and must not imply the process is currently alive.

For unsupported fields, display the configured/resolved metadata and the precise limitation; do not report that a third-party app receives it.

## 5. Runtime and privacy boundaries

- Supported process-scoped locale/time-zone application and package/user-scoped Engine hooks may be extended only with exact-scope validation and readback tests.
- Location behavior must remain scoped to the target Clone and must be verified through the Engine's own readback and device tests.
- Network profile fields require an actual supported routing provider, DNS/IPv4/IPv6 routing, and external egress/leak tests. A stored IP string is never proof of routing.
- Manufacturer/model/build, hardware, ABI, sensor, battery, memory, and display facts must not be fabricated as physical facts.
- Platform-restricted identifiers (IMEI, MEID, IMSI, serial, Android ID, MAC/BSSID and similar) remain read-only/platform-controlled.
- Account IDs, authenticator tokens, push tokens, Play Integrity and other service-owned values must remain truthful and service-controlled.
- Do not bypass anti-fraud, account eligibility, device-integrity, or security controls. Do not conceal virtualization or claim a cloned app is a separate physical handset.

## 6. Account and session isolation blocker

The existing source audit identified that the pinned Engine's persistent AccountManager bucket is keyed by numeric virtual userId in `accounts.conf`, while VeyraVault's Clone identity is packageName + userId and its allocator can reuse/share numeric IDs across packages.

This is a known architectural blocker, not a UI issue. Before changing Engine AccountManager, Session, token, or persistent account paths:
- complete the method-by-method AIDL/facade/proxy/service/storage/cache/session scope matrix;
- capture and validate trusted Binder caller identity at synchronous entry;
- carry immutable validated scope through asynchronous callbacks;
- add synthetic package/account/token isolation tests;
- preserve legacy ambiguous account buckets byte-for-byte;
- provide a reviewed backup, migration, rollback and explicit user-consent plan.

No account/session migration, re-keying, copying, deletion, ID remapping, or token cleanup is authorized by this design document.

## 7. Acceptance tests

### UI and localization
- Global and Clone editors use the same visual components and category ordering.
- Every field with a registry entry has a help affordance and accurate localized explanation.
- Help content correctly describes capability, adapter, API support, privacy class and readback.
- Persian RTL and English LTR render without clipping on small screens.
- Light, dark and system theme render legibly.
- Search finds localized label, stable key, category and help terms.

### Default/reset semantics
- Global Safe Default changes only the selected field.
- Clone Use Global removes only the selected override.
- Clone Safe Default changes only the selected field.
- Missing safe defaults remain unconfigured; no host value is imported.
- Invalid input and incomplete location coordinate pairs are rejected.
- Persistence failure leaves the prior UI/document state intact and displays an error.

### Resolver and isolation
- Clone override wins over Global per field.
- Unset Clone field inherits Global per field.
- Explicit Safe Default and INHERIT_GLOBAL suppress stale legacy Clone values.
- Same numeric userId with different package names yields distinct snapshots, caches, fingerprints and statuses.
- Same package with different userIds yields distinct snapshots.
- Global revision changes refresh inherited values but do not overwrite explicit Clone overrides.

### Runtime/session evidence
- Editor and session diagnostics resolve the same composite identity and profile fingerprint.
- Locale/time-zone tests assert target-process readback.
- Location tests assert exact package/user Engine readback.
- A profile revision change invalidates previous APPLIED evidence.
- A host-process readback cannot satisfy target-Clone APPLIED status.
- STORED_ONLY and NOT_TESTED never render as APPLIED.
- Third-party app/server observations are recorded as external evidence, not assumed from the VeyraVault UI.

### Preservation and regression
- Existing CloneStore keys/records, IDs, app data, accounts, credentials, tokens, sessions and cookies remain unchanged.
- No Room activation, schema migration, cleanup, re-key, or startup lifecycle change is included.
- Existing five-item navigation and current Clone launch behavior remain unchanged.

## 8. Delivery sequence

1. Implement settings-style category/row components and contextual help, presentation-only.
2. Add source-contract and UI instrumentation tests; run CI and inspect APK.
3. Add only validated safe-default actions and reset labels, preserving existing repository APIs.
4. Add/align immutable effective snapshot and revision/fingerprint diagnostics without changing account/session persistence.
5. Complete AccountManager scope design and synthetic tests before any Engine account/session runtime patch.
6. Expand runtime adapters one capability at a time, with exact-scope readback and physical-device verification.
7. Keep PR #4 open, Draft and unmerged; do not modify `main`.

## 9. Explicit non-actions

This document-only stage does not change Java/Kotlin runtime code, Android manifest, Gradle dependencies, profile values, CloneStore, clone IDs, pending reservations, Engine installation, Room state, account/session/token/cookie data, network routing, GPS, device identifiers, or the signed APK. Physical-device behavior remains unverified until tested on the user's device.


## 10. UI clarity addendum — configured versus effective Clone values (2026-12-01)

Source review found that each field card already displays the effective value/source/status and a Clone editor input may preview the inherited effective value. However, the local configured state is not labeled as a distinct layer, so a user can confuse an inherited preview with a persisted Clone override.

Presentation-only acceptance:
- In Clone mode, show a localized “This Clone setting” line for each field.
- If a valid explicit Clone value is stored, identify it as “Clone override” and display that stored value.
- If the field is marked INHERIT_GLOBAL or has no Clone override, identify it as “Inherits Global” / “بدون Override؛ پیروی از Global”.
- If the field is marked SAFE_DEFAULT, identify it as “Clone Safe Default” / “پیش‌فرض امن اختصاصی کلون”.
- Preserve the separate effective value/source/status line; the configured Clone state must never replace or masquerade as the effective result.
- In Global mode, identify the displayed value as the configured Global value and show an explicit “Not configured” state where no Global value is stored.
- Keep editor inputs as previews when no local value exists; saving remains the only operation that creates a Clone override.
- Do not change resolver precedence, ProfileDocument states, repository writes, validation, runtime adapters/readback, fingerprints, Clone identity, profile persistence or legacy bridges.
- Extend source-contract tests for all states, localized labels, no mutation and preservation of the effective-value/source line.
- No VERIFIED claim without running the contract, Android build, visual matrix and runtime tests.

Safety: no CloneStore/session/account/credential/token/cookie/app-data/Engine/ID/reservation changes. PR #4 remains OPEN + DRAFT + UNMERGED; main untouched.


11. IMPLEMENTATION RECORD — CONFIGURED VS EFFECTIVE SOURCE CLARITY — 2026-12-01

STATUS: IMPLEMENTED_NOT_VERIFIED.

- Profile field cards now render a separate configured-layer line below the existing effective value/source/status line.
- Clone mode distinguishes explicit Clone override (with its stored value), no override/INHERIT_GLOBAL (inherits Global or Safe Default), explicit Clone SAFE_DEFAULT, and invalid local data ignored with truthful fallback wording.
- Global mode distinguishes configured Global value, explicit Global SAFE_DEFAULT, not configured (Safe Default used), and invalid Global data ignored.
- Existing effective value, resolver source, capability/apply status, editor preview, Save Override, Use Global and explicit Clone Safe Default actions remain present.
- Change is presentation-only; no resolver, persistence, repository, runtime adapter, fingerprint, Clone identity, Engine, legacy bridge or stored profile value changed.
- scripts/test_profile_document_editor_contract.py now contains source-contract assertions for all localized configured states and preservation of the effective/source line and existing actions.
- GitHub readback assertions will be recorded after exact-head retrieval. The Python contract has NOT been executed. No Android build, visual matrix, runtime instrumentation or device validation is claimed.
- PR #4 remains OPEN + DRAFT + UNMERGED; base main; main untouched.


## 12. UI evidence-layer clarity addendum — configured / resolved / observed result (2026-12-01)

Exact-head review confirms the Clone editor already separates the configured Clone layer from the effective resolved value, and it loads the per-Clone runtime readback snapshot. The current row combines effective value/source with a “Last readback” status, while a separate summary labels the record as historical. Improve this presentation without changing the underlying runtime or persistence contracts.

Presentation-only acceptance:
- Label the resolver output explicitly as “Resolved” / “مقدار حل‌شده” and retain its exact effective value and source.
- Keep the existing “Configured” layer separate and unchanged, including Clone override, inherit, explicit Safe Default, Global configured and not-configured semantics.
- For PROCESS_SCOPED fields in Clone mode, add a separate “Observed result / نتیجه بازخوانی” line driven only by the exact Clone's ProfileRuntimeStatusStore snapshot.
- The observed-result line must show only the field's persisted readback outcome (APPLIED / FAILED / NOT_TESTED), evidence timestamp and process name where available; it must not fabricate or imply a raw observed value because the store persists statuses and a fingerprint, not raw locale/time-zone values.
- If the snapshot is missing, unavailable, stale, lacks the field status, or does not match the current effective fingerprint, display NOT_TESTED / unavailable / stale truthfully. Never promote a stale result to APPLIED.
- Always label persisted evidence as historical and explicitly state that it does not prove the target process is currently alive.
- Preserve the existing status-store freshness checks, profile fingerprint, packageName + userId scope, runtime applier, Engine adapters, location hook panel, resolver precedence, save/reset operations and editor performance/lazy materialization.
- No new live-process probing, polling, broadcasts, session/account inspection, credential/token/cookie access, persistence schema changes, or runtime behavior changes.

Focused source-contract acceptance:
- Assert distinct Configured, Resolved and Observed-result labels in both Persian and English.
- Assert Observed-result is rendered only for Clone PROCESS_SCOPED fields and is sourced from runtimeStatus / exact Clone status snapshot.
- Assert missing, stale, unavailable and missing-field cases never display APPLIED.
- Assert timestamp/process metadata is explicitly historical and raw observed values are not invented.
- Preserve existing resolver/effective value, configured state, Save Override, Use Global, Safe Default, location hook and lazy-render contracts.

Safety: presentation-only; do not modify CloneStore, Clone identity/IDs/reservations, Engine, runtime lifecycle, account/session/token/cookie/app data, status-store schema or profile persistence. PR #4 remains OPEN + DRAFT + UNMERGED; main untouched. No VERIFIED status without actual test/build/UI/runtime evidence.


## 13. IMPLEMENTATION RECORD — CONFIGURED / RESOLVED / OBSERVED-RESULT LAYERS — 2026-12-01

STATUS: IMPLEMENTED_NOT_VERIFIED.

- Clone field cards now label the effective resolver output as Resolved / مقدار حل‌شده and keep its source visible.
- Existing configured-layer details remain separate and unchanged.
- Clone PROCESS_SCOPED fields now show an independent Observed result line sourced from the exact Clone runtime-status snapshot.
- The observed-result line distinguishes unavailable, no evidence, stale fingerprint, missing field status, and recorded APPLIED / FAILED / NOT_TESTED outcomes.
- Timestamp and process name are labeled as historical; the UI explicitly states that current process liveness is not proven and raw observed values are not stored.
- Process-scoped apply status is no longer duplicated into the capability label; non-process-scoped capability/status presentation remains intact.
- No ProfileRuntimeStatusStore schema, resolver, runtime applier, Engine hook, profile persistence, Clone identity, CloneStore, session/account/token/cookie/app-data behavior was changed.
- Focused assertions were added to scripts/test_profile_document_editor_contract.py. Source and test changes were read back from GitHub after writes. The Python contract has NOT been executed; no Android build, visual matrix, runtime instrumentation or device validation is claimed.
- Source commit: d733c628f662f31358d06b38189db86c47077a49. Test commit: dca0ea4f7b4c41813a6c6a4655a610f9fb91a4f6.
- PR #4 remains OPEN + DRAFT + UNMERGED; main untouched.


## 14. Android API-compatible Locale readback — 2026-12-01

Exact source review found two direct reads of Configuration.locale in ProfileRuntimeApplier: target package Resources readback and host system baseline readback. The app minSdkVersion is 21. Configuration.locale is deprecated from API 24; Android documents Configuration.getLocales() as the preferred primary/multi-locale accessor from API 24 onward.

Implementation scope:
- Introduce one null-safe primary-locale helper taking a Configuration.
- API 24+ reads Configuration.getLocales().get(0), after checking the LocaleList is non-null and non-empty.
- API 21–23 retain Configuration.locale as the compatibility fallback; suppress deprecation only at that compatibility boundary.
- Use the helper in both target-resource readback and Resources.getSystem() host baseline readback.
- Keep Locale.getDefault() and TimeZone.getDefault() readback paths, apply order, resource updates, timezone behavior, status promotion and process identity checks unchanged.
- If no primary locale can be read, return null so existing verification fails closed; never mark APPLIED from an absent locale.

Tests:
- Source-contract asserts the API 24 guard, getLocales primary entry, pre-24 fallback and both call sites.
- Instrumentation test asserts primary locale can be read from a Configuration and system baseline remains a valid locale when available.
- Keep minSdk 21; no new dependencies or APIs below the guarded boundary.
- Preserve all Clone identity, profile resolver, safe defaults, runtime IPC, fingerprint and status-store contracts.

No profile values, CloneStore, IDs, reservations, sessions, accounts, credentials, tokens, cookies, app data, Engine behavior or host device settings may be modified. PR #4 remains OPEN + DRAFT + UNMERGED; main untouched. Do not mark VERIFIED until contract execution and Android API matrix build/runtime evidence exist.


## 15. IMPLEMENTATION RECORD — ANDROID API-COMPATIBLE LOCALE READBACK — 2026-12-01

STATUS: IMPLEMENTED_NOT_VERIFIED.

- ProfileRuntimeApplier now centralizes primary Configuration locale access in readPrimaryLocale(Configuration).
- API 24+ uses Configuration.getLocales(), null/empty guarded, and reads only the primary entry (index 0).
- API 21–23 use Configuration.locale only inside the guarded compatibility fallback; deprecation suppression is localized to that helper.
- Both target package resource readback and Resources.getSystem() host baseline readback use the helper.
- Existing Locale.getDefault(), TimeZone.getDefault(), safe-default application, package identity verification, resource updates, profile resolution, IPC, fingerprinting and status promotion remain unchanged.
- Added instrumentation coverage for API-selected primary locale access, null Configuration handling, and preserved existing same-process Locale/Time Zone readback coverage.
- Extended scripts/test_profile_runtime_hook_contract.py with API guard, primary LocaleList entry, legacy fallback, both call sites and minSdk 21 assertions.
- Source/test/spec/checklist writes are recorded below; no Python contract execution, Android compile, API 21/23/24+ emulator test, or runtime/device verification is claimed.
- Applier commit: 7ee8c345e87f9e662688542a1e3a38f4ff000c5a. Instrumentation commit: 3580c438b43ae823c9b28195bf1c19ba03a7cf02. Source-contract commit: d0e1efc1f3944682f1c5a1a05dd21f832e099108.
- PR #4 remains OPEN + DRAFT + UNMERGED; main untouched.


## 16. Clone lifecycle callback and actual runtime capability boundary audit — 2026-12-01

STATUS: SOURCE_REVIEWED; no implementation or runtime verification is claimed.

### Exact Engine lifecycle ordering
- Audited the pinned upstream Engine revision recorded by Stage 8.10: ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820.
- In that revision, BActivityThread.handleBindApplication creates the target package Context, invokes the registered AppLifecycleCallback.beforeCreateApplication callbacks, and only then calls LoadedApk.makeApplication.
- After Application creation, the Engine installs target providers, invokes beforeApplicationOnCreate, calls Application.onCreate, and then invokes afterApplicationOnCreate.
- VeyraVault's CloneProfileLifecycleCallback therefore runs at a valid pre-makeApplication boundary when it is registered in the current BlackBox worker process. This confirms ordering from source; it does not prove that every runtime worker registered successfully or that every target process reached the callback on a device.

### Registration and process isolation
- VaultApp.onCreate calls Engine.doOnCreate and then Engine.registerCloneProfileLifecycleCallback(this). The callback list belongs to the Engine singleton in that host process; Engine registration is not a single cross-process global registration.
- ProcessUtils restricts profile mutation to the host package's numeric :pN BlackBox worker processes and rejects the default host process, unrelated subprocesses and unknown process names.
- ProfileRuntimeProvider remains in the default host process. Virtual workers resolve the exact packageName + userId through same-UID IPC; the provider authenticates worker PID against the pinned Engine ProcessRecord package/user/process identity and rejects an unverified mapping.
- Reliability gap requiring a separate design decision: VaultApp currently ignores the boolean result from Engine.registerCloneProfileLifecycleCallback. A registration failure is logged/traced, but source does not establish a per-worker readiness handshake that prevents an accepted launch from proceeding without the callback. Do not add a blanket launch gate until a safe, race-free worker-readiness protocol is specified; do not silently treat registration as guaranteed.
- Multi-process coverage remains a runtime acceptance item: confirm the Engine creates/registers a worker for each target process and that each process records the matching packageName, userId and processName. Do not infer this from a single main-process trace.

### What the current profile runtime really applies
- ProfileRuntimeApplier applies and reads back the process-scoped localeTag and timeZoneId. Its RuntimeApplyResult and ProfileRuntimeClient promotion logic only mark those fields APPLIED / FAILED / NOT_TESTED from same-process readback.
- Location enablement and coordinates use the separate package/user-scoped VirtualHookManager / Engine hook path and have their own status result; this is not the same as the pre-Application Locale/Time Zone callback.
- Locale/formatting preferences such as country, region, city, currency, date/time format, measurement units, week start, calendar and number format are LOCAL_PREFERENCE_ONLY metadata unless a separately verified adapter is added.
- Device label, manufacturer, device model, Android release, screen profile, WebView profile and other NOT_IMPLEMENTED fields have no verified runtime adapter in the current registry. Platform-restricted identifiers and service-owned account/phone/security data must not be spoofed or presented as configurable.
- Consequently, an unchanged device/model/SIM/account value inside Eitaa or another target app is not evidence that the lifecycle callback failed when that field is metadata-only, NOT_IMPLEMENTED, platform-restricted or service-owned. The exact Eitaa symptom still requires a field-by-field comparison against capability, source, status, package/user/process identity and a real runtime trace before assigning a root cause.

### Acceptance criteria before any runtime fix
- Add a source contract proving VaultApp registration call ordering, Engine registration API binding, process-local callback semantics and the pinned Engine callback-before-makeApplication ordering.
- Define and test a per-worker registration/readiness handshake before any change that claims every worker is registered; preserve fail-closed identity validation.
- Exercise one target main process and each declared secondary process, recording only sanitized package/process/user and lifecycle milestones; verify callback entry precedes Application creation and onCreate.
- Verify exact Clone -> Global -> Safe Default resolution and field capability status separately from the actual runtime observation. Do not expect LOCAL_PREFERENCE_ONLY or NOT_IMPLEMENTED fields to appear as OS/device identity changes.
- Reproduce the reported Eitaa case only with the user's explicit runtime evidence when the code/CI stage is ready; do not inspect account content, messages, credentials, tokens, cookies or private app data.
- No changes to CloneStore, Clone IDs/reservations, sessions, accounts, credentials, tokens, cookies, app data, host device settings, or Engine lifecycle behavior in this audit.
- PR #4 remains OPEN + DRAFT + UNMERGED; base main; main untouched. No VERIFIED status without executed tests/build and runtime evidence.


## 17. Explicit per-process lifecycle callback registration outcome — 2026-12-01

STATUS: SPECIFIED; implementation is pending until the source and contract are updated.

### Source finding
- VaultApp.onCreate calls Engine.doOnCreate(this) and then Engine.registerCloneProfileLifecycleCallback(this) in each process that instantiates VaultApp.
- Engine.registerCloneProfileLifecycleCallback returns true only after invoking the pinned Engine addAppLifecycleCallback method and setting the process-local registration flag. Invalid context, unavailable Engine, reflection/API failure return false and emit a bounded registration-failed trace plus a diagnostic string.
- The current VaultApp call discards the boolean return. This makes the failure less explicit in the primary application log even though Engine emits a trace.
- The pinned Engine stores callbacks in an instance-local ArrayList. Each host process has its own Engine process state; registration in the default process does not prove registration in a :pN worker.

### Approved minimal change
- Capture the boolean result in VaultApp immediately after Engine.doOnCreate.
- On true, emit one concise INFO diagnostic with current host process name and the Engine diagnostic state.
- On false, emit one concise ERROR diagnostic with current host process name and Engine diagnostic state.
- Do not retry registration, add synchronization to the upstream callback list, add a launch gate, block Clone startup, or change Engine callback ordering in this change.
- Do not log target app content, user data, account/session information, credentials, tokens, cookies or profile field values.
- Keep Engine's existing registration trace and diagnostic as the source of detailed technical outcome; this addition is host-process observability only.

### Acceptance criteria
- A source contract asserts the registration call remains after Engine.doOnCreate and its boolean return is captured.
- Success and failure branches are both explicit and log only sanitized host process name plus Engine diagnostic.
- No change to Engine registration API, callback list, Clone launch flow, process creation, profile resolution, CloneStore, IDs/reservations, sessions, accounts, credentials, tokens, cookies, app data or host settings.
- No claim that every Worker is registered until runtime traces from each relevant :pN process demonstrate it.
- PR #4 remains OPEN + DRAFT + UNMERGED; base main; main untouched. Tests/build/device verification remain separate evidence gates.


## 18. Implementation record — explicit callback registration diagnostics

STATUS: IMPLEMENTED_NOT_VERIFIED.

- `VaultApp.onCreate` now captures the boolean result of `Engine.registerCloneProfileLifecycleCallback(this)` after `Engine.doOnCreate(this)`.
- It logs an explicit INFO result when registration succeeds and an ERROR result when it fails, including the current host process name and `Engine.getProfileLifecycleDiagnostic()`.
- Process-name lookup is diagnostic-only and falls back to the literal `unknown` if unavailable; it cannot prevent app startup.
- The change deliberately does not retry, gate Clone launch, modify Engine registration semantics, synchronize or mutate the upstream callback list, or change lifecycle ordering.
- `scripts/test_profile_runtime_hook_contract.py` now asserts the registration call order, captured boolean, diagnostic read, success/failure branches and safe process-name helper.
- Source readback is pending. The Python contract has not been executed; Android compilation, instrumentation, worker-process runtime traces and device validation have not been performed.
- No CloneStore, Clone ID/reservation, session, account, credential, token, cookie, app-data, host-setting or Engine behavior was changed.
- PR #4 remains OPEN + DRAFT + UNMERGED; base main; main untouched.


## 19. Per-worker lifecycle trace correlation — 2026-12-01

STATUS: SPECIFIED; implementation is pending.

### Exact-source findings
- The pinned Engine revision is `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`.
- `BlackBoxCore` owns an instance-local mutable `ArrayList<AppLifecycleCallback>`; `addAppLifecycleCallback` appends to that list and `BActivityThread` iterates the list at the three target Application lifecycle boundaries. No cross-process shared callback registration state exists in this API.
- VeyraVault's `Engine.profileLifecycleCallbackRegistered` is a process-local static flag. The success log emitted by `VaultApp` identifies the host process at registration time.
- `CloneProfileLifecycleCallback` currently records the Engine-supplied target `processName` in lifecycle trace entries. It separately reads the current host process name for the worker-boundary check, but does not include that host process name in the trace. Therefore a callback-entry trace cannot currently be correlated unambiguously to the host `:pN` worker that registered it.
- `ProfileRuntimeStatusStore` is keyed by package/user Clone identity and stores one latest target process name and status snapshot. It is not a worker-readiness registry and may be overwritten by a later target process callback. It must not be reinterpreted as per-worker liveness or registration proof.
- `ProfileRuntimeProvider` authenticates worker Binder PID against Engine ProcessRecord package/user/target-process identity. That authorization remains unchanged and is stronger than trusting a caller-supplied worker label.

### Approved bounded change
- Extend local Logcat lifecycle trace formatting with a distinct optional `hostProcess` field while preserving the existing `process` field for the Engine-supplied target process name.
- Capture the current host process name once at callback entry, use that same value for the existing `:pN` boundary decision, and include it in callback-entry, boundary-rejection, resolve, readback, apply-returned, fallback, and target Application lifecycle trace entries.
- Keep registration diagnostics emitted by `Engine` as the per-host-process registration outcome. The pair of registration and callback-entry traces can then distinguish registered/no callback observed from callback entered for the same host worker.
- Keep the trace local, bounded, sanitized and metadata-only. Do not persist worker readiness, add a new SharedPreferences/Room schema, store PIDs, or change ProfileRuntimeStatusStore semantics.
- Do not gate Clone launch, retry registration, mutate Engine callback lists, add upstream synchronization, change process naming, or change lifecycle ordering.
- If host process identity is unavailable, retain the existing safe boundary rejection; trace `hostProcess=unknown` only as diagnostic metadata and never treat it as a valid worker.

### Acceptance criteria
- A source contract verifies that target `process` and host `hostProcess` are separate trace fields, and that the same captured host process name is used for worker validation and trace correlation.
- All callback lifecycle milestones include host-worker correlation without logging profile values, credentials, accounts, sessions, tokens, cookies, PIDs or app-private data.
- Existing provider PID -> ProcessRecord identity authorization, Clone package/user identity, status-store schema, callback timing, Clone launch and safe fallback remain unchanged.
- Source readback alone is not runtime proof. Runtime proof requires registration and callback-entry traces from each active host `:pN` worker, followed by target process and profile readback milestones.
- PR #4 remains OPEN + DRAFT + UNMERGED; base main; main untouched. No VERIFIED status without executed tests/build and runtime evidence.


## 20. Implementation record — per-worker lifecycle trace correlation

STATUS: IMPLEMENTED_NOT_VERIFIED.

- `CloneRuntimeTrace` now retains the existing Engine-supplied target `process` field and adds a distinct optional `hostProcess` field. Existing five-argument callers remain source-compatible and emit no host-process field.
- `CloneProfileLifecycleCallback` captures the current host process name once at `beforeCreateApplication` entry, uses that same captured value for the existing `:pN` worker boundary decision, and includes it in callback-entry, rejection, resolution, readback, apply-returned and fallback traces.
- Target Application before/after onCreate milestones also include the current host process name while preserving the Engine-supplied target process name.
- Engine registration-success/failure trace events now place the registering host process in the distinct `hostProcess` field (with no misleading target `process` value); callback milestones use the same field for their executing host worker while retaining the Engine-supplied target process in `process`.
- Host process metadata is sanitized by the existing bounded Logcat append helper. It is diagnostic-only and is not used for Provider authorization.
- `ProfileRuntimeProvider` PID -> Engine ProcessRecord authorization, Clone package/user identity checks, `ProfileRuntimeStatusStore` schema/key/semantics, callback timing, safe defaults, resolver, Clone launch and Engine callback-list behavior are unchanged.
- `scripts/test_profile_runtime_hook_contract.py` now asserts separate target/host process fields, callback worker-gate reuse, and lifecycle trace correlation.
- Exact GitHub source/test/spec/checklist readback: PASS on the recorded feature-branch head. The Python contract has not been executed; Android compilation, instrumentation, active :pN worker traces, secondary-process lifecycle and physical-device validation have not been performed.
- No worker readiness persistence, PID logging, launch gate, retry, CloneStore/ID/reservation, account/session, credential/token/cookie or app-private data operation was added.
- PR #4 remains OPEN + DRAFT + UNMERGED; base main; main untouched.


## 21. Worker startup ordering audit — pinned Engine revision — 2026-12-01

STATUS: SOURCE_REVIEWED; runtime proof remains pending.

### Exact startup sequence reviewed
1. The merged app manifest declares `.VaultApp` as the Application. The pinned Bcore manifest declares ProxyActivity and ProxyContentProvider components in host processes `:p0` through `:p49`; those processes therefore instantiate the host Application class.
2. In each such process, Android creates the host Application and calls `attachBaseContext` before `onCreate`. VeyraVault's `VaultApp.attachBaseContext` calls `Engine.doAttachBaseContext`; `VaultApp.onCreate` then calls `Engine.doOnCreate` and registers the Clone lifecycle callback.
3. Pinned `ProxyContentProvider.onCreate()` returns false and does not bind a target app. Its `call("_Black_|_init_process_")` invokes `BActivityThread.initProcess(appConfig)`, which only records the process configuration and Binder death handling; it does not call `bindApplication`.
4. Pinned `BProcessManagerService.initAppProcessL` performs ProviderCall, attaches the returned client Binder and writes the proc cmdline. The examined method does not call target `bindApplication` before returning.
5. Pinned `BActivityThread.bindApplication` dispatches `handleBindApplication` to `BlackBoxCore.get().getHandler()` and blocks when invoked off the main Looper. When invoked on the main Looper it calls `handleBindApplication` directly.
6. Pinned `handleBindApplication` calls `onBeforeCreateApplication` before `makeApplication`; the callback dispatcher iterates the process-local `BlackBoxCore.get().getAppLifecycleCallbacks()` list. Thus the intended callback must already have been registered in that Worker before this main-Looper bind task executes.
7. Because the host Application's `onCreate` and the posted `handleBindApplication` execute on the same Worker main Looper, a bind request arriving while `VaultApp.onCreate` is still running is queued until `onCreate` returns. This supports registration-before-target-bind for the pinned flow reviewed.

### Scope and remaining uncertainty
- This is a source-order conclusion for the exact pinned Engine revision, not runtime proof for every Android version, OEM, worker slot, launch path or process-reuse path.
- The callback list is per BlackBoxCore instance/process. Every worker must still emit its own registration outcome and a matching callback-entry trace with the same `hostProcess=:pN`.
- A worker with registration success but no callback-entry trace is not proven to have processed a target app. A historical ProfileRuntimeStatusStore row is not worker-liveness proof.
- No code changes to Engine/Bcore, Android manifest, Provider, startup timing, callback list, launch gating, retry, Clone identity or persistence are authorized by this audit.

### Acceptance / next evidence
- `scripts/test_profile_runtime_hook_contract.py` now asserts `VaultApp.attachBaseContext -> Engine.doAttachBaseContext`, and `VaultApp.onCreate: Engine.doOnCreate -> registerCloneProfileLifecycleCallback`, while preserving the worker-boundary assertion.
- Exact-head tests/build must run before runtime collection.
- Runtime evidence must pair `ENGINE_LIFECYCLE_CALLBACK_REGISTERED` with `VIRTUAL_PROCESS_BEFORE_APP_CREATE` for the same host worker and target package/user/process, followed by resolve/readback and Application lifecycle events.
- Validate at least two distinct worker slots and a target secondary process when supported; capture evidence from real process logs, not inferred from source.


## 22. Implementation record — Worker startup order contract

STATUS: IMPLEMENTED_NOT_VERIFIED.

- Extended `scripts/test_profile_runtime_hook_contract.py` to assert that `VaultApp.attachBaseContext` precedes `onCreate`, Engine attach initialization is present in attachBaseContext, and `Engine.doOnCreate` precedes callback registration in onCreate.
- Retained the assertion that callback profile mutation is guarded by the exact `:pN` host worker check.
- This is a local-source regression contract. It does not vendor or dynamically execute upstream Bcore; pinned Engine ordering was separately source-reviewed in section 21.
- Exact GitHub source/test/spec/checklist readback: PASS. Python execution, Android build, instrumentation, worker runtime traces and device validation remain pending.


## 23. Worker allocation, reuse and process-death source audit — pinned Engine revision — 2026-12-01

STATUS: SOURCE_REVIEWED; runtime proof remains pending.

Pinned source: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`.
Files reviewed: `BProcessManagerService.java`, `ProcessRecord.java`, `BActivityManagerService.java`, and the previously reviewed `BActivityThread.java` lifecycle path.

### Findings
1. `startProcessLocked(packageName, processName, userId, bpid, callingPid)` resolves the package ApplicationInfo and computes the virtual UID from the package AppId plus virtual userId. Its active process map is nested by that virtual UID and target processName. This keeps process records scoped by the package-derived app identity, virtual user and target process name; it is not keyed by numeric userId alone.
2. For the normal `bpid == -1` path, an existing record for the same virtual UID + target processName is reused after waiting for initialization when needed, provided its `bActivityThread` is available. The existing Worker process therefore retains its process-local `BlackBoxCore` singleton and lifecycle callback list across that same-record reuse.
3. When no reusable record exists, `getUsingBPidL()` enumerates Android running host processes, parses the numeric `:pN` slot, and selects the first slot not currently present in that running-process set, bounded by `ProxyManifest.FREE_COUNT`. It does not choose an occupied live slot for a different process record. If all slots are occupied, it returns -1 and startup throws “No processes available”.
4. Identity nuance: the outer `mProcessMap` key is the composite virtual UID returned by `BUserHandle.getUid(userId, appId)`; its inner key is target `processName`. However, `ProcessRecord.buid` is assigned only `getAppId(packageName)` (the appId), while `ProcessRecord.userId` separately stores virtual userId. `ProcessRecord.getClientConfig()` forwards `buid` as appId and `userId` separately. Do not describe `record.buid` as the composite virtual UID.
5. Binder death calls `onProcessDie`, which currently looks up `mProcessMap.get(record.buid)` before removing the target process entry. Since the map was keyed by composite virtual UID but `record.buid` contains appId only, that lookup does not address the correct outer map for nonzero virtual userId. The record is removed from `mPidsSelfLocked` and proc cmdline metadata is removed, but the outer process-map entry may remain stale. This is a source-level defect/risk in the pinned upstream revision, not a confirmed VeyraVault runtime failure. The running OS process list remains the slot-allocation guard; it does not repair this stale map entry.
6. The restart path can pass the parsed current `:pN` slot back into `startProcessLocked` when the caller PID no longer maps to a ProcessRecord. This is a distinct explicit-bpid path and should be covered by runtime/process-death validation; source review alone does not establish all race outcomes around Binder death, stale process visibility or OEM process reporting.
7. Distinct target process names for one package/user are separate ProcessRecord entries and may be hosted by separate Worker slots. Each Worker is a separate host process and must instantiate VaultApp and register its own process-local callback. A callback registration in one Worker does not cover another Worker.
8. Additional map-key mismatch: `killAllByPackageName` also calls `mProcessMap.remove(processRecord.buid)` although the map is keyed by composite virtual UID. For nonzero userId, this may fail to remove the corresponding outer map entry. By contrast, `killPackageAsUser` computes the composite key with `BUserHandle.getUid(userId, appId)` and removes that key. These three paths (`onProcessDie`, `killAllByPackageName`, `killPackageAsUser`) therefore do not use a consistent key. This warrants upstream fix/review or a VeyraVault-owned safe adapter only after dependency ownership and compatibility are established; do not patch vendor Engine or change lifecycle behavior as part of this audit.

### Consequences for VeyraVault callback evidence
- Same package + same virtual user + same target process may legitimately reuse an existing live Worker; do not require a new registration event for every relaunch if the same process remains alive. Require a matching callback-entry event for each actual bind/lifecycle invocation being evaluated.
- A newly allocated or restarted Worker must emit its own registration outcome. Its callback-entry trace must carry the identical `hostProcess=:pN` and the expected package/user/target process.
- A distinct target secondary process must be validated independently; do not assume the main target process callback proves secondary-process callback execution.
- Registration success without a subsequent callback-entry event proves only that the callback was registered in that host process, not that a target app bind reached it.
- A historical status-store row is not worker liveness, not proof of current process reuse, and not proof that the latest launch executed the callback.
- The current trace does not include a unique bind-attempt correlation ID. Repeated lifecycle calls for the same package/user/process may therefore be distinguishable only by ordered event timing and process metadata; do not claim exact launch-attempt correlation from these fields alone.

### Next evidence gates
- Execute the focused and broader source-contract tests, then exact-HEAD Android build/instrumentation.
- On runtime evidence, exercise: first launch into a free Worker; relaunch into the same live package/user/process Worker; a distinct secondary target process; Worker death followed by restart; and two different package/user identities without assuming numeric userId uniqueness across packages.
- For every scenario, pair host Worker registration outcome with callback-entry and target lifecycle/readback milestones, preserving package + user + target process + host Worker identity. Verify that same-slot reuse does not leak a previous Clone's process-scoped profile.
- Capture only sanitized technical process metadata. Do not inspect third-party app content, accounts, messages, credentials, tokens, cookies or private app data.
- Do not add a persistent readiness registry, launch gate, retry loop, Engine lifecycle mutation, worker-pool change or status-store schema change on the basis of source review alone.

Safety: no Engine/Bcore/manifest/Provider lifecycle code, CloneStore, Clone IDs/reservations, sessions, accounts, credentials, tokens, cookies, app data or main branch changed. PR #4 remains OPEN + DRAFT + UNMERGED; base main; main untouched.


## 24. Composite virtual UID vs ProcessRecord.buid mismatch — pinned Engine source finding — 2026-12-01

STATUS: SOURCE_REVIEWED; HIGH-PRIORITY UPSTREAM DEFECT/RISK; runtime impact NOT VERIFIED.

### Exact source facts
- `BUserHandle.getUid(userId, appId)` returns `userId * 100000 + (appId % 100000)` when multi-user mode is enabled.
- `BProcessManagerService.startProcessLocked` uses that composite value as the outer `mProcessMap` key.
- The same method assigns `ProcessRecord.buid = BPackageManagerService.get().getAppId(packageName)`, which is appId only, and stores `record.userId` separately.
- `ProcessRecord.getClientConfig()` forwards `buid` and `userId` as separate values.
- `findProcessRecord`, `killPackageAsUser` and `getPackageProcessAsUser` compute the composite map key from userId + appId.
- In contrast, `onProcessDie` uses `mProcessMap.get(record.buid)`; `killAllByPackageName` uses `mProcessMap.remove(processRecord.buid)`. For nonzero userId, these appId-only lookups do not match the composite outer map key.

### Risk analysis (source-derived, not runtime-confirmed)
- Binder-death cleanup can remove the record from `mPidsSelfLocked` and delete proc cmdline metadata while leaving a stale entry in `mProcessMap` for nonzero virtual users.
- A later `startProcessLocked(..., bpid=-1, ...)` may find that stale inner entry. The reuse branch waits on the already-open initLock and checks only whether `bActivityThread != null`; the reviewed code does not test `isBinderAlive()` before returning that record. This creates a plausible stale-dead-Binder reuse path after the mismatched cleanup. Exact manifestation depends on Binder death timing and calling path; it is NOT claimed as a reproduced failure.
- `killAllByPackageName` may similarly leave outer map entries for nonzero virtual users, while `killPackageAsUser` uses the composite key correctly.
- User 0 is not sufficient coverage: appId and composite UID coincide only when userId is zero. Runtime acceptance must include at least one nonzero virtual user.

### Required disposition and build ownership audit
- Treat as a pinned-upstream source defect/risk and P0 investigation item for multi-user process cleanup/reuse correctness.
- Do not silently reinterpret ProcessRecord.buid as composite UID; it is appId in this revision and is passed as such to AppConfig and consumed by BActivityThread.getAppBUid().
- Build ownership was verified in VeyraVault scripts/prepare_workspace.py: it pins the exact upstream repository and commit, verifies a clean checkout, then applies only the listed cleanup, AccountManager and log-upload transformations. No process-map cleanup correction is currently applied. The production workspace therefore inherits this mismatch from the pinned source.
- Code search at the exact pinned revision found record.buid / processRecord.buid map-key use only inside BProcessManagerService; AppConfig.buid is separately consumed as appId by BActivityThread.getAppBUid(). Keep this semantic boundary intact.
- A narrowly scoped build-time hardening transformation in VeyraVault's ephemeral build_workspace is now authorized: add one helper that computes BUserHandle.getUid(record.userId, record.buid) for outer-map lookup/removal, synchronizes access to mProcessMap, and removes an inner entry only when it is still the exact same ProcessRecord instance. Apply it to onProcessDie and killAllByPackageName; leave killPackageAsUser semantics unchanged because it already computes the composite key.
- Do not edit the upstream checkout, commit Engine/Bcore source into the repository, change ProcessRecord.buid, AppConfig.buid, Provider initialization, callback timing, CloneStore, sessions or launch lifecycle. The transformation must fail closed if the pinned source shape changes and must be applied only after exact Engine pin verification.
- Add isolated fixture tests for userId=0 and userId>0 map keys, identity-guard behavior, both cleanup call sites, idempotency and fail-closed behavior. Add the test to the build workflow and source-pin ordering contract.
- The remaining pre-death callback race / stale Binder reuse window is a separate open investigation; this patch only corrects cleanup key consistency and must not be reported as proof that all Worker death/restart races are solved.
- Runtime proof must show a dead worker's record is absent from both active PID list and correct composite-key map, and a subsequent launch creates/attaches a live worker rather than returning a dead Binder. Include distinct target process names and package identities and prove no cross-user/package process collision.

Safety: this is a source audit and documentation amendment only. No Engine/Bcore/manifest/Provider lifecycle, CloneStore, Clone IDs/reservations, sessions, accounts, credentials, tokens, cookies, app data or main branch changed. PR #4 remains OPEN + DRAFT + UNMERGED; base main; main untouched.


## 25. Build-time Worker process-map cleanup key hardening — implementation specification — 2026-12-01

STATUS: SPECIFIED; implementation recorded in section 26; verification pending.

### Exact scope
- Add harden_worker_process_map_cleanup(workspace) to scripts/prepare_workspace.py.
- Target only pinned source Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java after verify_engine_source(WORKSPACE) succeeds.
- Introduce one private helper that derives the map key as BUserHandle.getUid(record.userId, record.buid), synchronizes on mProcessMap, removes only when process.get(record.processName) == record, and removes the outer key only when the inner map becomes empty.
- Route onProcessDie and killAllByPackageName cleanup through this helper. Preserve killPackageAsUser because it already computes the composite key.
- Preserve ProcessRecord.buid and AppConfig.buid as appId. Do not edit Engine checkout files in Git; transformation occurs only in disposable build workspace.

### Safety and non-goals
- No changes to worker allocation, restart explicit-bpid path, Binder death timing, PID handling, proc cmdline deletion, Provider init, callback registration, runtime profile resolver/applier, CloneStore, Clone IDs, sessions, accounts, credentials, tokens, cookies or app-private data.
- No launch gate, retry, persistent registry or new state.
- Do not claim to solve the independent Binder-death callback race or prove current Worker liveness.

### Acceptance criteria
1. Exact pinned Engine source must match the expected pre-patch structure; partial or unexpected transformations fail closed before writes.
2. The helper uses composite virtual UID from record.userId + appId-valued record.buid and uses identity comparison to avoid an old record removing a replacement record with the same process name.
3. Both onProcessDie and killAllByPackageName use the helper; no remaining mProcessMap.get(record.buid) or mProcessMap.remove(processRecord.buid) remains in those cleanup paths.
4. ProcessRecord.buid assignment and AppConfig.buid / BActivityThread.getAppBUid() appId semantics remain unchanged.
5. Fixture tests cover user 0 (where composite UID equals appId), nonzero user (where it differs), multiple process names in one package/user, identity mismatch, empty-map removal, idempotency and fail-closed source drift.
6. Stage 8.20 source-pin contract verifies this patch is invoked only after source identity verification and before workspace build. Workflow executes the new regression test.
7. Exact-HEAD workflow/build and runtime tests are required before [V]. Source fixture tests alone are not runtime verification.

Safety: only VeyraVault workspace-preparation scripts/tests/workflow and execution docs may change. Upstream Engine source and main remain untouched. PR #4 remains OPEN + DRAFT + UNMERGED; base main.

## 26. Implementation record — Worker process-map composite-key cleanup hardening — 2026-12-01

STATUS: IMPLEMENTED_NOT_VERIFIED.

### Files changed
- scripts/prepare_workspace.py: added harden_worker_process_map_cleanup(workspace), targeting only the pinned BProcessManagerService source in the disposable build workspace. The transformation runs after verify_engine_source(WORKSPACE) and after the existing Stage 8.25 cleanup transformation.
- The generated helper computes BUserHandle.getUid(record.userId, record.buid), synchronizes mProcessMap, removes the inner processName entry only if it still references the exact same ProcessRecord instance, and removes the outer key only when the inner map is empty.
- onProcessDie and killAllByPackageName now route map cleanup through that helper. killPackageAsUser is unchanged because it already computes the composite key.
- ProcessRecord.buid and AppConfig.buid semantics are unchanged (appId only). No upstream Engine checkout source is edited or committed.
- scripts/test_stage_8_48_worker_process_map_cleanup.py added with fixture cases for composite key behavior at user 0/nonzero user, identity guard, both cleanup call sites, idempotency, unexpected source rejection and partial-marker rejection.
- scripts/test_stage_8_20_engine_source_pin.py now asserts that the new transformation is invoked after exact source verification and before workspace build transformations continue.
- .github/workflows/build-and-audit.yml now includes the Stage 8.48 fixture regression script.

### Verification state
- Exact GitHub readback passed for prepare_workspace.py, the new Stage 8.48 test file, the updated Stage 8.20 source-pin test, the workflow step, this implementation record and the master checklist. Python test execution remains pending.
- Python fixture test has NOT been executed in this session. Android compile, full workflow, instrumentation and runtime Worker death/restart tests have NOT been run.
- The change corrects map-key cleanup consistency only. It does not solve or prove the independent race where a caller may observe a dead Binder before its death callback is processed; that remains open.
- No Engine/Bcore checkout source, manifest, Provider lifecycle, worker allocation, restart explicit-bpid path, callback timing, CloneStore, Clone IDs/reservations, sessions, accounts, credentials, tokens, cookies, app-private data or main branch changed.
- PR #4 remains OPEN + DRAFT + UNMERGED; base main; main untouched.


## 27. Worker process-map hardening follow-up — lock ordering and dead-Binder reuse audit — specification

STATUS: SPECIFIED; source/runtime audit and any implementation are pending.

### Why this follow-up is required
- Stage 8.48 changes Worker process-map cleanup to derive the composite virtual UID and synchronizes on mProcessMap while callers already hold their existing process locks.
- The new helper is invoked from both Binder-death cleanup and package-wide Worker cleanup. Its lock acquisition must be checked against every relevant mProcessMap reader/writer and the established mProcessLock / mPidsSelfLocked order.
- Stage 8.48 does not validate a cached ProcessRecord Binder before the normal reuse path returns it. A caller may race with Binder death notification and observe a non-null but dead Binder.
- These are separate concerns: lock-order safety and dead-Binder liveness/reuse. Do not combine them into a broad lifecycle rewrite.

### Required source audit before code changes
1. Re-open the exact pinned Engine revision and trace all reads/writes of mProcessMap, mProcessLock, mPidsSelfLocked, ProcessRecord.bActivityThread and Binder liveness.
2. Build a lock-order graph for startProcessLocked, findProcessRecord, onProcessDie, killAllByPackageName, killPackageAsUser, PID-list operations and any Binder-death callback. Identify nested acquisition order and callback re-entry.
3. Determine whether the new helper's mProcessMap synchronization can invert an existing lock order or block a Binder callback needed by a lock holder. A textual presence of synchronized(mProcessMap) is not sufficient evidence.
4. Trace the explicit-bpid restart path and the ordinary cached-record reuse path. Identify the authoritative Binder interface and safe liveness check supported by the pinned Android/Engine code; do not assume a method exists without source verification.
5. Distinguish stale outer-map entry, stale inner process entry, dead Binder before death callback, and PID-list/map disagreement. Record each separately.

### Acceptance criteria for a future narrow patch
- Exact pinned source identity is verified before any build-workspace transformation.
- No lock inversion, callback deadlock, or unsafe nested-lock expansion is introduced; all affected paths are covered by a lock-order regression fixture or equivalent deterministic test.
- A dead Binder is never returned as a reusable live Worker. If liveness is unknown or a remote call fails ambiguously, fail closed and use a safe cleanup/retry path only when its ordering is proven.
- Identity-guarded removal must not remove a replacement ProcessRecord installed under the same composite key/processName.
- Package/user composite identity and ProcessRecord.buid/AppConfig.buid appId semantics remain unchanged.
- UserId 0 and nonzero users, multiple target process names, simultaneous start/death, repeated death callback, explicit-bpid restart, map/PID-list consistency and replacement-record races are covered.
- No launch gate, persistent readiness store, CloneStore/ID changes, account/session/token/cookie/app-data mutation or main-branch change is authorized by this specification.

### Verification required
- Execute Stage 8.48 fixture and Stage 8.20 source-pin contract on the exact feature-branch HEAD.
- Add and execute any narrowly scoped lock-order / dead-Binder fixture tests only after source audit determines a deterministic seam.
- Run full exact-HEAD workflow, Android compile and instrumentation.
- Runtime proof must cover nonzero user process death, restart, concurrent start/death and same-slot reuse, with correlated host worker + target package/user/process traces.
- Until runtime evidence exists, keep Worker liveness and process-death/restart behavior NOT VERIFIED.

### Safety boundary
No upstream Engine checkout source, manifest, Provider lifecycle, CloneStore, Clone IDs/reservations, sessions, accounts, credentials, tokens, cookies, app-private data or main branch may be changed as part of this source-audit specification. PR #4 remains OPEN + DRAFT + UNMERGED; base main.


## 28. Worker lock-order and cached Binder liveness — pinned-source audit record

Source identity: ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820. Audited file: Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java (GitHub blob b699bcbaf356b2ac45b4d4368a52e3cc2bb0b51c) and ProcessRecord.java (blob 4b5bbd271a3977525ac89e894cf9201e3e095300).

### Findings — source review only
1. startProcessLocked enters mProcessLock, reads mProcessMap using the composite virtual UID, and for bpid == -1 returns a cached ProcessRecord when initLock has completed and bActivityThread is non-null. That reuse branch does not re-check bActivityThread.asBinder().isBinderAlive().
2. initAppProcessL checks the newly returned appThread Binder with isBinderAlive() before attachClientL, and attachClientL registers linkToDeath before assigning bActivityThread and opening initLock. This protects initial attachment but does not close the cached-record reuse window before DeathRecipient cleanup runs.
3. onProcessDie is serialized by mProcessLock and removes the ProcessRecord from mPidsSelfLocked. The Stage 8.48 helper is called while mProcessLock is held; killAllByPackageName calls it while holding mProcessLock and mPidsSelfLocked.
4. In the audited class, relevant nested order is mProcessLock -> mPidsSelfLocked -> mProcessMap (bulk cleanup), and mProcessLock -> mProcessMap (death cleanup). findProcessRecord and getPackageProcessAsUser acquire mProcessMap only; findProcessByPid acquires mPidsSelfLocked only. No reverse mProcessMap -> mProcessLock or mPidsSelfLocked -> mProcessLock acquisition was found within this file. This is a bounded class-local audit, not a proof about all external callers or runtime scheduling.
5. startProcessLocked reads mProcessMap while holding mProcessLock; mutation paths in this class are also serialized by mProcessLock, with insertion additionally synchronized on mProcessMap. The read-only map methods hold mProcessMap and do not call back into mProcessLock in the inspected methods.
6. ProcessRecord.buid remains appId while the outer process map is keyed by BUserHandle.getUid(userId, appId); Stage 8.48's composite-key cleanup is consistent with that model. The identity guard avoids removing a replacement record under the same processName.
7. Cached Binder liveness is a concrete gap to test. A candidate check is bActivityThread.asBinder().isBinderAlive(), but no patch is authorized until the exact generated AIDL contract, lock scope, dead-object handling, replacement semantics, and restart behavior are tested. Do not treat isBinderAlive() as an atomic guarantee against death immediately after the check.

### Remaining unknowns
- Full repository-wide callers and cross-service lock order are not exhaustively audited.
- The precise race between Binder death and DeathRecipient callback delivery is not runtime reproduced.
- The ordinary cached reuse path, explicit-bpid restart path, multi-process target cases, and nonzero-user cases have no runtime evidence.
- Stage 8.48 fixture and Stage 8.20 source-pin tests remain unexecuted in this record.

### Next acceptance steps
- Audit every call site of startProcessLocked, findProcessRecord, getPackageProcessAsUser, onProcessDie, killAllByPackageName, killPackageAsUser, and findProcessByPid across the pinned source tree.
- Confirm generated IBActivityThread interface and supported asBinder/isBinderAlive behavior at the pinned revision.
- Design a deterministic fixture for cached dead Binder reuse and death-callback/replacement ordering. Include a death occurring immediately after a positive liveness check; ensure subsequent remote failure cannot be mistaken for a live worker.
- Only then specify a narrow fail-closed change, update Stage 8.46 and the master checklist first, and add tests before implementation.
- Execute Stage 8.48 and Stage 8.20 tests, exact-HEAD CI/build/instrumentation, then runtime tests before marking any runtime behavior VERIFIED.

Safety: no Engine source, worker lifecycle, Binder handling, manifest, CloneStore, Clone IDs/reservations, sessions, accounts, credentials, tokens, cookies, app-private data or main branch changed by this audit. PR #4 remains OPEN + DRAFT + UNMERGED; base main.


## 29. Worker external call-site and lock-order follow-up — pinned source review

Pinned source: ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820.

### Call-site review findings
- Direct startProcessLocked call sites found by pinned-revision code search include ActivityStack.startActivityProcess, BActivityManagerService.acquireContentProviderClient, ActiveServices service startup, and BJobManagerService's findProcessRecord-then-startProcessLocked path.
- These callers obtain or pass virtual userId from activity/provider/service context; the visible call patterns preserve the explicit userId argument. This is a call-site sample from code search, not an exhaustive AST-based repository inventory.
- The AIDL/generated IBActivityThread declaration could not be located with the available pinned-revision file search. The source imports top.niunaijun.blackbox.core.IBActivityThread and calls Stub.asInterface, but its generated interface contract remains unverified.

### Lock-order refinement
- In BProcessManagerService, startProcessLocked and onProcessDie hold mProcessLock. The Stage 8.48 cleanup helper then synchronizes mProcessMap. killAllByPackageName holds mProcessLock, then mPidsSelfLocked, then invokes the helper which takes mProcessMap.
- findProcessRecord and getPackageProcessAsUser hold mProcessMap only; findProcessByPid holds mPidsSelfLocked only. In the inspected service methods, no path was found that holds mProcessMap or mPidsSelfLocked and then acquires mProcessLock. This reduces the identified class-local inversion concern but does not prove cross-service or callback-level deadlock freedom.
- The original pinned Engine onProcessDie removes using record.buid (appId), while the outer map key is BUserHandle.getUid(userId, appId). Stage 8.48 correctly derives the composite map key from record.userId and record.buid, then removes only if the stored ProcessRecord object is identical.
- ProcessRecord.buid remains appId; it must not be reinterpreted as the composite virtual UID. User identity must be included only when addressing the outer process map.

### Remaining gates
- AIDL/generated source contract and exact Binder methods remain unresolved.
- Repository-wide call-site inventory and cross-service lock-order review remain incomplete.
- Cached Binder reuse race remains source-observed but not runtime reproduced.
- No deterministic concurrency fixture, Android build, instrumentation, or runtime test has been executed in this review.
- No additional Engine transformation is authorized until these gates are closed and the dead-Binder race has a deterministic test seam.

Safety: no Engine source, worker lifecycle, Binder handling, manifest, CloneStore, IDs/reservations, sessions, accounts, credentials, tokens, cookies, app-private data or main branch changed. PR #4 remains OPEN + DRAFT + UNMERGED; base main.


## 30. IBActivityThread AIDL contract and stale-record caller audit — pinned source

Pinned source: ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820.

### AIDL contract inventory
The source AIDL declares getActivityThread, bindApplication, restartJobService, acquireContentProviderClient(ProviderInfo), peekService, stopService, finishActivity, handleNewIntent, and scheduleReceiver. No method is marked one-way; these are synchronous Binder transactions by default. BActivityThread extends IBActivityThread.Stub and provides matching implementations for the listed methods. restartJobService is currently an empty implementation.

### Confirmed AIDL import defect candidate
IBActivityThread.aidl references ProviderInfo in acquireContentProviderClient(in ProviderInfo providerInfo), but the pinned file imports IBinder, ComponentName, Intent, List, ResolveInfo, ActivityInfo and ReceiverData, and does not import android.content.pm.ProviderInfo. Android's official AIDL documentation requires explicit imports for non-built-in types. Treat this as a source-confirmed missing-import defect candidate; add a fail-closed build-preparation transform and fixture test, then require an actual AIDL/Gradle compile before marking build verified. Do not edit the upstream pin or generated sources in place; patch only the VeyraVault build-time preparation copy.

### Stale-record call-site findings
- BActivityManagerService.sendBroadcast finds a ProcessRecord and calls bindApplication; RemoteException is logged, but no stale-record invalidation/restart is performed at that call site.
- BActivityManagerService.scheduleBroadcastReceiver finds a ProcessRecord and calls scheduleReceiver without a local RemoteException recovery branch; the method itself propagates RemoteException.
- ActiveServices.peekService finds a ProcessRecord and calls peekService; RemoteException is logged and null is returned. This is a safe result but does not refresh the process record.
- BJobManagerService.schedule finds a record and starts a process only when the map lookup returns null. A non-null stale record bypasses the start fallback and is passed to scheduleJob, which uses its bpid for the proxy JobService route; it does not perform an IBActivityThread transaction in the shown method.
- ActiveServices.startService/stopService/bindService and BActivityManagerService.acquireContentProviderClient call startProcessLocked, which may return a cached record before a new liveness check; subsequent Binder operations can still fail if death races after lookup.

### Worker-side initialization observations
- BActivityThread.initProcess guards against a different packageName when mAppConfig is already set, but the inspected guard does not compare userId, processName, buid or bpid. Worker allocation currently intends one virtual app process per Worker slot; treat this as an invariant to test, not as proof that the weaker guard is always safe.
- initProcess registers a DeathRecipient on its own Binder and clears mAppConfig on death. The server-side ProcessRecord Binder also has a DeathRecipient. These are separate sides of the lifecycle and need race tests for callback ordering and record replacement.
- AIDL methods are synchronous, so caller latency and Binder failure behavior must be included in the test plan; no method is declared oneway.

### Acceptance criteria for next implementation step
1. Build-preparation patch inserts exactly one import android.content.pm.ProviderInfo; after the package/import header in the pinned AIDL copy; idempotent on second run and fail-closed on unexpected layout or partial marker.
2. Fixture test asserts the ProviderInfo import, AIDL method signature, no duplicate import, idempotency, and fail-closed behavior.
3. Source-level tests cover stale non-null ProcessRecord paths in sendBroadcast, scheduleBroadcastReceiver, peekService, and BJobManagerService.schedule.
4. A deterministic test seam must prove that a stale record cannot be treated as a healthy cached Worker and that an old DeathRecipient cannot remove a replacement record.
5. Run exact-HEAD Python fixture tests and actual Gradle AIDL compilation before changing the status from implemented to verified.

Safety: no production Worker lifecycle, Binder policy, CloneStore, IDs/reservations, sessions, accounts, credentials, tokens, cookies, app-private data, or main branch changed in this audit.


### Stage 8.49 implementation record — AIDL import preparation
- Added harden_worker_aidl_provider_info_import(workspace) to scripts/prepare_workspace.py and wired it into the pinned Engine preparation sequence after source verification.
- The transform changes only the prepared workspace copy of Bcore/src/main/aidl/top/niunaijun/blackbox/core/IBActivityThread.aidl; it adds one explicit android.content.pm.ProviderInfo import with a marker.
- The transform is idempotent and fails closed for changed signature, unexpected import anchor, duplicate import, unmarked pre-existing import, or partial marker state.
- Added scripts/test_stage_8_49_worker_aidl_provider_info_import.py with six fixture cases: insertion/contract preservation, idempotency, unexpected layout, changed method signature, partial marker, and pre-existing unmarked import.
- GitHub readback confirms helper invocation, marker and six test cases on branch HEAD. The Python test file has NOT been executed; actual Gradle AIDL compilation and Android build remain NOT VERIFIED.
- No upstream pinned source, generated AIDL Java, Worker runtime behavior, CloneStore, IDs, sessions, accounts, credentials or main branch changed.


## 31. Worker stale-record caller source-contract audit — specification — 2026-12-01

Pinned Engine under review: ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820.

### Purpose and boundary
Add a build-preparation source audit for the four concrete stale-ProcessRecord call paths identified in section 30. This is a regression tripwire for the exact pinned source layout and call semantics; it is not a Binder-liveness fix, a process-recovery policy, or runtime proof. The audit must run only against the verified ephemeral Engine workspace after immutable source-pin verification. It must not edit any Engine source file.

### Required call-site contracts
1. BActivityManagerService.sendBroadcast: locate the method; require findProcessRecord lookup, null-record continue, synchronous bindApplication call and the existing RemoteException catch. Record that the catch currently logs only; do not silently add retry, record invalidation or restart behavior.
2. BActivityManagerService.scheduleBroadcastReceiver: require findProcessRecord, non-null guard, ReceiverData construction and scheduleReceiver call. Preserve the current throws RemoteException propagation; do not swallow it or add a restart policy.
3. ActiveServices.peekService: require findProcessRecord, null guard, peekService call, RemoteException catch and null fallback. Treat the null fallback as a safe return value, not evidence that the cached ProcessRecord was refreshed.
4. BJobManagerService.schedule: require findProcessRecord; require startProcessLocked fallback only in the null-record branch; require scheduleJob to consume the resulting record. Explicitly document that a stale non-null record bypasses the null-only fallback in the pinned source.

### Implementation constraints
- Add a dedicated source-audit helper in scripts/prepare_workspace.py, invoked after verify_engine_source() has verified the exact pinned checkout and before any workspace transformations.
- The helper reads only the four pinned Java source files; it must not write them.
- Use bounded method-body extraction (brace-balanced, signature anchored) so similarly named methods or unrelated class text cannot satisfy assertions.
- Fail closed on missing/duplicate method declarations, changed signatures, missing expected call/guard/error-handling fragments, or unexpected source layout.
- Add an isolated fixture test with positive assertions for all four contracts and negative tests for missing lookup, missing null guard, changed call target, and altered exception handling. The test must prove the helper leaves fixture files byte-for-byte unchanged.
- Do not assert that the current patterns are safe. Do not claim liveness, retry, cleanup, restart, or race protection.
- No production lifecycle/Binder change is authorized by this stage. A deterministic dead-Binder/DeathRecipient/replacement race seam remains a separate required investigation before any lifecycle patch.

### Acceptance gates
- Source audit is wired after immutable Engine pin verification and before workspace mutation.
- Fixture tests pass on exact feature-branch HEAD.
- Full workflow must run the audit against the exact pinned checkout and pass.
- Android Gradle/AIDL compile and runtime Worker validation remain separate gates; this source audit cannot satisfy them.

### Safety
No upstream Engine file, generated AIDL, CloneStore, Clone IDs/reservations, sessions, accounts, credentials, tokens, cookies, app-private data, APK state or main branch may be modified. PR #4 remains OPEN + DRAFT + UNMERGED with base main.


### Stage 8.50 implementation record — read-only stale-record caller audit
- Added `audit_worker_stale_record_call_sites(workspace)` to `scripts/prepare_workspace.py`; it is invoked immediately after exact immutable Engine source verification and before any workspace transformation.
- The audit reads the pinned `BActivityManagerService.java`, `ActiveServices.java`, and `BJobManagerService.java` files only. It extracts each method body using a signature-anchored, brace-balanced scanner that ignores Java comments and string/character literals.
- The audit guards the four reviewed call-site shapes: `sendBroadcast`, `scheduleBroadcastReceiver`, `peekService`, and `BJobManagerService.schedule`. It fails closed when signatures, lookup/null-guard/call/error-handling fragments change, or if Binder liveness calls appear inside those methods and require re-review.
- Added `scripts/test_stage_8_50_worker_stale_record_callsite_audit.py` with five fixture tests: positive read-only audit, missing lookup, missing null guard, changed receiver call target, and altered exception handling. Fixtures are snapshotted to prove the audit does not write source files.
- Added Stage 8.49 and Stage 8.50 test commands to `.github/workflows/build-and-audit.yml`; Stage 8.49 had previously been present as a script but was not wired into this workflow.
- GitHub readback confirms the helper, invocation order, fixture file and workflow steps. These tests have NOT been executed yet; no passing CI, actual AIDL compile, Android build or runtime Worker validation is claimed.
- This stage intentionally preserves the currently observed behavior; it does not add Binder liveness checks, retry, invalidation, recovery, restart or lifecycle changes.
- No upstream Engine source, generated AIDL, CloneStore, IDs/reservations, sessions, accounts, credentials, tokens, cookies, app-private data or main branch changed.


## 32. Package-manager / Worker lock-order audit — source finding — 2026-12-01

Pinned source: ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820.

### Confirmed lock-order inversion candidate
- `BPackageManagerService.installPackageAsUser` acquires `mInstallLock` and delegates to `installPackageAsUserLocked`; the install path subsequently accesses package state under `mPackages` (including synchronized Settings/package-map paths).
- `BPackageManagerService.uninstallPackageAsUser` explicitly acquires `mInstallLock` and then `mPackages`.
- `BPackageManagerService.deleteUser` explicitly holds `mPackages` while iterating package settings and calls `uninstallPackageAsUser`; that nested call attempts to acquire `mInstallLock` while the outer `mPackages` monitor is still held.
- Thus the source contains both lock orders: `mInstallLock -> mPackages` and `mPackages -> mInstallLock`. If an install/uninstall path and deleteUser overlap on different threads, each can hold one monitor while waiting for the other. This is a source-confirmed deadlock risk; runtime reproduction has NOT been performed.

### Related bounded observations
- `uninstallPackageAsUser` holds `mInstallLock` and `mPackages` while calling `BProcessManagerService.killPackageAsUser`, which acquires `mProcessLock`.
- `Settings.scanPackage` holds `mPackages` while its package reload path can call `killAllByPackageName`, which acquires `mProcessLock`. This is a second observed `mPackages -> mProcessLock` path.
- In the inspected `BProcessManagerService.startProcessLocked`, `getApplicationInfo` and `getAppId` are called before acquiring `mProcessLock`; the package-manager lookup lock is released before the process lock is entered. The inspected process-manager `killPackageAsUser` / `killAllByPackageName` calls `getAppId` directly, whose current implementation reads `mPackages` without acquiring its monitor. This is not evidence that every external callback path is inversion-free.
- The Stage 8.48 process-map helper's lock order remains `mProcessLock -> mPidsSelfLocked -> mProcessMap` for the bulk cleanup path. The current review has not completed all cross-service callbacks, notification-manager calls, or Settings/package-monitor re-entry.

### Required next investigation
1. Add a read-only source-contract guard for the `deleteUser` / `uninstallPackageAsUser` lock nesting so source drift forces re-review.
2. Build a deterministic two-thread fixture: Thread A holds `mPackages` via `deleteUser` and reaches the nested install-lock acquisition; Thread B holds `mInstallLock` and waits for `mPackages`. Use bounded latches/timeouts and assert the deadlock pattern without touching real Clone data.
3. Audit all `mInstallLock`, `mPackages`, `mProcessLock`, `mPidsSelfLocked`, and `mProcessMap` acquisition paths plus callbacks/re-entry before proposing a lock-order correction.
4. Any correction must avoid holding `mPackages` while calling into `mInstallLock`; design a stable package-name snapshot or other safe iteration strategy only after proving concurrent mutation semantics. Do not patch by guesswork.

### Status and safety
Status: SOURCE_REVIEWED; deadlock risk source-confirmed, runtime reproduction NOT VERIFIED. No lock-order correction is authorized yet.
No Engine source, CloneStore, Clone IDs/reservations, sessions, accounts, credentials, tokens, cookies, app-private data, APK state or main branch changed. PR #4 remains intended OPEN + DRAFT + UNMERGED with base main.


### Stage 8.51 specification — Package-manager lock-order source contract and deterministic deadlock fixture — 2026-12-01

#### Purpose and scope
Convert the source-confirmed `mPackages -> mInstallLock` / `mInstallLock -> mPackages` inversion recorded in section 32 into a read-only, fail-closed source contract and a deterministic, bounded concurrency fixture. This stage is diagnostic only; it must not alter pinned Engine behavior or propose a lock correction.

#### Required source contract
- Verify the exact pinned Engine revision before inspecting source.
- Extract the exact `BPackageManagerService.deleteUser`, `uninstallPackageAsUser`, and `installPackageAsUser` method bodies with a signature-anchored, brace-balanced parser that ignores comments and string/character literals.
- Assert the reviewed nesting/order: `deleteUser` enters/holds `mPackages` before calling `uninstallPackageAsUser`; the uninstall path acquires `mInstallLock` and then `mPackages`; the install path acquires `mInstallLock` before the package-state path.
- Fail closed on signature drift, ambiguous/multiple method matches, missing lock/call tokens, altered nesting, parser uncertainty, or unexpected synchronization constructs. Do not treat lexical presence alone as proof of runtime lock ownership.
- Audit source text only; never rewrite or normalize the pinned Engine files.

#### Deterministic fixture contract
- Use isolated in-memory test doubles representing the two monitors and the reviewed call sequence; do not instantiate Android services or touch CloneStore/Engine data.
- Use two worker threads, explicit latches/barriers and bounded waits. Thread A models deleteUser holding the package monitor before requesting the install monitor; Thread B models uninstall/install holding the install monitor before requesting the package monitor.
- Assert both threads reach the opposing wait points within a bounded deadline, then release the fixture safely in `finally` so the test process cannot hang.
- Include negative cases proving no false deadlock classification when the lock order is consistent, a nested call is absent, or a required synchronization point is not reached.
- The fixture demonstrates the lock-order cycle under the modeled schedule only; it is not a full Android runtime reproduction and must be labelled accordingly.

#### Acceptance gates
- Add a dedicated source-contract script and isolated fixture test; wire both into the source/contract CI stage.
- Run the new fixture and source-contract tests locally or in CI on the exact PR head; record exact command, commit SHA and result.
- Complete a broader acquisition/callback/re-entry inventory for `mInstallLock`, `mPackages`, `mProcessLock`, `mPidsSelfLocked`, and `mProcessMap` before any corrective patch.
- No lock-order correction, Engine lifecycle patch, retry, cleanup, process kill, package mutation or Clone data operation is authorized by this stage. Any correction requires a separate reviewed design and separate acceptance criteria.

#### Safety boundary
No Engine source, generated code, CloneStore namespace/records, Clone IDs or reservations, sessions, accounts, credentials, tokens, cookies, app-private data, APK state or `main` branch may be modified. PR #4 remains OPEN + DRAFT + UNMERGED with base `main`.


### Stage 8.51 implementation record — read-only Package Manager lock-order audit and bounded model fixture

- Re-read the immutable upstream file `Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageManagerService.java` at Engine pin `89b59836c66f173756a4ae258cf379a957649820`.
- Confirmed `deleteUser` holds `mPackages` while invoking `uninstallPackageAsUser`; that method enters `mInstallLock` and then `mPackages`. Confirmed `installPackageAsUser` enters `mInstallLock` before calling `installPackageAsUserLocked`, whose body enters `mPackages`.
- Added read-only `audit_package_manager_lock_order(workspace)` to `scripts/prepare_workspace.py`, invoked immediately after the immutable Engine pin verification and the Stage 8.50 caller audit. The audit extracts exact method/block bodies and fails closed on missing/duplicate signatures or lock/call nesting drift.
- Added `scripts/test_stage_8_51_package_manager_lock_order.py`: positive read-only source fixture, negative nested-call and lock-block drift fixtures, a two-thread opposing-lock-order model with bounded acquisitions, and a consistent-order negative model. All fixture threads use bounded waits and cleanup; no Android service or Clone data is used.
- Added the Stage 8.51 test to `.github/workflows/build-and-audit.yml`.
- GitHub readback of the updated implementation, test and workflow is required before execution evidence is recorded. Tests have NOT yet been executed; no CI pass, Android runtime deadlock reproduction, or lock-order correction is claimed.
- This is a source contract plus a synthetic scheduling model, not proof of an actual Android runtime deadlock. Full cross-service lock/callback/re-entry inventory remains open.
- No pinned Engine source, generated code, CloneStore, Clone IDs/reservations, sessions, accounts, credentials, tokens, cookies, app-private data, APK state or `main` branch was modified. PR #4 remains OPEN + DRAFT + UNMERGED with base `main`.


## 33. Process-manager lock ownership and callback boundary — source findings — 2026-12-01

Pinned source: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`.

### Confirmed source observations
- `startProcessLocked` obtains package application information before entering `mProcessLock`; the inspected `getApplicationInfo` call releases its `mPackages` monitor before the process lock is acquired. Inside `mProcessLock`, it calls `getAppId`, whose inspected implementation reads the package map without synchronizing on `mPackages`.
- `findProcessRecord` and `getPackageProcessAsUser` synchronize on `mProcessMap`, then call `getAppId`; the inspected `getAppId` does not acquire `mPackages` or `mProcessLock`. This is not a demonstrated reverse lock acquisition, but it is an unsynchronized package-map read.
- `killAllByPackageName` explicitly nests `mPidsSelfLocked` inside `mProcessLock`; `findProcessByPid` synchronizes on `mPidsSelfLocked` alone. By contrast, `startProcessLocked` (add and failed-init remove), `onProcessDie` (remove), and `killPackageAsUser` (remove) mutate the list while holding `mProcessLock` but without entering `mPidsSelfLocked`. The mismatch is source-confirmed; concrete race outcomes remain unverified.
- The VeyraVault Stage 8.48 workspace transform adds explicit `mProcessMap` synchronization to selected mutation/cleanup paths. That does not automatically establish a consistent ownership rule for `mPidsSelfLocked`.
- `onProcessDie` calls `BNotificationManagerService.deletePackageNotification` while holding `mProcessLock`. The notification method invokes Android NotificationManager operations and updates notification-record state. A lock inversion or callback cycle through the platform manager has not been demonstrated; this remains an external-call-under-lock review item.
- `Settings.updatePackageLP` calls `killAllByPackageName` while reached under `Settings.scanPackage`'s `mPackages` monitor, giving a second observed `mPackages -> mProcessLock` path. The earlier `deleteUser -> uninstallPackageAsUser` path remains the confirmed `mPackages -> mInstallLock` candidate.

### Required next investigation
1. Inventory every read/write of `mPidsSelfLocked` and classify the actual monitor held at each access, including workspace-transformed source.
2. Build deterministic synthetic race fixtures for concurrent add/remove/find-by-PID operations; do not use live process records or Clone data.
3. Review all calls made while holding `mProcessLock`, especially Binder, notification/platform-manager and process-kill operations, for callbacks/re-entry and lock acquisition.
4. Reconcile `mProcessLock`, `mPidsSelfLocked`, and `mProcessMap` into one documented lock ownership/order model before proposing any code correction.
5. Keep `mPackages` / `mInstallLock` correction separate; no lock change is authorized by these source observations.

Status: SOURCE_REVIEWED; synchronization mismatch and external-call boundary identified, runtime race/deadlock NOT VERIFIED. No production lock or lifecycle changes authorized.


## 34. Stage 8.52 — exact PID-list and process-map monitor inventory — 2026-12-01

Pinned upstream: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`. This section distinguishes pinned source from VeyraVault's ephemeral prepared-workspace transforms.

### `mPidsSelfLocked` inventory in pinned source
| Method / operation | Monitor context in pinned source | Finding |
|---|---|---|
| `startProcessLocked`: `add(app)` | `mProcessLock`, not `mPidsSelfLocked` | list write without the monitor used by PID lookup |
| `startProcessLocked`: failed-init `remove(app)` | `mProcessLock`, not `mPidsSelfLocked` | same mismatch |
| `onProcessDie`: `remove(record)` | `mProcessLock`, not `mPidsSelfLocked` | same mismatch |
| `killAllByPackageName`: copy / iterate / clear / addAll | nested `mProcessLock -> mPidsSelfLocked` | explicit dual-lock path |
| `killPackageAsUser`: `remove(value)` | `mProcessLock`, not `mPidsSelfLocked` | same mismatch |
| `findProcessByPid`: iteration | `mPidsSelfLocked` only | reader synchronizes on list monitor |

### Lock ordering and callouts
- No inspected path was found that holds `mPidsSelfLocked` and then acquires `mProcessLock`; this is limited to the reviewed methods, not a whole-program proof.
- `startProcessLocked` holds `mProcessLock` while invoking `initAppProcessL`. That calls `ProviderCall.callSafely` and later `IBActivityThread.getActivityThread()` over Binder, registers a DeathRecipient, and calls `createProc`. These are blocking/external or callback-capable boundaries under the process monitor and require a separate re-entry/deadlock analysis.
- `onProcessDie` holds `mProcessLock` while calling `record.kill()`, `removeProc(record)`, and `BNotificationManagerService.deletePackageNotification`. `ProcessRecord.kill()` calls `android.os.Process.killProcess`; notification cleanup calls the platform NotificationManager. A callback cycle has not been demonstrated.
- In pinned source, `mProcessMap` is read/written under different synchronization regimes: `startProcessLocked` enters `mProcessLock` and then `mProcessMap`; `findProcessRecord` and `getPackageProcessAsUser` synchronize on `mProcessMap`; `onProcessDie`, `killAllByPackageName`, and `killPackageAsUser` mutate/read the map under `mProcessLock` without consistently taking `mProcessMap`.
- The VeyraVault ephemeral transform `harden_worker_process_map_cleanup` changes the death and bulk-cleanup paths to call `removeProcessRecordFromMapLocked`, which takes `mProcessMap` while callers hold `mProcessLock`, and uses composite virtual UID plus record-identity checking. This improves those selected cleanup paths only; it does not by itself resolve every `mProcessMap` access, nor the `mPidsSelfLocked` mismatch above.
- `Settings.scanPackage` holds `mPackages` while `updatePackageLP` may call `killAllByPackageName`, so the observed order is `mPackages -> mProcessLock -> mPidsSelfLocked`. No reverse chain was established in this bounded review.

### Stage 8.52 conclusion and guardrails
- Confirmed: several PID-list mutations do not use the list monitor used by PID lookup; one bulk path does use nested `mProcessLock -> mPidsSelfLocked`.
- Confirmed: Binder/provider calls and platform cleanup calls occur under `mProcessLock` in inspected process lifecycle paths.
- Not confirmed: an actual deadlock, data corruption, callback re-entry cycle, or deterministic race manifestation on Android.
- No production lock changes are authorized by this source review. Before a correction, define a single lock ownership/order rule and assess whether moving Binder/provider/process-kill/NotificationManager calls outside locks changes lifecycle atomicity.
- Next: add a fail-closed read-only source audit over every exact list mutator and the prepared-workspace transform; add bounded synthetic tests for concurrent add/remove/find; then review all `mProcessLock` callouts and process-map accessors.

Status: SOURCE_REVIEWED; no production code changed; runtime behavior NOT VERIFIED.


### Stage 8.52 implementation record — PID-list source inventory guard

- Corrected the earlier section 33 wording: pinned `killAllByPackageName` does explicitly nest `mPidsSelfLocked` inside `mProcessLock`; the unsynchronized list writes are specifically in `startProcessLocked` add/failed-init remove, `onProcessDie` remove, and `killPackageAsUser` remove. `findProcessByPid` synchronizes on the list monitor.
- Added `audit_process_manager_pid_list_lock_ownership(workspace)` to `scripts/prepare_workspace.py`, invoked after the ephemeral Stage 8.48 process-map cleanup transform. It extracts the five exact methods, verifies the observed lock contexts, and counts every direct list mutator to fail closed on new/unreviewed write sites.
- Added `scripts/test_stage_8_52_process_manager_pid_lock_audit.py` with six positive/negative source fixtures: read-only pass, moved mutation, missing nested list monitor, missing reader monitor, unexpected new writer, and signature drift.
- Added the test to `.github/workflows/build-and-audit.yml`.
- Re-read the modified preparation script, test file and workflow from GitHub; verified the audit invocation, six test cases and CI step are present. This is GitHub source readback only.
- Tests have NOT been executed. No runtime race, deadlock, data-corruption result or lock correction is claimed.
- The audit deliberately records the current mismatched monitor contexts; it does not certify them as safe and does not change pinned Engine behavior. A separate lock-ownership design and lifecycle/callback review are still required before correction.
- No pinned Engine source, generated code, CloneStore, Clone IDs/reservations, sessions, accounts, credentials, tokens, cookies, app-private data, APK state or `main` branch was modified. PR #4 remains OPEN + DRAFT + UNMERGED with base `main`.


#### Stage 8.52 follow-up — indirect lock acquisition and callout boundary
- Additional call-chain inspection found `startProcessLocked` calls `getBUidByPidOrPackageName(callingPid, packageName)` while inside `mProcessLock`; that helper calls `findProcessByPid(pid)`, which enters `mPidsSelfLocked`. Therefore the reviewed lock graph includes an indirect `mProcessLock -> mPidsSelfLocked` edge in addition to the direct nested edge in `killAllByPackageName`.
- The Stage 8.52 source audit and fixture were extended to require this exact helper chain under the extracted `mProcessLock` block.
- `createProc` and `removeProc` are filesystem operations against the virtual proc directory; `ProcessRecord.kill` invokes `Process.killProcess`. These are external side-effect boundaries under `mProcessLock`, but no callback cycle is inferred from source alone.
- `BPackageManagerService.uninstallPackageAsUser` and `uninstallPackage` hold `mInstallLock -> mPackages` while invoking Process Manager kill methods; `Settings.scanPackage` can hold `mPackages` while invoking bulk kill. The broader graph therefore includes `mInstallLock -> mPackages -> mProcessLock -> mPidsSelfLocked` and `mPackages -> mProcessLock -> mPidsSelfLocked` in reviewed paths. These are acquisition paths, not proof of deadlock absent a reverse edge or runtime schedule.
- `killPackageAsUser` accesses `mProcessMap` under `mProcessLock` without the map monitor, while lookup APIs synchronize on `mProcessMap`. The Stage 8.48 transform synchronizes selected death/bulk cleanup paths only; this remaining accessor requires separate design review.

Status: SOURCE_REVIEWED; indirect lock edge confirmed, runtime deadlock/race NOT VERIFIED.


## 35. Stage 8.53 — complete Process Manager call-site, map-access and callback-boundary inventory — 2026-12-01

Pinned upstream remains `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`. This stage is READ-ONLY source analysis and fail-closed source-contract instrumentation only. It must not alter Engine production behavior.

### Scope
1. Enumerate every direct `mProcessMap` read/write/iteration site in the pinned `BProcessManagerService`, including all methods not covered by Stage 8.52; classify the enclosing monitor and call path.
2. Enumerate all callers across the pinned Bcore Java source tree of `killPackageAsUser`, `killAllByPackageName`, `findProcessByPid`, `findProcessRecord`, and `getPackageProcessAsUser`. Record caller method, lock context, and whether the call crosses Binder/platform/provider/filesystem/process-kill boundaries.
3. Inspect `restartAppProcess` and indirect PID lookup paths, including calls to `findProcessByPid` while `mProcessLock` is held.
4. Review all calls made while holding `mProcessLock`, including ProviderCall, Binder transactions and DeathRecipient registration/callback, process kill, NotificationManager, ActivityManager, and virtual proc filesystem operations. Distinguish an external/callback-capable boundary from a demonstrated re-entry or deadlock; do not infer a cycle without a reverse path.
5. Search for reverse acquisition edges involving `mProcessMap`, `mPidsSelfLocked`, `mProcessLock`, `mPackages`, and `mInstallLock` across the bounded source tree. State the exact search boundary and unresolved dynamic/Binder edges.

### Acceptance criteria
- A read-only report identifies each direct map/list access and the exact synchronization context; newly added/unrecognized accesses fail closed.
- Call-site inventory includes method signature and source path for every discovered caller, with explicit counts and no silent truncation.
- External-call inventory distinguishes synchronous Binder/provider calls, callback registration, platform service calls, process termination and filesystem effects.
- Lock graph records only source-proven acquisition edges and does not claim global deadlock freedom or runtime safety.
- Fixture tests cover positive inventory, unexpected new map access/caller, signature drift, changed monitor context, and byte-for-byte non-mutation.
- The audit is wired into the pinned-source preparation workflow and reads the immutable pinned source, not a mutable upstream branch.
- No production lock, lifecycle, callback, process-map, PID-list, package-manager, account/session, or persistence changes are made in this stage.

### Safety and delivery
No Engine source patch, CloneStore/session/account/token/cookie/app-data mutation, ID/reservation change, Room/schema migration, APK signing/state change, or `main` modification. Do not execute live clone/process operations. A synthetic source fixture is not Android runtime proof. Keep PR #4 OPEN + DRAFT + UNMERGED, base `main`.

Status at specification: SPECIFIED / IN PROGRESS; no production behavior changed.


### Stage 8.53 partial source findings — exact pinned revision

- Direct `mProcessMap` access sites in the pinned Process Manager are confined to six methods: `startProcessLocked` (lookup and insertion), `onProcessDie` (lookup/removal), `findProcessRecord` (lookup), `killAllByPackageName` (removal), `killPackageAsUser` (lookup/removal), and `getPackageProcessAsUser` (lookup/copy). Synchronization differs: start enters `mProcessLock` and takes `mProcessMap` only for insertion; death/bulk/package-kill map operations are under `mProcessLock` without consistently taking `mProcessMap`; the two lookup methods synchronize on `mProcessMap`.
- `restartAppProcess` also holds `mProcessLock` while calling `findProcessByPid`, creating a second direct caller path into `mPidsSelfLocked`; it can then call `startProcessLocked` while still in the reentrant process monitor.
- Search located `findProcessByPid` call paths in Process Manager, Activity Manager, Package Manager, Notification Manager and Account Manager; `findProcessRecord` callers in Job Manager, ActiveServices and Activity Manager; and `getPackageProcessAsUser` caller in Activity Manager. These call sites still require exact enclosing-method/lock review before declaring the inventory complete.
- `killPackageAsUser` is called from Package Manager uninstall/clear/stop/install flows; `killAllByPackageName` is called from Settings package scan/load/error paths and Package Manager uninstall. Existing source confirms Package Manager paths can hold `mInstallLock` and/or `mPackages` when entering Process Manager; Settings package scan can hold `mPackages` when entering bulk kill.
- `BPackageManagerService.getPackagesForUid` holds `mPackages` while calling `findProcessByPid`, adding a source-proven `mPackages -> mPidsSelfLocked` edge. This is not, by itself, a demonstrated reverse edge or deadlock.
- The current findings are bounded to the immutable pinned Java sources searched and inspected. No dynamic Binder callback cycle, actual deadlock, data race manifestation, or Android runtime failure has been demonstrated.

Status: PARTIAL SOURCE REVIEW ONLY; Stage 8.53 remains IN PROGRESS. No production code changed.


### Stage 8.53 second-pass caller and external-boundary findings

Pinned source caller review (all paths below are under `Bcore/src/main/java/top/niunaijun/blackbox/core/system/`):

- `BJobManagerService.schedule`: calls `findProcessRecord` after package service resolution and without a visible local monitor in the method body; if absent, calls `startProcessLocked`. No enclosing Process Manager lock is acquired by this caller.
- `ActiveServices.peekService`: calls `findProcessRecord` while its Activity Manager entry point `BActivityManagerService.peekService` holds the per-user `userSpace.mActiveServices` monitor. This is a separate monitor-to-`mProcessMap` acquisition path. `ActiveServices.getRunningServiceInfo` also calls `findProcessRecord`, but its visible Activity Manager caller does not wrap that call in the same monitor.
- `BActivityManagerService.sendBroadcast`, `scheduleBroadcastReceiver`, `onActivityCreated`, `onActivityResumed`, `onActivityDestroyed`, `onFinishActivity`, `getRunningAppProcesses`, and `acquireContentProviderClient` use Process Manager lookup/start APIs without a visible `mProcessLock` acquisition in those caller method bodies. The activity lifecycle methods subsequently enter per-user stack monitors; broadcast/provider paths call into client Binder interfaces after lookup/start.
- `BPackageManagerService.getPackagesForUid` holds `mPackages` while invoking `findProcessByPid`. This is a confirmed `mPackages -> mPidsSelfLocked` acquisition path.
- `BPackageManagerService.uninstallPackageAsUser` holds `mInstallLock -> mPackages` while invoking `killPackageAsUser`; `uninstallPackage` holds both while invoking `killAllByPackageName`. `installPackageAsUserLocked` is entered under `mInstallLock` and calls `killPackageAsUser`; `clearPackage` and `stopPackage` invoke `killPackageAsUser` without a visible local monitor in their method bodies.
- `Settings.scanPackage` holds `mPackages` while calling `updatePackageLP`; that method calls `killAllByPackageName` in both system-package replacement and error cleanup paths. This confirms `mPackages -> mProcessLock -> mPidsSelfLocked` for the bulk path. The Settings load path also performs package file read/write/delete and Package Manager calls while this monitor is held.
- `BNotificationManagerService` obtains process identity via `findProcessByPid` in notification Binder methods, then calls the platform NotificationManager outside any Process Manager monitor acquired by those caller methods. Separately, Process Manager `onProcessDie` invokes `deletePackageNotification` while holding `mProcessLock`; the downstream implementation calls platform NotificationManager cancellation and mutates notification-record collections. This is an external platform-service boundary under the process lock; no callback cycle is proven by this source inspection.
- `BAccountManagerService.getCallingPackageName` calls `findProcessByPid` before the account operation takes the user-account lock in the reviewed methods. The account manager also registers/unregisters response Binder DeathRecipients in its session lifecycle; these are not shown to be under `mProcessLock` in the reviewed call path.
- `ActiveServices` and `BAccountManagerService` contain Binder DeathRecipient registration/unregistration. The Process Manager's own `attachClientL` registers a client Binder DeathRecipient while `startProcessLocked` holds `mProcessLock`; the death callback re-enters `onProcessDie`, which synchronizes on the same Java monitor. Java intrinsic monitors are reentrant for same-thread acquisition, but Binder death callback delivery may occur on a different Binder thread; no deterministic timing/race proof is supplied here.
- Under `mProcessLock`, `startProcessLocked` calls ActivityManager process enumeration, a ProviderCall transaction, Binder liveness/DeathRecipient operations, a synchronous `getActivityThread` Binder call, and virtual proc-directory creation. `onProcessDie` calls process termination, virtual proc-directory deletion and notification cleanup. These are potentially blocking or external boundaries; the review has not proven a reverse acquisition path or a deadlock.

Search-boundary note: GitHub code search surfaced the complete set of indexed references for the queried exact method/field names in the repository at the time of search, and the relevant pinned Java source files were fetched at the immutable commit above. The full repository-wide pinned tree has not yet been exhaustively downloaded and parsed; therefore the caller inventory remains bounded and is not certified exhaustive. No dynamic Binder callback graph, platform-service re-entry cycle, or runtime deadlock has been demonstrated.

Status: expanded source review; complete pinned-tree enumeration and automated fail-closed audit remain open. No production Engine changes.


### Stage 8.53.1 — deterministic audit implementation contract (2026-12-01)

The implementation audit must run against the prepared, immutable Engine workspace after the existing Worker process-map composite-key hardening and all other source-preparation transforms. It must not infer completeness from a hosted code-search index.

- Recursively enumerate every `.java` file below `Bcore/src/main/java`, read all files as UTF-8, and fail closed on missing roots, unreadable files, duplicate/missing required sources, or changed signatures.
- The complete direct `mProcessMap` and `mPidsSelfLocked` reference inventory must be attributed to `BProcessManagerService.java`; any new Java file or other owner containing either field is a hard failure.
- On the prepared Worker source, guard the composite-key helper, identity comparison before removal, map-monitor blocks, and the expected direct map operation inventory (`get=5`, `put=1`, `remove=2`). The expected textual `mProcessMap` reference count is 14 after the currently specified transform; a count or method-layout change requires review.
- Preserve the existing PID-list writer/read-monitor checks and additionally guard the internal indirect lookup paths (`restartAppProcess`, `getBUidByPidOrPackageName`, and `getUserIdByCallingPid`).
- Verify the repository-wide API reference inventory, including the method-definition occurrences in the Process Manager: `killPackageAsUser` (Process Manager 1; Package Manager 4), `killAllByPackageName` (Process Manager 1; Package Manager 1; Settings 2), `findProcessByPid` (Process Manager 4; Package Manager 1; Activity Manager 4; Notification Manager 7; Account Manager 1), `findProcessRecord` (Process Manager 1; Activity Manager 2; Job Manager 1; ActiveServices 2), and `getPackageProcessAsUser` (Process Manager 1; Activity Manager 1). The scan covers the entire Java tree, not only this allowlisted file set.
- Pin the caller methods and their source-visible monitor context: Package Manager install/uninstall/clear/stop and UID lookup; Settings scan/update; Activity Manager broadcast, lifecycle, service and running-process paths; Job Manager scheduling; ActiveServices lookups; Notification Manager Binder entry points; and Account Manager calling-package resolution.
- Recheck external/blocking boundaries reached while `mProcessLock` is held, including ActivityManager process enumeration, ProviderCall, Binder liveness/DeathRecipient/getActivityThread, process termination, virtual proc-directory work and notification cleanup. Any unreviewed call or context drift fails closed.
- Add isolated fixtures for read-only success, exact caller inventory, a new/moved caller, method-signature drift, a changed monitor context and an unexpected external/Binder boundary under the process lock. Every successful fixture must prove byte-for-byte source non-mutation.
- Report source inventory and source-proven lock edges only. The audit is not proof of Android runtime deadlock freedom, Binder callback ordering, race absence or physical-device correctness. No production Engine lock changes are authorized by this stage.


### Stage 8.53.2 — implementation evidence and current boundaries (2026-12-01)

- The pinned Engine recursive tree was fetched with `truncated=false`: 1,021 entries total, including 501 Java files under `Bcore/src/main/java`. The pinned repository `main` ref resolved to the same immutable commit `89b59836c66f173756a4ae258cf379a957649820`.
- GitHub indexed-code search and method-level reads identified the eight expected Java source files and expected API token counts listed in section 35.1. This is not yet a certified full-content scan; the newly implemented recursive audit is intended to enforce that inventory when executed in CI.
- The prepared-source audit is implemented as `audit_process_manager_call_graph(workspace)` in `scripts/prepare_workspace.py`. It recursively scans every prepared Bcore Java file after all source transformations, including remote log-upload disabling; it checks exclusive map/PID-list ownership, map operation inventory, exact API call counts, required method signatures, source-visible monitor contexts, and expected external/Binder/process boundaries.
- The fixture file is `scripts/test_stage_8_53_process_manager_call_graph_audit.py`; it defines six positive/negative source fixtures including byte-for-byte non-mutation.
- CI wiring was added after the Stage 8.52 source test in `.github/workflows/build-and-audit.yml`.
- Implementation is present in the feature branch but is not yet verified by an executed test run. No Android build, instrumentation, runtime concurrency result, or physical-device outcome is claimed.
- This remains a read-only audit of prepared Engine sources. It does not alter production Process Manager locking or establish global deadlock freedom.


### Stage 8.53.3 — Package Manager app-ID lookup boundary (2026-12-01)

A second-pass immutable-source inspection found that `BPackageManagerService.getAppId(String packageName)` directly reads `mPackages.get(packageName)` and returns the stored appId without acquiring `synchronized (mPackages)`. The pinned `BProcessManagerService` invokes this API seven times:
- twice in `startProcessLocked` (once before and once inside `mProcessLock`);
- once in `findProcessRecord` while holding `mProcessMap`;
- once in `killAllByPackageName` while holding `mProcessLock -> mPidsSelfLocked`;
- once in `killPackageAsUser` while holding `mProcessLock`;
- once in `getPackageProcessAsUser` while holding `mProcessMap`;
- once in the fallback path of `getBUidByPidOrPackageName`.

Acceptance criteria:
- The Stage 8.53 audit must extract the exact `getAppId` method and fail closed if its signature/body changes or it starts acquiring `mPackages` without a separately reviewed lock-order update.
- The seven Process Manager call sites must remain an exact inventory, with the lock-context distribution above checked independently.
- Record this as a lock-free map-read boundary, not as a proven race or deadlock. No concurrent mutation failure has been demonstrated. The audit must not add a production lock or alter the Engine behavior.
- Add an isolated negative fixture proving that adding `synchronized (mPackages)` to `getAppId` is caught, while retaining byte-for-byte non-mutation checks.


### Stage 8.53.3 implementation evidence

- The recursive source audit now extracts the exact pinned `BPackageManagerService.getAppId(String packageName)` method, verifies the direct `mPackages.get(packageName)` body and fails closed if a `synchronized (mPackages)` block appears.
- It checks exactly seven Process Manager calls and checks their distribution across the two `startProcessLocked` regions, `findProcessRecord`, `killAllByPackageName`, `killPackageAsUser`, `getPackageProcessAsUser` and the `getBUidByPidOrPackageName` fallback.
- The Stage 8.53 test script now has a seventh negative fixture for an added `mPackages` monitor in `getAppId`. The existing Workflow test invocation automatically covers this additional case.
- This remains source-level contract coverage only; the lock-free map read is a concurrency boundary to review, not proof of an observed data race. No Engine production lock change was made, and test execution remains pending.


### Stage 8.53.4 — transitive process-kill / PID / filesystem / notification boundary inventory (2026-12-01)

The direct Process Manager lock bodies invoke helper methods whose behavior contains additional process, Binder, ActivityManager, filesystem or platform-notification boundaries. The fail-closed audit must explicitly inspect:
- `BProcessManagerService.getPid(Context, String)`: ActivityManager `getRunningAppProcesses()`, called from `startProcessLocked` while `mProcessLock` is held.
- `BProcessManagerService.createProc(ProcessRecord)` and `removeProc(ProcessRecord)`: virtual proc-directory write/delete paths reached from `initAppProcessL` and `onProcessDie` under `mProcessLock`.
- `ProcessRecord.kill()`: platform `Process.killProcess(pid)`, reached from `onProcessDie`, `killAllByPackageName` and `killPackageAsUser` while Process Manager monitors are held.
- `BNotificationManagerService.deletePackageNotification(String, int)`: platform NotificationManager channel/group deletion and notification cancellation, plus notification-record removal, called by `onProcessDie` under `mProcessLock`.

Acceptance criteria:
- Extract and pin all four exact helper/method signatures and the source fragments proving the transitive boundary calls.
- Guard the kill invocation in all three Process Manager methods, not only the death callback.
- Fail closed if these helper bodies or the relevant calls change; do not infer runtime callback or platform-service re-entry behavior from source alone.
- Keep this read-only. No production Engine lock modifications.


### Stage 8.53.4 implementation evidence

- The audit now extracts and verifies `BProcessManagerService.getPid`, `createProc`, `removeProc`, `ProcessRecord.kill` and `BNotificationManagerService.deletePackageNotification`.
- It verifies ActivityManager PID enumeration, virtual proc-directory writes/deletes, `android.os.Process.killProcess(pid)`, platform notification channel/group deletion and cancellation.
- The Process Manager's four existing `.kill()` call sites are counted and guarded; their method-level locations are checked in startup/death/bulk/per-user kill paths.
- The Stage 8.53 fixture now includes the ProcessRecord and notification-cleanup source files. Two additional negative fixtures guard unexpected extra kill calls and ProcessRecord.kill signature drift.
- The fixture script now defines nine cases. Existing Workflow wiring remains in place and invokes the expanded script. Execution is still pending.
