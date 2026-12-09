# Stage 9.74 — Android 11 ARM64 PackageInstaller preflight repair

Status: IMPLEMENTED WITH A FAIL-CLOSED BLOCKER — signer input fixed and smoke APK signature verified; latest CI found Package Manager service unavailable at install time. Add a bounded live-service health gate and diagnostics before retrying installation.

## Context and evidence
Stage 9.73 Run #47 (workflow run 48234728281; job 148066870273) completed with failure during fixture installation. The uploaded artifact `provider-caller-arm64-fixture-preflight` (artifact 16253249893) proves:
- Host and Caller APK signatures verify and have different SHA-256 signer fingerprints.
- Runner is Apple Silicon ARM64; emulator reports API 30 / arm64-v8a and boot completion.
- Release isolation check passed: fixture application, fixture activity, caller package, and testOnly markers are absent.
- Installation is blocked before package UID evidence is generated. Android 11 PackageInstaller throws a NullPointerException in `StorageManagerService.allocateBytes`, calling `PackageManagerInternal.freeStorage(...)` on a null reference from `PackageInstallerSession.doWriteInternal`.
- Cleanup reports PASS. No Host/Caller package installation, package UID proof, app startup, Provider call, Binder acquisition, or T287 test is proven.

## Stage 9.74 implementation evidence — Run #60 (2026-12-09)

- Feature-branch head: `0119e42c1c5d68d33b811a558ced4e238962deab`; Provider fixture workflow Run #60 (`48247749130`) completed **FAILURE**.
- Contract tests, shell syntax validation, fixture preparation/build and Release-isolation check passed. API 30 Google APIs ARM64 emulator booted; PackageManager and ActivityManager readiness passed.
- The synthetic smoke APK build stopped at `apksigner sign` with exit code 2. The helper captured stdout/stderr internally but its exception summary did not include either stream, so the precise signer error is not yet known. This is a diagnostics gap, not evidence that PackageInstaller failed.
- The fail-closed gate worked: Host/Caller installation was not attempted; no package UID evidence, Host startup, Caller preflight, Provider call, Binder acquisition or T287 occurred. Cleanup reported PASS. Release isolation reported PASS.
- Artifact `16259626160` SHA-256 `f406344a04923602637c08ce07008368fb6e5f5feb2ecdfe31d021363d974514` contains the bounded reports and synthetic APK build failure summary.
- Next patch must surface bounded `apksigner` stdout/stderr (never command-line secrets or password contents), add contract coverage for diagnostic propagation and secret redaction, then rerun the same fail-closed pipeline. Do not guess the signer cause or weaken signing checks.

## Goal
Repair only the disposable security-fixture emulator/install harness so it can reliably install two separately signed APKs and obtain real, distinct Android application UIDs. Do not change production app or pinned Engine source.

## Required changes (spec first, implementation next)
1. Keep Android API 30 and ARM64 as the primary compatibility target. Replace the current default AOSP system-image choice with the API-30 Google APIs ARM64 image, or another documented API-30 image proven to avoid the observed PackageInstaller NPE. Do not silently change API level or ABI.
2. Add a preflight installation smoke test using a minimal synthetic APK/package with no Provider declarations and no production code. The smoke test must install, report its numeric UID, and uninstall successfully before attempting Host/Caller APKs.
3. If smoke installation fails, capture the complete bounded failure output and system-service diagnostics, mark the run BLOCKED, clean up only packages created by this fixture, and do not attempt Host/Caller installation or any Provider/Binder operation.
4. If smoke installation passes, install Host and Caller separately, verify exactly one numeric UID for each package and prove they differ. Capture package UID evidence and signer fingerprints.
5. Preserve current Release-isolation check, secure keystore/password-file handling, signer checks, and no-input-injection emulator policy.
6. Keep artifact upload under `if: always()`; include smoke-install report, install-preflight report, Release-isolation report, UID report, and bounded emulator diagnostics. Do not include secrets.
7. Keep workflow entrypoint and current branch behavior compatible. No fallback to streaming installation. Do not weaken any fail-closed check.

