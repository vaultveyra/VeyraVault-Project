# Stage 8.97 — Whole-tree Engine call-site and cleanup race audit

## Objective
Complete a whole-tree source inventory of every Java source under app/src/main/java and classify every direct Engine interaction that can affect Clone, Space, account, profile, location, launch, installation, or runtime state. Then inspect queue serialization, process-death boundaries, exported entry points, and recovery semantics.

## Required audit
- Enumerate every direct Engine method invocation and every Engine API wrapper use across the complete app Java tree; classify as read-only, package+user Clone mutation, Space/user-scoped mutation, provisioning rollback, diagnostics, or unrelated.
- For every Clone-scoped Engine mutation, prove that it is submitted through EngineOperationQueue and checks exact packageName + userId operational state inside the queued task immediately before Engine IPC.
- Provisioning rollback is a separate reserved-identity case: before its queued Engine uninstall, revalidate the exact reservation token and confirm that the identity is not committed in the Clone registry, not retired, and not present in the cleanup journal. If the reservation was released/consumed or state is ambiguous, do not uninstall; preserve state for manual recovery.
- For Space/user-scoped operations (for example GMS), explicitly preserve their Space scope; do not broaden them into package cleanup or whole-user deletion.
- Inspect all direct Engine read paths that may run during cleanup. Reads must not authorize later mutations without revalidation inside the queued mutation.
- Inspect every external/implicit intent, receiver, exported activity/provider/service, shortcut, notification/deep-link entry point, and stale UI callback that can trigger Clone actions.
- Audit all CloneStore cleanup journal stages for process death/restart. Only REGISTRY_RETIRED may auto-complete under the existing strict startup recovery; REQUESTED and intermediate stages must remain durable and must not auto-advance without independent Engine ABSENT and exact managed-root absence proof.
- Audit lock order and deadlock risks: CloneStore -> profile stores; never hold CloneStore.class across Engine/Binder IPC; Engine queue task must not wait on work that needs the same queue.
- Add targeted tests/source-contract checks for any confirmed bypass or ambiguity. Do not invent runtime guarantees from static inspection.

## Acceptance
- Whole-tree Java file count and scanned file inventory are recorded.
- Every direct Engine invocation is listed/classified; all package-scoped mutators are guarded or explicitly documented as an unresolved defect.
- No broad user-ID cleanup; exact packageName + userId isolation preserved.
- Any changes are small, source-backed, and accompanied by tests and docs.
- Stage status distinguishes audited source from tests actually executed. No build/test/CI/APK/device success claim without execution evidence.

## Constraints
- Do not access or delete real Clone, account, session, credential, or user profile data.
- Do not modify main, merge PR #4, or change its Draft/open state.
- Preserve AIDL/API compatibility, cleanup journal schema/stages, and existing behavior unrelated to verified defects.
- If the full inventory cannot be completed, document exact remaining files/categories rather than claiming completion.

## Initial status
SPEC_RECORDED; WHOLE_TREE_SCAN_NOT_STARTED; NO_RUNTIME_VALIDATION.
