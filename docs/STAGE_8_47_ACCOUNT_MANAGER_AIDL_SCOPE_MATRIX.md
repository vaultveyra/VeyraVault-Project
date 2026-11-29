# Stage 8.47 — Complete AccountManager AIDL-to-storage scope matrix

Status: **read-only source inventory complete; CI source-contract implementation pending. No Engine runtime/AIDL behavior or account data was changed.**

Repository: `vaultveyra/VeyraVault-Project`  
Feature branch: `feat/veyra-vault-product-foundation`  
Pinned upstream Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

## Product and security invariants

- Keep `virtualUserId` as the existing logical Space identity. Different application packages may intentionally have the same numeric Space/userId.
- Preserve CloneStore's existing composite Clone identity `(packageName, userId)` and package-scoped allocation. Do not globally renumber Space IDs or switch allocation policy to work around Engine AccountManager.
- The required caller scope for future AccountManager operations is the immutable trusted tuple `(virtualPackageName, virtualUserId)`.
- A package argument that identifies a *target visibility package* is not the same thing as the trusted identity of the Binder caller.
- Legacy `accounts.conf` data is keyed by numeric userId and has no authoritative package owner when multiple packages share that number. Ambiguous buckets remain byte-for-byte preserved and unresolved.

## Source provenance and inventory

This review reads the exact immutable Engine pin listed above, not a moving upstream branch.

Files inspected:

- `IBAccountManagerService.aidl`
- `BAccountManagerService.java`
- `BUserAccounts.java`
- `BAccount.java`
- `TokenCache.java`
- `BAccountManager.java`
- `IAccountManagerProxy.java`
- `ProcessRecord.java`
- `BProcessManagerService.java`

The immutable upstream AIDL at the pinned Engine commit declares **34 active methods**. Commented-out declarations (`hasAccountAccess`, `createRequestAccountAccessIntentSenderAsUser`, and `onAccountAccessed`) are not active transactions and are excluded.

The prepared VeyraVault build workspace intentionally adds **one VeyraVault-only AIDL extension** after the exact upstream checkout: `int[] getKnownAccountUserIds();`. It is inserted by `scripts/prepare_workspace.py:harden_account_manager_id_inventory()` as the Stage 8.38 read-only numeric AccountManager bucket inventory. Therefore the actual prepared build interface has **35 active methods = 34 pinned upstream methods + 1 documented VeyraVault overlay extension**. The extension is not part of the upstream commit and must be audited separately from the 34 base methods.

## Complete active AIDL method matrix

