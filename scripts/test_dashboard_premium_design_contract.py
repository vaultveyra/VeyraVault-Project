from pathlib import Path
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
ui = root / "app/src/main/java/com/veyravault/space/ui"
palette = (ui / "UiPalette.java").read_text(encoding="utf-8")
dashboard = (ui / "DashboardActivity.java").read_text(encoding="utf-8")
base = (ui / "BaseActivity.java").read_text(encoding="utf-8")
light_root = ET.parse(root / "app/src/main/res/values/colors.xml").getroot()
dark_root = ET.parse(root / "app/src/main/res/values-night/colors.xml").getroot()

def colors(resource_root):
    return {entry.attrib["name"]: entry.text.strip().upper()
            for entry in resource_root.findall("color")}

light = colors(light_root)
dark = colors(dark_root)

# The shared resources and UiPalette must implement the approved dual visual identity.
assert light["bg_page"] == "#F4F2FF"
assert light["bg_card"] == "#FFFFFF"
assert light["primary_blue"] == "#1D4ED8"
assert light["brand_violet"] == "#7048D8"
assert dark["bg_page"] == "#080D2B"
assert dark["bg_card"] == "#151D49"
assert dark["primary_blue"] == "#9CB2FF"
assert dark["brand_violet"] == "#AD8BFF"
for key in light:
    assert key in dark, f"Light color {key} has no dark-theme counterpart"

for token in (
    "surfaceElevated(Context context)",
    "accentSecondary(Context context)",
    "accentTertiary(Context context)",
    "accentSecondarySurface(Context context)",
    "onAccent(Context context)",
    "divider(Context context)",
    "successSurface(Context context)",
    "warningSurface(Context context)",
    "errorSurface(Context context)",
):
    assert token in palette, f"Missing semantic UiPalette token: {token}"

# Dashboard hierarchy follows the approved reference without replacing live data.
create_start = dashboard.index("    @Override protected void onCreate(Bundle state)")
create_end = dashboard.index("private android.graphics.drawable.GradientDrawable dashboardCardBackground()", create_start)
on_create = dashboard[create_start:create_end]
for marker in (
    "createLanguageAction(fa)",
    "createQuickLockControl(fa)",
    "ic_veyra_shield_mark",
    "VeyraVault",
    "root.addView(pageTitleRow)",
    'clockCard(fa ? "تهران" : "Tehran", "Asia/Tehran", fa, true)',
    'View newYorkClock = clockCard(fa ? "نیویورک" : "New York",',
    '"America/New_York", fa, false);',
    "final TextView deviceInfo = addSummaryCard",
    "System VPN & network status",
    "final TextView globalMetadataSummary = addSummaryCard",
    "final TextView profileSummary = addSummaryCard",
    "root.addView(stats, new LinearLayout.LayoutParams(",
    "Security & Engine status (read-only)",
    'createVeyraBottomNavigation(fa, "dashboard")',
    "AsyncCloneRepository.getInstance(getApplicationContext()).loadClones(",
):
    assert marker in on_create, f"Dashboard missing required design/behavior marker: {marker}"

ordered = (
    "root.addView(clocks, new LinearLayout.LayoutParams(",
    "final TextView deviceInfo = addSummaryCard",
    "hostNetworkSummary = addSummaryCard",
    "final TextView globalMetadataSummary = addSummaryCard",
    "root.addView(stats, new LinearLayout.LayoutParams(",
    "platformSecuritySummary = addSummaryCard",
    'addSectionHeading(root, fa ? "دسترسی سریع" : "Quick actions")',
)
positions = [on_create.index(marker) for marker in ordered]
assert positions == sorted(positions), "Dashboard's page-specific visual hierarchy is out of order"

# Live clocks and date lifecycle remain platform-backed and time-zone specific.
for marker in (
    "new TextClock(this)",
    'clock.setTimeZone(zoneId)',
    '"Asia/Tehran"',
    '"America/New_York"',
    'clock.setFormat24Hour("HH:mm:ss")',
    'clock.setFormat12Hour("h:mm:ss a")',
    "DashboardDateFormatter.formatTehranJalaliDate(now, fa)",
    "DashboardDateFormatter.formatNewYorkGregorianDate(now, fa)",
    "dateRefreshHandler.removeCallbacks(task)",

    "dateRefreshTasks.clear()",
):
    assert marker in dashboard, f"Dashboard clock/date behavior missing: {marker}"

assert 'clock.setFormat24Hour("hh:mm:ss a")' not in dashboard, "Dashboard must not use the obsolete 24-hour format"

# Counts, profiles, VPN/network and security remain real, asynchronous or read-only.
for marker in (
    "cloneCount.setText(String.valueOf(result.getValue().size()))",
    "spaceCount.setText(String.valueOf(spaces.size()))",
    "loadEffectiveProfileSummary(result.getValue(), profileSummary, fa)",
    "ProfileResolver.resolve(",
    "ProfileRuntimeApplier.systemFallback()",
    "NetworkCapabilities.TRANSPORT_VPN",
    "getActiveNetwork()",
    "SecurityManager",
    "EngineOperationQueue.submit(() ->",
    "Core detected; full readiness is not verified",
    "Public IP",
    "Not checked",
):
    assert marker in dashboard, f"Dashboard real-data contract missing: {marker}"

# The common quick-lock must still delegate to the authenticated security authority.
assert "createQuickLockControl(boolean fa)" in base
assert "SecurityManager.lockSession()" in base
assert "SecurityLockActivity.class" in base
assert "Turning it OFF never authenticates" in base or "never authenticates" in base
assert "createVeyraBottomNavigation(boolean fa, String selectedTab)" in base

# Keep first-frame work bounded: no package scan, URL lookup, blocking sleep or bitmap decode in Dashboard creation.
for forbidden in (
    "queryIntentActivities(",
    "loadIcon(",
    "HttpURLConnection",
    "URL.openConnection(",
    "BitmapFactory.decode",
    "Thread.sleep(",
    "StrictMode.setThreadPolicy(",
):
    assert forbidden not in on_create, f"Expensive or external work added to Dashboard onCreate: {forbidden}"

# No fabricated network endpoint or decorative status source.
lower = dashboard.lower()
for forbidden in ("api.ipify", "ifconfig.me", "icanhazip", "fake vpn", "mock connected"):
    assert forbidden not in lower

assert "shield.setImageResource(com.veyravault.space.R.drawable.ic_veyra_shield_mark);" in on_create
assert "shield.setImageResource(com.veyravault.space.R.drawable.ic_vv_nav_vpn);" not in on_create
assert "dashboardCardBackground()" in dashboard
assert "UiPalette.surfaceElevated(this)" in dashboard
assert "setElevation(dp(2))" in dashboard
print("PASS: dual-theme VeyraVault semantic palette and resource parity.")
print("PASS: Dashboard follows the approved branded hierarchy with live clocks and responsive cards.")
print("PASS: counts/profile/network/security remain real, async/read-only and lifecycle-aware.")
print("PASS: no package scan, remote IP lookup, bitmap decode or blocking sleep was added to Dashboard creation.")
