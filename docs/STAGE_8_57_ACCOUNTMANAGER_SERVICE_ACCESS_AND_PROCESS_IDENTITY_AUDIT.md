# Stage 8.57 — AccountManager Service Access Path and Process Identity Audit

Date: 2026-12-02

## Scope and pinned source

Read-only source audit of the Engine pinned by VeyraVault:
- Repository: `ALEX5402/NewBlackbox`
- Commit: `89b59836c66f173756a4ae258cf379a957649820`

Inspected source:
- `Bcore/src/main/java/top/niunaijun/blackbox/fake/service/IAccountManagerProxy.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/fake/frameworks/BAccountManager.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/fake/frameworks/BlackManager.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/BlackBoxCore.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/SystemCallProvider.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/ServiceManager.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/BlackBoxSystem.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/ProcessRecord.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/app/BActivityThread.java`
- `Bcore/src/main/aidl/top/niunaijun/blackbox/core/system/accounts/IBAccountManagerService.aidl`
- `Bcore/src/main/AndroidManifest.xml`

This is a source audit only. No Engine source or runtime code was modified.

## Verified service access path

1. `HookManager.init()` registers `IAccountManagerProxy` in the BlackBox/server process hook set.
2. `IAccountManagerProxy` replaces the virtual process's Android `Context.ACCOUNT_SERVICE` and routes intercepted account operations through `BAccountManager`.
3. `BAccountManager` inherits `BlackManager`; the latter asks `BlackBoxCore.getService("account_manager")` for the Binder and creates the AIDL interface.
4. `BlackBoxCore.getService()` obtains the service through `ProviderCall.callSafely(ProxyManifest.getBindProvider(), "VM", ...)`.
5. `SystemCallProvider.call("VM")` reads the requested service name, calls internal `ServiceManager.getService(name)`, and places the Binder in the returned Bundle.
6. `ServiceManager` maps `account_manager` to `BAccountManagerService.get()`; `BlackBoxSystem.startup()` also registers that service in its system-service lifecycle.

## External provider boundary

The pinned Engine manifest declares `SystemCallProvider` with:
- authority: `${applicationId}.blackbox.SystemCallProvider`
- `android:exported="false"`

Therefore, an unrelated installed application cannot ordinarily bind/call this provider across the Android application boundary. This finding narrows the threat model: the source inspected does not establish a public, exported provider route for arbitrary third-party apps to obtain the AccountManager Binder.

Do not confuse this provider boundary with per-request authorization inside the Binder service. The virtual app processes execute under the host application's process/UID arrangement, and the intended internal caller path still reaches the same Binder Stub. The Binder service must authenticate each virtual caller from trusted runtime process state; it must not treat a client-provided numeric `userId`, package argument, or Bundle field as identity proof.

The manifest also declares per-process `proxy_content_provider_N` authorities as exported, but their inspected `ProxyContentProvider.call()` handles the process-init method and delegates other methods to `super.call()`. They are not the `SystemCallProvider` service-broker implementation. Their exported status must not be used to claim that they expose the AccountManager Binder.

## Process identity observations

- `BActivityThread.getUserId()` reads `AppConfig.userId`; the static getter returns 0 when no AppConfig is installed. It is client-side process configuration, not an independent server-side authentication check.
- `ProcessRecord` stores package identity through `info.packageName`, virtual user through `userId`, and runtime PID through `pid`. Its `getClientConfig()` passes an AppConfig containing the package, userId and a Binder token (`this`) to the virtual process.
- `BProcessManagerService.startProcessLocked()` constructs the ProcessRecord, records it in process collections, initializes the app process, and later assigns `app.pid` from the proxy process name.
- `attachClientL()` links the client Binder to death and invokes `onProcessDie(record)` when the client Binder dies. `onProcessDie()` removes the record from process maps and the PID list while holding `mProcessLock`.
- `findProcessByPid()` searches `mPidsSelfLocked` under that list monitor. The PID-to-record lookup is therefore the existing source of runtime virtual-process identity, but the prior Stage 8.52/8.53 audits show multiple lock patterns for writers/readers. A new identity snapshot must not introduce an unsafe lock-order inversion or return a stale record across lifecycle changes.
- A PID lookup must fail closed when no live ProcessRecord is found. The legacy fallback in `getBUidByPidOrPackageName(pid, packageName)` returns a package-derived app ID when the PID is unknown; that fallback is unsuitable as an authentication result for AccountManager scope.
- A process-incarnation token is needed for in-flight asynchronous sessions/callbacks so that a later callback cannot silently attach to a replacement process that reused a PID or the same package/user identity.

## Security conclusions

1. The ordinary AccountManager facade is an intercepted Android framework service path, not evidence that the AIDL Binder is publicly exported.
2. The internal service broker provider is non-exported in the pinned manifest; no external-app direct-provider exploit is established by this audit.
3. The AIDL methods still receive client-supplied numeric user IDs. The server must resolve one immutable trusted caller snapshot from Binder PID to a live ProcessRecord and validate the requested scope against it.
4. The trusted snapshot must include at least package name, virtual userId, PID and a process-incarnation token. Durable account ownership remains the composite package + virtual user identity; the process token is only for runtime/callback validity.
5. Unknown PID, stale/dead ProcessRecord, package mismatch, virtual-user mismatch and unauthorized cross-user operations must fail closed.
6. Host/system maintenance calls require a separately defined and narrowly authorized path; do not make a broad fallback that treats an unrecognized caller as privileged.
7. This audit does not prove that the current service has a working cross-Clone exploit. It proves that service-side trust must be designed independently of the client facade and that existing caller fallbacks cannot be reused as authentication.

## Required next work

- Inspect the exact ProcessRecord publication/visibility timing and establish a lock-safe immutable identity snapshot API. Review lock ordering against all audited PID-list writers, including `startProcessLocked`, `onProcessDie`, `killAllByPackageName`, and `killPackageAsUser`.
- Enumerate trusted Host/System callers and their legitimate operations before adding a server-side guard.
- Add synthetic tests for unknown PID, stale ProcessRecord, package mismatch, user mismatch, same-package different-user, different-package same-user, cross-user copy denial, and process-incarnation invalidation.
- Only after that, design one common entry guard and propagate its immutable AccountScope into all direct methods and asynchronous Session callbacks.
- Preserve all legacy `accounts.conf` buckets unchanged; do not migrate, delete, attribute or rewrite account data as part of this stage.

## Validation boundary

- Source inspection only, against the pinned Engine commit above.
- No Engine/AIDL/ProcessManager/AccountManager/CloneStore runtime changes.
- No account, password, token, session or other user data was accessed.
- No tests, build, CI workflow, APK or physical-device validation was run.
- No migration or cleanup was performed.
- VeyraVault changes for this stage are documentation-only on `feat/veyra-vault-product-foundation`.
- PR #4 remains open and Draft; `main` remains untouched.
- Status: `INTERNAL_SERVICE_PATH_MAPPED`; `SYSTEM_CALL_PROVIDER_NON_EXPORTED_CONFIRMED`; `PID_PROCESSRECORD_IDENTITY_PATH_MAPPED`; `SERVER_SIDE_SCOPE_GUARD_NOT_IMPLEMENTED`; `PROCESS_INCARNATION_GUARD_NOT_IMPLEMENTED`; `RUNTIME_VALIDATION_NOT_RUN`.
