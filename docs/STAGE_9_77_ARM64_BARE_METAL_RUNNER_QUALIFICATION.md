# Stage 9.77 — ARM64 bare-metal runner qualification

Date: 2026-12-09
Status: SPEC FIRST / NO RUNNER SELECTED / BLOCKED ON HARDWARE ACCESS
Target branch: feat/veyra-vault-product-foundation
PR #4 invariant: OPEN + DRAFT + UNMERGED; base main
Engine pin: 89b59836c66f173756a4ae258cf379a957649820
Parent: docs/STAGE_9_76_ARM64_EMULATOR_STABILITY_ONLY_GATE.md

## 1. Purpose

Establish a genuine, same-architecture accelerated Android Emulator execution
host for the pinned ARM64 security fixture. Stage 9.76 proved that a successful
`emulator -accel-check` result is not sufficient to prove that nested
virtualization can actually launch the ARM64 QEMU guest.

This stage qualifies infrastructure only. It does not install an APK or call
the VeyraVault Engine Provider.

## 2. Evidence requiring this stage

- Stage 9.75 runner-matrix Run #2 (48340510786) selected `macos-15` ARM64
  because the official Emulator binary and API-30 ARM64 image were present and
  `emulator -accel-check` returned success with Hypervisor.Framework.
- Stage 9.76 Run #4 (48343400929), job 148450959211, artifact 16304838849,
  disproved that selection: the real QEMU launch terminated with
  `HVF error: HV_UNSUPPORTED` and
  `qemu-system-aarch64-headless: failed to initialize HVF: Invalid argument`.
- Stage 9.76 report: `result=BLOCKED`, `boot_completed=false`,
  `samples_passed=0`; ADB never became ready. No APK, Provider, Binder,
  AIDL or T287 action occurred.
- The artifact's actual emulator command included `-enable-hvf`; the
  accelerator check was therefore a false-positive for usable nested
  virtualization on that hosted VM.

## 3. Verified infrastructure constraints

The following sources were reviewed on 2026-12-09:

- GitHub's larger-runner reference explicitly states that nested
  virtualization is not supported on macOS larger runners because of Apple's
  Virtualization Framework limitation:
  https://docs.github.com/en/actions/reference/runners/larger-runners
- GitHub's hosted-runner concepts document says nested VM use is experimental,
  unsupported and without stability/performance/compatibility guarantees:
  https://docs.github.com/en/actions/concepts/runners/github-hosted-runners
- GitHub's ARM runner-images issue #14062 reports that the GitHub-hosted ARM64
  fleet does not expose a nested KVM device; the only path identified there for
  accelerated ARM64 guests is a self-hosted bare-metal ARM64 runner (or an
  ARM64 host that genuinely exposes nested virtualization):
  https://github.com/actions/runner-images/issues/14062
- The recorded Stage 9.76 runtime trace independently confirms that the
  selected `macos-15` runner cannot launch this ARM64 guest despite
  `-accel-check` succeeding.

Consequences:

- Do not retry `macos-15`, `macos-15-xlarge` or another hosted macOS
  runner on the assumption that more CPU/RAM resolves nested virtualization.
- Do not assume a GitHub-hosted ARM64 Ubuntu runner exposes `/dev/kvm`.
- An x86_64 KVM host cannot hardware-accelerate the ARM64 guest required by
  this fixture. Do not silently substitute TCG or translate the Host ABI.
- Do not treat `-accel-check` as a sufficient acceptance test.

## 4. Candidate host requirements

A candidate may proceed only when all requirements are verified before it is
registered as a CI runner:

1. Physical/bare-metal ARM64 host, or a separately documented ARM64 host that
   has genuine nested virtualization enabled and exposes KVM to the runner.
2. Linux ARM64 kernel and usable `/dev/kvm` device. Record the device type,
   permissions, runner-user access and successful KVM API probe without
   exposing unrelated host inventory.
3. Official Android SDK Emulator executable is native ARM64 and the exact
   API-30 Google APIs ARM64 image is available.
4. The Emulator is launched with acceleration forced on. Actual QEMU process
   launch must succeed; an `-accel-check` result alone is insufficient.
