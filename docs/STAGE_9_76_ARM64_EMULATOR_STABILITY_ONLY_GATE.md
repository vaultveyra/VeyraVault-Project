# Stage 9.76 — ARM64 emulator stability-only gate

Date: 2026-12-09
Status: SPEC FIRST / DIAGNOSTIC-ONLY TEST HARNESS / NOT IMPLEMENTED
Target branch: feat/veyra-vault-product-foundation
PR #4 invariant: OPEN + DRAFT + UNMERGED; base main
Engine pin: 89b59836c66f173756a4ae258cf379a957649820
Parent: docs/STAGE_9_74_ANDROID_11_PACKAGEINSTALLER_REPAIR.md
Runner qualification: Stage 9.75 Run #2 (48340510786), macos-15 ARM64 only

## 1. Purpose

Prove that the Stage 9.75-qualified Apple Silicon ARM64 runner can boot the
official Android API-30 Google APIs ARM64 emulator using Hypervisor.Framework
and keep Android core services alive for a bounded observation window.

This is a stability-only test. It is not the Stage 9.74 install preflight and
must not install any APK, start any application activity, acquire Binder,
call a Provider or exercise AIDL/T287.

## 2. Selected runner evidence

Stage 9.75 Run #2 completed SUCCESS with all five jobs and 12/12 contract
tests passing. macOS ARM64 artifact 16304092408 proves:
- host architecture: arm64; CPU count: 3; memory: 7 GiB;
- official Android Emulator 37.3.10.0, native Mach-O arm64;
- API-30 Google APIs arm64-v8a system image installed;
- emulator -accel-check returned exit code 0 and
  "Hypervisor.Framework OS X Version 15.8";
- eligibility status ELIGIBLE_ARM64_ACCELERATED.

No emulator was booted in Stage 9.75. Stage 9.76 must establish runtime
stability, not infer it from -accel-check.

## 3. Allowed scope

1. Add scripts/run_provider_fixture_arm64_stability_gate.sh.
2. Add standard-library contract tests for the stability script.
3. Add a dedicated diagnostic workflow restricted to macos-15.
4. Use only a newly created disposable AVD and the official Google SDK
   Emulator/API-30 ARM64 image.
5. Collect bounded, secret-free emulator runtime/stability reports and
   diagnostics on success or failure.
6. Keep Stage 9.74 install workflow's emulator step disabled until this
   stability gate has a verified PASS.

## 4. Runner preflight

Before creating the AVD:
- require uname -m == arm64;
- require the official Emulator executable to be native arm64;
- require the API-30 Google APIs ARM64 image directory;
- require emulator -version to exit 0;
- require emulator -accel-check to exit 0 and positively report
  Hypervisor.Framework;
- launch only with -accel on. Do not set ANDROID_I_WANT_MY_TCG; never pass
  -accel off or a TCG/HVF-disabling flag.
- if any condition fails, mark BLOCKED and stop before AVD creation.

## 5. Bounded boot and stability checks