## Explicit prohibitions
- No production source, manifest, provider, Binder, AIDL, or pinned Engine changes.
- No Provider.call, no `_Black_|_init_process_` request, no Binder returned-object operation, and no T287 in this stage.
- No changes to `main`, upstream repository, PR base, PR draft state, or merge state.
- No use of real user app/session/account data, credentials, cookies, or tokens. Synthetic fixture only.

## Acceptance criteria
- Contract tests cover selected API-30 image, smoke-install gate ordering, UID parsing, fail-closed behavior, diagnostics capture, cleanup, and absence of Provider/Binder/T287 calls.
- GitHub Actions contract tests pass before fixture build.
- CI proves API 30 ARM64 boot, synthetic smoke APK install + UID + uninstall, Host and Caller install, distinct numeric UIDs, Host startup, Caller metadata preflight, and Release isolation.
- Artifact contains the evidence files and no secrets.
- If any gate fails, stage remains BLOCKED and no T287 is authorized.

## Rollback
Revert only Stage 9.74 harness/test/workflow commits on the feature branch. Preserve Stage 9.73 evidence and all prior reports. Never touch production Release inputs or main/upstream.

## Tracking
- [x] Stage 9.73 failure evidence retrieved and root cause identified.
- [x] Stage 9.74 specification committed before implementation.
- [x] Inspect image availability and implement API-30 Google APIs ARM64 smoke gate.
- [x] Add synthetic smoke APK and Stage 9.74 contract tests.
- [x] Update disposable ARM64 emulator runner and preflight scripts.
- [x] Run GitHub Actions and inspect full artifact evidence; Run #60 is BLOCKED at smoke APK signing.
- [x] Reconfirm PR #4 remains Open + Draft + Unmerged.
- [ ] Add bounded signer stdout/stderr diagnostics with secret redaction and tests.
- [ ] Rerun CI; prove smoke install + UID + uninstall before any Host/Caller install.


## Follow-up evidence — Run 48266066134 (2026-12-09)

- Feature-branch head: `414d331d8a6db886ad277fbb699855b9f1d5d426`; Provider fixture workflow Run `48266066134` completed **FAILURE**; generic Build and audit workflow Run `48266066029` completed **SUCCESS**.
- Contract tests, disposable pinned Engine workspace preparation, Host/Caller/Release assembly, Release-isolation check, API 30 ARM64 emulator boot, PackageManager readiness, and ActivityManager readiness passed.
- Artifact `16268649426` (SHA-256 `faeefef85e871048856f0f748ed7f6cae1ab385c56660227dda168c7ae8d1a0`) shows the synthetic smoke APK signing stopped because the password file ended after the first read: apksigner successfully read the keystore password, then reported EOF while reading the private-key password for alias `caller-fixture`.
- Root cause: the builder passed the same `file:` password source to both `--ks-pass` and `--key-pass`, but wrote only one password line. apksigner consumes one line for each password source read. This is a fixture-input formatting defect, not evidence of an Android PackageInstaller failure or bad key material.
- Host and Caller signatures remain distinct and verified; Release isolation passed. The smoke APK was not produced, so it was not installed. Host/Caller installation, numeric UID proof, app startup, Caller metadata preflight, Provider call, Binder acquisition and T287 remain unperformed.
- Required narrow fix: write the same disposable password twice as two newline-terminated lines in the private mode-0600 temporary password file; retain file-backed password arguments, redaction, bounded diagnostics, cleanup, and no-secret-in-argv policy. Add a contract test proving two lines are written for the two apksigner password reads, without exposing the secret. Then rerun the pipeline.
- No changes to production code, pinned Engine source, main, upstream, or PR #4 state.

## Updated tracking
- [x] Retrieve and inspect Run 48266066134 artifact and exact signer diagnostic.
- [x] Identify the password-file EOF cause from apksigner stderr.
- [ ] Correct the private smoke password file to contain two newline-terminated password entries.
- [ ] Add regression coverage for two password reads and verify secret remains absent from argv/logs.
- [ ] Rerun CI and prove smoke install + UID + uninstall before Host/Caller install.
- [ ] Prove Host/Caller distinct numeric UIDs, Host startup, Caller metadata preflight, and Release isolation.


## Follow-up evidence — Run 48281973032 (2026-12-09)