| # | AIDL method | Current source path / behavior | Scope finding |
|---:|---|---|---|
| 1 | `getPassword` | `getUserAccounts(userId)` → account password | Numeric bucket; no package scope |
| 2 | `getUserData` | `getUserAccounts(userId)` → account userData | Numeric bucket; no package scope |
| 3 | `getAuthenticatorTypes` | Scans accounts in `getUserAccounts(userId)` | Numeric bucket |
| 4 | `getAccountsForPackage` | Numeric bucket; filters visibility using explicit `packageName` | Target-package visibility is not caller identity |
| 5 | `getAccountsByTypeForPackage` | Numeric bucket; filters visibility using explicit `packageName` | Target-package visibility is not caller identity |
| 6 | `getAccountsAsUser` | Returns accounts from `getUserAccounts(userId)` | Numeric bucket enumeration |
| 7 | `getAccountByTypeAndFeatures` | Numeric bucket + `getCallingPackageName()` | Binder-derived package only; requested userId is not validated against ProcessRecord |
| 8 | `getAccountsByFeatures` | Numeric bucket + `getCallingPackageName()` | Same userId validation gap |
| 9 | `addAccountExplicitly` | Delegates to `addAccountExplicitlyWithVisibility` | Numeric bucket write |
| 10 | `removeAccountAsUser` | Numeric bucket + asynchronous `RemoveAccountSession` | Session retains bucket, not immutable composite scope |
| 11 | `removeAccountExplicitly` | `getUserAccounts(userId)` → account removal | Numeric bucket mutation |
| 12 | `copyAccountToUser` | Reads `getUserAccounts(userFrom)` and `getUserAccounts(userTo)`; async Session | Two numeric buckets; no package identity |
| 13 | `invalidateAuthToken` | Numeric bucket + custom TokenCache invalidation | Invalidates by numeric user/account/token criteria, not a complete composite scope |
| 14 | `peekAuthToken` | `getUserAccounts(userId)` → persistent authTokens | Numeric bucket |
| 15 | `setAuthToken` | `getUserAccounts(userId)` → persistent authTokens | Numeric bucket |
| 16 | `setPassword` | Numeric bucket password write; clears account authTokens and matching cache entries | Numeric bucket and cache invalidation |
| 17 | `clearPassword` | Delegates to `setPassword(account, null, userId)` | Inherits numeric-bucket behavior |
| 18 | `setUserData` | `getUserAccounts(userId)` → account userData | Numeric bucket |
| 19 | `updateAppPermission` | Empty implementation; AIDL signature has no userId | Not implemented |
| 20 | `getAuthToken` | Numeric bucket; persistent token lookup; asynchronous authenticator path | `KEY_ANDROID_PACKAGE_NAME` is read from caller Bundle for custom cache package; not trusted Binder scope |
| 21 | `addAccount` | Numeric bucket + asynchronous Session | Session captures bucket only |
| 22 | `addAccountAsUser` | Empty implementation | Not implemented |
| 23 | `updateCredentials` | Numeric bucket + asynchronous Session | Session captures bucket only |
| 24 | `editProperties` | Numeric bucket + asynchronous Session | Session captures bucket only |
| 25 | `confirmCredentialsAsUser` | Empty implementation | Not implemented |
| 26 | `accountAuthenticated` | Reads/updates authentication time in numeric bucket | Numeric bucket |
| 27 | `getAuthTokenLabel` | Numeric bucket + asynchronous Session | Session captures bucket only |
| 28 | `getPackagesAndVisibilityForAccount` | Returns a new empty `HashMap` | Stub result; not a working visibility inventory |
| 29 | `addAccountExplicitlyWithVisibility` | Numeric bucket write + explicit visibility map | Visibility values do not define trusted caller identity |
| 30 | `setAccountVisibility` | Numeric bucket; explicit `packageName` targets a visibility entry | Target package must be separately authorized |
| 31 | `getAccountVisibility` | Numeric bucket; explicit `packageName` targets a visibility lookup | Target package must be separately authorized |
| 32 | `getAccountsAndVisibilityForPackage` | Numeric bucket; explicit `packageName` targets visibility query | Target package must be separately authorized |
| 33 | `registerAccountListener` | Empty implementation | Listener registration is not implemented |
| 34 | `unregisterAccountListener` | Empty implementation | Listener unregistration is not implemented |

## VeyraVault prepared-workspace extension (method 35)

| # | Prepared AIDL method | Origin | Current source behavior | Scope finding |
|---:|---|---|---|---|
| 35 | `getKnownAccountUserIds` | VeyraVault Stage 8.38 overlay only; not in the immutable upstream AIDL | Returns a sorted `int[]` containing validated numeric keys from `mUserAccountsMap`; throws `RemoteException` when the initial account-map load is unconfirmed or an invalid bucket is found | ID-only inventory; no account payload, package attribution, credential or token is returned |

The overlay is applied only to the disposable `build_workspace` after the exact upstream Engine commit has been verified. Its source markers are `VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY_AIDL` and `VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY`. The app wrapper `Engine.getKnownAccountUserIds()` resolves the exact `IBAccountManagerService` Binder interface by reflection, validates the returned `int[]`, rejects negative or duplicate IDs, and returns an immutable sorted list. It deliberately calls the service interface directly; it is not a `BAccountManager` facade transaction.

This extension only supports diagnostics/ID-only inventory. It does not change Clone ID allocation, promote a global allocator, claim account isolation, read account names/passwords/userData/tokens, or mutate `accounts.conf`.

## Cross-cutting source findings

### 1. Persistent bucket and record schema

- `BAccountManagerService.mUserAccountsMap` is `Map<Integer, BUserAccounts>`.
- `accounts.conf` serializes that numeric-keyed map.
- `BUserAccounts` carries `int userId` and `List<BAccount> accounts`; it has no packageName field.
- `BAccount` stores account, password, accountUserData, visibility, authTokens and last-authenticated time; it has no packageName field.
- `BAccount.authTokens` is a map of token type to token value within the numeric account bucket. It is not package-keyed.
- Stage 8.37's ephemeral build-workspace hardening normalizes the embedded `BUserAccounts.userId` from the outer numeric map key. It does not make the bucket package-scoped.

### 2. Trusted Binder identity is incomplete

The service helper `getCallingPackageName()` performs:

`Binder.getCallingPid()` → `BProcessManagerService.findProcessByPid(pid)` → `ProcessRecord.getPackageName()`.

This is a possible trusted source for package identity at the synchronous Binder boundary. However:

