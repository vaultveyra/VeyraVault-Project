# Stage 9.05 — Clone notification badge feasibility and lifecycle audit (SPEC FIRST)

## Status
Specification only. No production implementation or Spaces badge integration is authorized in this stage.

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
- The main app manifest does not declare a NotificationListenerService or notification-listener binding.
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

## Safety
No main-branch changes. PR #4 remains open, Draft and unmerged. No changes to CloneStore, Global settings, profile documents, runtime binding, accounts, credentials, sessions, tokens, cookies, app-private data or Engine source.