# Stage 9.05 — Clone notification badge feasibility and lifecycle audit (SPEC FIRST)

## Status
Read-only audit contract and CI wiring are implemented at source level. No production notification counter or Spaces badge integration has been added.

## User requirement
Each Clone tile should eventually show:
- Existing Space number at the physical top-right.
- Unread-message count at the physical top-left: 1–99, then ∞ above 99; blank when there are none.
- A passive per-Clone profile-applied/configured marker at the physical bottom-right. It is not a GPS/location status indicator.

The user explicitly requires read-only notification lifecycle and identity tests first. Do not connect notification counters to Spaces until identity collisions and count completeness are proven.

## Verified baseline
- MainActivity already renders the Space number at top-right.
- MainActivity already renders a passive bottom-right per-Clone custom-profile marker only when the exact Clone identity is present in cloneProfileConfiguredIdentities. Its current icon is ic_vv_action_device, not a GPS indicator. This marker is based on configuration presence, not proof that runtime values were applied.
- MainActivity explicitly documents that exact per-Clone unread-message counts are not exposed by the current Engine contract and does not fabricate a zero count.
- Neither the app manifest nor the pinned Engine Bcore manifest declares a NotificationListenerService or BIND_NOTIFICATION_LISTENER_SERVICE binding. The Engine manifest does contain POST_NOTIFICATIONS and launcher badge permissions such as READ_APP_BADGE; those are not a listener implementation.
- The pinned Engine source is ALEX5402/NewBlackbox commit 89b59836c66f173756a4ae258cf379a957649820.
- Its BNotificationManagerService keeps a process-local NotificationRecord keyed by package and user. NotificationRecord.mIds is a Set<Integer>; enqueue adds a generated ID, cancel removes it, and package cleanup cancels tracked IDs then removes the record.
- The pinned Engine computes the platform notification ID as (packageName + userId + notificationId).hashCode(); the supplied notification tag is not included in this key.
- The Engine's in-memory ID set is not a durable unread-message model. It does not establish whether a user dismissed a notification from the system shade, whether an app message was read, or whether the app has unread messages without posting a notification. A notification can also be updated/replaced rather than representing a new unread message.

## Core correctness risks
1. Java String hash collisions can cause distinct package/user/notification tuples to share one platform integer ID.
2. Omitting the notification tag from the ID derivation can conflate distinct tagged notifications with the same package/user/id.
3. The in-memory Set tracks generated integer IDs, not semantic message IDs or unread state.
4. App-side cancellation removes an ID, but system-shade dismissal is not shown to update this Engine Set.
5. The notification records are process-local and are lost when the Engine process restarts.
6. Counting active Android notifications would still not equal unread messages for all apps, and Android versions/OEMs may limit visibility.
7. No generic API can infer unread counts for apps that do not expose them through a supported integration.

## Measurement decision table

| Candidate source | What it actually measures | Available in current project | Equivalent to unread messages? | Spaces badge decision |
|---|---|---:|---:|---|
| Per-app semantic unread API | Messages an app itself considers unread | No generic Engine/API contract found | Yes, only when that app exposes a supported exact value | Not available today |
| Android active-notification inventory | Notifications currently visible/active in the OS | No NotificationListenerService or listener binding is declared in the app manifest | No; a notification can exist for a read message, or unread content can exist without a notification | Do not use |
| Engine-tracked notification IDs | Integer IDs submitted through Engine enqueue and removed through Engine cancel/package cleanup | Internal process-local Set only; no durable or supported exact unread-count API | No | Do not use |
| Unknown / unavailable | No source can prove a per-Clone unread value or exact zero | This is the current state | No | Leave the badge blank; do not fabricate 0 |

A future proven exact count of zero should also render blank per the requested visual rule. The UI/accessibility state must nevertheless distinguish a proven zero from an unavailable count so the product does not imply that missing data means there are no unread messages.

The current Engine set may also undercount or misattribute because it stores only generated integer IDs: updates to the same ID coalesce, Java hash collisions and omitted tags can merge different logical notifications, system-shade dismissal is not represented by the app-side cancel method, and the set is lost on Engine process restart.