- Feature-branch head: `8ea8e867ae4dd2f07bccaf3b0de2ee63af7b6e5c`; Provider fixture workflow Run `48281973032` completed **FAILURE**; job `148226653540`.
- All contract suites passed, disposable pinned Engine workspace preparation passed, Host/Caller/Release assembly passed, Release-isolation passed, and API 30 Google APIs ARM64 emulator reached the earlier shell-readiness gate.
- The smoke APK was successfully built and signed: `smoke_signature=verified`; its install command used non-streaming mode.
- Installation then failed with exact Android output: `cmd: Can't find service: package` followed by `Performing Push Install`. The artifact has no evidence that PackageInstaller session creation or app installation occurred.
- Host and Caller installation were correctly blocked. No smoke UID, Host/Caller UID proof, app startup, Caller metadata preflight, Provider call, Binder acquisition or T287 occurred. Cleanup reports PASS. Release isolation remains PASS.
- Artifact `16275102042`, SHA-256 `736be6460816ddad08cf25d6b52d5c8ad30bfd6c8f95bca90579ce90a09fd81f`.
- The emulator runner's earlier readiness gate only observes a successful `pm list packages -U` and `am get-current-user`; it does not prove that the Package Manager Binder service remains alive immediately before installation. Emulator boot is very slow under ARM64 TCG/software mode and internal emulator commands time out. Do not infer the root cause beyond the observed unavailable service.
- Required next harness-only patch: immediately before smoke install, probe `service check package` and a bounded `cmd package list packages`; retry readiness for a short bounded window; if unavailable, capture bounded package-service, system_server/logcat diagnostics and block without calling install. Recheck the service after any wait. Add contract tests that this health gate is before install and Host/Caller remain downstream of smoke PASS. Do not weaken smoke install, UID, or cleanup gates.
- Do not change production code, pinned Engine source, main, upstream, or PR #4 state.

## Updated tracking after Run 48281973032
- [x] Correct the two-read apksigner password file and add regression coverage.
- [x] Verify smoke APK signing succeeds in CI.
- [x] Inspect failed run artifact and identify exact Package Manager service error.
- [ ] Add bounded Package Manager Binder health gate immediately before smoke install.
- [ ] Capture bounded Package Manager/system_server diagnostics on service loss.
- [ ] Add contract tests for health-gate ordering and fail-closed behavior.
- [ ] Rerun CI; prove smoke install + UID + uninstall before Host/Caller install.
- [ ] Prove Host/Caller distinct numeric UIDs, Host startup, Caller metadata preflight, and Release isolation.


## Package Manager live-service gate implementation

- Added `scripts/wait_for_android_package_service.py`: bounded 60-second readiness check requires both `service check package` to report the Binder service as found and `cmd package list packages` to return package records.
- On failure, helper records bounded service-check, package-command, dumpsys service-list and filtered system_server/PackageManager/PackageInstaller logcat diagnostics. Individual adb probes have bounded timeouts.
- The smoke-install preflight now invokes this health gate immediately after smoke APK signature verification and immediately before setting the install-attempt flag and calling `adb install`. If the service is unavailable, the run blocks before any install attempt.
- Stage 9.74 contract tests now cover ordering, both independent readiness signals, fail-closed behavior, and diagnostic collection.
- Implementation commits: helper `6514fff`; install wiring `429df89`; contract tests `636c44a`.
- CI validation pending; do not mark the gate verified until the new workflow artifact confirms it.


## Follow-up — live-service gate contract test correction (2026-12-09)

- Run `48294472354` stopped before fixture workspace preparation because two new Stage 9.74 contract tests failed.
- First failure: the static contract expected the literal contiguous phrase `service check package`, while the helper correctly constructs the command as a tokenized argument list. The contract must assert the argument list, not an incidental phrase.
- Second failure exposed a genuine test weakness: checking whether the string contains `found` also accepted `not found`. Tighten the service probe to require the exact positive status suffix `: found` and reject all negative/unrecognized responses.
- No emulator or APK install was attempted in this run; all earlier test suites passed, and the new Stage 9.74 suite failed closed before fixture preparation. No artifact was produced.
- Next change is limited to the service-status parser and its contract assertions; do not alter install gates or weaken checks.


## Follow-up — Run #78 cancelled during unstable ARM64 TCG emulator startup (2026-12-09)

