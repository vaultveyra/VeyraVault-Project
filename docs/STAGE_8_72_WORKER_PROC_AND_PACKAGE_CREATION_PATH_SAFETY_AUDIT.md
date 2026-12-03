# Stage 8.72 — Worker Proc and Package-Creation Path Safety Audit

Date: 2026-12-02

## 1. Scope and pinned source

Audited the immutable Engine source `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820` and VeyraVault's ephemeral build-preparation transformations.

The pinned source contains two additional Worker proc-tree recursive deletion sites:
- `BProcessManagerService.removeProc(ProcessRecord)` deletes `BEnvironment.getProcDir(record.bpid)` during process death.
- `BProcessManagerService.systemReady()` deletes the complete `BEnvironment.getProcDir()` tree during service startup.

The same class also creates process metadata by writing `cmdline` under the per-process proc directory. Protecting only deletion would leave a redirected-path write path.

## 2. Worker proc-path guard added

Added `harden_worker_proc_directory_cleanup(workspace)` to `scripts/prepare_workspace.py` and wired it into the main preparation sequence immediately after Worker process-map hardening.

The transformation:
- checks the virtual root and target path using canonical containment;
- rejects a symlinked root, target, or any symlinked ancestor;
- rejects unreadable/non-directory roots, paths outside the canonical virtual root, and inspection exceptions;
- validates the `cmdline` target before writing process metadata;
- validates the per-process proc directory before deleting it on process death;
- validates the proc root before startup stale-tree cleanup;
- verifies directory absence after each recursive deletion;
- uses a unique marker and required-fragment checks so partial or drifted transformations fail closed.

The transformation is path-based and does not claim race-free protection against concurrent filesystem replacement between validation and use.

## 3. Additional package APK deletion path found and covered

The broader `FileUtils.deleteDir` inventory found `CreatePackageExecutor.exec` also recursively deletes `BEnvironment.getAppDir(packageName)` before recreating package APK/library directories. This is the same shared APK directory guarded in `RemoveAppExecutor`; guarding uninstall alone would leave package creation/replacement as an alternate destructive path.

Extended `harden_clone_cleanup_semantics(workspace)` to read, transform, verify and write the pinned `CreatePackageExecutor.java` as part of the same all-fragments-before-write transaction. Its new private helper validates the canonical virtual-root boundary and rejects symlinked roots, target and ancestors before deletion. It returns failure if the target directory remains after deletion and only recreates the APK and library directories after confirmed absence.

The corresponding isolated fixture in `scripts/test_stage_8_25_engine_cleanup_failure_semantics.py` now includes CreatePackageExecutor and asserts validation-before-delete, symlink rejection, and the post-delete absence check.

## 4. Recursive deletion inventory and remaining audit items

The pinned repository search returned these additional call sites, beyond the already hardened RemoveUserExecutor, RemoveAppExecutor and CreateUserExecutor paths:

| Source | Target | Stage 8.72 disposition |
|---|---|---|
| `BProcessManagerService` | per-process and whole proc tree | Guarded in this stage; process metadata write guarded too |
| `CreatePackageExecutor` | shared package APK directory | Guarded in this stage |
| `BUserManagerService.deleteUser` | internal user root and external user root | Separate follow-up required; user-level deletion ordering and path guards must be audited together |
| `Settings.updatePackageLP` error recovery | package APK directory passed as `app` from app-root scan | Separate follow-up required; validate app-root child identity before cleanup and metadata removal |
| `BPackageManagerService` install `finally` | temporary `apkFile` when `FLAG_URI_FILE` | Ownership and staging-path provenance must be traced before changing cleanup |
| `BLocationManagerService.loadConfig` | fixed fake-location configuration file | File-only cleanup, not recursive directory deletion; still needs symlink/atomic-file behavior review |
| `Settings.loadUidLP` error recovery | fixed UID configuration file | Uses `File.delete()`, not `FileUtils.deleteDir`; out of recursive-delete scope |

The search is a source inventory, not proof that each site is exploitable. In particular, the temporary APK cleanup must not be restricted to the virtual root without first tracing where the Engine creates/copies that file. User deletion must not be changed independently of package-manager state transitions, since it currently mutates package/user metadata before deleting user directories.

## 5. Regression coverage and validation boundary

Updated:
- `scripts/prepare_workspace.py`
- `scripts/test_stage_8_25_engine_cleanup_failure_semantics.py`
- `scripts/test_stage_8_48_worker_process_map_cleanup.py`

The Stage 8.25 fixture now includes the CreatePackageExecutor transformation. The Stage 8.48 fixture now includes Worker process creation, process-death cleanup and startup cleanup source fragments, with assertions for validation-before-write/delete, idempotence and source-drift rejection.

These tests are wired into the existing workflow steps. They were not executed in this stage. No filesystem symlink fixture, Java compilation, Build, CI, APK, emulator or physical-device execution is claimed.

No upstream Engine source or pin was modified. Only VeyraVault's build-time preparation and isolated fixture tests were changed. No user Clone data, profile, account, credential, token or session data was accessed or deleted.

PR #4 remains open and Draft; `main` remains unchanged.

Status: `WORKER_PROC_WRITE_AND_DELETE_PATHS_GUARDED_IN_PREPARATION`; `CREATE_PACKAGE_SHARED_APK_CLEANUP_GUARDED`; `RECURSIVE_DELETE_INVENTORY_EXPANDED`; `USER_ROOT_AND_SETTINGS_RECOVERY_CLEANUP_DEFERRED_FOR_SEPARATE_STATEFUL_AUDIT`; `TESTS_ADDED_NOT_RUN`.


## 2026-12-03 — Worker proc-creation fixture completeness correction

### Observed CI failure
Actions run `47118184140` passed Stage 8.25 (4/4 tests) and then failed two Stage 8.48 cases:
- `test_proc_cleanup_validates_root_and_ancestors_before_recursive_delete`
- `test_proc_cleanup_patch_is_idempotent`

Both stop at `prepare.harden_worker_proc_directory_cleanup()` with `RuntimeError: Pinned Worker proc creation method changed; refusing partial patch`.

### Source comparison
The immutable Engine source `ALEX5402/NewBlackbox` at `89b59836c66f173756a4ae258cf379a957649820` contains exactly one `createProc(ProcessRecord)` method with the expected `File cmdline`, `FileUtils.writeToFile`, and `IOException` catch. The synthetic `FIXTURE` in `scripts/test_stage_8_48_worker_process_map_cleanup.py` already contains the matching `removeProc` and `systemReady` fragments but omitted `createProc` and its `java.io.IOException` import. The helper correctly rejects the incomplete fixture before applying a partial patch.

### Bounded correction approved
- Add `import java.io.IOException;` and the exact pinned `createProc(ProcessRecord)` method to the synthetic fixture only.
- Add a dedicated source-fixture assertion that the expected import and method anchor occur exactly once.
- Do not change `prepare_workspace.py`, Worker cleanup implementation, pinned Engine files, process identity semantics or user Clone data.

### Acceptance
- Stage 8.48 fixture suite passes all 10 tests.
- Existing process-map composite-key, process identity, safe proc-root, ancestor/symlink and fail-closed tests remain intact.
- Workflow proceeds to the Stage 9.05 read-only notification audit; its result is reported separately.
- PR #4 remains open and Draft; `main` and upstream Engine remain unchanged.
