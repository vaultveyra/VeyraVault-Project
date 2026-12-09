# Stage 9.74 — Android 11 ARM64 PackageInstaller preflight repair

Status: IMPLEMENTED WITH A FAIL-CLOSED BLOCKER — latest CI exposed a two-read password-file formatting defect in the synthetic smoke APK signer input; apply a narrowly scoped harness-only correction.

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
