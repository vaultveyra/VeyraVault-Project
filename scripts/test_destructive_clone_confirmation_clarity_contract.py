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
uninstall_end = MAIN.index("private void confirmBatchUninstall", uninstall_start)
uninstall = MAIN[uninstall_start:uninstall_end]
batch_start = uninstall_end
batch_end = MAIN.index("private TextView makePillChip", batch_start)
batch = MAIN[batch_start:batch_end]

for name, method in (("clear data", clear), ("uninstall", uninstall)):
    require("formatCloneTargetIdentity(item)" in method,
            name + " confirmation must identify exact Clone")
    require(".setNegativeButton(" in method and ".setPositiveButton(" in method,
            name + " must keep explicit cancel and confirm buttons")
    require("EngineOperationQueue.submit(" in method,
            name + " must preserve Engine operation queue")

require("Engine.clearCloneData(item.packageName, item.userId)" in clear,
        "clear-data Engine call changed")
require("Engine.isCloneConfirmedAbsent(item.packageName, item.userId)" in uninstall
        and "Engine.uninstallClone(item.packageName, item.userId)" in uninstall,
        "uninstall Engine call changed")
require("repository.removeClone(item.packageName, item.userId" in uninstall,
        "registry cleanup transaction missing")
require("item.getSpaceNumber()" in helper,
        "single target Space number missing")

require("entry.displayName == null" in batch and "entry.displayName.trim().isEmpty()" in batch,
        "batch display-name fallback missing")
require("entry.packageName" in batch and "entry.getSpaceNumber()" in batch,
        "batch target must show package and Space number")
require("runBatchUninstall(all, checked, 0, new int[]{0, 0, 0})" in batch,
        "batch confirmation must retain sequential runner entry")
runner_start = MAIN.index("private void runBatchUninstall")
runner_end = MAIN.index("private String formatCloneTargetIdentity", runner_start)
runner = MAIN[runner_start:runner_end]
require("while (next < all.size() && !checked[next]) next++" in runner,
        "batch runner must continue to process selected entries only")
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
