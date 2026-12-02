# Stage 8.44 — Pinned Engine AccountManager direct-API scope audit
Date: 2026-12-02
Status: READ-ONLY SOURCE AUDIT COMPLETE — PACKAGE-SCOPED STORAGE NOT IMPLEMENTED
Pinned Engine: ALEX5402/NewBlackBox@89b59836c66f173756a4ae258cf379a957649820
PR #4: OPEN + DRAFT + UNMERGED; base main

## 1. Files and evidence
Inspected at the exact pinned Engine commit:
- Bcore/src/main/java/top/niunaijun/blackbox/core/system/accounts/BAccountManagerService.java
- Bcore/src/main/java/top/niunaijun/blackbox/core/system/accounts/BUserAccounts.java
- Bcore/src/main/java/top/niunaijun/blackbox/core/system/accounts/BAccount.java
- Bcore/src/main/java/top/niunaijun/blackbox/core/system/accounts/TokenCache.java
- Bcore/src/main/aidl/top/niunaijun/blackbox/core/system/accounts/IBAccountManagerService.aidl

This is source evidence only. No Engine source, runtime, CloneStore, account, credential, token, session, profile or user data was changed or accessed.

## 2. Confirmed persistent storage key is numeric userId only
- BAccountManagerService.mUserAccountsMap is Map<Integer, BUserAccounts>.
- loadAccounts() restores a HashMap<Integer, BUserAccounts> from accounts.conf; saveAllAccounts() writes the same numeric-keyed map through AtomicFile.
- getUserAccounts(int userId) looks up and creates entries solely by numeric userId.
- BUserAccounts contains userId and a list of BAccount records; it has no virtual package identity.
- BAccount contains Account, password, accountUserData, visibility and authTokens; it has no packageName owner field.
- Therefore persistent password, user-data, visibility and auth-token data are nested under the shared numeric user bucket, not under (packageName,userId).

## 3. Direct API findings
The following service methods resolve the numeric-only getUserAccounts(userId) bucket:
- getPassword / readPasswordInternal
- getUserData / readUserDataInternal
- peekAuthToken / setAuthToken
- setPassword / clearPassword
- setUserData
- addAccountExplicitly / addAccountExplicitlyWithVisibility / addAccountInternal
- removeAccountAsUser / removeAccountExplicitly / removeAccountInternal
- invalidateAuthToken
- accountAuthenticated
- getAuthToken and its persistent read/write helpers
- updateCredentials, addAccount, editProperties, getAuthTokenLabel and their Session callbacks
- copyAccountToUser uses numeric source and target buckets.

This confirms that package-aware enumeration is not a credential-isolation boundary.

## 4. Package identity and visibility findings
- getCallingPackageName() derives the package from Binder.getCallingPid() -> BProcessManagerService.findProcessByPid() -> ProcessRecord.getPackageName().
- In this source, that helper is used by getAccountByTypeAndFeatures() and getAccountsByFeatures() listing paths. It is not applied consistently to the direct credential/token methods listed above.
- getAuthToken() instead reads AccountManager.KEY_ANDROID_PACKAGE_NAME from loginOptions Bundle as callerPkg for the custom-token cache path. That value is not independently authenticated against ProcessRecord in this method.
- getAccountsForPackage() and getAccountsByTypeForPackage() accept packageName as an AIDL method argument and use it to check visibility; the service method itself does not establish that the supplied package equals the authenticated virtual caller.
- getAccountsAsUser() enumerates the numeric bucket by account type without applying package visibility in this service method. Any future package-scoped design must audit the facade/authorization contract rather than assuming this method is safe because other listing methods filter visibility.

## 5. Token cache is only partially package-scoped
- TokenCache stores userId, Account, token type, packageName and token value.
- readCachedTokenInternal() matches userId + Account + token type + packageName. This is a package-aware custom-token cache lookup.
- Persistent BAccount.authTokens remain stored inside the numeric-only BUserAccounts bucket and are read by readAuthTokenInternal() without package identity.
- invalidateAuthToken() removes matching cache entries by account type + userId + token value, without packageName.
- setPassword() removes cache entries by Account + userId, without packageName.
- Consequently cache lookup has a package component, but invalidation boundaries are broader and persistent token storage is not package-scoped. Both paths need separate synthetic tests and a unified identity contract.

## 6. Lifecycle and callback observations
- onPackageUninstalled(packageName, isRemove, userId) reloads authenticator metadata; it does not delete or re-key the numeric AccountManager bucket.
- Session objects retain a BUserAccounts reference and userId-derived state. Authenticator callbacks, result handling, last-authenticated-time updates and account-removal callbacks must retain the originating trusted package+user identity through asynchronous re-entry.
- mSessions is a service-level map of active Session objects, not a package/user storage partition. The Session's BUserAccounts reference alone does not add package identity.
- mAuthenticatorCache is keyed by account type and is service-global; authenticator package binding/ownership must be reviewed separately when designing package-scoped sessions.
- updateAppPermission(), registerAccountListener(), and unregisterAccountListener() are empty in this pinned source; do not describe them as functioning isolation controls.

## 7. Required next design boundary
Any future prototype must:
1. Introduce a trusted immutable identity object (virtualPackageName, virtualUserId) derived from authenticated ProcessRecord for virtual-app calls.
2. Reject unknown PID, missing ProcessRecord, package mismatch, invalid userId and caller-supplied identity spoofing before accessing storage.
3. Partition all persistent and in-memory account state by the same composite identity, including account visibility, passwords, userData, persistent authTokens, TokenCache, invalidation, permission state, listeners and Session callback/re-entry context.
4. Define safe behavior for system/host-originated calls separately; never misclassify the host process as a virtual app.
5. Keep ambiguous legacy numeric-only accounts.conf buckets byte-for-byte unchanged and inaccessible as a package-owned bucket until a separately approved ownership/migration plan exists.
6. Explicitly address same-package/same-userId reuse after package uninstall; the package monitor currently does not remove the old bucket.
7. Test only synthetic package names, fake Accounts and sentinel credentials/tokens in an isolated Engine workspace. No production account data.
8. Obtain a compatible pinned-Engine runtime target; generated Stub/Proxy inspection or source-contract PASS is not live Binder proof.

## 8. Status
- Numeric-only persistent AccountManager bucket: SOURCE_CONFIRMED.
- Direct credential APIs package-scoped: NO.
- Package-aware listing: PARTIAL; selected methods derive caller package, others accept package argument or enumerate numeric bucket.
- Custom TokenCache lookup: PACKAGE_AWARE; invalidation remains broader.
- Persistent authTokens: NUMERIC_USER_BUCKET_ONLY.
- Session/callback identity propagation: NOT_PROVEN / REQUIRES DESIGN.
- Package-scoped AccountManager storage: DESIGN ONLY / NOT IMPLEMENTED.
- Legacy ambiguous bucket ownership: UNRESOLVED / PRESERVE ONLY.
- Same-package identity reuse lifecycle: OPEN BLOCKER.
- No tests/build/CI/APK/device execution in this audit.
