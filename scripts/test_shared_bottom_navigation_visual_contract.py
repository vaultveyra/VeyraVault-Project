from pathlib import Path


source = Path(
    "app/src/main/java/com/veyravault/space/ui/BaseActivity.java"
).read_text(encoding="utf-8")

navigation = source.split(
    "private void addVeyraNavItem(", 1
)[1].split(
    "protected View createVeyraDetailHeader(", 1
)[0]

# Five weighted items must constrain their labels to each actual item width.
assert "nav.addView(item, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));" in navigation
assert "text.setTextSize(11f);" in navigation
assert "text.setSingleLine(true);" in navigation
assert "text.setEllipsize(android.text.TextUtils.TruncateAt.END);" in navigation
assert (
    "item.addView(text, new LinearLayout.LayoutParams("
    in navigation
)
assert (
    "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));"
    in navigation
)

# Preserve full localized accessible names, touch targets and interaction semantics.
assert "item.setContentDescription(label +" in navigation
assert "item.setMinimumHeight(lockActionDp(60));" in navigation
assert "item.setClickable(true);" in navigation
assert "item.setFocusable(true);" in navigation
assert "item.setSelected(selected);" in navigation
assert "if (!selected) item.setOnClickListener(" in navigation

# All five real destinations remain in the shared navigation factory and in order.
factory = source.split(
    "protected View createVeyraBottomNavigation(", 1
)[1].split(
    "private void addVeyraNavItem(", 1
)[0]
destinations = (
    "DashboardActivity.class",
    "MainActivity.class",
    "AddAppActivity.class",
    "VpnStatusActivity.class",
    "SettingsHubActivity.class",
)
positions = [factory.index(destination) for destination in destinations]
assert positions == sorted(positions), "Five-tab navigation order changed"
assert len(set(positions)) == 5

print("PASS: Shared bottom-navigation labels are width-constrained and END-ellipsized.")
print("PASS: Full accessible names, 60dp touch targets, selection and click behavior remain.")
print("PASS: Dashboard, Spaces, Add, VPN and Settings destinations remain in order.")
