from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = (root / "app/src/main/java/com/veyravault/space/ui/DashboardActivity.java").read_text(encoding="utf-8")


def method_body(text: str, signature: str) -> str:
    start = text.index(signature)
    brace = text.index("{", start)
    depth = 0
    for index in range(brace, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[brace + 1:index]
    raise AssertionError(f"Unclosed method: {signature}")


action = method_body(source, "private void addAction(LinearLayout root, int iconResource")
for marker in (
    "card.setPadding(dp(14), dp(12), dp(14), dp(12))",
    "new android.graphics.drawable.RippleDrawable(",
    "android.content.res.ColorStateList.valueOf(UiPalette.accentSurface(this))",
    "dashboardCardBackground(), rippleMask",
    "rippleMask.setColor(android.graphics.Color.WHITE)",
    "rippleMask.setCornerRadius(dp(18))",
    "card.setMinimumHeight(dp(64))",
    "card.setElevation(dp(1))",
    "icon.setContentDescription(heading)",
    "card.setClickable(true)",
    "card.setFocusable(true)",
    "card.setContentDescription(heading + \". \" + detail)",
    "card.setOnClickListener(click)",
):
    assert marker in action, f"Dashboard quick-action interaction/visual marker missing: {marker}"

# The existing content background remains the semantic elevated surface with border/radius.
background = method_body(source, "private android.graphics.drawable.GradientDrawable dashboardCardBackground()")
for marker in (
    "shape.setColor(UiPalette.surfaceElevated(this))",
    "shape.setCornerRadius(dp(18))",
    "shape.setStroke(dp(1), UiPalette.border(this))",
):
    assert marker in background, f"Quick-action ripple content background changed: {marker}"

# Keep the four existing destinations and localized labels/details exactly wired.
for marker in (
    'fa ? "مدیریت فضاها" : "Manage Spaces"',
    "MainActivity.class",
    'fa ? "افزودن برنامه" : "Add an app"',
    "AddAppActivity.class",
    '"VPN"',
    "VpnStatusActivity.class",
    'fa ? "تنظیمات" : "Settings"',
    "SettingsHubActivity.class",
):
    assert marker in source, f"Dashboard quick-action destination missing: {marker}"

print("PASS: Dashboard quick-action cards have semantic rounded RippleDrawable feedback and a 64dp minimum height.")
print("PASS: Existing card surface, accessibility, click callback and four destinations remain intact.")
