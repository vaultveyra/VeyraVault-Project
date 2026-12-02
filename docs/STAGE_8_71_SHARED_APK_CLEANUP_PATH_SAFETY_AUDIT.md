# Stage 8.71 — Shared APK Cleanup Path Safety Audit

Date: 2026-12-02

## 1. Finding

Pinned Engine source: `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`.

`BEnvironment.getAppDir(packageName)` resolves to a package directory beneath `BEnvironment.getVirtualRoot()/data/app/`.

The existing VeyraVault preparation transformation hardened `RemoveUserExecutor` with canonical containment and symlink checks, but `RemoveAppExecutor` only:
1. called `FileUtils.deleteDir(BEnvironment.getAppDir(...))`;
2. checked whether the target still existed.

That post-delete check detects incomplete deletion but is not a pre-delete path trust check.

Pinned `FileUtils.deleteDir` recursively traverses directory children. Its internal symlink check is best-effort: an exception while checking the link is caught and treated as `link=false`, after which recursion can proceed. It also checks the final directory but does not establish that all parent components remain beneath the expected virtual root. Therefore the shared APK cleanup path lacked the same fail-closed containment guarantee as per-user data cleanup.

This is a source-level path-safety gap in the prepared transformation. It has not been reproduced on a device or through an exploit fixture.

## 2. Bounded correction added to build preparation

Updated `harden_clone_cleanup_semantics(workspace)` so the prepared `RemoveAppExecutor` now:

1. obtains `BEnvironment.getVirtualRoot()` as the expected trust root;
2. obtains the exact package APK directory;
3. validates the target with canonical containment and symlink checks before deletion;
4. rejects a symlinked root, target directory, or any symlinked package/app ancestor;
5. rejects unreadable/non-directory roots, paths outside the canonical root, and path-inspection exceptions;
6. calls `FileUtils.deleteDir` only after validation;
7. verifies that the APK directory is absent afterward and returns failure if it remains.

The transformation uses a private helper in `RemoveAppExecutor`, avoiding cross-class visibility changes. It remains scoped to the ephemeral Engine workspace after exact pinned-source verification; the upstream source repository and pin are unchanged.

## 3. Retry and idempotence implications

The path guard does not require the target leaf to exist. When a previous attempt already removed the directory, the canonical target path can still be checked beneath the expected root; deletion of the absent leaf is a no-op and the postcondition remains absent. If the root or any ancestor cannot be safely inspected, the operation fails closed rather than treating the path as absent.

This supports retry after partial deletion, but it is not a durable transaction journal and does not provide race-free directory-handle deletion. A concurrent filesystem replacement between validation and recursive deletion remains outside what this path-based check can conclusively prevent. No stronger race-resistance claim is made.

## 4. Regression assertions

Extended `scripts/test_stage_8_25_engine_cleanup_failure_semantics.py` to assert:
- the shared APK path is rooted at `getVirtualRoot()`;
- `isSafeDirectoryPath(root, appDirectory)` occurs before `FileUtils.deleteDir(appDirectory)`;
- canonical containment and root/target/ancestor symlink checks exist;
- path inspection helper rejects ancestors before accepting the canonical root boundary.

The existing fixture suite also checks transformation idempotence and rejects unexpected pinned source drift before partial writes. A dedicated drift test now covers the RemoveAppExecutor anchor as well as the existing manager-source drift test. These tests are configured in the existing workflow, but have not yet been executed for this commit.

## 5. Validation boundary

- Inspected pinned `BEnvironment.getAppDir/getVirtualRoot`, `FileUtils.deleteDir/isSymlink`, original `RemoveAppExecutor`, and the current preparation transformation.
- Added the pre-delete path guard to the preparation script and extended its isolated-source fixture assertions.
- No direct change to upstream Engine source; no change to AIDL or VeyraVault runtime UI code.
- No actual filesystem symlink fixture execution, Java compilation, Build, CI, APK, emulator or device execution is claimed.
- No user Clone, app data, account, credential, token or session data was accessed or deleted.
- PR #4 remains open and Draft; `main` remains unchanged.

Status: `SHARED_APK_PREDELETE_CONTAINMENT_GAP_IDENTIFIED_IN_SOURCE`; `PREDELETE_CANONICAL_AND_SYMLINK_GUARD_ADDED_TO_PREPARATION`; `FIXTURE_ASSERTIONS_EXTENDED_NOT_RUN`; `NO_RUNTIME_REPRODUCTION_CLAIMED`.
