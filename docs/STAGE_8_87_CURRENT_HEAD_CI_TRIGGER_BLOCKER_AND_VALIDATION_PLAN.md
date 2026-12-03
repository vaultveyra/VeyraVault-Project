# Stage 8.87 — Current-Head CI Trigger Blocker and Validation Plan

## Scope

Determine why the current feature-branch head has no CI evidence after the Stage 8.86 test-source correction. Preserve PR #4 as Draft and do not merge or alter `main`.

## Verified workflow configuration

- `.github/workflows/build-and-audit.yml` declares:
  - `push` on `main` only;
  - `pull_request` targeting `main`;
  - `workflow_dispatch`.
- The build job includes the Stage 8.83 and 8.84 Python static-contract checks.
- The emulator runner assembles the Debug and AndroidTest APKs and invokes `:app:connectedDebugAndroidTest` on API 34, with separate API 21 and API 27 compatibility steps.
- Release signing is gated to non-`pull_request` events, so the ordinary PR validation path does not execute the signing job.

## Current-head run inventory

- Current feature branch head at review: `a2a320be9c0ac0ac423811fd853edad8458f0178`.
- GitHub Actions run listing for this branch contains historical PR runs through 2026-11-30 and manual `workflow_dispatch` runs through 2026-12-01.
- No workflow run is associated with the current head; the per-SHA pull_request run query is empty.
- The latest historical manual run `46668992709` targets old SHA `36aca1df4794ec0db98ace06333fd42ba41258c7`, not the current branch head. Re-running it would not validate current code and was not attempted.
- The repository's workflow listing endpoint was not available through the read-only fetch connector; this does not establish that Actions are disabled.
- The available GitHub connector exposes workflow-run inspection and rerun of existing failed jobs, but no action to create a new workflow_dispatch run. No current-head CI run can therefore be started through the available actions.

## Event-trigger diagnosis

The workflow file contains a valid pull_request trigger, and the repository has historical pull_request runs. However, the available evidence does not establish why later commits on the branch did not produce new runs. Possible token/event suppression or repository-side Actions settings cannot be confirmed from the accessible read-only endpoints. Do not claim either cause as fact.

## Safe validation route

1. Start `Build and audit VeyraVault APK` using GitHub Actions **Run workflow** for branch `feat/veyra-vault-product-foundation`, or use an authorized API token with the required Actions workflow-dispatch permission.
2. Confirm the resulting run's `head_sha` exactly equals the then-current feature branch head before interpreting its result.
3. Inspect the failed job and logs if any step fails; fix the root cause once and rerun against the new head.
4. Require the Android instrumentation steps to complete; assemble-only success is not a substitute for connected tests.
5. Keep PR #4 open and Draft; do not merge and do not modify `main`.

This manual dispatch is a validation prerequisite, not a request to merge or change project ownership. It may be performed by an authorized account holder when Actions access is available.

## Status

- `WORKFLOW_CONFIGURATION`: source-inspected; expected test commands are present.
- `CURRENT_HEAD_CI`: blocked; no run exists for current head.
- `OLD_RUN_RETRY`: deliberately not used because it targets obsolete source.
- `STAGE_8_86_TEST_SOURCE_FIX`: committed, but not yet compiled or executed.
- `BUILD / ANDROID INSTRUMENTATION / APK`: not verified for current head.
- `PR #4`: open, Draft, unmerged.
- `main`: unchanged.
