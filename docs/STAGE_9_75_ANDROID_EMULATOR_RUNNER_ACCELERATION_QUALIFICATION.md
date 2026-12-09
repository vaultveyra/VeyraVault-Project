# Stage 9.75 — Android Emulator runner acceleration qualification

Date: 2026-12-09
Status: SPEC FIRST / DIAGNOSTIC-ONLY TEST HARNESS / NOT IMPLEMENTED
Target branch: feat/veyra-vault-product-foundation
PR #4 invariant: OPEN + DRAFT + UNMERGED; base main
Engine pin: 89b59836c66f173756a4ae258cf379a957649820
Parent: docs/STAGE_9_74_ANDROID_11_PACKAGEINSTALLER_REPAIR.md

## 1. Purpose

Qualify an available GitHub-hosted runner for the Stage 9.74 ARM64 Android
security fixture. The immediate objective is to stop repeating long,
unaccelerated TCG emulator boots and establish a proven path to a stable
API-30 ARM64 emulator. This stage is diagnostic only: no APK installation,
UID test, Provider operation, Binder/AIDL operation or T287.

## 2. Run #78 evidence that motivates this stage

Provider fixture Run #78 (48294877795), job 148271592308, head
5c47ae9bab84c43e5de19255b42106e71be2bceb, was cancelled after the contract
suites, fixture workspace preparation/build and Release-isolation check
passed. The API-30 Google APIs ARM64 emulator ran on macos-15 in forced
TCG/software mode (emulator -accel off -feature -HVF). Boot completion took
about 4,806,203 ms (~80 minutes). Repeated zygote SIGKILL exits, Binder
transaction failures, a Broken pipe while reaching the settings service and
subsequent service-unavailable messages were recorded. The SIGKILL cause
is not established; no OOM/LMK cause is proven.

The run entered the PackageManager/ActivityManager readiness loop and was
cancelled before it could create install-preflight.txt or smoke-install.txt.
The artifact contained only Host APK, Caller APK, Release-isolation and
emulator-runtime evidence. No smoke install, UID proof, Host/Caller install,
Host startup, Caller metadata preflight, Provider call, Binder acquisition,
AIDL operation or T287 occurred.

## 3. Technical basis

The Android Emulator command-line reference says -accel off disables
virtualization acceleration and selects software emulation; it is very slow.
The same reference documents -accel-check to verify KVM, WHPX or
Hypervisor.Framework before launch. The accelerator must match the host
architecture and guest system image architecture.

The current Host fixture is ARM64-specific. The generated engineSecurity
variant is filtered to arm64-v8a; the pinned Engine Bcore NDK config and
prebuilt Dobby library are limited to armeabi-v7a and arm64-v8a. Therefore
an x86_64 emulator is not an acceptable replacement for this test without
a separately specified, reviewed native-ABI fixture. This stage must not
silently downgrade the architecture.

Google's current Emulator release notes describe Linux ARM64-host support
as source-built cross-compilation with KVM and SwiftShader, and say Apple
Silicon support is in progress. This makes runner/package availability a
specific qualification item, not an assumption.

## 4. Allowed implementation scope

1. Add a short runner capability probe that records only:
   - runner OS and architecture;
   - kernel/OS version and available CPU/memory summary;
   - presence, permissions and group membership for /dev/kvm on Linux;
   - Hypervisor.Framework capability metadata on macOS;
   - Android Emulator package availability and exact emulator version;
   - bounded emulator -accel-check stdout/stderr/exit code;
   - a final eligibility result with explicit reasons.
2. Run this diagnostic on a small matrix of standard GitHub-hosted runners:
   - ubuntu-24.04 (x86_64);
   - ubuntu-24.04-arm (ARM64);
   - macos-15 (Apple Silicon);
   - macos-15-intel (Intel), only to classify capability and ABI mismatch.
3. Upload one bounded, secret-free diagnostic report per runner. A missing
   emulator binary or unsupported SDK package is a recorded BLOCKED result,
   not a reason to download unofficial binaries or bypass validation.
