from pathlib import Path

ui=Path("app/src/main/java/com/veyravault/space/ui")
base=(ui/"BaseActivity.java").read_text(encoding="utf-8")
settings=(ui/"SettingsHubActivity.java").read_text(encoding="utf-8")
profile=(ui/"ProfileDocumentEditorActivity.java").read_text(encoding="utf-8")
vpn=(ui/"VpnStatusActivity.java").read_text(encoding="utf-8")
add=(ui/"AddAppActivity.java").read_text(encoding="utf-8")

# The five primary routes and the profile editor share one bar with per-screen selected state.
for screen,marker in (
 ("DashboardActivity.java",'createVeyraBottomNavigation(fa, "dashboard")'),
 ("MainActivity.java",'createVeyraBottomNavigation(fa, "spaces")'),
 ("AddAppActivity.java",'createVeyraBottomNavigation(fa, "add")'),
 ("VpnStatusActivity.java",'createVeyraBottomNavigation(fa, "vpn")'),
 ("SettingsHubActivity.java",'createVeyraBottomNavigation(fa, "settings")'),
 ("ProfileDocumentEditorActivity.java",'createVeyraBottomNavigation(fa, "settings")')):
 assert marker in (ui/screen).read_text(encoding="utf-8"), f"{screen} missing common nav state"
for icon in ("ic_vv_nav_dashboard","ic_vv_nav_spaces","ic_vv_nav_add","ic_vv_nav_vpn","ic_vv_nav_settings"):
 assert icon in base
for destination in ("DashboardActivity.class","MainActivity.class","AddAppActivity.class","VpnStatusActivity.class","SettingsHubActivity.class"):
 assert destination in base

# Settings group headers are operational, accessible disclosure controls.
assert "private void addCollapsibleSection" in settings
assert "header.setOnClickListener" in settings
assert "content.setVisibility(expanded ? View.VISIBLE : View.GONE)" in settings
assert "content.setImportantForAccessibility" in settings
assert "chevron.setRotation(fa" in settings
for category in ("Personalization","Environment Profiles","Security & Privacy","Tools & Diagnostics"):
 assert category in settings
assert "addFutureBackupSection(section, fa)" in settings

# Profile editor must retain exact Clone identity and lazy registry behavior while showing new header controls.
assert "populateResponsiveHeaderActions(headerActions, fa);" in profile
assert "final View language = createLanguageAction(fa);" in base
assert "final LinearLayout quickLock = (LinearLayout) createQuickLockControl(fa);" in base
assert "cloneDisplayName = entry.displayName" in profile
assert "cloneSpaceNumber = entry.getSpaceNumber()" in profile
assert "materializeCategory(categoryKey)" in profile
assert "performMutation(card, mutation" in profile

# Package queries, labels and icons are resolved on a background executor after loading UI is installed.
assert "Preparing your app list…" in add
assert "appEnumerationExecutor.execute(() ->" in add
assert "getApplicationContext().getPackageManager()" in add
assert "queryIntentActivities(mainIntent, 0)" in add
assert "resolveInfo.loadLabel(pm)" in add and "resolveInfo.loadIcon(pm)" in add
assert "mainHandler.post(() ->" in add
assert "generation != appEnumerationGeneration" in add
assert "isFinishing() || isDestroyed()" in add
assert "appEnumerationExecutor.shutdownNow()" in add
assert "Could not load apps. Tap to retry." in add
assert "private void renderGridBatch(" in add
assert "Math.min(startIndex + 18, visibleApps.size())" in add
assert "grid.post(() -> renderGridBatch(visibleApps, endIndex, generation, query))" in add
assert "gridRenderGeneration" in add

# VPN UI remains strictly read-only and does not fake connection/provider state.
assert 'createVeyraBottomNavigation(fa, "vpn")' in vpn
assert "private enum VpnObservation { ACTIVE, INACTIVE, UNKNOWN }" in vpn
assert "readSystemVpnState()" in vpn
assert "ConnectivityManager" in vpn
assert "cm.getAllNetworks()" in vpn
assert "NetworkCapabilities.TRANSPORT_VPN" in vpn
assert "return VpnObservation.UNKNOWN" in vpn
assert "This release does not implement a dedicated VeyraVault VPN service" in vpn
assert "new VpnService" not in vpn and "VpnService.Builder" not in vpn
print("PASS: common navigation, Settings disclosures, scoped profile header, async Add App and truthful VPN screen.");
