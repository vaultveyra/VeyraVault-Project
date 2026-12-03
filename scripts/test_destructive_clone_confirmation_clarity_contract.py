#!/usr/bin/env python3
"""Source contract for destructive Clone confirmation identity and safety."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github/workflows/build-and-audit.yml").read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        raise SystemExit("FAIL: " + message)


helper_start = MAIN.index("private String formatCloneTargetIdentity")
helper_end = MAIN.index("private void confirmClearCloneData", helper_start)
helper = MAIN[helper_start:helper_end]
require("item.displayName == null" in helper and "item.displayName.trim().isEmpty()" in helper,
        "single Clone display-name fallback missing")
require("item.packageName" in helper and "item.getSpaceNumber()" in helper,
        "single Clone identity must include package and Space number")
require('"App: "' in helper and '"\\nPackage: "' in helper and '"\\nSpace: "' in helper,
        "English identity labels missing")
require('"برنامه: "' in helper and '"\\nشناسه بسته: "' in helper and '"\\nشماره فضا: "' in helper,
        "Persian identity labels missing")

clear_start = MAIN.index("private void confirmClearCloneData")
uninstall_start = MAIN.index("private void confirmUninstallClone", clear_start)
clear = MAIN[clear_start:uninstall_start]

execute_single_start = MAIN.index("private void executeCloneUninstall", uninstall_start)
confirm_uninstall = MAIN[uninstall_start:execute_single_start]
batch_start = MAIN.index("private void confirmBatchUninstall", execute_single_start)
execute_single = MAIN[execute_single_start:batch_start]

batch_end = MAIN.index("private TextView makePillChip", batch_start)
batch = MAIN[batch_start:batch_end]

require("formatCloneTargetIdentity(item)" in clear,
        "clear data confirmation must identify exact Clone")
require(".setNegativeButton(" in clear and ".setPositiveButton(" in clear,
        "clear data must keep explicit cancel and confirm buttons")
require("EngineOperationQueue.submit(" in clear,
        "clear data must preserve Engine operation queue")
require("Engine.clearCloneData(item.packageName, item.userId)" in clear,
        "clear-data Engine call changed")

# Uninstall confirmation is a UI boundary; the serialized transaction is a separate method.
require("formatCloneTargetIdentity(item)" in confirm_uninstall,
        "uninstall confirmation must identify exact Clone")
require(".setNegativeButton(" in confirm_uninstall and ".setPositiveButton(" in confirm_uninstall,
        "uninstall must keep explicit cancel and confirm buttons")
require("executeCloneUninstall(item)" in confirm_uninstall,
        "uninstall confirmation must delegate to the queued transaction")
require("Engine.uninstallClone(" not in confirm_uninstall,
        "uninstall dialog must not call Engine directly")
require("repository.removeClone(" not in confirm_uninstall + execute_single,
        "uninstall dialog must use journal cleanup resume, not legacy direct removal")

require("EngineOperationQueue.submit(" in execute_single,
        "single uninstall must use shared Engine queue")
require("requestExactCloneUninstall(item)" in execute_single,
        "single uninstall must use exact journal helper")
require("CloneUninstallDispatch.ENGINE_UNKNOWN" in execute_single
        and "CloneUninstallDispatch.ENGINE_FAILED" in execute_single,
        "single uninstall must preserve UNKNOWN and FAILED outcomes")
require("engineFailure != null || dispatch == null" in execute_single,
        "single uninstall must reject failed or missing queue outcomes")
require("repository.resumeCloneCleanup(item.packageName, item.userId" in execute_single,
        "single uninstall must resume exact journal cleanup after accepted Engine outcome")
require(execute_single.index("EngineOperationQueue.submit(")
        < execute_single.index("requestExactCloneUninstall(item)")
        < execute_single.index("repository.resumeCloneCleanup(item.packageName, item.userId"),
        "single uninstall queue/helper/cleanup ordering changed")

# The helper persists exact cleanup intent before querying or mutating Engine state.
request_start = MAIN.index("private CloneUninstallDispatch requestExactCloneUninstall(")
request_end = MAIN.index("private String formatCloneTargetIdentity(", request_start)
request_uninstall = MAIN[request_start:request_end]
require("CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)" in request_uninstall,
        "exact cleanup intent must be written before Engine state lookup")
require("Engine.getCloneInstallState(item.packageName, item.userId)" in request_uninstall,
        "exact Clone Engine state query missing")
require("if (state == Engine.CloneInstallState.UNKNOWN) return CloneUninstallDispatch.ENGINE_UNKNOWN;" in request_uninstall,
        "UNKNOWN Engine state must block uninstall")
require("if (state == Engine.CloneInstallState.ABSENT) return CloneUninstallDispatch.ALREADY_ABSENT;" in request_uninstall,
        "already absent Clone must be handled idempotently")
require("Engine.uninstallClone(item.packageName, item.userId)" in request_uninstall,
        "exact per-Clone Engine uninstall dispatch missing")
require(request_uninstall.index("CloneStore.requestCloneCleanup(")
        < request_uninstall.index("Engine.getCloneInstallState(")
        < request_uninstall.index("Engine.uninstallClone("),
        "cleanup intent / state check / uninstall order changed")
require("Engine.isCloneConfirmedAbsent(" not in MAIN,
        "MainActivity must delegate independent Engine absence verification to repository resume")

require("item.getSpaceNumber()" in helper,
        "single target Space number missing")

require("entry.displayName == null" in batch and "entry.displayName.trim().isEmpty()" in batch,
        "batch display-name fallback missing")
require("entry.packageName" in batch and "entry.getSpaceNumber()" in batch,
        "batch target must show package and Space number")
require("Final confirmation for batch uninstall" in batch
        and ".setNegativeButton(" in batch and ".setPositiveButton(" in batch,
        "batch uninstall must retain final confirmation and cancel action")
require("runBatchUninstall(all, checked, 0, new int[]{0, 0, 0, 0, 0})" in batch,
        "batch confirmation must retain its five distinct outcome counters")

runner_start = MAIN.index("private void runBatchUninstall")
runner_end = MAIN.index("private CloneUninstallDispatch requestExactCloneUninstall(", runner_start)
runner = MAIN[runner_start:runner_end]
require("while (next < all.size() && !checked[next]) next++" in runner,
        "batch runner must continue to process selected entries only")
require("EngineOperationQueue.submit(" in runner
        and "requestExactCloneUninstall(entry)" in runner,
        "batch uninstall must use the shared queue and exact Clone helper")
require("CloneUninstallDispatch.ENGINE_UNKNOWN" in runner
        and "CloneUninstallDispatch.ENGINE_FAILED" in runner,
        "batch uninstall must preserve UNKNOWN and FAILED outcomes")
require("repository.resumeCloneCleanup(entry.packageName, entry.userId" in runner,
        "batch uninstall must resume cleanup for the exact selected Clone")
require(runner.index("EngineOperationQueue.submit(")
        < runner.index("requestExactCloneUninstall(entry)")
        < runner.index("repository.resumeCloneCleanup(entry.packageName, entry.userId"),
        "batch queue/helper/cleanup ordering changed")
require("runBatchUninstall(all, checked, nextIndex, counts)" in runner,
        "batch runner must preserve sequential order")

confirm_style_start = MAIN.index("private void showConfirmationDialog")
confirm_style_end = MAIN.index("private void showBatchUninstallDialog", confirm_style_start)
style = MAIN[confirm_style_start:confirm_style_end]
for token in ("UiPalette.textPrimary", "UiPalette.textSecondary", "UiPalette.error",
              "setMinHeight(dp(48))", "fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR"):
    require(token in style, "confirmation style contract missing: " + token)
require("test_destructive_clone_confirmation_clarity_contract.py" in WORKFLOW,
        "destructive confirmation contract must be wired into build-and-audit workflow")

print("PASS: destructive Clone confirmation identity, explicit confirmation and batch safety")
