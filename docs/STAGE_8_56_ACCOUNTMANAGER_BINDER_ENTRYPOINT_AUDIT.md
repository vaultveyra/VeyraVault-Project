# Stage 8.56 — AccountManager Binder Entry-Point and Facade Trust Audit

Date: 2026-12-02
Status: **READ-ONLY SOURCE AUDIT COMPLETE — SERVER-SIDE CALLER SCOPE VALIDATION NOT PRESENT CONSISTENTLY**
Pinned Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`
VeyraVault branch at audit start: `feat/veyra-vault-product-foundation`

## 1. Scope and evidence

Inspected the pinned Engine source:
- `Bcore/src/main/aidl/top/niunaijun/blackbox/core/system/accounts/IBAccountManagerService.aidl`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/accounts/BAccountManagerService.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/fake/frameworks/BAccountManager.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/ServiceManager.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/BlackBoxSystem.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/ProcessRecord.java`
- `Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java`

This is source-level evidence only. No account data, credentials, tokens, sessions, user data or production app data were read or changed. No Engine or VeyraVault runtime source was changed in this audit.

## 2. Binder surface confirmed

`BAccountManagerService` directly extends `IBAccountManagerService.Stub`. The AIDL exposes direct credential, account mutation, account enumeration, visibility, token, listener and asynchronous authenticator operations. The service is registered by `BlackBoxSystem` and cached by `ServiceManager` under `account_manager`.

The fake-framework `BAccountManager` facade generally supplies `BActivityThread.getUserId()` as the AIDL userId. This is a client-side convenience, not a server-side authentication boundary: the service must independently derive the caller's trusted package and virtual user from the Binder caller's live ProcessRecord. Direct Binder callers must not be able to select another package's scope by supplying an arbitrary userId or Bundle value.

## 3. Confirmed direct-entry findings

The following service methods consume the supplied numeric userId and access account state without resolving a trusted caller scope in the method body:

- Secret reads: `getPassword`, `getUserData`, `peekAuthToken`.
- Secret/account writes: `addAccountExplicitly`, `addAccountExplicitlyWithVisibility`, `setAuthToken`, `setPassword`, `clearPassword`, `setUserData`.
- Account mutation: `removeAccountExplicitly`, `removeAccountAsUser`, `copyAccountToUser`.
- Token operations: `invalidateAuthToken`, persistent token read/write paths.
- Enumeration: `getAuthenticatorTypes`, `getAccountsAsUser`, `getAccountsForPackage`, `getAccountsByTypeForPackage`, `getAccounts`.
- Visibility: `setAccountVisibility`, `getAccountVisibility`, `getAccountsAndVisibilityForPackage`.
- Asynchronous operations: `getAuthToken`, `addAccount`, `addAccountAsUser`, `updateCredentials`, `editProperties`, `confirmCredentialsAsUser`, `getAuthTokenLabel`, `copyAccountToUser`.

Specific evidence:
- `getPassword` and `getUserData` log Binder UID/PID but then select `getUserAccounts(userId)`; the log is not validation.
- `getAccountsForPackage` and `getAccountsByTypeForPackage` use the caller-supplied target packageName for visibility filtering without establishing that it is the authenticated virtual caller.
- `getAccountsAsUser` returns the account-type entries from the numeric bucket without package visibility filtering in this service method.
- `getAccounts(int userId, String opPackageName)` ignores opPackageName and returns all accounts in that numeric bucket.
- `getAuthToken` reads `AccountManager.KEY_ANDROID_PACKAGE_NAME` from loginOptions for custom-token cache identity; this value is request metadata and is not independently authenticated against ProcessRecord in this method.
- `copyAccountToUser` accepts separate source and target user IDs and performs asynchronous authenticator work without a caller-scope/privileged-cross-user authorization check in the inspected service method.
- `getCallingPackageName()` resolves Binder PID through ProcessManager, but the helper is only used in selected account-listing paths. It is not a common entry guard.
- `registerAccountListener`, `unregisterAccountListener` and `updateAppPermission` are empty in this pinned source; they are not functioning isolation controls.

The existing facade's use of `BActivityThread.getUserId()` does not cure these server-side gaps. All Binder entry points need an explicit policy for virtual-app calls versus trusted host/system calls.

## 4. Async boundary

`Session` retains a `BUserAccounts` reference and userId-derived state. Its callbacks execute after the initiating Binder transaction has ended. The current Session constructor does not carry an immutable composite AccountScope or a process-incarnation token. Callback code must not re-read Binder caller identity and accidentally attribute the authenticator's or host's Binder identity to the original app.

The required design is to capture one immutable trusted scope synchronously at entry, then carry it explicitly through Session, authenticator callback, storage, cache and final response paths. Callback validation must use the captured operation identity and its lifecycle token, not a fresh Binder PID lookup.

## 5. Risk classification and required design actions

1. **Credential confidentiality/integrity:** direct password, userData and persistent token methods need authenticated scope checks before storage access.
2. **Cross-package enumeration:** package-argument listing methods and unfiltered account enumeration require authenticated caller identity and separate target-package authorization where applicable.
3. **Cross-user operations:** `copyAccountToUser` and any privileged cross-user API need a separate explicit authorization path; ordinary app calls must match the captured virtual userId.
4. **Bundle spoofing:** Bundle package names must never define caller identity.
5. **Async confusion:** Session and callbacks need immutable captured scope and process-incarnation validation.
6. **Host/system callers:** explicitly classify trusted internal callers; do not reject them by pretending they are virtual apps, and do not let their exception weaken ordinary virtual-app checks.
7. **Cache symmetry:** lookup, invalidation, password change, account removal and package cleanup must use the same composite scope predicate.
8. **Legacy storage:** do not migrate, reinterpret, delete or rewrite ambiguous numeric-only `accounts.conf` buckets in this stage.

## 6. Required synthetic contract tests

Before implementation approval, add isolated tests proving:
- every AIDL entry point either resolves trusted scope or is explicitly host/system-only;
- mismatched userId, missing/stale PID record and package spoof fail before storage access;
- direct password/userData/token reads and writes cannot cross package or user scopes;
- target package parameters cannot replace caller identity;
- `getAccountsAsUser` and `getAccounts` cannot leak another package's account list;
- `copyAccountToUser` is denied to ordinary app callers unless a separately authorized policy allows it;
- asynchronous callback retains the original scope after the Binder entry returns;
- cache lookup and every eviction/invalidation path are symmetric;
- legacy numeric buckets remain byte-for-byte unchanged and inaccessible as package-owned data.

Use disposable package identities, fake Account values and sentinel secrets only. Do not use any real user credentials or accounts.

## 7. Acceptance boundary and non-actions

This stage records additional source evidence and a complete Binder-surface audit. It does not implement AccountScope, ProcessManager snapshot APIs, account partitioning, AIDL changes, Session changes, authorization, migration, Clone-generation identity or UI changes. No tests, build, CI, APK, emulator or physical-device validation were run by this source audit.

Pinned Engine source may differ from the actual VeyraVault workspace if the pin changes; implementation must re-verify the exact source and workspace before editing.

PR #4 must remain **Open + Draft + Unmerged**. Do not merge or modify `main`.