5. The emulator process stays alive, ADB reports the expected device, and
   `sys.boot_completed=1` is observed within the bounded launch timeout.
6. All logs/artifacts are bounded and contain no runner registration token,
   credentials, private keys, personal data or unrelated host data.

If the host is not ARM64, `/dev/kvm` is absent/unusable, actual QEMU launch
fails, or any result is ambiguous, mark the candidate BLOCKED and stop.

## 5. Self-hosted runner security controls

No self-hosted runner is to be registered or provisioned automatically by
this stage. It requires a separately approved, user-controlled host.

Before any runner is registered:

- Use a dedicated machine or disposable clean VM only if it truly exposes
  nested ARM64 KVM; do not assume a VM does.
- Restrict the runner to this repository and a dedicated label such as
  `veyra-arm64-kvm-security`.
- Do not run pull-request code or untrusted branch content on this runner.
  The qualification workflow must be manual-only and branch-restricted.
- Keep the runner registration token ephemeral and out of files, logs,
  command-line history, workflow outputs and artifacts.
- Do not place application signing keys, release keystores, personal files,
  production app data or secrets on the runner.
- Prefer ephemeral runner lifecycle or guaranteed cleanup after each job.
- Do not add a paid cloud runner or purchase hardware without an explicit
  cost/ownership decision.

## 6. Allowed qualification actions

After a candidate host is available and the workflow security controls are
reviewed, a later implementation may:

- run a bounded architecture/KVM/SDK preflight;
- create one uniquely named disposable AVD;
- run the official ARM64 Emulator with hardware acceleration forced on;
- prove actual process start, ADB readiness and Android boot completion;
- upload a bounded report containing only the required pass/fail evidence;
- clean up only the AVD and files created by the qualification job.

This stage is not authorized to install the smoke APK or Host/Caller APKs.
A successful launch qualification only makes the candidate eligible for
Stage 9.76 stability re-test; it does not itself satisfy Stage 9.76.

## 7. Prohibited actions

- No APK install/uninstall, no UID test, no app launch.
- No Provider.call, no `_Black_|_init_process_` request, no Binder acquisition,
  no returned-object/AIDL operation and no T287.
- No production source, application manifest, Provider, Binder, AIDL or
  pinned Engine source modification.
- No x86_64 ABI substitution, unofficial emulator binary, TCG fallback or
  reduced acceptance threshold.
- No self-hosted runner registration, paid resource provisioning or hardware
  purchase without explicit user-controlled setup/approval.
- No changes to VeyraVault `main`, upstream NewBlackbox, PR base, PR state or
  PR draft/merge status.
- No real clone/app/session/account data, credentials, cookies or tokens.

## 8. Acceptance criteria

- The runner host is demonstrably ARM64.
- KVM device and API are actually usable by the runner user.
- Official native ARM64 Emulator and API-30 ARM64 image are present.
- The real Emulator/QEMU process starts with hardware acceleration forced on.
- ADB readiness and Android boot completion occur within bounded time.
- The candidate report is secret-free and uploaded successfully.
- The candidate is only marked QUALIFIED_FOR_STAGE_9_76; no later stage is
  automatically started.
- PR #4 is verified OPEN + DRAFT + UNMERGED with base main.

## 9. Tracking

- [x] Record Stage 9.76 real-launch failure and exact HVF error.
- [x] Review current GitHub documentation and ARM64 hosted-runner constraints.
- [x] Reject `-accel-check` as sole evidence of usable nested virtualization.
- [ ] Obtain an approved bare-metal ARM64 host with usable KVM, or a host with
      independently proven ARM64 nested virtualization.
- [ ] Review and enforce dedicated self-hosted runner security controls.
- [ ] Implement a manual-only, branch-restricted launch-qualification workflow.
- [ ] Prove actual QEMU launch, ADB readiness and boot completion.
- [ ] Only after qualification, rerun Stage 9.76; only after Stage 9.76 PASS
      may the separate Stage 9.74 smoke/install/UID gate be reconsidered.

## 10. Decision

Stage 9.77 remains BLOCKED until an eligible host exists. No paid resource,
runner registration, hardware purchase, ABI downgrade or security test
escalation is authorized by this specification alone.
