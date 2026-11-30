from pathlib import Path
ui=Path("app/src/main/java/com/veyravault/space/ui")
source=(ui/"DashboardActivity.java").read_text(encoding="utf-8")
base=(ui/"BaseActivity.java").read_text(encoding="utf-8")
main=(ui/"MainActivity.java").read_text(encoding="utf-8")
settings=(ui/"SettingsHubActivity.java").read_text(encoding="utf-8")

assert 'createVeyraBottomNavigation(fa, "dashboard")' in source
assert 'createVeyraBottomNavigation(fa, "spaces")' in main
assert 'createVeyraBottomNavigation(fa, "settings")' in settings
assert "createVeyraBottomNavigation(boolean fa, String selectedTab)" in base
for target in ("DashboardActivity.class","MainActivity.class","AddAppActivity.class",
               "VpnStatusActivity.class","SettingsHubActivity.class"):
    assert target in base
for icon in ("ic_vv_nav_dashboard","ic_vv_nav_spaces","ic_vv_nav_add","ic_vv_nav_vpn","ic_vv_nav_settings"):
    assert icon in base
assert "setContentDescription(label" in base
assert "setClickable(true)" in base and "setFocusable(true)" in base
assert 'icon.setContentDescription(fa ? "افزودن برنامه" : "Add app")' in base
assert "new LinearLayout.LayoutParams(lockActionDp(42), lockActionDp(42))" in base
assert "setContentView(shell)" in source
assert "createLanguageAction(fa)" in source and "createImmediateLockSwitch(fa)" in source
assert "AsyncCloneRepository.getInstance(getApplicationContext()).loadClones(" in source
assert "loadEffectiveProfileSummary(result.getValue(), profileSummary, fa)" in source
print("PASS: Dashboard and Spaces use the shared, accessible five-destination navigation shell.")
