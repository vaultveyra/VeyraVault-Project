# Stage 8.55 — Trusted AccountManager Binder Scope Capture Design

Status: **design contract only; no runtime implementation or data operation.** This stage consolidates the identity trust boundary required before any AccountManager isolation patch. It does not claim that account/session isolation is implemented.

Repository: `vaultveyra/VeyraVault-Project`  
Feature branch: `feat/veyra-vault-product-foundation`  
Pinned upstream Engine: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`

## 1. Controlling product invariants

- A virtual Space keeps its existing numeric `virtualUserId`; the product mapping remains Space ID + 1.
- Different virtual packages may intentionally share that numeric userId when they are in the same Space.
- CloneStore identity and allocation remain package-scoped; no global allocator, high-water ledger, Space renumbering or Clone ID remapping is authorized.
- The storage scope for new AccountManager data is the composite tuple `(virtualPackageName, virtualUserId)`.
- Legacy numeric-only `accounts.conf` buckets with ambiguous package ownership remain byte-for-byte untouched and unavailable for automatic package attribution.
- Same-package + same-userId reuse after Clone removal remains a separate unresolved lifecycle blocker. Process incarnation must not be confused with durable Clone identity.

## 2. Trust boundary at synchronous Binder entry

A future AccountManager service entry point must create one immutable internal `AccountScope` before reading or mutating account state:

```text
AccountScope {
  virtualPackageName
  virtualUserId
  processIdentityToken
  capturedCallingPid
  capturedCallingUid
}
```

The exact representation may be a Java value object, but all fields must be final/immutable and the object must not expose caller-controlled setters.

Resolution requirements:

1. Capture `Binder.getCallingPid()` and `Binder.getCallingUid()` synchronously at the Binder entry point, before clearing Binder identity or entering asynchronous work.
2. Resolve the PID only through the Engine's live ProcessManager PID registry. A package name supplied in an AIDL argument, Bundle, AccountManager option, or intent is never the source of caller identity.
3. Require a live ProcessRecord whose recorded PID exactly matches the captured PID. Missing, stale, ambiguous, or concurrently removed records fail closed.
4. Obtain both package name and virtual userId from that same ProcessRecord snapshot. Do not combine a package from one lookup with a userId from another.
5. For ordinary virtual-app calls, require the AIDL `userId` to equal the ProcessRecord's virtual userId. Cross-user/system operations, if required, must use a separate explicitly authorized internal path; they must not weaken the ordinary caller check.
6. Validate calling UID only according to the pinned Engine's actual host/virtual UID mapping. Do not assume Binder's host UID numerically equals the virtual UID. Any mapping failure or mismatch must fail closed.
7. Capture a stable process-incarnation token or equivalent record identity while the PID registry lock protects the snapshot. A bare PID is insufficient because operating systems can reuse PIDs.

## 3. ProcessManager API requirement

The existing PID lookup pattern returns a ProcessRecord reference. A future implementation must not read mutable ProcessRecord fields after releasing the registry lock and assume the record is still current.

Preferred boundary: add a read-only ProcessManager resolver that, while holding the correct PID-list lock, verifies live membership and copies the required identity fields into an immutable snapshot. The resolver must not return the mutable ProcessRecord itself to AccountManager.

The resolver must be reviewed together with the existing process-map/list lock ordering and lifecycle cleanup. It must not introduce a lock inversion with package-manager locks, process-map locks, or process-death callbacks. The Stage 8.48–8.53 source-contract fixtures are useful regression guards, but their existence alone is not proof that the generated build or runtime behavior is correct.

The process token is for validating an in-flight call and its callbacks. It is not automatically part of the durable account-storage key.

## 4. AIDL parameters and target-package arguments

- Any explicit `userId` parameter must be checked against the trusted scope for ordinary virtual-app calls.
- Any explicit `packageName` used for visibility APIs denotes a target package, not the caller. Authenticate the caller first, then separately authorize the requested target-package operation.
- `AccountManager.KEY_ANDROID_PACKAGE_NAME` and similar Bundle fields are request metadata only. Ignore them for identity or require exact equality with the trusted package after authentication; never use them to construct the AccountScope.
- The VeyraVault-only `getKnownAccountUserIds()` extension remains ID-only diagnostics. It does not identify package ownership and must not be used to attribute legacy buckets.

## 5. Asynchronous Session and callback propagation

At the synchronous entry point, capture the immutable AccountScope and pass the same object (or a strictly equivalent immutable serialization) through:

- authenticator binding and Session construction;
- authenticator result/error/cancel callbacks;
- account existence and visibility checks;
- persistent account/password/userData/token operations;
- custom TokenCache lookup and eviction;
- delayed callback re-entry and final client response.

Never reconstruct caller identity from Binder PID inside a later callback: callback Binder identity may belong to the authenticator, host service, or another process. A callback must validate that its captured process-incarnation token is still valid for the intended in-flight operation; if the originating process died or the operation was invalidated, stop safely without widening scope.

## 6. Persistent storage and cache key contract

Future new-format account storage must partition all account-owned state by the exact composite durable key:

`(virtualPackageName, virtualUserId)`

This includes account records, passwords, userData, visibility, persistent authTokens, last-authenticated metadata, and any account-scoped auxiliary indexes.

The in-memory TokenCache must use the same durable scope plus Account and token type. Cache lookup, invalidation, password-change eviction, account removal, and package cleanup must all use symmetric scope predicates. A package-aware lookup with package-blind eviction is not acceptable.

Do not implement this storage redesign in this stage. Do not dual-write or migrate legacy data until a separate reviewed migration plan exists.

## 7. Fail-closed behavior

Reject the operation without reading or mutating account state when:
- PID has no live ProcessRecord;
- ProcessRecord PID does not exactly match Binder PID;
- ProcessRecord identity is incomplete or internally inconsistent;
- requested userId conflicts with the trusted virtual userId;
- UID-to-virtual-process validation cannot be established under the pinned Engine mapping;
- the process-incarnation token is stale;
- an asynchronous callback cannot prove it belongs to the captured scope;
- a target-package visibility operation lacks separate authorization.

Do not fall back to numeric-only account buckets for a failed or ambiguous identity resolution.

## 8. Separate unresolved lifecycle question

Composite package + userId scope prevents cross-package collisions when different packages share a Space ID. It does not distinguish two successive Clone lifetimes that reuse the same package + userId after removal.

Before production support can be claimed, investigate whether CloneStore/Engine provides a durable Clone-generation identifier and define its lifecycle across:
- uninstall and reinstall;
- remove and recreate;
- launch-time recovery install for an existing identity;
- process death/restart;
- backup/restore.

Do not invent a generation value from PID, process name, timestamp, or current UI row. Do not add a generation field to the product identity or storage key until its persistence and migration semantics are proven. Legacy account data remains preserved.

## 9. Required synthetic tests before implementation approval

Use disposable package identities, fake Accounts and sentinel secrets only:

1. Same userId, package A vs package B: no cross-read or cross-write for password, userData, visibility, persistent token, cache, add/remove.
2. Same package, different userIds: independent state.
3. Requested userId mismatch: fail closed before storage access.
4. Bundle package spoofing: trusted ProcessRecord package wins; spoof is ignored or rejected.
5. Missing PID record, stale record, PID reuse and process-death race: fail closed.
6. ProcessRecord userId mismatch and UID mapping mismatch: fail closed.
7. Target visibility package cannot replace caller identity and requires separate authorization.
8. Delayed authenticator callback retains the original immutable scope and rejects stale process-incarnation tokens.
9. Cache invalidation and password/account removal are scoped identically to cache lookup.
10. Process restart preserves durable composite buckets without relying on process token.
11. Same-package/userId remove-and-recreate behavior is blocked or explicitly resolved by a separately approved lifecycle policy.
12. Ambiguous legacy numeric buckets remain byte-for-byte unchanged and are not exposed as package-owned.

## 10. Explicit non-actions and acceptance boundary

This is a design-only document. It does not modify Engine source/AIDL, VeyraVault Java/Kotlin runtime, ProcessRecord, ProcessManager, AccountManager service/facade/proxy, CloneStore, IDs, accounts.conf, passwords, userData, visibility, tokens, sessions, cookies, app data, or user data. It does not run tests, build, CI, APK, device, migration, or workflow dispatch.

Acceptance of this design document means only that the proposed trust boundary and required tests are recorded. It does not mean AccountManager isolation is implemented or supported.

PR #4 must remain **Open + Draft + Unmerged**. The `main` branch remains untouched.
