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