4. Add standard-library contract tests for architecture matching, bounded
   command execution, output redaction, KVM/HVF status parsing, and fail-closed
   eligibility rules.
5. Keep the existing Stage 9.74 smoke/install/UID sequence unchanged.

## 5. Hard eligibility rules

A candidate may be marked ELIGIBLE for the ARM64 Stage 9.74 fixture only if
all are proven:

- runner host architecture is ARM64;
- the official Android Emulator executable is available for that host;
- the API-30 Google APIs ARM64 system image is available;
- emulator -accel-check reports a usable Hypervisor.Framework or KVM;
- the emulator will run with acceleration forced on, not TCG fallback;
- the host exposes enough memory and CPU for a stable emulator process.

An x86_64 runner may be recorded as ACCELERATED_BUT_ABI_MISMATCH. It is not
eligible for the ARM64 Provider fixture merely because KVM works.

If no standard runner meets all requirements, report BLOCKED and stop. A
future option requiring a paid larger runner, self-hosted bare-metal ARM64
KVM host or official emulator source build requires a separate cost/security
review. Do not select or enable a paid or self-hosted runner automatically.

## 6. Prohibited actions

- No APK install, smoke install, UID proof or emulator app launch in this stage.
- No Provider.call, no _Black_|_init_process_ request, no Binder acquisition,
  no returned-object/AIDL operation, no T287.
- No production source, application manifest, provider, Binder, AIDL or pinned
  Engine source modification.
- No ABI downgrade, architecture translation assumption, unofficial emulator
  binary or weakened acceleration requirement.
- No changes to main, upstream, PR base, PR draft or merge state.
- No real clone/app/session/account data, credentials, cookies or tokens.

## 7. Acceptance criteria

- Contract tests pass before the diagnostic workflow starts.
- Each runner candidate produces a bounded report containing architecture,
  emulator package/version, -accel-check output and eligibility.
- No runner lacking usable hardware acceleration attempts to boot an emulator.
- ARM64 eligibility is awarded only to an ARM64 runner with official emulator
  binary, API-30 ARM64 image and usable KVM/HVF.
- PR #4 is verified Open + Draft + Unmerged, base main.
- Stage 9.74 remains BLOCKED until a qualified runner later proves stable
  PackageManager and ActivityManager service availability, then smoke install,
  UID and uninstall, then Host/Caller install, distinct numeric UIDs, Host
  startup and Caller metadata preflight.

## 8. Tracking

- [x] Record Stage 9.74 Run #78 cancellation and artifact evidence first.
- [x] Confirm pinned Engine/fixture ABI support is ARM-only (armeabi-v7a,
      arm64-v8a) from exact source at the immutable pin.
- [x] Review current Android and GitHub runner virtualization documentation.
- [ ] Implement the bounded runner capability probe and tests.
- [ ] Add diagnostic-only runner matrix workflow; no Emulator boot/install.
- [ ] Run matrix and select only an evidence-qualified ARM64 runner.
- [ ] Update Stage 9.74 only after an eligible runner is proven.


## Interim CI evidence — runner matrix Run #2 (2026-12-09)

- Workflow: Provider ARM64 emulator runner acceleration qualification, Run #2 (48340510786), head a8dc63e2627e135865556cf00b6d72b4c99e64db.
- The Stage 9.75 contract test job completed SUCCESS. All 12 standard-library contract tests passed, including ARM64-only eligibility, fail-closed acceleration parsing, bounded command timeout/output redaction, pinned artifact action reference, and proof that the legacy fixture runner no longer permits TCG.
- Three candidate probes completed with artifacts. The Mac ARM64 candidate remained queued at the time of this interim update. This is not yet a complete matrix result.

### Ubuntu ARM64 (ubuntu-24.04-arm)

- Artifact ID 16303081944; digest sha256:4162dc5d7c3ec71c9cca59fa00b499eb98f1f0d197de0af5cf3a5fa555cb08f0.
- Host architecture aarch64, 4 CPUs, ~16 GiB RAM. /dev/kvm was absent.
- The official Google SDK repository did not provide the emulator package for this runner (Failed to find package 'emulator'); therefore no Emulator executable, API-30 ARM64 image, or usable KVM acceleration was available.
- Result: BLOCKED. Do not try to substitute an unofficial binary or assume Linux ARM64 support is available through the standard SDK package.

