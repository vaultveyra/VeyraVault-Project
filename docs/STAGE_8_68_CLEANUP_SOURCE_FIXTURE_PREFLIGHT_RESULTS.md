# Stage 8.68 — Cleanup Source Fixture Preflight Results

Date: 2026-12-02

## Scope and evidence boundary

This stage fetched the exact five Engine source files named by `harden_clone_cleanup_semantics(workspace)` from pinned commit `ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820`, and inspected the corresponding VeyraVault transformation at branch commit `3d7ba65c6438d63f02fdfb1dcaeb0044d389d7b7`.

This was an in-memory source-pattern/patch-contract preflight using the exact fetched source text. It was not execution of the complete `prepare_workspace.py` function in a filesystem fixture, not a Java compilation, and not a runtime test. No production or temporary workspace was modified.

## Pinned fixture inputs

| Engine source file | Git blob SHA | Bytes/chars reported |
|---|---|---:|
| RemoveUserExecutor.java | `2a8aace43b3d2f21bc8e4bfa93fec3d8ce7860fc` | 743 |
| RemoveAppExecutor.java | `e13111bbb687135b2187dcd835c9a68e4111547c` | 521 |
| CreateUserExecutor.java | `7aa74f5af2f087e29aa44010b51ac71e478e69ef` | 976 |
| BPackageInstallerService.java | `2454921d840270824f58cfa71ab4ac90d011b26c` | 3550 |
| BPackageManagerService.java | `d5d0a05f8ce3348ed18b7f46ca98127cbb11ab12` | 30462 |

## Preflight results

The seven source regex preconditions used by the cleanup transformation each matched exactly once in the pristine pinned source, and each target marker was absent before transformation:

- RemoveUser data-removal body: 1 match.
- RemoveApp binary-removal body: 1 match.
- CreateUser data-reset body: 1 match.
- Installer executor ordering block: 1 match.
- Per-user uninstall failure branch: 1 match.
- Full-package uninstall failure branch: 1 match.
- Clear-data failure call: 1 match.

The simulated installer replacement places `RemoveUserExecutor` before `RemoveAppExecutor`.

The full-package replacement contract was checked against the exact manager source: the failure return is positioned before both `mSettings.removePackage(packageName)` and `mComponentResolver.removeAllComponents(ps.pkg)`, while both finalization operations remain present on the successful path.

The CreateUser replacement was also checked with the full replacement body and required fragments from the preparation source: its source anchor matched once, the output contained all required safety fragments, the marker appeared once, and a drifted anchor did not match.

The preparation helper `_patch_engine_fragment` was inspected. It is designed to treat an existing marker as an idempotent no-op only if all required fragments remain present; otherwise it raises for partial/unexpected patch state. On a pristine source, it requires exactly one regex match and validates required output fragments.

## Source drift and idempotence boundary

- A deliberately altered CreateUser anchor no longer matched the expected regex, demonstrating the expected fail-closed precondition behavior for that anchor.
- Marker/required-fragment guard behavior was inspected and checked for the tested replacement output.
- The complete five-file preparation function was not run twice on a disposable directory. Therefore full-pipeline idempotence remains unverified.
- A write-failure simulation between the sequential file writes was not performed. The function verifies all transformed source fragments before writing, but its final writes are sequential and do not provide an atomic multi-file commit.

## Important implementation observation

The full-package failure replacement returns from a `void` method. This prevents the later package settings/component removal in that method, but it does not produce a typed failure result for the caller. The caller-visible failure/reporting path must be audited separately before the behavior can be considered production-complete.

Also, the early return does not journal progress if earlier user IDs were already cleaned successfully. A durable package-level/per-user recovery journal remains a separate requirement.

## Outcome

- `PINNED_SOURCE_REGEX_PRECONDITIONS_MATCHED_EXACTLY_ONCE`
- `FULL_PACKAGE_FAILURE_RETURN_PRECEDES_METADATA_AND_COMPONENT_REMOVAL`
- `INSTALLER_REMOVE_USER_PRECEDES_REMOVE_APP`
- `CREATE_USER_FULL_REPLACEMENT_REQUIRED_FRAGMENTS_CHECKED`
- `SOURCE_DRIFT_REJECTION_CHECKED_FOR_CREATE_USER_ANCHOR`
- `FULL_PREPARATION_FUNCTION_FILESYSTEM_FIXTURE_NOT_EXECUTED`
- `FULL_PIPELINE_IDEMPOTENCE_NOT_EXECUTED`
- `JAVA_BUILD_AND_RUNTIME_TESTS_NOT_EXECUTED`
- `DURABLE_RECOVERY_JOURNAL_ABSENT`
- `CALLER_VISIBLE_FULL_UNINSTALL_FAILURE_RESULT_REQUIRES_AUDIT`

## Validation boundary

- Exact pinned source fetched and inspected; source-pattern and selected replacement-contract checks performed in memory.
- No Engine source, runtime, preparation script, CloneStore, workflow, schema or migration changes.
- No filesystem fixture created; no tests/build/CI/APK/emulator/physical-device execution.
- No app-private, account, credential, token or session data accessed.
- No deletion or cleanup.
- PR #4 remains open and Draft; `main` remains untouched.

Implementation gate: NOT PASSED.