- Create only the disposable AVD provider-caller-arm64-stability.
- Launch on a fixed, private emulator serial and record PID and process exit.
- Wait up to 180 seconds for ADB device readiness.
- Wait up to 600 seconds for sys.boot_completed=1. Timeout is BLOCKED.
- After boot, require both PackageManager and ActivityManager readiness.
- Start a 120-second continuous observation window, sampled every 10 seconds
  (12 samples). Every sample must satisfy all:
  - sys.boot_completed remains 1;
  - service check package reports exactly a positive ": found" result;
  - cmd package list packages exits 0 and contains package records;
  - service check activity reports exactly a positive ": found" result;
  - am get-current-user exits 0 and returns exactly one numeric user ID;
  - zygote64 (or the platform's explicit zygote process if named differently)
    and system_server both have observable process IDs;
  - zygote and system_server PIDs remain identical across all samples;
  - emulator process remains alive.
- Any missing response, command timeout, PID change, process disappearance,
  service loss or failed sample makes the gate BLOCKED. Do not retry by
  disabling acceleration or by increasing the wait beyond these bounds.

## 6. Failure diagnostics

On any failure, collect a bounded report containing:
- last failed service/process/sample observation;
- service check package and activity;
- cmd package list packages and am get-current-user;
- sys.boot_completed, zygote/system_server PID observations;
- dumpsys -l and ps -A (bounded);
- filtered logcat for init, zygote, system_server, PackageManager,
  PackageInstaller, ServiceManager, Binder, FATAL EXCEPTION and Watchdog;
- Emulator process exit code and bounded tail of emulator runtime log.

Never upload passwords, signing secrets, tokens, cookies, user data or full
application data. The emulator is an empty disposable fixture.

## 7. Explicit prohibitions

- No APK build or install. No adb install, pm install or PackageInstaller
  session.
- No Host, Caller or smoke app package creation.
- No app activity launch and no user-input/key/touch injection.
- No ContentProvider.call, no _Black_|_init_process_ request, no Binder
  acquisition/returned-object operation, no AIDL operation and no T287.
- No production source, manifest, provider, Binder, AIDL or pinned Engine
  modification.
- No ABI downgrade, unofficial Emulator binary or TCG/software CPU fallback.
- No main/upstream/PR base/state changes.

## 8. Dedicated workflow

- Use the candidate runner only after Stage 9.77 qualifies actual ARM64 guest launch; a hosted macos-15 runner is not eligible. Keep the job timeout bounded to 30 minutes.
- Run stability-gate contract tests before SDK/emulator boot.
- Use SHA-pinned official GitHub Actions.
- Upload emulator-runtime.txt, emulator-stability.json and emulator-diagnostics.txt
  with if: always() and 7-day retention.
- No workflow path may invoke scripts/run_dual_apk_provider_fixture_preflight.sh.
- Do not automatically continue to Stage 9.74 after stability PASS; keep the
  install workflow disabled until its own explicit reviewed change.

## 9. Acceptance criteria

- Contract tests pass.
- ARM64 executable/image/Hypervisor preflight passes.
- Emulator boots within 600 seconds.
- All 13 stability samples pass continuously for 120 seconds.
- PackageManager, ActivityManager, zygote and system_server remain alive and
  stable with unchanged PIDs for the full observation window.
- Artifact contains bounded runtime/stability reports.
- No APK install, Provider, Binder, AIDL or T287 activity is present.
- PR #4 remains Open + Draft + Unmerged, base main.

## 10. Tracking

- [x] Stage 9.75 diagnostic inventory completed; its macos-15 ARM64 selection was later invalidated by actual QEMU launch evidence.
- [x] Stage 9.76 specification written before implementation.
- [x] Implement stability-only shell runner and bounded diagnostics.
- [x] Add contract tests and dedicated workflow (boot now disabled pending Stage 9.77).
- [x] Run stability-only CI and inspect full artifact; Run #4 BLOCKED before ADB readiness.
- [ ] If PASS, update Stage 9.74 gate and request/resume the separately scoped
      synthetic smoke-install + UID + uninstall preflight.


## First CI attempt — contract assertion mismatch, emulator not booted (2026-12-09)

- Stage 9.76 Workflow Run #1: 48342961018; Job 148442215649; head 85aee488a9d6faa656f3125a7101c8c04839ccd3.
- Nine of ten contract tests passed. The one failure was a static assertion looking for a source spelling of the -accel-check argument that did not match the actual argv form. The runner implementation itself was not executed by that failing assertion.
- Because the first workflow revision used an always() condition on the boot step, the boot script was invoked despite the contract test failure and SDK-package step being skipped. It immediately failed closed with "API-30 Google APIs ARM64 system image is missing".
- Artifact 16303564518 reports result=BLOCKED, api30_arm64_image_available=false, boot_completed=false and samples_passed=0. Runtime log is empty. Diagnostics show ADB device emulator-5554 was not present. No AVD was created; no emulator boot occurred; no APK, Provider, Binder, AIDL or T287 activity occurred.
- Corrective changes:
  - The boot step now requires success() AND successful contract-tests AND successful sdk-packages steps. Artifact upload remains always().
  - The static assertion now checks the actual command argv: str(emulator), "-accel-check".
  - The runner explicitly responds "no" to the AVD creation prompt and "yes" when deleting only its disposable AVD.
- A rerun was triggered by these changes. Run #2 (48343129461, head c992f567ab1435dd7a81fcd5428d4e5700019a08) was queued; Run #3 (48343258114, head 972b7d2592953c45f83920a0531e2e26f7d3da46) was cancelled by the subsequent test correction; Run #4 (48343400929, head 195b0755334debb94b735d8461ae5236f357518b) is pending at this checkpoint.
- Do not interpret Run #1 as an Emulator/Hypervisor failure or stability result. The next valid stability result must come from the corrected workflow where contract-tests and sdk-packages both pass before boot can start.

### Updated tracking after first attempt

- [x] Record first-run contract assertion mismatch and fail-closed missing-image outcome.
- [x] Prevent boot when contract tests or official SDK package install fail.
- [x] Correct the -accel-check contract assertion.
- [x] Make disposable AVD create/delete prompts explicit.
- [ ] Obtain a corrected 10-test contract PASS.
- [ ] Install official ARM64 image and boot accelerated emulator.
- [ ] Pass all 13 stability samples spanning 120 seconds.
- [ ] Only after Stage 9.76 PASS, resume Stage 9.74 smoke install + UID + uninstall.


## Corrected CI result — actual HVF launch failure (2026-12-09)

Stage 9.76 Run #4 completed and is the first valid run that passed both
contract tests and official SDK/API-30 ARM64 image installation before
attempting the real Emulator launch.

- Workflow Run #4: 48343400929.
- Job: 148450959211, `macOS ARM64 emulator core-service stability`.
- Job conclusion: FAILURE. Contract-test step: SUCCESS. SDK package step:
  SUCCESS. Emulator stability step: FAILURE. Bounded artifact upload: SUCCESS.
- Artifact ID: 16304838849; filename: `stage-9-76-run-48343400929.zip`.
- Preflight identified Android Emulator 37.3.10.0, native arm64 executable,
  API-30 Google APIs ARM64 image, and Hypervisor.Framework.
- Actual QEMU launch attempted `-enable-hvf` and exited with:
  `HVF error: HV_UNSUPPORTED`;
  `qemu-system-aarch64-headless: failed to initialize HVF: Invalid argument`.
- The emulator process exited before ADB device readiness. The JSON report
  states `result=BLOCKED`, `boot_completed=false`,
  `samples_expected=13`, `samples_passed=0`; no zygote/system_server PID
  was observed.
- No APK install, app launch, UID test, Provider call, Binder acquisition,
  AIDL operation or T287 occurred.

### Root-cause correction

The Stage 9.75 `emulator -accel-check` success did not prove that the hosted
macOS virtual machine could create a nested Hypervisor.Framework guest.
GitHub's larger-runner reference now explicitly documents that nested
virtualization is not supported on macOS larger runners. GitHub's ARM64
runner-images issue #14062 reports that the GitHub-hosted ARM64 fleet does not
expose nested KVM. The actual Stage 9.76 QEMU error independently confirms the
limitation for this runner.

Consequently, Stage 9.76 is **BLOCKED**, not passed. The previous macOS runner
selection is withdrawn. Stage 9.77 now specifies qualification of a
user-controlled bare-metal ARM64/KVM host or an independently proven
ARM64 nested-virtualization host. No paid resource or self-hosted runner is
being provisioned automatically.

### Corrective containment

- The macOS-hosted Emulator boot step is disabled until Stage 9.77 qualifies a
  real ARM64/KVM host.
- No Stage 9.74 smoke install, UID proof, Host/Caller install, Provider test,
  Binder, AIDL or T287 may start before Stage 9.77 qualification and a fresh
  Stage 9.76 stability PASS.
- Stage 9.75 documentation is amended to mark its macOS ARM64 selection as
  provisional and superseded by this real-launch evidence.

### Updated tracking

- [x] Contract tests passed on corrected Run #4.
- [x] Official API-30 ARM64 image installation passed.
- [x] Actual launch failure captured in the bounded artifact.
- [x] Exact HVF failure and zero-sample outcome recorded.
- [x] No APK install or protected Provider/Binder/AIDL/T287 operation occurred.
- [x] Stage 9.77 prerequisite specification created first.
- [x] Disable further Emulator boot attempts on hosted macOS.
- [ ] Obtain and approve an eligible ARM64/KVM host.
- [ ] Rerun actual launch qualification, then Stage 9.76 stability gate.
- [ ] Reconsider Stage 9.74 only after all previous gates pass.
