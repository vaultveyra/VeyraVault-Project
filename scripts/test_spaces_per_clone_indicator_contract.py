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

require("Exact per-Clone unread-message counts are not exposed" in cell,
        "unknown unread count must not be fabricated")
require("NotificationListenerService" not in MANIFEST,
        "do not silently add notification-listener access as a substitute for in-app unread count")
require("unread" not in ENGINE.lower() and "notification" not in ENGINE.lower(),
        "VeyraVault Engine.java wrapper must not claim an exact unread-count API")

print("PASS: per-Clone profile marker, physical corner placement, async snapshot and unread-count honesty")

require("Gravity.TOP | Gravity.LEFT" in cell, "Space number badge must be physically top-left")
require("Gravity.BOTTOM | Gravity.RIGHT" in cell, "custom-profile marker must remain physically bottom-right")
require("Exact per-Clone unread-message counts are not exposed by the current Engine contract." in cell,
        "top-right unread badge must remain absent while exact source is blocked")
