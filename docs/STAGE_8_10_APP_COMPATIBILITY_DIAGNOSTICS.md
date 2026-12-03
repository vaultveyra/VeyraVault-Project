# Stage 8.10 — Per-app compatibility diagnostics (initial source audit)

**Status: partial — static source audit, fail-closed launch correction, a read-only per-Clone report and bounded local lifecycle tracing are implemented. Physical app reproduction is still outstanding.**

## Scope

The outstanding user-reported failures concern Chrome, Instagram and Soroush running in virtual Spaces. The prior acceptance audit records those observations but does not contain per-app install traces, clone-process startup traces or redacted exception reports. No root cause is assigned to any of the three apps by this commit.

The pinned engine revision inspected here is `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`, the exact revision resolved by `scripts/prepare_workspace.py`.

## Findings confirmed from source

1. **The existing Compatibility report is host-only.** It reads the host Android API, supported ABI list, host native-library directory, host WebView provider, declared host permissions and whether the Engine singleton can be resolved. It explicitly does not certify the runtime of a virtualized package. These host facts cannot by themselves explain a Chrome, Instagram or Soroush failure inside a Clone.
2. **An unknown Engine install query was previously treated as absence during launch.** `queryInstalledAsUser` returns `null` when reflection, binder/service access or result decoding fails. The old boolean helper converted that into `false`; `launchCloneDetailed` then attempted installation. This conflated “Engine confirms absent” with “Engine could not determine state”.
3. **Install source handling is base-APK-only in the pinned Engine path.** `BlackBoxCore.installPackageAsUser(String, int)` obtains `PackageInfo.applicationInfo.sourceDir` and passes that single path to `BPackageManagerService`. The inspected install parser, ABI check and `CopyExecutor` then operate on that APK file. This path does not pass `splitSourceDirs` to the installer. If a host-installed app depends on split APKs, the virtual installation may therefore be incomplete. This is a conditional compatibility risk, not proof that any named app on the user's device is split-installed or that this explains its failure.
4. **The pinned Engine ABI check is architecture-limited.** `AbiUtils` accepts arm64 only when an `arm64-v8a` library entry is present and 32-bit only for `armeabi` / `armeabi-v7a`; it does not recognize x86/x86_64 ABI directories. APKs without native libraries pass this particular check. Actual compatibility also depends on the host/runtime architecture and packaged libraries.
5. **A successful launch return is not proof that the target stayed alive.** `BlackBoxCore.launchApk` resolves a launch Activity, calls `startActivity`, and returns true. That confirms the Engine accepted the launch request; it does not prove the target Application completed startup or remained visible.
6. **Some adjacent signals require explicit unknown states.** The previous GMS convenience wrapper returned false both when GMS was absent and when its reflection call failed. Stage 8.10 now adds a tri-state read-only diagnostic query so those cases are not conflated. The pinned Engine also has an Android R+ all-files-access warning path; neither signal alone establishes a target-app failure cause.

## Changes in this increment

