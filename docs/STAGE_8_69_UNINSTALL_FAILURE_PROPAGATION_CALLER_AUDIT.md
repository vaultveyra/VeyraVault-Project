# Stage 8.69 — Uninstall Failure Propagation Caller Audit

Date: 2026-12-02

## Scope

Read-only audit of uninstall call paths in the pinned Engine source:
`ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`.

VeyraVault cleanup preparation transformation inspected at branch commit `1186c0eed6ce00ec2436cb2522df045aae29f19c`.

No runtime change was made.

## Critical finding: fail-closed early return is not caller-visible

The preparation transformation changes the cleanup failure branch in both:
- `BPackageManagerService.uninstallPackageAsUser(String, int)`
- `BPackageManagerService.uninstallPackage(String)`

to an early `return;`.

Both service methods have `void` return types and their AIDL declarations are also `void`.

Therefore the early return prevents later destructive metadata operations in the service method, but it does not communicate a cleanup failure as a result to the caller. A normal Binder call can return without a RemoteException even though cleanup was rejected.

## Per-user UI path — upstream sample app, not VeyraVault's caller

The pinned upstream repository contains `app/src/main/java/top/niunaijun/blackboxa/data/AppsRepository.kt`. Its `unInstall` method unconditionally updates its app-sort list, scans users and posts success after the void call. This is a real defect candidate in that upstream sample UI path because the early return is not an exception.

**Important scope correction:** VeyraVault does not use this upstream `AppsRepository` UI path. Its app module has its own `Engine.uninstallClone` and `MainActivity` flow. That VeyraVault-specific flow is audited in Stage 8.70 and performs post-call Engine state and data-directory readback before deleting its Clone registry record. Therefore the upstream sample-app false-success finding must not be presented as a reproduced or established VeyraVault UI defect.

The shared lower-level Engine path still uses void AIDL/service/wrapper methods, so callers that do not independently verify the postcondition cannot distinguish a silent cleanup-failure return from success.

## Full-package path

Pinned Engine `BPackageManagerService.uninstallPackage(String)` is exposed through:
- AIDL `void uninstallPackage(String packageName)`;
- fake-framework `BPackageManager.uninstallPackage(String)`, which catches/logs `RemoteException` and returns void;
- `BlackBoxCore.uninstallPackage(String)`, which returns void.

The repository search found the public forwarding wrappers and AIDL/service declaration. No matching app UI caller was identified in the search results for this pinned source. This does not prove no reflective/external caller exists.

The full-package preparation early return similarly has no typed result path to report failure.

## Adjacent clear-data issue

The preparation transformation changes a non-zero clear result into `IllegalStateException` in the service. This is different from the uninstall early returns and may be observable as a failed Binder transaction/runtime exception, but the UI repository wrapper and AIDL exception behavior still require dedicated integration verification. Do not assume it has the same result semantics as a typed AIDL return.

## Consequences and scope

- The upstream sample UI can show false success because it trusts the void call; this is not VeyraVault's actual app flow.
- The Engine's void API remains ambiguous for generic callers. VeyraVault currently mitigates this with explicit postcondition verification in `Engine.uninstallClone` (Stage 8.70).
- AIDL-level typed results may still be useful for other Engine consumers, but changing the interface is not justified for VeyraVault until the verified wrapper and all actual callers have been evaluated.

## Recommended result contract (design only)

Prefer a typed result across all layers rather than a silent return:

`UninstallResult` or stable integer/status parcelable with:
- SUCCESS
- NOT_INSTALLED / NO_OP (explicitly defined)
- CLEANUP_FAILED
- PARTIAL_CLEANUP_RECOVERY_REQUIRED
- SERVICE_UNAVAILABLE

Include packageName, userId for per-user operation, operation token/generation where relevant, and a safe diagnostic code. Do not expose private filesystem paths or secrets in UI messages.

Required propagation:
1. Engine service returns a typed result; full-package operation must also return an aggregate result.
2. AIDL contract is updated with a compatible Parcelable/structured result or stable status code; update all implementations and callers.
3. Fake-framework wrapper returns the service result and distinguishes RemoteException/service unavailable from cleanup failure.
4. BlackBoxCore returns the result unchanged.
5. AppsRepository updates sort list and posts success only for confirmed SUCCESS/defined NO_OP.
6. On CLEANUP_FAILED/PARTIAL_CLEANUP_RECOVERY_REQUIRED, retain local app list, show a failure/recovery-needed state, and refresh authoritative installed state.
7. For multi-user uninstall, report partial progress explicitly; do not represent earlier successful users as rolled back.
8. Tests cover service result, Binder/AIDL transport, wrapper propagation, repository state mutation and UI message.

## Compatibility and migration gate

Changing AIDL method return types may alter generated Binder transaction contracts and all call sites must be updated together. Do not implement as an isolated Engine patch. Audit API usage, build variants, any external consumers and versioned persisted state before changing signatures.

Do not rely solely on throwing an unchecked exception from the service as the final contract: exception behavior through Binder and wrappers must be tested, and broad catch blocks may mask it. A typed result is the preferred explicit contract.

## Required tests before implementation approval

- Per-user cleanup failure produces CLEANUP_FAILED or PARTIAL_CLEANUP_RECOVERY_REQUIRED at AppsRepository.
- AppsRepository does not remove sort metadata or post success on failure.
- Success updates sort metadata and success message exactly once.
- Service unavailable / RemoteException is not reported as success.
- Full-package failure returns aggregate failure and preserves metadata.
- Multi-user partial progress is represented accurately.
- Repeated requests with same operation token are safe and do not duplicate destructive work.
- Clear-data failure propagates through Binder and repository as failure.
- User-facing UI can distinguish retryable failure from recovery-required state.

## Validation boundary

- Pinned source call chain and repository uninstall method inspected.
- Search results used to locate direct wrapper/service references; search completeness is not guaranteed.
- No AIDL, Engine, runtime, repository, UI, workflow or preparation-script change.
- No fixture, Build, CI, APK, emulator or physical-device execution.
- No app-private, account, credential, token or session data accessed.
- No deletion or cleanup.
- PR #4 remains open and Draft; `main` unchanged.

Status: `VOID_UNINSTALL_EARLY_RETURN_NOT_CALLER_VISIBLE`; `PER_USER_UI_CAN_REPORT_FALSE_SUCCESS_ON_CLEANUP_FAILURE`; `LOCAL_SORT_METADATA_MUTATION_MUST_WAIT_FOR_CONFIRMED_SUCCESS`; `TYPED_RESULT_CONTRACT_DESIGNED_NOT_IMPLEMENTED`; `IMPLEMENTATION_GATE_NOT_PASSED`.


## Stage 8.70 scope correction (2026-12-02)

The previous section about `AppsRepository.unInstall` described the pinned upstream sample application. It did not describe VeyraVault's own `MainActivity` call path. VeyraVault-specific source inspection found a separate postcondition guard in `Engine.uninstallClone`: it requires both Engine metadata to report the package absent and all managed package/user data directories to be confirmed absent. Single and batch UI flows retain the Clone registry if that guard fails. See `docs/STAGE_8_70_VEYRAVAULT_UNINSTALL_POSTCONDITION_AND_AIDL_COMPATIBILITY_AUDIT.md`.

Accordingly, the prior claim that VeyraVault itself can currently show false uninstall success from the void return is withdrawn. The upstream sample-app issue remains scoped to that sample app only.