## Stage scope — read-only only
- Add synthetic, deterministic tests/contracts to characterize the current notification ID derivation and its collision surface, tag omission, Set add/remove semantics, package/user record scoping, and lack of durable/system-dismissal/unread semantics.
- Tests must use synthetic package names, user IDs, notification IDs and tags only. No real notifications are posted, canceled, queried or observed.
- Test data must be isolated and restored; no app accounts, sessions, credentials, app-private data, or actual Clone records may be accessed.
- Produce a decision table distinguishing: exact unread count, active-notification count, Engine-tracked notification-ID count, and unknown/unavailable.
- Define fail-closed UI semantics: unknown is blank/unavailable, never display 0 unless a future source proves an exact zero for that exact Clone.
- Keep existing top-right Space number and bottom-right configured-profile marker unchanged in this stage.
- Do not add a NotificationListenerService, notification access permission/settings route, receiver, polling, broadcasts, persistence, counter, badge, or Spaces UI integration.
- Do not patch the pinned upstream Engine or alter its notification ID algorithm in this audit stage.
- Add a Python source contract and wire it once in the workflow only if it can remain strictly read-only and does not imply unread-count support.

## Acceptance criteria
- Collision and tag-omission risks are demonstrated by deterministic synthetic cases.
- Source confirms exactly which lifecycle events add/remove Engine-tracked IDs and what is not observed.
- No test posts/cancels a real notification or changes real Clone state.
- The resulting design explicitly refuses to equate Engine-tracked IDs or active notifications with unread messages.
- No unread counter is integrated into Spaces.
- Existing Space-number and configured-profile markers remain unchanged.
- Report source-readback, tests-added, tests-run, CI/build, and runtime validation separately.

## Next-stage decision gate
Only after the read-only audit is reviewed may a separate specification propose a reliable per-Clone notification inventory. Any future count source must have:
- collision-resistant identity including packageName, userId, notification tag and notification ID (or an equivalent stable opaque key);
- update/replacement semantics rather than duplicate increments;
- explicit removal/dismissal semantics;
- process-restart recovery or a truthful unavailable state;
- clear distinction between notifications and unread messages;
- exact Clone isolation and API 27 compatibility review.

No implementation is pre-approved by this specification.

## Implementation and source-readback evidence

- Added `scripts/test_stage_9_05_clone_notification_badge_audit.py` with 10 read-only unit/source-contract tests. It reads the pinned Engine files from `build_workspace` after the verified workspace preparation step, plus the app's MainActivity and both app/Engine manifests. It imports only Python standard-library `unittest` and `pathlib`; it does not create, post, cancel, enumerate, or listen for real notifications.
- Synthetic collision case 1 proves delimiter-free concatenation collision: same package, (user 1, notification 23) and (user 12, notification 3) produce the same concatenated input.
- Synthetic collision case 2 proves the standard Java String hash collision for distinct package names `com.synthetic.Aa` and `com.synthetic.BB`, with the same synthetic user and notification ID.
- The tests verify the production ID method excludes `tag`; verify the package/user-scoped in-memory record and `Set<Integer>`; characterize enqueue/add, app cancel/remove, and exact package cleanup behavior; verify both manifests contain no notification-listener service/binding despite existing posting/launcher-badge permissions; reject assumptions of OS dismissal/unread callbacks or durable storage; and preserve both existing Spaces markers.
- A pure, unconnected presentation helper is tested for the requested thresholds: 1–99 render numerically, values above 99 render `∞`, and zero/unknown render blank. This helper is not called by MainActivity and does not connect any notification source to Spaces.
- Wired the Stage 9.05 contract exactly once in `.github/workflows/build-and-audit.yml`, immediately after `Prepare build workspace`, when the immutable pinned Engine source is available. It runs before build/test stages.
- Spec commit: `656bf7d945a82bb29ad495db37f3c8e8ac963f64`; source contract commits: `163e35eb59e98b471981a7aa7352a12ab141f412`, `c7688dfd356d60ee73889ef852e5e5e42d64aeaf`, `b24abededbdf90f293cd6c0b8479a44100309cdd`, `6320571fd50b83a9ccc07e37eb620d2d03388036` and permission-name correction `de9c71e0421b02eb162526926a3d34463cf8ed6d`; workflow wiring commit: `9a6efe266a849fa9fe0d85999f82aad6c8f84507`.
- GitHub readback confirmed the test source contains the synthetic collision cases, tag-omission check, 1/99/100 threshold cases, ten test methods, and no integration into MainActivity. Workflow readback confirms exactly one test step after workspace preparation.
- The Python contract has NOT been executed. CI has NOT been dispatched. Java compilation, Gradle build, APK, emulator, and physical-device validation are NOT claimed.

## Current status
`SPECIFICATION_ADDED_AND_READ_BACK_PASS; TEST_CONTRACT_ADDED_AND_READ_BACK_PASS; WORKFLOW_WIRED_ONCE_AND_READ_BACK_PASS; CONTRACT_NOT_RUN; CI_NOT_RUN; NO_BUILD_OR_RUNTIME_VALIDATION.`

## Safety
No main-branch changes. PR #4 remains open, Draft and unmerged. No changes to CloneStore, Global settings, profile documents, runtime binding, accounts, credentials, sessions, tokens, cookies, app-private data or Engine source.


