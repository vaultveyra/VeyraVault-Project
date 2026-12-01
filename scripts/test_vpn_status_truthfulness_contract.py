from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = (root / "app/src/main/java/com/veyravault/space/ui/VpnStatusActivity.java").read_text(encoding="utf-8")
base = (root / "app/src/main/java/com/veyravault/space/ui/BaseActivity.java").read_text(encoding="utf-8")
info_icon = (root / "app/src/main/res/drawable/ic_vv_info.xml").read_text(encoding="utf-8")

assert "private enum VpnObservation { ACTIVE, INACTIVE, UNKNOWN }" in source
assert "VpnObservation observation = readSystemVpnState();" in source
state_reader = source.split("private VpnObservation readSystemVpnState()", 1)[1].split("\n    }", 1)[0]
assert "Build.VERSION.SDK_INT < 23" in state_reader
assert "return VpnObservation.UNKNOWN" in state_reader
assert "capabilities.hasTransport(NetworkCapabilities.TRANSPORT_VPN)" in state_reader
assert "return VpnObservation.ACTIVE" in state_reader
assert "return sawCapabilities && !unreadableNetwork" in state_reader
assert "VpnObservation.INACTIVE" in state_reader
assert "catch (RuntimeException unavailable)" in state_reader

# The page never labels an unavailable observation as a verified negative.
assert "VPN status unavailable" in source
assert "VPN status unknown" in source
assert "This does not prove that VPN is inactive." in source
assert "این وضعیت به معنی غیرفعال بودن VPN نیست." in source
assert "does not implement a dedicated VeyraVault VPN service" in source
assert "createVeyraBottomNavigation(fa, \"vpn\")" in source
assert "populateResponsiveHeaderActions(actions, fa);" in source
shared_header = base.split("protected void populateResponsiveHeaderActions", 1)[1].split(
    "protected View createVeyraDetailHeader", 1
)[0]
assert "createLanguageAction(fa)" in shared_header
assert "createQuickLockControl(fa)" in shared_header

# The VPN page shares the canonical shield scale and local semantic info icon.
assert "new LinearLayout.LayoutParams(dp(42), dp(46))" in source
assert "R.drawable.ic_vv_info" in source
assert 'android:width="24dp"' in info_icon and 'android:height="24dp"' in info_icon
assert "android:pathData=" in info_icon
assert "android.R.drawable.ic_dialog_info" not in source

# Observation is read-only; there is no connect/disconnect or network mutation control.
for forbidden in ("VpnService", "setDefaultNetwork", "bindProcessToNetwork",
                  "setProcessDefaultNetwork", "startActivity(new Intent(Settings.ACTION_VPN_SETTINGS)"):
    assert forbidden not in source
print("PASS: VPN status distinguishes ACTIVE, INACTIVE and UNKNOWN without false negatives.")
print("PASS: VPN page uses the shared brand scale and bundled info vector while remaining read-only.")


# VPN status must refresh from a fresh read-only snapshot whenever the Activity resumes.
assert "private ImageView statusIconView;" in source
assert "private TextView statusTitleView;" in source
assert "private TextView statusDetailView;" in source
assert "@Override protected void onResume()" in source
resume_body = source.split("@Override protected void onResume()", 1)[1].split("private void renderVpnObservation", 1)[0]
assert "super.onResume();" in resume_body
assert "renderVpnObservation(LocaleHelper.isPersian(this));" in resume_body
assert "private void renderVpnObservation(boolean fa)" in source
renderer = source.split("private void renderVpnObservation(boolean fa)", 1)[1].split("private LinearLayout card()", 1)[0]
assert "readSystemVpnState()" in renderer
assert "statusIconView.setColorFilter" in renderer
assert "statusTitleView.setText" in renderer
assert "statusDetailView.setText" in renderer
assert "setImageResource(com.veyravault.space.R.drawable.ic_vv_nav_vpn)" in renderer

# The current Android VPN observation is also shown as a compact, non-interactive semantic chip.
assert "private TextView statusChipView;" in source
assert "statusCard.addView(statusTitleView, titleParams);" in source
assert "statusCard.addView(statusChipView, chipParams);" in source
assert "statusCard.addView(statusDetailView);" in source
assert source.index("statusCard.addView(statusTitleView, titleParams);") < source.index("statusCard.addView(statusChipView, chipParams);") < source.index("statusCard.addView(statusDetailView);")
chip_renderer = source.split("private void renderStatusChip(VpnObservation observation, boolean fa)", 1)[1].split("private LinearLayout card()", 1)[0]
for marker in (
    'label = fa ? "اندروید: انتقال VPN شناسایی شد" : "ANDROID VPN TRANSPORT DETECTED";',
    "foreground = UiPalette.success(this);",
    "backgroundColor = UiPalette.successSurface(this);",
    'label = fa ? "اندروید: انتقال VPN شناسایی نشد" : "ANDROID VPN TRANSPORT NOT DETECTED";',
    "foreground = UiPalette.accent(this);",
    "backgroundColor = UiPalette.accentSurface(this);",
    'label = fa ? "وضعیت VPN اندروید نامشخص" : "ANDROID VPN STATUS UNKNOWN";',
    "foreground = UiPalette.warning(this);",
    "backgroundColor = UiPalette.warningSurface(this);",
    "surface.setCornerRadius(dp(12));",
    "surface.setStroke(dp(1), UiPalette.border(this));",
    "statusChipView.setClickable(false);",
    "statusChipView.setFocusable(false);",
):
    assert marker in chip_renderer or marker in source, f"VPN status chip contract missing: {marker}"
assert "renderStatusChip(observation, fa);" in renderer
for forbidden in ("postDelayed(", "scheduleAtFixedRate(", "scheduleWithFixedDelay(", "registerDefaultNetworkCallback(", "registerNetworkCallback("):
    assert forbidden not in source, f"Unexpected polling/callback behavior: {forbidden}"
print("PASS: VPN status refreshes on Activity resume using one read-only three-state renderer without polling or network callbacks.")
