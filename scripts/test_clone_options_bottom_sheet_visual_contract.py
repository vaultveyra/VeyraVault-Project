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
    require(method.count(route) == 1,
            "existing Clone action route must appear exactly once: " + route)

require(method.count("makeSheetActionBtn(") == 10,
        "the ten established action tiles must remain represented exactly once")

management_start = method.index("addSheetActionSection(root, R.string.clone_options_management")
profile_start = method.index("addSheetActionSection(root, R.string.clone_options_profile_access")
caution_start = method.index("addSheetActionSection(root, R.string.clone_options_caution")
sheet_end = method.index("sheetScroll.addView(root", caution_start)
management_group = method[management_start:profile_start]
profile_group = method[profile_start:caution_start]
caution_group = method[caution_start:sheet_end]
for route in routes[:3]:
    require(route in management_group, "routine action moved out of management group: " + route)
for route in routes[3:6]:
    require(route in profile_group, "profile/access action moved out of its group: " + route)
for route in routes[6:10]:
    require(route in caution_group, "caution action moved out of its group: " + route)

location_action = method[method.index("btnSetLoc.setOnClickListener"):management_start]
require("SetLocationActivity.class" in location_action
        and 'putExtra("pkg", item.packageName)' in location_action
        and 'putExtra("uid", item.userId)' in location_action,
        "Set Location must preserve its exact Activity destination and pkg/uid extras")
require("process termination is not verified" in method
        and "پایان فرایند قابل تأیید نیست" in method,
        "Stop App must retain truthful non-termination-confirmation feedback")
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

# Saved profile metadata must never be presented as live device/GPS observation.
require("getString(R.string.clone_saved_location," in method,
        "saved coordinates/status must carry an explicit saved-location label")
require("getString(R.string.clone_saved_device_identity," in method,
        "saved device model must carry an explicit saved-metadata label")
for marker in ("getLastKnownLocation(", "getCurrentLocation(", "requestLocationUpdates(",
               "FusedLocationProviderClient"):
    require(marker not in method, "bottom sheet must not query live location: " + marker)

title_row = method.split("TextView titleTv =", 1)[1].split("infoCol.addView(titleTv)", 1)[0]
location_row = method.split("TextView locSub =", 1)[1].split("infoCol.addView(locSub)", 1)[0]
require("setMaxLines(" not in title_row and "setEllipsize(" not in title_row,
        "Clone display name must wrap naturally without line truncation")
require("setMaxLines(" not in location_row and "setEllipsize(" not in location_row,
        "saved location summary must wrap naturally without line truncation")
if "TextView devSub =" in method:
    device_row = method.split("TextView devSub =", 1)[1].split("infoCol.addView(devSub)", 1)[0]
    require("setMaxLines(" not in device_row and "setEllipsize(" not in device_row,
            "saved device summary must wrap naturally without line truncation")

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

for name in ("clone_options_management", "clone_options_profile_access", "clone_options_caution",
             "clone_saved_location", "clone_saved_device_identity"):
    require(re.search(r'<string name="' + name + r'">[^<]+</string>', STRINGS_FA) is not None,
            "Persian base string missing: " + name)
    require(re.search(r'<string name="' + name + r'">[^<]+</string>', STRINGS_EN) is not None,
            "English string missing: " + name)

for name in ("clone_saved_location", "clone_saved_device_identity"):
    require(re.search(r'<string name="' + name + r'">[^<]*%1\$s[^<]*</string>', STRINGS_FA) is not None,
            "Persian saved-metadata string must expose the formatted value: " + name)
    require(re.search(r'<string name="' + name + r'">[^<]*%1\$s[^<]*</string>', STRINGS_EN) is not None,
            "English saved-metadata string must expose the formatted value: " + name)

require("test_clone_options_bottom_sheet_visual_contract.py" in WORKFLOW,
        "bottom sheet contract must be wired into build-and-audit workflow")
require("NotificationListenerService" not in MAIN,
        "visual refinement must not add notification-listener access")
# Read-only CloneStore lifecycle/metadata access is allowed during rendering. Direct
# registry, reservation and cleanup mutation APIs are not allowed in this method.
for mutator in (
    "CloneStore.saveAll(",
    "CloneStore.upsertClone(",
    "CloneStore.removeClone(",
    "CloneStore.requestCloneCleanup(",
    "CloneStore.finalizeCloneCleanup(",
    "CloneStore.commitReservedClone(",
):
    require(mutator not in method,
            "bottom sheet rendering must not invoke CloneStore mutator: " + mutator)

require("CloneStore.CleanupStage" in method and "getCloneCleanupStage(item)" in method,
        "sheet may inspect the exact Clone cleanup stage without mutating it")
require("CloneStore.requireCloneOperational(getApplicationContext()," in method,
        "queued Stop action must retain its exact Clone operational guard")

print("PASS: Clone Options semantic groups, responsive layout, localization and callback preservation")
