# Stage 8.43 — Account identity and Clone ID allocation decision
Date: 2026-12-02
Status: ARCHITECTURE DECISION RECORDED — NO RUNTIME IMPLEMENTATION
Repository: vaultveyra/VeyraVault-Project
Required governance: PR #4 remains OPEN + DRAFT + UNMERGED; base main
Pinned Engine: ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820

## 1. Decision and precedence

Stage 8.42's explicit product invariant controls the next implementation steps:
- VeyraVault's numeric virtual userId is the logical Space ID plus one.
- Multiple different app packages may intentionally belong to the same Space and therefore share the same numeric virtual userId.
- The existing package-scoped CloneStore allocator and this Space mapping are preserved.

Accordingly, the proposed globally unique, monotonic virtual-user allocator described in earlier Stage 8.36 / allocator-spec sections 30 and 34 is NOT approved for implementation. Those proposals remain historical design records only and are superseded wherever they conflict with Stage 8.42. Do not add a global high-water allocator, renumber Spaces, alter existing Clone IDs, or change Add/Duplicate provisioning on the basis of those earlier proposals.

## 2. Required AccountManager identity

The target storage identity for new AccountManager operations is the exact trusted tuple:

`(virtualPackageName, virtualUserId)`

The package component must be derived from authenticated virtual process / Binder caller identity, not trusted from a caller-supplied Bundle or arbitrary method argument. The virtual user component must be verified against the active ProcessRecord for virtual-app calls. Every relevant API family must use the same scope: account add/remove, listing/visibility, password, user data, auth-token read/write, persistent token storage, cache lookup/invalidation, permissions, listeners, and authenticator/session callbacks.

A package-aware list filter alone is insufficient. Direct credential and token APIs must not resolve another package's bucket merely because the packages share a Space/userId.

## 3. Legacy account data safety

Existing accounts.conf records are keyed only by numeric userId. When multiple packages share that userId, their historical ownership cannot be inferred safely from the old key. Preserve every legacy bucket byte-for-byte; do not split, copy, re-key, delete, migrate, or assign it to a package automatically. Report ambiguous ownership as UNRESOLVED / BLOCKED. Any later migration requires an independently verified ownership source, backup/rollback design, synthetic tests, and explicit user-directed approval.

The same-package / same-userId reuse lifecycle after Clone removal is a separate unresolved risk because package-scoped allocation may reuse an old identity while Engine account records can outlive package uninstall. Do not claim this is solved by the composite-key design. Before any account/session isolation capability is marked supported, define a safe lifecycle policy for this case without changing the product's Space mapping or silently discarding user data.

## 4. Explicit non-actions

- No global Clone ID allocator or global high-water ledger.
- No Space renumbering or Clone ID remapping.
- No CloneStore allocator change.
- No Engine/AIDL/runtime source change in this decision stage.
- No account, password, userData, token, session, cookie, app-private data, or Clone data access or mutation.
- No Room activation, migration, or cutover.
- No workflow dispatch, APK build, emulator run, or device operation.
- No PR merge, draft-to-ready transition, rebase, force-push, or main-branch change.

## 5. Verification gates before implementation

1. Complete method-by-method source audit of the pinned AccountManager service and all callbacks/re-entry paths.
2. Implement a synthetic-only package+user scope prototype in an isolated Engine workspace; no real accounts or device data.
3. Prove two packages sharing one numeric userId cannot read/write each other's passwords, userData, or persistent tokens.
4. Prove one package with two userIds has independent buckets.
5. Prove caller package/user spoofing is rejected using authenticated Binder/ProcessRecord identity.
6. Cover TokenCache and persistent authTokens independently, plus process restart and remove/reinstall lifecycle.
7. Preserve ambiguous legacy numeric buckets byte-for-byte and fail closed.
8. Obtain a compatible runtime test target for the exact pinned Engine; generated AIDL Stub/Proxy shape or source-contract PASS is not live Binder proof.
9. Only after all gates pass, propose a separately reviewed implementation PR/commit and a migration/rollback plan. No production capability flag may be marked supported from source inspection alone.

## 6. Status

- Product identity decision: PACKAGE_SCOPED_CLONE_ID_AND_SPACE_MAPPING_PRESERVED.
- Global monotonic virtual-user allocator: REJECTED_FOR_THIS_ARCHITECTURE / NOT_IMPLEMENTED.
- AccountManager composite package+user storage: DESIGN_ONLY / NOT_IMPLEMENTED.
- Legacy ambiguous accounts.conf ownership: UNRESOLVED / PRESERVE_ONLY.
- Same-package identity reuse lifecycle: OPEN BLOCKER.
- Account/session isolation capability: NOT_IMPLEMENTED.
- PR #4 governance: OPEN + DRAFT + UNMERGED; main untouched.
