#!/usr/bin/env python3
"""Source contract for Set Location manual coordinate dialog polish."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app/src/main/java/com/veyravault/space/ui/SetLocationActivity.java").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github/workflows/build-and-audit.yml").read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        raise SystemExit("FAIL: " + message)


start = SOURCE.index("private void showCitiesDialog")
end = SOURCE.index("\n    }", start)
method = SOURCE[start:end]

require("ابتدا عرض جغرافیایی و سپس طول جغرافیایی را وارد کنید." in method,
        "Persian coordinate order guidance missing")
require("Enter latitude first, followed by longitude." in method,
        "English coordinate order guidance missing")
require("Example: 1.3588, 103.8742" in method,
        "English coordinate example missing")
require("نمونه: 1.3588, 103.8742" in method,
        "Persian coordinate example missing")
require("TYPE_NUMBER_FLAG_DECIMAL" in method and "TYPE_NUMBER_FLAG_SIGNED" in method,
        "signed decimal numeric keyboard must be requested")
require("setTextDirection(View.TEXT_DIRECTION_LTR)" in method,
        "coordinate entry must remain LTR in both app languages")
require("setMinHeight(dp(52))" in method,
        "coordinate field must have a comfortable minimum height")
require("setMinHeight(dp(48))" in method,
        "dialog actions must retain minimum 48dp height")
require("ScrollView coordinateScroll" in method and "coordinateScroll.setFillViewport(false)" in method,
        "coordinate dialog content must be scrollable")
require('String[] p = et.getText().toString().split(",")' in method,
        "existing comma-separated coordinate format changed")
require("Double.parseDouble(p[0].trim())" in method and "Double.parseDouble(p[1].trim())" in method,
        "existing latitude/longitude parsing order changed")
require(method.count("updateSelectedPoint(") == 1,
        "manual coordinate confirmation must update the pending point exactly once")
require("private void updateSelectedPoint" in SOURCE,
        "existing geographic validation method missing")
validation = SOURCE[SOURCE.index("private void updateSelectedPoint"):SOURCE.index("private void selectCity")]
for check in ("Double.isNaN(lat)", "Double.isInfinite(lat)", "lat < -90.0d", "lat > 90.0d",
              "Double.isNaN(lng)", "Double.isInfinite(lng)", "lng < -180.0d", "lng > 180.0d"):
    require(check in validation, "existing geographic range validation missing: " + check)
require("test_set_location_manual_coordinate_dialog_contract.py" in WORKFLOW,
        "coordinate dialog contract must be wired into build-and-audit workflow")
require("ACCESS_FINE_LOCATION" not in method and "requestPermissions" not in method,
        "manual coordinate entry must not add location permission requests")

print("PASS: Set Location manual coordinate dialog layout, localization and parser preservation")
