# Stage 9.72 — Host/Caller APK signer verification hardening

Status: SPEC COMMITTED FIRST; implementation and CI validation pending.

## Objective
Harden the existing disposable provider-security fixture signer check so the Host and external Caller APKs are each verified by Android apksigner, their embedded V1 signer certificates are compared to the exact disposable JKS aliases used to build them, and the two APK signer identities are proven distinct before either APK is installed.

## Scope
- Test harness and disposable fixture only.
- Preserve the existing repository entry point and CLI contract: scripts/check_provider_fixture_apk_signers.py with required arguments --host-apk, --caller-apk, --workspace, and --android-sdk.
- Preserve current fixture locations, aliases, and Gradle property names:
  - build_workspace/security-fixture-keys/host-security-fixture.jks, alias host-fixture
  - build_workspace/security-fixture-keys/caller-security-fixture.jks, alias caller-fixture
  - securityFixtureHostStorePassword
  - securityFixtureCallerStorePassword
- Add isolated synthetic tests and wire them into the provider fixture workflow before any APK installation or emulator-side caller action.
- Do not access production signing keys, real user credentials, Clone data, app sessions, cookies, or tokens.

## Required behavior
1. Fail closed if either APK, either disposable keystore, Gradle properties file, Android SDK signer tool, keytool, or OpenSSL is missing.
2. Run apksigner verify --verbose for both APKs before parsing signer material.
3. Require exactly one V1 signature entry and exactly one certificate in its PKCS#7 payload per APK. Reject missing, duplicate, malformed, or ambiguous signer entries.
4. Extract certificate DER fingerprints from APK signatures and from the exact JKS aliases; require Host APK = Host alias, Caller APK = Caller alias, and Host != Caller.
5. Never place passwords in process arguments, logs, exception text, or CI output. Read each password from the disposable workspace Gradle properties file, use private temporary password files for keytool -storepass:file, and remove temporary files on success or failure.
6. Apply restrictive permissions to temporary directories and password files where supported.
7. Apply bounded timeouts to external verification commands and emit actionable but non-secret failure reasons.
8. Keep the existing checker filename and CLI invocation unchanged so the current preflight script remains compatible.
9. Unit tests must use synthetic APK/PKCS#7/JKS fixtures and mocked apksigner; they must not install APKs or invoke ContentProvider/Binder operations.
10. Any failure must stop the preflight before installation. No T287 request may be sent by this stage.

## Required tests
- Matching Host/Caller certificates to their respective aliases and distinct from one another.
- Same signer used by both APKs is rejected.
- Host alias mismatch and Caller alias mismatch are rejected.
- Missing V1 entry, multiple V1 entries, and multiple certificates in a PKCS#7 payload are rejected.
- Missing/duplicate required password properties are rejected.
- Escaped Java-properties values are parsed correctly or rejected safely.
- apksigner failure prevents later work.
- Passwords are absent from process arguments and emitted output.
- Temporary password files are removed after success and failure.
- External command timeout fails closed.

## Acceptance criteria
- Existing preflight continues to invoke the same script path and arguments.
- All signer contract tests pass on the hosted runner before any APK installation.
- Python compilation succeeds.
- CI reports the Host and Caller signer checks as PASS only after all certificate comparisons succeed.
- The test harness does not modify production app source, release signing configuration, Clone state, or Engine runtime.
- PR #4 remains open, Draft, unmerged, and based on main. No main-branch or upstream Engine writes.

## Explicit non-goals / gates
- No external ContentProvider call, _Black_|_init_process_ request, Binder method invocation, T287, or AIDL operation.
- No proof of distinct Linux UIDs is inferred from certificate verification.
- No production security approval or runtime isolation claim is made from these tests.
- Real APK and ARM64 emulator validation remains a later, separately gated step after this checker is integrated and CI passes.
