#!/usr/bin/env python3
"""Source contract for per-Clone Spaces profile marker and unread-count honesty."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
REPO = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java").read_text(encoding="utf-8")
ENGINE = (ROOT / "app/src/main/java/com/veyravault/space/core/Engine.java").read_text(encoding="utf-8")
MANIFEST = (ROOT / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")

def require(condition, message):
    if not condition:
        raise SystemExit("FAIL: " + message)

cell_start = MAIN.index("private View buildCloneCell")
cell_end = MAIN.index("private void showCloneConfigBottomSheet", cell_start)
cell = MAIN[cell_start:cell_end]

require("Gravity.TOP | Gravity.LEFT" in cell, "Space number must be physically top-left")
require("Gravity.BOTTOM | Gravity.RIGHT" in cell, "profile marker must be physically bottom-right")
require("R.drawable.ic_vv_settings_location" in cell, "profile marker must use the non-GPS location-pin glyph")
require("cloneProfileConfiguredIdentities.contains(cloneIdentity)" in MAIN,
        "profile marker must be scoped by packageName#userId")
require("loadCloneProfileConfiguredIdentities(cloneResult.getValue()" in MAIN,
        "profile indicator snapshot must be loaded asynchronously before staged rendering")
require("custom profile configured" in cell and "no custom profile overrides" in cell,
        "tile accessibility description must distinguish Clone profile from global fallback")

method_start = REPO.index("public void loadCloneProfileConfiguredIdentities")
method_end = REPO.index("/** Read-only APK/ABI validation", method_start)
method = REPO[method_start:method_end]
require("ProfileStore.readCloneOverrideStrict" in method, "legacy Clone overrides must be inspected")
require("ProfileDocumentStore.readCloneStrict" in method, "typed Clone profile must be inspected")
require("ProfileLegacyEnvironmentBridge.mergeClone" in method, "legacy per-Clone environment values must be included")
require("clone.packageName + \"#\" + clone.userId" in method,
        "profile status key must use composite Clone identity")
require("Collections.unmodifiableSet" in method, "returned profile snapshot must be immutable")
require("readGlobalStrict" not in method, "global-only settings must not light the custom-profile marker")
require("clone.mockGpsEnabled" in method and "clone.customDeviceEnabled" in method,
        "legacy per-Clone location/device profile metadata must be recognized")

require("final TextView notificationBadge = new TextView(this);" in cell,
        "each Clone must have a dedicated top-right notification badge")
require("notificationBadge.setVisibility(View.GONE);" in cell,
        "zero or unknown counts must remain visually blank")
require("Gravity.TOP | Gravity.RIGHT" in cell,
        "notification/message badge must be physically top-right")
require("Engine.getCloneNotificationCounts(clone.packageName, clone.userId)" in MAIN,
        "active counts must be queried for the exact packageName+userId Clone")
require('total > 99 ? "∞" : String.valueOf(total)' in MAIN,
        "badge must show 1-99 and infinity above 99")
require("postDelayed(notificationRefreshRunnable, 4000L)" in MAIN,
        "active notification counts must refresh while Spaces is visible")
require("getCloneNotificationCounts(String packageName, int userId)" in ENGINE,
        "Engine facade must expose explicit package/user notification counts")
require("NotificationListenerService" not in MANIFEST,
        "do not request notification-listener access or inspect unrelated app notifications")

print("PASS: per-Clone profile marker, physical corner placement, async snapshot and unread-count honesty")

require("Gravity.TOP | Gravity.LEFT" in cell, "Space number badge must be physically top-left")
require("Gravity.BOTTOM | Gravity.RIGHT" in cell, "custom-profile marker must remain physically bottom-right")
require("buildingNotificationBadgeViews.put(cloneIdentity, notificationBadge);" in cell,
        "top-right badge view must be registered for its exact Clone identity")
