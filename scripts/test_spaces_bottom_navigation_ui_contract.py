from pathlib import Path
ui=Path("app/src/main/java/com/veyravault/space/ui")
source=(ui/"MainActivity.java").read_text(encoding="utf-8")
base=(ui/"BaseActivity.java").read_text(encoding="utf-8")
assert 'createVeyraBottomNavigation(fa, "spaces")' in source
for target in ("DashboardActivity.class","MainActivity.class","AddAppActivity.class",
               "VpnStatusActivity.class","SettingsHubActivity.class"):
    assert target in base
for icon in ("ic_vv_nav_dashboard","ic_vv_nav_spaces","ic_vv_nav_add","ic_vv_nav_vpn","ic_vv_nav_settings"):
    assert icon in base
assert "refreshSpaces();" in source
assert "EngineOperationQueue.submit(" in source
# Spaces remains wired to the unified nav while Clone cleanup uses the durable journal path.
assert "private CloneUninstallDispatch requestExactCloneUninstall(" in source
assert "requestExactCloneUninstall(item)" in source
assert "repository.resumeCloneCleanup(item.packageName, item.userId" in source
assert "requestExactCloneUninstall(entry)" in source
assert "repository.resumeCloneCleanup(entry.packageName, entry.userId" in source
assert "repository.removeClone(" not in source
assert "AsyncCloneLaunchRepository" in source
assert "private int dp(int value)" in source
print("PASS: Spaces shares the unified five-destination nav and retains all async/queued Clone actions.")