- Provider fixture workflow Run #78: `48294877795`; Job `148271592308`; head `5c47ae9bab84c43e5de19255b42106e71be2bceb`; conclusion **CANCELLED** (not PASS and not an ordinary test failure).
- The contract suites for Gradle insertion, emulator runner, signer verification, Stage 9.73 and Stage 9.74 all completed successfully. Disposable pinned Engine workspace preparation, Host/Caller/Release assembly and Release isolation also passed.
- Release isolation artifact: `result=PASS`, with fixture application, fixture Activity, Caller package and `testOnly` absent.
- The API 30 Google APIs ARM64 emulator started in forced TCG/software mode (`-accel off -feature -HVF`). The log reports boot completion after approximately 4,806,203 ms (~80 minutes). The runner then entered its 180-second PackageManager/ActivityManager shell readiness loop.
- The emulator log records repeated `zygote` SIGKILL exits (with Android init restarting dependent services), Binder transaction failures, a Broken pipe while the emulator attempted a `settings` service command, and subsequent `Can't find service: settings` output. The cause of the `zygote` SIGKILL is **not established** by the available log; no OOM or LMK cause is proven. Do not label this an Android PackageInstaller defect.
- Job log records the cancellation while the PackageManager/ActivityManager readiness loop was running. The job-level `timeout-minutes: 90` and workflow `cancel-in-progress: true` are relevant configuration; the exact cancellation trigger is not proven by the available log.
- Artifact ID `16290680323`; ZIP SHA-256 `99e661b4218ebabb36bc2e7c29131e53233aca0b35fd499547c61fae9be5be6b`. It contains Host APK, Caller APK, Release isolation report and emulator runtime log only. `install-preflight.txt`, `smoke-install.txt` and UID evidence were not created, confirming the preflight/install stage was never reached.
- No smoke APK installation, smoke UID, smoke uninstall, Host/Caller install, distinct Linux UID proof, Host startup or Caller metadata preflight occurred. No Provider call, Binder acquisition/AIDL operation or T287 occurred.
- Related generic VeyraVault Build and audit workflow Run `48294877891` completed **SUCCESS** on the same head. This validates that workflow only; it is not evidence of the separate security-fixture runtime gate.
- PR #4 was rechecked after the run: **Open + Draft + Unmerged**, base `main`, head remains this feature branch at the above SHA.
- Scope remained test-harness-only. Production sources, `main` and upstream Engine were not changed.

### Engineering interpretation and next gate

- The latest failure is no longer the smoke APK signing issue. The current blocker is an extremely slow and unstable **unaccelerated ARM64 TCG emulator** on the `macos-15` hosted runner. `sys.boot_completed=1` alone did not establish a stable framework; the later Binder/service failures prove that boot completion is insufficient.
- Do not retry the same 90-minute TCG boot unchanged. First qualify a runner with working hardware virtualization / Android Emulator acceleration using a short, non-installing capability probe. The probe must record host architecture, OS, `emulator -accel-check` result and the relevant host capability (`/dev/kvm` on Linux or Hypervisor.framework capability on macOS) and exit quickly if acceleration is unavailable.
- Do not switch to a Linux ARM64 runner blindly: Android Linux ARM64 emulator distribution and KVM availability must be independently proven. Do not use unofficial emulator binaries for this security fixture.
- Only a runner that passes the capability probe may proceed to the API-30 ARM64 emulator stability check. Add repeated stable PackageManager + ActivityManager checks after boot; any service loss or `zygote` restart must stop the run and preserve bounded diagnostics.
- The existing smoke-install / UID / uninstall sequence remains unchanged and fail-closed. It may run only after the stable-emulator gate passes. Host/Caller installation remains downstream of smoke PASS.
- No weakening of signer verification, unique numeric UID proof, Release isolation, cleanup, API level or ABI requirements. No Provider/Binder/T287.

### Updated tracking after Run #78