- `Engine.launchCloneDetailed` now uses the tri-state `getCloneInstallState` result. It installs only when the Engine explicitly returns `ABSENT` and fails closed with `ENGINE_INSTALL_STATE_UNKNOWN` for an indeterminate query.
- Added a tri-state read-only GMS query (`INSTALLED`, `ABSENT`, `UNKNOWN`) so a reflection failure is no longer displayed as proof that GMS is absent. The existing boolean helper remains as a backward-compatible convenience method.
- Added a per-Clone snapshot to `CompatibilityManager`. It records host-source package version (not virtual Clone version readback), base/split APK counts, base-versus-split native ABI directories read from APK ZIP metadata, Engine install state, GMS state for the selected virtual user, host ABI/bitness, WebView provider and host all-files-access state.
- Added `AppCompatibilityDiagnosticsActivity`: it reads the existing Clone registry through `AsyncCloneRepository.loadClones`, allows selecting a Clone, builds the report on a worker thread, and shares only the bounded text report with Android's share sheet.
- The report deliberately omits Clone user IDs, coordinates, denied-permission sets, credentials, messages, photos, app-private files and session data. It does not launch, install, uninstall, clear or change settings for a target app.
- Added a test contract for read-only report scope, tri-state GMS, manifest registration and sharing; CI executes it.
- Added `CloneRuntimeTrace`, a bounded Logcat-only trace for Engine launch request/result, hook preparation, per-host-process lifecycle-callback registration success/failure, virtual-process entry, and target `Application.onCreate` begin/complete. Package/process/outcome fields are sanitized and truncated; no file, preference, network, account, or session data is accessed.
- Lifecycle callback registration markers include the VeyraVault host process name when Android can resolve it. This distinguishes registration in the default UI process from registration in a separate virtual host process; a success marker from one process is not evidence that another process registered the callback.
- The pinned Engine calls `beforeCreateApplication` before `makeApplication`, then calls `beforeApplicationOnCreate`, the target `Application.onCreate`, and `afterApplicationOnCreate` in that order. The local tag `VeyraCloneRuntime` can be filtered with `adb logcat -v threadtime -s VeyraCloneRuntime:I`; the diagnostic screen does not collect or share Logcat.
- An Engine launch-accepted marker means only that `launchApk` returned true. An `onCreate` complete marker means only that target `Application.onCreate` returned; it does not prove the first Activity was rendered or that the app remained alive.
- Added a static trace contract and CI wiring to protect the allowlisted events and read-only boundary.
- `scripts/test_engine_contract.py` continues to assert fail-closed launch behavior and the hook/launch/active-marker ordering.
- `scripts/test_stage_8_10_compatibility_diagnostics.py` continues to preserve the source-audit findings and host-only scope boundary.

## Acceptance boundary / next evidence required

This is a source-level correction and read-only per-Clone report, not a physical-device reproduction. The report can be exported through Android's share sheet, but it does not capture the target process's actual startup or crash outcome. It does not establish the actual failure mode of Chrome, Instagram or Soroush.

A complete per-app diagnosis still needs a device-side run for each affected Clone. Use the filtered `VeyraCloneRuntime` tag, plus the selected Clone's read-only snapshot, to compare Engine launch acceptance with virtual-process entry and target Application lifecycle markers. Record only the minimum redacted technical fields required. Do not capture account credentials, messages, media, authentication tokens, precise location, raw unrestricted logcat, or third-party private data. Do not clear logs, reinstall, reset, or modify existing Clone data as a diagnostic shortcut.

Interpret the milestones conservatively:
- `ENGINE_LIFECYCLE_CALLBACK_REGISTERED`: callback registration completed in the named VeyraVault host process. A marker from the default UI process does not confirm registration in a separate virtual host process.
- `ENGINE_LIFECYCLE_CALLBACK_REGISTRATION_FAILED`: registration did not complete in that process; the sanitized outcome indicates the failure category without logging an exception message.
- `ENGINE_LAUNCH_ACCEPTED`: Engine's `launchApk` call returned true; target startup is not yet confirmed.
- `VIRTUAL_PROCESS_BEFORE_APP_CREATE`: the pinned Engine invoked the callback before constructing the target Application.
- `TARGET_APPLICATION_ONCREATE_BEGIN`: the Engine reached the callback immediately before target `Application.onCreate`.
- `TARGET_APPLICATION_ONCREATE_COMPLETE`: target `Application.onCreate` returned to the Engine. This does not prove an Activity rendered or that the process remained alive.
- `PROFILE_APPLY_RETURNED`: strict profile resolution completed and `ProfileRuntimeApplier.apply()` returned without throwing. The current applier does not perform a separate platform readback, so this marker is not proof that the target app observed the selected Locale/TimeZone values.

The trace is emitted only to local Android Logcat and is not stored in CloneStore/SharedPreferences, exported by the diagnostics screen, or uploaded. A missing later marker narrows the stage to investigate but is not, by itself, a definitive crash diagnosis; process death, callback-registration problems, and log-buffer rotation must also be considered.

No split-APK installer patch is attempted here: the pinned Engine currently accepts a single APK path, and a correct split-aware implementation would need an end-to-end review of package parsing, package settings, ABI selection, native-library copying and rollback semantics before it could be safely introduced.

## Non-destructive invariants

