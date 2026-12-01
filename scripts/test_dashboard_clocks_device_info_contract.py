from pathlib import Path

source = Path("app/src/main/java/com/veyravault/space/ui/DashboardActivity.java").read_text(encoding="utf-8")

# Live clocks must use platform TextClock with explicit IANA zones, not hard-coded strings.
assert "new TextClock(this)" in source
assert 'clock.setTimeZone(zoneId)' in source
assert '"Asia/Tehran"' in source
assert '"America/New_York"' in source
assert 'clock.setFormat24Hour("HH:mm:ss")' in source
assert 'clock.setFormat12Hour("h:mm:ss a")' in source
assert 'clock.setFormat24Hour("hh:mm:ss a")' not in source

# Periodic date refresh is foreground-only and lifecycle-safe.
assert "scheduleDateRefreshTasks();" in source
assert "private void scheduleDateRefreshTasks()" in source
assert "dateRefreshHandler.postDelayed(task, 60_000L);" in source
assert "for (Runnable task : dateRefreshTasks) dateRefreshHandler.removeCallbacks(task);" in source
clock_card = source.split("private View clockCard(", 1)[1].split("private int dp(", 1)[0]
assert "dateRefreshHandler.postDelayed(refreshTask, 60_000L);" not in clock_card

# Device details are sourced from Android Build fields.
assert "Build.MANUFACTURER" in source
assert "Build.MODEL" in source
assert "Build.VERSION.RELEASE" in source

# Preserve asynchronous registry-backed counts and all existing dashboard destinations.
assert "AsyncCloneRepository.getInstance(getApplicationContext()).loadClones(" in source
assert "DashboardActivity.this,MainActivity.class" in source
assert "DashboardActivity.this,AddAppActivity.class" in source
assert "DashboardActivity.this,VpnStatusActivity.class" in source
assert "DashboardActivity.this,SettingsHubActivity.class" in source

print("PASS: Dashboard city clocks use live platform TextClock with Tehran/New York time zones.")
print("PASS: City-date refresh tasks are scheduled only while Dashboard is resumed.")
print("PASS: Device model/Android version are sourced from platform Build fields.")
print("PASS: Registry-backed counts and existing dashboard navigation remain present.")