### Ubuntu x86_64 (ubuntu-24.04)

- Artifact ID 16303981271; digest sha256:7ede312a19e8acbde76ea721be183aa63fbf4eed4447f469a5261bae3e3a1564.
- Host architecture x86_64, 4 CPUs, ~15.6 GiB RAM; /dev/kvm present/readable/writable; emulator -accel-check confirmed KVM (version 12) is installed and usable.
- Official SDK package installation and API-30 ARM64 image download succeeded. The installed Emulator executable was x86_64, and its -version invocation failed because the runner lacked libpulse.so.0.
- Result: ACCELERATED_BUT_ABI_MISMATCH. KVM alone does not make this runner suitable: the pinned fixture Host is ARM64-only and cannot be tested as an x86_64 host process. The missing libpulse.so.0 is an additional Emulator runtime dependency blocker; no attempt was made to modify the runner to hide it.

### macOS Intel (macos-15-intel)

- Artifact ID 16303207140; digest sha256:f16ecd72046332cf79ae3dab984f79bded377b16f543142a48b9edfa831417ae.
- Host architecture and installed Emulator binary were both x86_64. kern.hv_support=1 and emulator -accel-check confirmed Hypervisor.Framework is installed.
- Official Emulator version check and API-30 ARM64 image installation succeeded, but the host and Emulator binary remain the wrong architecture for the pinned ARM64 Host fixture.
- Result: ACCELERATED_BUT_ABI_MISMATCH. It cannot be selected for the primary ARM64 security fixture.

### Safety boundary

- All three reports explicitly show emulator_boot_attempted=false, apk_install_attempted=false, provider_call_attempted=false, binder_acquisition_attempted=false and t287_attempted=false.
- No AVD was created, no emulator was booted, no APK was installed, and no user or Clone data was accessed.
- Mac ARM64 remains pending. Runner selection stays BLOCKED until that candidate's exact report is inspected and all hard eligibility rules pass.


## Final runner matrix evidence — Run #2 completed (2026-12-09)

- Workflow Run #2 (48340510786) completed **SUCCESS**. All five jobs succeeded: contract-tests plus all four candidate probes. The diagnostic workflow did not boot an emulator or install any APK.
- Contract tests: 12/12 PASS.
- Artifacts:
  - Ubuntu ARM64: 16303081944.
  - Ubuntu x86_64: 16303981271.
  - macOS Intel: 16303207140.
  - macOS ARM64: 16304092408; digest sha256:0c3fe99bd6c74e95aee07775fc1ec6f4ce7b68ccecc1aa1d1c0dab6147474909.

### macOS ARM64 — ELIGIBLE

- Runner host: Darwin arm64, 3 CPUs, 7 GiB memory.
- Official Android Emulator package: installed successfully; Android Emulator version 37.3.10.0.
- Emulator executable: Mach-O 64-bit arm64.
- API-30 Google APIs ARM64 system image: installed successfully.
- emulator -accel-check: exit 0; output "Hypervisor.Framework OS X Version 15.8".
- Candidate eligibility: ELIGIBLE_ARM64_ACCELERATED; no eligibility reasons.
- The auxiliary sysctl kern.hv_support probe returned exit 1 / unavailable on this runner, but the Android Emulator's own -accel-check succeeded and is the authoritative acceleration signal for this gate. Do not rely on the unavailable sysctl result as a substitute.
- Strict limitation: this was a capability probe only. No AVD was created, emulator boot was not attempted, PackageManager/ActivityManager runtime stability was not tested, no APK was installed, and no UID/Provider/Binder/T287 activity occurred.

### Final selection

