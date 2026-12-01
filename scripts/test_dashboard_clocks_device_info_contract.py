from pathlib import Path

ui = Path("app/src/main/java/com/veyravault/space/ui")
source = (ui / "DashboardActivity.java").read_text(encoding="utf-8")
base = (ui / "BaseActivity.java").read_text(encoding="utf-8")

# Live clocks must use platform TextClock with explicit IANA zones, not hard-coded strings.
assert "new TextClock(this)" in source
assert 'clock.setTimeZone(zoneId)' in source
assert '"Asia/Tehran"' in source
assert '"America/New_York"' in source
assert 'clock.setFormat24Hour("HH:mm:ss")' in source
assert 'clock.setFormat12Hour("h:mm:ss a")' in source
assert 'clock.setFormat24Hour("hh:mm:ss a")' not in source

# Responsive layout must protect the live clock strings on narrow screens and enlarged text.
assert "float screenWidthDp = getResources().getDisplayMetrics().widthPixels" in source
assert "float fontScale = getResources().getConfiguration().fontScale;" in source
assert "screenWidthDp <= 380f || fontScale >= 1.25f" in source
assert "clocks.setOrientation(stackClockCards" in source
assert "? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL" in source
clock_layout = source.split("// Keep both live clocks side-by-side", 1)[1].split(
    "root.addView(clocks);", 1
)[0]
assert "ViewGroup.LayoutParams.MATCH_PARENT" in clock_layout
assert "nyStackedLp.topMargin = dp(8);" in clock_layout
assert clock_layout.count("0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f") == 2
assert clock_layout.index('"Asia/Tehran"') < clock_layout.index('"America/New_York"')

# Periodic date refresh is foreground-only and lifecycle-safe.
assert "scheduleDateRefreshTasks();" in source
assert "private void scheduleDateRefreshTasks()" in source
assert "dateRefreshHandler.postDelayed(task, 60_000L);" in source
assert "for (Runnable task : dateRefreshTasks) dateRefreshHandler.removeCallbacks(task);" in source
clock_card = source.split("private View clockCard(", 1)[1].split("private int dp(", 1)[0]
assert "dateRefreshHandler.postDelayed(refreshTask, 60_000L);" not in clock_card

# Dashboard statistics cards adapt to narrow windows and enlarged system text.
stats_layout = source.split("LinearLayout stats = new LinearLayout(this);", 1)[1].split(
    "root.addView(stats);", 1
)[0]
assert "boolean stackStatsCards = screenWidthDp <= 380f || fontScale >= 1.25f;" in stats_layout
assert "stats.setOrientation(stackStatsCards" in stats_layout
assert "? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL" in stats_layout
assert "ViewGroup.LayoutParams.MATCH_PARENT" in stats_layout
assert "spaceParams.topMargin = dp(8);" in stats_layout
assert "spaceParams.setMarginStart(dp(10));" in stats_layout
assert stats_layout.count("0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f") == 2
assert stats_layout.index('fa ? "تعداد کلون‌ها" : "Clones"') < stats_layout.index(
    'fa ? "تعداد فضاها" : "Spaces"'
)
assert "final TextView cloneCount = (TextView) cloneCard.getChildAt(0);" in stats_layout
assert "final TextView spaceCount = (TextView) spaceCard.getChildAt(0);" in stats_layout

# Host VPN/network status is refreshed when Dashboard returns to foreground.
assert "private TextView hostNetworkSummary;" in source
resume_block = source.split("@Override protected void onResume()", 1)[1].split(
    "@Override protected void onPause()", 1)[0]
pause_block = source.split("@Override protected void onPause()", 1)[1].split(
    "private void hideReadOnlyPlatformStatus()", 1)[0]
create_block = source.split("@Override protected void onCreate(Bundle state)", 1)[1].split(
    "private android.graphics.drawable.GradientDrawable dashboardCardBackground()", 1)[0]
assert "loadHostNetworkSummary(hostNetworkSummary, LocaleHelper.isPersian(this));" in resume_block
assert "dashboardNetworkGeneration++;" in pause_block
assert "loadHostNetworkSummary(" not in create_block
assert "dashboardNetworkExecutor.execute(() ->" in source

# Device details are sourced from Android Build fields.
assert "Build.MANUFACTURER" in source
assert "Build.MODEL" in source
assert "Build.VERSION.RELEASE" in source

# Preserve asynchronous registry-backed counts and all existing dashboard destinations.
assert "AsyncCloneRepository.getInstance(getApplicationContext()).loadClones(" in source
# Dashboard delegates the five destinations to BaseActivity's shared navigation.
assert 'createVeyraBottomNavigation(fa, "dashboard")' in source
navigation = base.split("protected View createVeyraBottomNavigation(", 1)[1].split(
    "private void addVeyraNavItem(", 1)[0]
for destination in (
    "DashboardActivity.class",
    "MainActivity.class",
    "AddAppActivity.class",
    "VpnStatusActivity.class",
    "SettingsHubActivity.class",
):
    assert destination in navigation, f"Shared Dashboard navigation is missing {destination}"

print("PASS: Dashboard city clocks use live platform TextClock with Tehran/New York time zones.")
print("PASS: City-date refresh tasks are scheduled only while Dashboard is resumed.")
print("PASS: Host VPN/network summary refreshes on resume and ignores stale inactive-screen results.")
print("PASS: Device model/Android version are sourced from platform Build fields.")
print("PASS: Registry-backed counts and existing dashboard navigation remain present.")
