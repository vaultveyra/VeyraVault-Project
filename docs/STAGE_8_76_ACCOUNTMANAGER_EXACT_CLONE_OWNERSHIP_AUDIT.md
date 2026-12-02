# Stage 8.76 — AccountManager Ownership Boundaries for Exact Clone Removal

Date: 2026-12-02

## 1. Purpose

Continue Stage 8.75's requirement: remove data owned by the exact Clone being uninstalled, but never delete another app's or another Clone's account state.

Pinned Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`.

This is a source-only ownership audit. No live account values, credentials, tokens, sessions or Clone data were accessed or changed.

## 2. Additional pinned source inspected

- `BAccountManagerService.java` blob `ed08606ac8405f2a4ae3f6c842c4fe17bf88bafb`
- `BAccount.java` blob `f96af718f4da25b24aa33ebb50014d4b03f015d3`
- `BUserAccounts.java` blob `b83288c7f8e67ec258b83710d82a905b8e4c6983`
- `TokenCache.java` blob `5ff0792333c003113b8f6ca7f860c3df73a6c906`

## 3. Data ownership model observed

### Persisted account records

- `mUserAccountsMap` is keyed by numeric `userId`; it is serialized to one Engine accounts configuration file.
- Each `BUserAccounts` bucket contains an account list and its own lock.
- `BAccount` contains account identity, password, account user-data map, package visibility map, auth-token map and last-authenticated time.
- `BAccount` does not persist an explicit owner package name.
- Its `visibility` map is keyed by package name, but visibility is not the same thing as ownership. A package can be allowed to see/use an account without owning the account or its password.
- Account type is associated with an authenticator service through the authenticator cache; that can identify the authenticator package, but does not prove that no other package consumes the account.

Therefore, the account row is not safely deletable merely because the removed Clone's package appears in its visibility map.

### Package-specific token cache

- `TokenCache` carries both `userId` and `packageName` (the calling package), in addition to account and token-type identity.
- This is a more precise scope than the persisted `BAccount.authTokens` map, which is keyed by token type and is not caller-package-specific.
- A future cleanup can consider removing only in-memory TokenCache entries whose exact `userId` and `packageName` match the removed Clone, after checking every cache consumer and lock order.
- Do not clear the account's persisted auth-token map wholesale: another package may use the same account/token type.

### Outstanding authenticator sessions

- Session objects retain a `BUserAccounts` reference and `mAccountType`; the session map itself is global.
- The Session base object does not expose a direct caller-package field in the inspected declaration.
- The authenticator cache maps account type to authenticator service information. A safe cancellation policy must establish whether the session's account type is owned by the removed package and whether the session belongs to the exact user bucket.
- Do not cancel every session for a numeric user ID or account type without proving ownership; another app may be performing a valid operation in that bucket.

### Uninstall callback

Pinned `BAccountManagerService.onPackageUninstalled(packageName, isRemove, userId)` only calls `loadAuthenticatorCache(null)`. It does not:
- remove the package's visibility key from BAccount records;
- delete accounts whose authenticator belongs to the removed package;
- remove package/user-scoped TokenCache entries;
- cancel outstanding sessions for the removed package.

This confirms the account-related cleanup gap recorded in Stage 8.75.

## 4. Safe future cleanup contract

The Engine needs an additive, typed, package-aware cleanup operation. It must not be implemented by deleting the complete `mUserAccountsMap[userId]` bucket.

Proposed ownership rules:
1. Remove only the visibility entry for the exact removed package from each affected account; preserve other package visibility entries.
2. Delete a persisted account row only if an explicit owner-package field (or another reviewed, durable ownership proof) identifies the removed package AND no other package has a valid sharing/ownership relationship.
3. For legacy rows without a durable owner field, do not infer ownership from account type or visibility alone. Preserve the account row and return a typed `OWNERSHIP_UNCONFIRMED` / cleanup-incomplete outcome.
4. Remove only TokenCache entries matching the exact `(packageName, userId)`, after confirming cache semantics and safe lock ordering.
5. Cancel a Session only when both the exact user bucket and authenticator owner package can be proven to match the removed Clone; otherwise leave it untouched and report unresolved work.
6. Make account-file persistence result-bearing. Do not report cleanup success if AtomicFile write/finish fails.
7. Make cleanup idempotent and retryable; never clear another package's credentials/tokens to make a deletion appear complete.

A schema addition for explicit account ownership would require a compatibility-preserving parcel/persistence migration and must not silently assign owners to legacy records. If ownership cannot be proven, safe retention is preferable to destructive overreach.

## 5. Relation to exact Clone deletion

The host identity remains `(packageName, userId)`. However, the Engine account store is user-bucket-scoped and can contain records with broader sharing semantics. The ordinary Clone deletion flow must not call whole-user deletion to clear these records.

The cleanup result must distinguish:
- exact Clone app data confirmed absent;
- exact host Clone metadata/settings confirmed removed;
- package-owned account data confirmed removed;
- account cleanup incomplete because ownership is unconfirmed;
- shared account data preserved because another consumer remains.

A Clone registry row must not be silently released if required target-owned cleanup remains incomplete. If some legacy account data cannot be safely attributed, surface that as an explicit limitation instead of deleting the entire bucket.

## 6. Required synthetic tests

1. Account with authenticator owned by target package and no other consumers: only after ownership is durable/proven may the account row be removed.
2. Account authenticator owned by target package but visible to another package: remove target visibility only; preserve account/password/tokens used by the other package.
3. Account authenticator owned by another package but visible to target: remove target visibility only; preserve account row and credentials.
4. Legacy account row with no owner metadata: preserve it and return ownership-unconfirmed.
5. TokenCache with target package/user and sibling package/user entries: remove only exact target entries.
6. Sessions across different account types and user buckets: cancel only the exact target-owned session; preserve all others.
7. Inject AtomicFile failure: return failure and preserve a retryable cleanup state.
8. Process restart after partial cleanup: repeated operation is idempotent and does not broaden its scope.
9. Concurrency stress across account updates, token reads, authenticator callbacks and Clone uninstall; prove lock order and bounded completion.

## 7. Decision

No Engine patch is safe until explicit account ownership semantics, legacy-row behavior, TokenCache invalidation and Session cancellation are implemented and covered by synthetic fixtures. Do not solve this by clearing a complete user bucket.

No Java patch, tests, Build, CI, APK, emulator or physical-device execution was performed. No live user account data, passwords, user-data values, auth tokens or sessions were accessed or deleted. PR #4 remains open and Draft; no merge was performed.