- [x] Re-read Run #78 status, job step results and complete job log.
- [x] Download and inspect Artifact `16290680323`; compute ZIP digest and inventory files.
- [x] Reconfirm PR #4 state and base/head refs.
- [x] Record that all Stage 9.74 contract suites and Release isolation passed.
- [x] Record the emulator cancellation and evidence gap without inferring an unproven SIGKILL cause.
- [ ] Add Stage 9.75 runner-acceleration qualification specification before implementation.
- [ ] Add a short capability-only workflow for standard runner candidates; no APK install or Provider operation.
- [ ] Select only a runner with proven hardware acceleration and stable emulator boot.
- [ ] Rerun API30 ARM64 stability gate and demonstrate continuously available core services.
- [ ] Prove smoke install + UID + uninstall.
- [ ] Prove Host/Caller distinct numeric UIDs, Host startup, Caller metadata preflight and Release isolation.


## Stage 9.75 runner qualification gate (2026-12-09)

- Opened Stage 9.75 in docs/STAGE_9_75_ANDROID_EMULATOR_RUNNER_ACCELERATION_QUALIFICATION.md after Run #78 showed that the forced TCG/software ARM64 boot was extremely slow and lost core Binder services.
- The legacy boot step in provider-caller-security-fixture.yml is now explicitly disabled (if: false) until an accelerated ARM64 runner is proven. Its push trigger is scoped to the fixture inputs so documentation-only changes do not re-run the emulator.
- scripts/run_provider_fixture_arm64_emulator.sh now requires emulator -accel-check to prove usable KVM or Hypervisor.Framework before AVD creation and launches with -accel on. It refuses software TCG fallback. Contract tests were updated to enforce this.
- The first diagnostic-only Stage 9.75 matrix Run #2 (48340510786) passed all 12 Stage 9.75 contract tests. Its first three candidate findings are recorded in the Stage 9.75 specification; Mac ARM64 remained queued at the time of this update.
- Ubuntu ARM64 did not provide the official SDK Emulator package and had no /dev/kvm. Ubuntu x86_64 proved KVM but was ABI-incompatible with the ARM64-only fixture; its Emulator -version also exposed a missing libpulse.so.0 dependency. macOS Intel proved Hypervisor.Framework but had an x86_64 host and Emulator binary, so it was also ABI-incompatible.
- Do not retry the Stage 9.74 boot/install flow until the Mac ARM64 probe or another reviewed host candidate meets every Stage 9.75 eligibility rule. Keep the synthetic smoke-install, numeric UID, uninstall, Host/Caller install, distinct UID, startup and metadata gates unchanged.
- No AVD was booted, no APK was installed, no UID was read, and no Provider/Binder/AIDL/T287 operation occurred during Stage 9.75.

### Updated tracking after Run #78 and Stage 9.75 interim probe

- [x] Record Run #78 cancellation and inspect the uploaded emulator diagnostics.
- [x] Document Stage 9.75 runner-acceleration qualification before new runner work.
- [x] Disable the legacy TCG boot step until an ARM64 accelerated runner is qualified.
- [x] Add an explicit -accel-check / -accel on gate to the legacy fixture runner.
- [x] Add diagnostic-only runner matrix and contract tests; 12/12 contract tests passed in Run #2.
- [x] Record first three Stage 9.75 runner reports and exclude ABI-mismatched candidates.
- [ ] Inspect the final Mac ARM64 report and complete the candidate matrix.
- [ ] If no standard ARM64 candidate qualifies, obtain a separate cost/security decision before considering larger or self-hosted hardware.
- [ ] Prove stable PackageManager and ActivityManager service availability on the selected accelerated ARM64 runner.
- [ ] Prove smoke install + numeric UID + uninstall.
- [ ] Prove Host/Caller distinct numeric UIDs, Host startup, Caller metadata preflight and Release isolation.
- [ ] Only after all prior gates pass, seek explicit authorization for the separate Provider/Binder test stage; T287 remains blocked.


## Stage 9.75 final decision — eligible standard ARM64 runner found (2026-12-09)