- SharedPreferences / CloneStore remains the live clone/profile registry; Room remains inactive.
- No Clone records, reservations, account/session data or virtual app-private data are modified by this diagnostic correction.
- No host-global Build/device property changes, identifier spoofing or third-party integrity bypass is introduced.
- PR #4 must remain open and Draft; all work stays on the feature branch.


### Trace semantic precision

- The profile milestone is named `PROFILE_APPLY_RETURNED`, not `PROFILE_APPLIED`. It confirms that profile resolution completed and the applier returned without throwing; it does not claim a runtime readback or target-app observation of Locale/TimeZone.
- The human-readable `VeyraCloneProfile` log message uses the same conservative wording.


## 2026-12-03 — diagnostics page shared-header contract alignment

### Observed failure
Push CI run 47156222874 passed Stages 8.96 through 9.04, then the Stage 8.10 diagnostic-screen contract failed because it expected AppCompatibilityDiagnosticsActivity itself to call createLanguageAction(fa) and createImmediateLockSwitch(fa).

### Current architecture
- AppCompatibilityDiagnosticsActivity now delegates its branded header to BaseActivity.createVeyraDetailHeader(fa, ...).
- BaseActivity.createVeyraDetailHeader owns the responsive controls row and calls populateResponsiveHeaderActions(controls, fa).
- BaseActivity.populateResponsiveHeaderActions creates the bilingual createLanguageAction(fa) and the quick-lock control through createQuickLockControl(fa).
- BaseActivity.createQuickLockControl embeds createImmediateLockSwitch(fa), preserving the real authenticated lock behavior.
- The shared responsive helper moves the same language and lock View instances between horizontal and compact layouts based on available width/font scaling.
- Therefore the UI controls still exist on the diagnostics screen through its shared header; they are no longer called directly by the page Activity.

### Bounded test-contract correction
- Keep the Stage 8.10 read-only report, Engine queue, sharing, manifest and privacy assertions unchanged.
- Replace only the obsolete direct Activity-call assertions with a check that AppCompatibilityDiagnosticsActivity invokes createVeyraDetailHeader(fa, ...).
- Add source checks against BaseActivity to prove the shared detail header invokes populateResponsiveHeaderActions, that the responsive helper creates the bilingual language action and quick-lock control, and that the quick-lock control embeds createImmediateLockSwitch.
- Do not add a bespoke header or duplicate language/lock controls in AppCompatibilityDiagnosticsActivity.
- Do not change any profile, session, Clone, Engine, notification, or data behavior.

### Acceptance and safety
- Read back this amendment before editing the source-contract script.
- Read back the contract and confirm shared header invocation, language action, quick-lock control and stateful switch linkage are protected.
- Run the Stage 8.10 contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — lifecycle trace host-process-name helper assertion

### Observed failure
In Push CI run 47156685436, the Stage 8.10 Clone runtime lifecycle trace contract failed after the previous per-Clone diagnostics contract was corrected.

### Source/test comparison
- CloneProfileLifecycleCallback.beforeCreateApplication obtains the host process identity by calling currentHostProcessName().
- The private currentHostProcessName() helper performs the guarded ProcessUtils.currentProcessName(appContext) lookup and normalizes missing/blank/exceptional results to "unknown".
- The source contract incorrectly expected ProcessUtils.currentProcessName(appContext) to appear directly inside beforeCreateApplication, although the helper boundary is intentional and the result is still used for the BlackBox Worker-process gate and trace metadata.
- All other assertions in the lifecycle trace contract were compared with current source; the host-process-name location is the only stale expectation identified.

### Bounded test-contract correction
- Keep the existing beforeCreateApplication checks for the Worker-process boundary, trace events, safe-default ordering, profile readback and outcomes.
- Assert that beforeCreateApplication calls currentHostProcessName().
- Extract the currentHostProcessName() helper and assert that it calls ProcessUtils.currentProcessName(appContext).
- Do not inline the helper or change process detection, sanitization, trace output, or callback gating in production code.
- Preserve the negative assertion that the trace never emits the ambiguous PROFILE_APPLIED event.

### Acceptance and safety
- Read back this amendment before editing the source-contract script.
- Read back the contract and confirm both helper invocation and helper implementation are protected.
- Run the Stage 8.10 lifecycle trace contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