- The only standard GitHub-hosted runner candidate that satisfies Stage 9.75 architecture, official SDK/image, emulator binary and acceleration criteria is macOS ARM64 (macos-15).
- Ubuntu ARM64 remains blocked because the official Android SDK repository did not provide the Emulator package and /dev/kvm was absent.
- Ubuntu x86_64 and macOS Intel both have usable hardware virtualization but have x86_64 host/emulator binaries and cannot validate the pinned ARM64 Host fixture. Ubuntu x86_64 additionally had a missing libpulse.so.0 dependency at Emulator version startup.
- Selection for the next diagnostic phase: macos-15 ARM64 only.
- Stage 9.75 is **COMPLETE for runner capability qualification**. Stage 9.74 is **NOT COMPLETE**; it remains blocked on a separate accelerated emulator boot/stability proof before the smoke installer can run.

### Updated tracking after Run #2

- [x] Run all 4 standard GitHub-hosted runner candidates.
- [x] Verify official Android Emulator executable architecture and version.
- [x] Verify API-30 Google APIs ARM64 image availability.
- [x] Verify hardware acceleration with emulator -accel-check.
- [x] Confirm macos-15 is the sole eligible standard ARM64 candidate.
- [x] Confirm no emulator boot, APK install, Provider call, Binder acquisition or T287 occurred.
- [ ] Run a separate macOS ARM64 emulator stability-only gate. It must not build/install Host, Caller or smoke APKs.
- [ ] Require PackageManager, ActivityManager, zygote and system_server to remain stable across a bounded observation window.
- [ ] Only after stability PASS, resume Stage 9.74 smoke install + numeric UID + uninstall.


## Post-qualification correction — real Emulator launch disproved hosted macOS selection (2026-12-09)

The Stage 9.75 result above is a capability-probe result only. It must not be
read as proof that the hosted macOS VM can actually launch an accelerated
ARM64 guest.

- Stage 9.76 Run #4 (48343400929), job 148450959211, used the selected
  `macos-15` ARM64 runner and passed the Stage 9.76 contract suite and official
  SDK/API-30 ARM64 image installation.
- The real Android Emulator 37.3.10.0 process launched QEMU with
  `-enable-hvf`, but QEMU exited immediately:
  `HVF error: HV_UNSUPPORTED`;
  `qemu-system-aarch64-headless: failed to initialize HVF: Invalid argument`.
- Artifact 16304838849 records `result=BLOCKED`, `boot_completed=false`,
  `samples_expected=13`, `samples_passed=0`; ADB did not become ready.
- No APK install, Provider call, Binder acquisition, AIDL operation or T287
  occurred.
- GitHub's current larger-runner documentation explicitly says nested
  virtualization is not supported on macOS larger runners. GitHub's ARM64
  runner-images issue #14062 records that the hosted ARM64 fleet does not
  expose nested KVM. See:
  https://docs.github.com/en/actions/reference/runners/larger-runners
  https://github.com/actions/runner-images/issues/14062
- Therefore, the earlier `ELIGIBLE_ARM64_ACCELERATED` label is superseded.
  The macOS ARM64 runner is **NOT QUALIFIED** for actual ARM64 Emulator boot.
  `emulator -accel-check` is only a capability hint and is not sufficient
  acceptance evidence.

### Corrected decision

- Stage 9.75 remains complete only as a diagnostic inventory of standard
  hosted candidates; its macOS ARM64 execution selection is invalidated.
- No standard GitHub-hosted ARM64 runner has yet demonstrated an accelerated
  ARM64 guest launch in this project.
- A bare-metal ARM64 host with usable KVM, or an independently proven ARM64
  host with genuine nested virtualization, is now a prerequisite.
- Stage 9.77 owns this runner qualification. Do not retry macOS hosted runners,
  assume KVM exists on hosted ARM64 Linux, use x86_64 KVM for ARM64, or fall
  back to TCG.

### Corrected tracking

- [x] Record Stage 9.76 actual QEMU launch failure and the exact HVF error.
- [x] Review current GitHub documentation on hosted-runner nested virtualization.
- [x] Supersede macOS ARM64's earlier provisional eligibility.
- [ ] Obtain an approved ARM64 host with working KVM/nested virtualization.
- [ ] Qualify actual Emulator launch on that host.