## 2026-12-03 — Validation trigger amendment (specification before workflow change)

### Reason
The Stage 9.05 contract is wired into the build workflow after the pinned Engine workspace is prepared, but the latest feature-branch commit has no associated Actions run. The workflow currently listens for pushes only on `main`, pull requests targeting `main`, and manual `workflow_dispatch`. PR #4 must remain Draft, and the available GitHub connection does not expose a workflow-dispatch action. Therefore, a branch-scoped push trigger is required to validate this feature branch without changing PR review state or touching `main`.

### Approved scope for this amendment
- Add `feat/veyra-vault-product-foundation` to the workflow's push branch filter while retaining the existing `main` push, PR-to-`main`, and manual-dispatch triggers.
- A push to the feature branch must run the existing read-only Stage 9.05 contract after `Prepare build workspace` and may run the existing unsigned build/audit job.
- Do not sign artifacts for a feature-branch push. Preserve signing for manual dispatch and pushes to `main`; pull-request builds remain unsigned.
- Do not mark PR #4 ready for review, merge it, alter its base, change `main`, or alter upstream Engine files.
- Keep unread-count integration out of Spaces; do not modify notification listeners, permissions, runtime profiles, CloneStore, Global settings, or user/session data.

### Acceptance criteria
- Workflow push filter includes only the existing `main` plus this exact feature branch.
- The Stage 9.05 test step remains present exactly once and after workspace preparation.
- Feature-branch push runs the audit/build job without executing the signing job.
- A run on the resulting head commit is inspected; test result, build result, and signing state are reported separately.
- PR #4 remains open, Draft, and unmerged, and `main` remains unchanged.
- If the push event does not create an Actions run, report that limitation rather than treating source checks as an executed test.

### Evidence before workflow amendment
- Corrected the stale singleton-modifier assertion in `scripts/test_stage_9_05_clone_notification_badge_audit.py`; commit `ff24c14ee4c31086f05680891ba1eb36ad9332dc`.
- GitHub readback confirmed the corrected assertion exactly once and no stale assertion.
- Twelve deterministic source-contract checks against the pinned Engine/app/workflow sources passed in-session. These checks are a source-readback cross-check, not execution of the Python unittest suite.
- The Python suite and CI remain NOT RUN at this point.


### Temporary compatibility with the Stage 8.32 anti-duplicate trigger contract
- This feature-branch push is a temporary validation exception to Stage 8.32's original policy of validating feature-branch commits through the PR event only.
- It is limited to `feat/veyra-vault-product-foundation` while PR #4 remains Draft and must not add any other branch to the push allowlist.
- The Stage 8.32 contract test must validate the exact push allowlist `main` + this feature branch, retain pull requests targeting `main`, and reject any additional branch entries.
- Do not mark PR #4 ready for review. After the full feature-branch CI run succeeds (including the Stage 9.05 contract and build/audit), remove this temporary feature-branch push entry and restore Stage 8.32's main-only push policy. This avoids duplicate push/PR workflows once the PR leaves Draft.


## 2026-12-03 — pinned Engine singleton modifier-order assertion

### Source/test comparison
- The immutable Engine source is pinned to ALEX5402/NewBlackbox@89b59836c66f173756a4ae258cf379a957649820.
- Its BNotificationManagerService singleton declaration is exactly: private final static BNotificationManagerService sService = new BNotificationManagerService();
- The Stage 9.05 source contract currently expects the modifier order private static final, which does not match the pinned source.
- Java permits both modifier orders, but the audit must assert the actual pinned source spelling rather than imply an Engine code defect.

### Bounded test-contract correction
- Change only the singleton declaration substring in scripts/test_stage_9_05_clone_notification_badge_audit.py to private final static BNotificationManagerService sService.
- Retain the package/user-keyed in-memory NotificationRecord map checks, ID-generation collision checks, tag omission, notification enqueue/cancel/delete behavior, manifest listener-permission checks, and the synthetic unread formatting boundaries.
- Keep the audit read-only. Do not edit the pinned Engine source, add NotificationListenerService, infer unread state from the Android notification shade, or connect any count to Spaces.
- Keep current Space-number and bottom-right configured-profile markers unchanged; unread count integration remains blocked until source/data completeness and collision semantics are proven.

### Acceptance and safety
- Read back this amendment before editing the source-contract script.
- Read back the assertion and confirm it exactly matches the pinned Engine declaration.
- Run the Stage 9.05 read-only contract only after earlier workflow gates pass; do not mark it executed while its step is skipped.
- No real Clone, notification, account, credential, session, token, cookie, or app-private data is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