- the helper does not inspect or validate `ProcessRecord.userId`;
- it does not accept the requested AIDL userId for comparison;
- only the feature-listing methods use this helper in the inspected code;
- `getAuthToken` instead reads `AccountManager.KEY_ANDROID_PACKAGE_NAME` from `loginOptions`, which is request data and not an authenticated caller identity.

### 3. Asynchronous Session boundary

The inner Session stores `BUserAccounts mAccounts`. It does not capture an immutable trusted `(packageName, userId)` scope. A future implementation must capture a validated immutable scope at the synchronous Binder entry and pass that same scope through authenticator binding, callbacks, account-presence checks, visibility, token cache and persistence. Re-reading Binder PID from a later callback is not a valid substitute.

### 4. Token paths are not equivalent

- The custom in-memory `TokenCache` includes numeric userId, Account, token type and packageName in its object matching.
- Its packageName is populated from the `callerPkg` argument, which in the `getAuthToken` route is read from the caller Bundle.
- Persistent `BAccount.authTokens` is stored under the numeric user bucket and keyed within each account by token type, without package identity.
- The custom cache and persistent token map therefore require separate scope and invalidation tests.

### 5. Visibility package versus caller package

Methods accepting a packageName for visibility (`getAccountsForPackage`, `getAccountsByTypeForPackage`, `setAccountVisibility`, `getAccountVisibility`, `getAccountsAndVisibilityForPackage`) address a target package's visibility state. A future implementation must separately authenticate the caller AccountScope and authorize that caller to query or mutate the target package. It must not let a caller-supplied target package replace the trusted caller identity.

### 6. Empty/stub transactions that must not be misrepresented

The pinned implementation currently has empty bodies for:

- `updateAppPermission`
- `addAccountAsUser`
- `confirmCredentialsAsUser`
- `registerAccountListener`
- `unregisterAccountListener`

In addition, `getPackagesAndVisibilityForAccount` returns an empty map. These methods are not evidence of a working per-Clone permission/listener/visibility capability.

## Required CI source contract for this stage

The Stage 8.47 audit test must:

1. Read the raw upstream AIDL from the pinned Engine Git object (`git show <pinned-commit>:<AIDL path>`) and require exactly the 34 named upstream methods, with no missing, duplicate or unexpected transaction.
2. Parse the prepared workspace AIDL and require exactly 35 active methods: those same 34 upstream methods plus exactly one Stage 8.38 `getKnownAccountUserIds` extension. Verify both overlay markers and that the patch function is invoked only after pinned-source verification.
3. Verify all 34 upstream AIDL methods have service and `BAccountManager` facade implementations and exactly one upstream classification. Verify the additional inventory method is a direct Binder-service extension (not a facade method) with a matching service implementation and fail-closed ID-only semantics.
3. Guard the numeric map and record schema (`Map<Integer, BUserAccounts>`, no package owner in BUserAccounts/BAccount).
4. Guard the known Binder identity gap (PID→ProcessRecord package helper exists but does not validate requested userId).
5. Guard the getAuthToken Bundle package input and distinguish custom TokenCache from persistent authTokens.
6. Guard the Session's missing immutable AccountScope and the six empty/stub methods.
8. Remain strictly read-only: no account-store file opening by this audit, account/password/token enumeration, cache mutation, Engine install/uninstall, CloneStore write, allocator activation or migration.

A PASS means the pinned source was inventoried consistently. It does **not** mean AccountManager isolation is implemented or verified.

## Required synthetic integration tests before any future implementation can be called complete

Use disposable package identities, fake Accounts and sentinel values only:

- same numeric userId across package A and package B: password, userData, account mutations, persistent tokens, custom TokenCache and visibility are independent;
- same package across two userIds: independent account/token buckets;
- target visibility package is authorized separately from caller AccountScope;
- Bundle package spoofing is ignored/rejected in favor of trusted Binder identity;
- missing/stale PID mapping, process reuse and ProcessRecord.userId mismatch fail closed;
- delayed authenticator callback retains the original immutable AccountScope after Binder call returns;
- process restart/reload retains both composite buckets;
- account listeners are scoped and removed on unregister/Binder death;
- package uninstall/reinstall cannot delete or inherit another package's account bucket;
- legacy numeric buckets remain byte-for-byte unchanged when ownership is ambiguous.

## Explicit non-actions

No Engine runtime source, AIDL, production account API, CloneStore, Space ID, Clone ID, reservation, allocator, Room state, account record, password, userData, visibility, token, session, cookie or app-private data was changed. No migration, split, copy, re-key, cleanup, dual-write or user-wide delete was performed.

PR #4 must remain Open + Draft + Unmerged; main is untouched.
