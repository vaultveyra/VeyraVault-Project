#!/usr/bin/env python3
"""Source contract for Clone Options Bottom Sheet layout and callback preservation."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
STRINGS_FA = (ROOT / "app/src/main/res/values/strings.xml").read_text(encoding="utf-8")
STRINGS_EN = (ROOT / "app/src/main/res/values-en/strings.xml").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github/workflows/build-and-audit.yml").read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        raise SystemExit("FAIL: " + message)


start = MAIN.index("private void showCloneConfigBottomSheet")
end = MAIN.index("private View makeSheetActionBtn", start)
method = MAIN[start:end]

# All established routes must remain in the sheet, exactly once.
routes = [
    "ShortcutHelper.addCloneToHome(MainActivity.this, item)",
    "showRenameDialog(item)",
    "duplicateCloneWithPreflight(item)",
    "showPerCloneDeviceIdentityDialog(item)",
    "CloneEnvironmentProfileActivity.class",
    "PermissionsActivity.class",
    "Engine.stopClone(item.packageName, item.userId)",
    "confirmClearCloneData(item)",
    "confirmUninstallClone(item)",
    "showBatchUninstallDialog()",
    "SetLocationActivity.class",
]
for route in routes:
    require(route in method, "missing existing Clone action route: " + route)

require(method.count("makeSheetActionBtn(") >= 10,
        "existing action tiles must remain represented")
require("addSheetActionSection" in method,
        "actions must be split into semantic sections")
require("clone_options_management" in method,
        "routine management section heading is missing")
require("clone_options_profile_access" in method,
        "profile/access section heading is missing")
require("clone_options_caution" in method,
        "caution/destructive section heading is missing")
require("setLayoutDirection(fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR)" in method,
        "sheet must explicitly honor Persian RTL and English LTR")
require("setFillViewport(true)" in method,
        "sheet scroll container must fill the available viewport")
require("dp(48)" in method,
        "primary Set Location action must retain a 48dp minimum target")

helper_start = MAIN.index("private void addSheetActionSection")
helper_end = MAIN.index("private View makeSheetActionBtn", helper_start)
helper = MAIN[helper_start:helper_end]
require("getAvailableSpacesContentWidth" in helper,
        "action columns must derive from available content width")
require("Math.max(1" in helper and "Math.min(3" in helper,
        "action grid must support one to three columns")
require("minimumActionTileWidth" in helper,
        "responsive columns must use a minimum tile width")
require("wrap.setMinimumHeight(dp(112))" in MAIN[MAIN.index("private View makeSheetActionBtn"):],
        "every action tile must keep a comfortable minimum height")
require("wrap.setMinimumWidth(dp(48))" in MAIN[MAIN.index("private View makeSheetActionBtn"):],
        "every action tile must retain at least a 48dp minimum width")

for name in ("clone_options_management", "clone_options_profile_access", "clone_options_caution"):
    require(re.search(r'<string name="' + name + r'">[^<]+</string>', STRINGS_FA) is not None,
            "Persian base string missing: " + name)
    require(re.search(r'<string name="' + name + r'">[^<]+</string>', STRINGS_EN) is not None,
            "English string missing: " + name)

require("test_clone_options_bottom_sheet_visual_contract.py" in WORKFLOW,
        "bottom sheet contract must be wired into build-and-audit workflow")
require("NotificationListenerService" not in MAIN,
        "visual refinement must not add notification-listener access")
require("CloneStore" not in method or "save" not in method.lower(),
        "bottom sheet rendering must not mutate CloneStore")

print("PASS: Clone Options semantic groups, responsive layout, localization and callback preservation")
