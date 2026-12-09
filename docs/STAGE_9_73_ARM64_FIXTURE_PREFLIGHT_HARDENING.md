# Stage 9.73 — ARM64 Fixture Install Reliability, UID Proof, and Keystore Password Hygiene

Status: SPECIFICATION COMMITTED; implementation not yet started.

## Purpose
Close the specific Stage 9.72 runtime-preflight failure without widening the security test boundary. Run #40 built both disposable APKs and proved the production Release contains no fixture code, but the emulator preflight was blocked during streamed APK installation by Android API 30 PackageInstaller:

`StorageManagerService.allocateBytes()` attempted to call `PackageManagerInternal.freeStorage(...)` on a null reference. The failure occurred before either APK was installed, before UID inspection, and before any Provider request.

## Scope
All changes are limited to the feature-branch test harness and generated disposable fixture workspace. No production application or pinned Engine source changes are permitted.

### 1. Non-streaming installation fallback
- Change the dual-APK preflight to install the Host and Caller with `adb install --no-streaming` (preserving existing `-t` / `-r` flags as applicable).
- The preflight must fail closed if either install fails. It must not silently retry with streamed installation.
- Record the exact install mode in the bounded report.
- Keep cleanup ownership flags accurate: mark a package installed only after adb confirms success.

### 2. Numeric distinct-UID assertion
- Parse PackageManager's `pm list packages -U` output for the exact Host and Caller package IDs.
- Require exactly one valid decimal UID for each package; reject missing, malformed, duplicate or ambiguous records.
- Require Host UID != Caller UID. Record both numeric UIDs and `distinct_uids=true` only after the comparison passes.
- Remove any success text that claims distinct UIDs unless this numeric assertion has passed.
- Do not use app-visible/hooked UID APIs; this is OS PackageManager metadata from the disposable emulator.

### 3. Ephemeral keystore password hygiene
- Replace `-storepass <secret>` and `-keypass <secret>` command-line arguments in fixture keystore generation with private temporary password files and keytool's file password options.
- Create password files with restrictive permissions (0600 where supported), keep them inside a private temporary directory, and remove them on success and all failure paths.
- Never print password contents or include them in process arguments, logs, exception messages or reports.
- Keep per-run random fixture passwords and existing disposable-workspace-only behavior.
- Do not alter release signing keys or repository secrets.

## Required tests
- Shell contract verifies both fixture installs use non-streaming mode and that no streaming retry exists.
- UID parser tests: distinct valid UIDs pass; equal UIDs, missing package, malformed UID, duplicate package record and ambiguous UID fail closed.
- Integration/source contract verifies the distinct-UID check occurs before Host/Caller activity launch and before any Provider interaction.
- Keystore tests mock keytool and assert file-based password flags are used, raw passwords are absent from argv, password files are restrictive and removed after success, keytool failure and timeout.
- Existing signer, plugin-order and emulator-runner contract tests remain in the workflow and must pass before fixture preparation.

## Safety gates / explicit exclusions
- No `ContentProvider.call()`, no `_Black_|_init_process_` request, no Binder acquisition, no AIDL call and no T287 in this stage.
- Do not inspect or access real Clone data, app data, account/session contents, credentials, cookies or tokens. Use only disposable synthetic Host/Caller packages.
- No production APK installation, no production source patch, no change to the pinned Engine commit `89b59836c66f173756a4ae258cf379a957649820`.
- Do not infer security safety from successful APK build, Release isolation, signer verification or UID separation alone.

## Acceptance criteria
1. All synthetic contract tests pass in CI.
2. Both disposable APKs install successfully on the pinned ARM64 API 30 emulator using non-streaming install.
3. PackageManager returns one unambiguous numeric UID per fixture package and the values differ.
4. Host Engine startup and existing read-only P0/P25/P49 metadata preflight pass without any Provider call or Binder request.
5. The production Release isolation check remains PASS.
6. Keystore password material is never exposed in process arguments or logs and temporary files are cleaned on every exit path.
7. Evidence artifact is uploaded with bounded reports and synthetic APKs only.

## Rollback and change control
- Revert only the Stage 9.73 test-harness commits on `feat/veyra-vault-product-foundation`; do not alter `main` or upstream.
- PR #4 must remain open, Draft, and unmerged, with base `main`.
- Do not push while a relevant workflow run is active because the workflow concurrency group cancels in-progress runs.
- Stage 9.73 completion does not authorize T287. T287 remains a separately gated, one-shot external-UID test requiring explicit review of the completed evidence.