- Stage 9.75 runner qualification Run #2 (48340510786) completed SUCCESS; all five jobs passed, including 12/12 contract tests and the four runner probes.
- Only macos-15 (Apple Silicon ARM64) met the Stage 9.75 hard criteria. Its artifact 16304092408 proves: host arm64; official Android Emulator 37.3.10.0 Mach-O arm64; API-30 Google APIs arm64-v8a image installed; emulator -accel-check exit 0 with Hypervisor.Framework OS X Version 15.8; 3 CPUs and 7 GiB memory.
- The other three runner candidates were excluded: Ubuntu ARM64 lacked an official Emulator package and /dev/kvm; Ubuntu x86_64 and macOS Intel had usable acceleration but host and Emulator binary architectures were x86_64, incompatible with the pinned ARM64 Host fixture.
- Stage 9.75 is complete for capability qualification. It did not boot an emulator and did not install any APK.
- Selected candidate for the next gate: macos-15 ARM64 only.
- Stage 9.74 remains BLOCKED until a separate stability-only test proves the accelerated Emulator boots and keeps PackageManager, ActivityManager, zygote and system_server stable for a bounded observation window. That test must not install a smoke, Host or Caller APK.
- After stability-only PASS, and only then, resume the existing unchanged smoke install + numeric UID + uninstall gate. Host/Caller install and UID proofs remain downstream. Provider/Binder/AIDL/T287 remain separately blocked.

### Stage tracking update

- [x] Stage 9.75 runner matrix completed; macos-15 ARM64 selected based on exact artifact.
- [ ] Stage 9.76 stability-only emulator boot and core-service lifetime proof.
- [ ] Stage 9.74 synthetic smoke APK install, numeric UID and uninstall.
- [ ] Host/Caller install, distinct numeric UID proof, Host startup and Caller metadata preflight.
- [ ] Final security review before a separate Provider/Binder test stage; no T287 in Stage 9.74.


## Final runner-selection correction — Stage 9.76 blocked; Stage 9.77 required (2026-12-09)

The provisional Stage 9.75 macOS ARM64 runner selection was invalidated by the
real launch attempt in Stage 9.76 Run #4 (48343400929). The selected hosted
macOS runner passed `emulator -accel-check` and had the official ARM64 image,
but actual QEMU launch failed with `HVF error: HV_UNSUPPORTED` and
`qemu-system-aarch64-headless: failed to initialize HVF: Invalid argument`.
The emulator exited before ADB readiness; no stability sample completed.

The GitHub-hosted macOS runner does not expose usable nested virtualization
for this ARM64 guest. GitHub's larger-runner reference documents that nested
virtualization is not supported on macOS larger runners, and GitHub's ARM64
runner-images issue #14062 records that nested KVM is not exposed on the
hosted ARM64 fleet. Stage 9.77 now defines the prerequisite for a
user-controlled bare-metal ARM64/KVM host or an independently proven ARM64
nested-virtualization host.

### Current gate state

- Stage 9.74: **BLOCKED / NOT COMPLETE**.
- Stage 9.75: diagnostic candidate inventory complete; previous macOS ARM64
  eligibility is superseded by Stage 9.76 actual-launch evidence.
- Stage 9.76: **BLOCKED**; actual emulator guest launch failed before ADB.
- Stage 9.77: specification recorded; no runner provisioned or registered.
- The legacy Stage 9.74 boot step remains disabled with `if: false`.
- The Stage 9.76 hosted macOS boot step is also disabled with `if: false`
  until Stage 9.77 qualifies a real ARM64/KVM host.

### Prohibited downstream progression

Do not run the synthetic Smoke APK install, PackageInstaller test, UID proof,
uninstall, Host/Caller installation, Host startup, Caller metadata preflight,
Provider call, Binder acquisition, AIDL operation or T287 until the required
runner is qualified and a fresh Stage 9.76 stability run passes. A generic
x86_64 emulator or software/TCG boot is not an acceptable replacement for the
pinned ARM64 Host fixture.

### Updated tracking

- [x] Record Stage 9.76 actual launch error and inspect artifact 16304838849.
- [x] Invalidate the provisional hosted macOS ARM64 runner selection.
- [x] Record Stage 9.77 bare-metal ARM64/KVM qualification specification.
- [x] Keep Stage 9.74 boot/install workflow disabled.
- [ ] Obtain an approved ARM64 host with genuinely usable KVM/nested virtualization.
- [ ] Qualify actual ARM64 QEMU launch and ADB/boot readiness.
- [ ] Pass Stage 9.76 stability observation (13 samples / 120 seconds).
- [ ] Only then resume Stage 9.74 Smoke install + numeric UID + uninstall.
- [ ] Complete Host/Caller, Release-isolation and separate security-review gates.
- [ ] Seek separate explicit authorization before any Provider/Binder/AIDL test;
      T287 remains outside this stage.
