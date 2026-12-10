from pathlib import Path
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
ui = root / "app/src/main/java/com/veyravault/space/ui"
base = (ui / "BaseActivity.java").read_text(encoding="utf-8")
main = (ui / "MainActivity.java").read_text(encoding="utf-8")
global_environment = (ui / "GlobalEnvironmentActivity.java").read_text(encoding="utf-8")
security_settings = (ui / "SecuritySettingsActivity.java").read_text(encoding="utf-8")
pending = (ui / "PendingReservationsActivity.java").read_text(encoding="utf-8")
identity = (ui / "CloneIdentityDiagnosticsActivity.java").read_text(encoding="utf-8")
app_diag = (ui / "AppCompatibilityDiagnosticsActivity.java").read_text(encoding="utf-8")
compat = (ui / "CompatibilityReportActivity.java").read_text(encoding="utf-8")
compatibility_manager = (root / "app/src/main/java/com/veyravault/space/core/CompatibilityManager.java").read_text(encoding="utf-8")
launcher = (ui / "AppIconNameActivity.java").read_text(encoding="utf-8")
about = (ui / "AboutActivity.java").read_text(encoding="utf-8")
add_app = (ui / "AddAppActivity.java").read_text(encoding="utf-8")
vpn = (ui / "VpnStatusActivity.java").read_text(encoding="utf-8")
settings = (ui / "SettingsHubActivity.java").read_text(encoding="utf-8")
dashboard = (ui / "DashboardActivity.java").read_text(encoding="utf-8")

# Shared detail shell remains branded, accessible and backed by real language/lock authorities.
for marker in (
    "protected View createVeyraDetailHeader(boolean fa, String titleText, String subtitleText)",
    "R.drawable.ic_veyra_shield_mark",
    "createLanguageAction(fa)",
    "createQuickLockControl(fa)",
    "setOnClickListener(v -> finish())",
):
    assert marker in base, f"Shared detail header missing: {marker}"
assert "SecurityManager.lockSession()" in base
assert "SecurityLockActivity.class" in base

# Shared responsive language / quick-lock actions use the same authenticated controls on all primary headers.
responsive_start = base.index("    protected void populateResponsiveHeaderActions(")
responsive_end = base.index("    /**\n     * Shared, theme-aware header for settings/detail destinations.", responsive_start)
responsive_header = base[responsive_start:responsive_end]
for marker in (
    "createLanguageAction(fa)",
    "createQuickLockControl(fa)",
    "actions.setLayoutParams(new LinearLayout.LayoutParams(",
    "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT",
    "actions.addOnLayoutChangeListener(",
    "right - left", 
    "actions.getPaddingLeft() - actions.getPaddingRight()",
    "availableWidth <= lockActionDp(320)",
    "fontScale >= 1.25f",
    "actions.getOrientation() == LinearLayout.VERTICAL",
    "quickLock.setGravity(Gravity.CENTER)",
    "lockParams.topMargin = lockActionDp(8);",
    "actions.addView(language,",
    "actions.addView(quickLock,",
):
    assert marker in responsive_header, f"Responsive header action contract missing: {marker}"
assert responsive_header.count("createLanguageAction(fa)") == 1
assert responsive_header.count("createQuickLockControl(fa)") == 1
for source in (main, add_app, vpn, settings):
    assert "populateResponsiveHeaderActions(" in source, "Primary page must use shared responsive header actions."
assert "populateResponsiveHeaderActions(controls, fa);" in base
assert "SecurityManager.lockSession();" in base
assert "SecurityLockActivity.class" in base
assert "LocaleHelper.toggleLanguage(BaseActivity.this);" in base
# Dashboard retains its intentional centered intrinsic-size utility-control arrangement.
assert "createLanguageAction(fa)" in dashboard
assert "createQuickLockControl(fa)" in dashboard
assert "populateResponsiveHeaderActions(" not in dashboard

# Dashboard Global App Settings summary is meaningful supporting copy, not decorative branding.
global_summary_start = main.index('bSub.setText(fa ? "در حال خواندن پروفایل سراسری…"', main.index("private void build") if "private void build" in main else 0)
global_summary_end = main.index("globalProfileSummary = bSub;", global_summary_start)
global_summary = main[global_summary_start:global_summary_end]
assert "bSub.setTextSize(12f);" in global_summary
assert "bSub.setTextColor(UiPalette.textSecondary(this));" in global_summary
assert "bSub.setLineSpacing(dp(2), 1f);" in global_summary
assert "bSub.setPadding(0, dp(4), 0, 0);" in global_summary

# Settings supporting copy is readable and retains natural wrapping.
settings_row_start = settings.index("    private void addRow(LinearLayout root, int iconResource, String heading, String detail,")
settings_row_end = settings.index("    private LinearLayout createCard()", settings_row_start)
settings_row = settings[settings_row_start:settings_row_end]
assert "description.setTextSize(12f);" in settings_row
assert "description.setLineSpacing(dp(2), 1f);" in settings_row
assert "card.setMinimumHeight(dp(76));" in settings_row
assert "card.setOnClickListener(v -> startActivity(new Intent(SettingsHubActivity.this, target)));" in settings_row

# VPN page remains a read-only Android system VPN observation with explicit tri-state truth.
assert "private enum VpnObservation { ACTIVE, INACTIVE, UNKNOWN }" in vpn
assert "NetworkCapabilities.TRANSPORT_VPN" in vpn
assert "renderStatusChip(observation, fa);" in vpn
assert vpn.count("does not implement a dedicated VeyraVault VPN service") == 1
assert "This page only reads Android's system VPN transport status" in vpn
assert "does not change network settings" in vpn
assert "This does not prove that VPN is inactive." in vpn

# Detail action hierarchy is semantic across the existing screens.
for source, marker in (
    (base, "protected void styleVeyraPrimaryAction(Button button)"),
    (base, "protected void styleVeyraSecondaryAction(Button button)"),
    (base, "protected void styleVeyraWarningAction(Button button)"),
    (pending, "styleVeyraSecondaryAction(refresh);"),
    (pending, "styleVeyraWarningAction(release);"),
    (identity, "styleVeyraSecondaryAction(refresh);"),
    (app_diag, "styleVeyraPrimaryAction(shareButton);"),
    (compat, "styleVeyraSecondaryAction(cloneDiagnostics);"),
    (launcher, "selected.setButtonTintList(veyraSelectionTint());"),
    (about, "styleVeyraSecondaryAction(button);"),
    (add_app, "styleVeyraPrimaryAction(batchConfirmBtn);"),
):
    assert marker in source, f"Semantic detail action contract missing: {marker}"

# Pending reservations: truthful Engine tri-state and fresh, confirmed release only after ABSENT.
assert "createVeyraDetailHeader(fa," in pending
assert "repository.loadPendingReservations(result ->" in pending
assert "EngineOperationQueue.execute(() ->" in pending
assert "Engine.getCloneInstallState(" in pending
for marker in (
    "case ABSENT:",
    "case INSTALLED:",
    "Engine state is unknown.",
    "if (item.engineState == Engine.CloneInstallState.ABSENT)",
    "confirmAndRelease(item.reservation)",
    "latest != Engine.CloneInstallState.ABSENT",
    "repository.releaseReservationAfterEngineAbsenceOnEngineQueue(",
    "generation == refreshGeneration",
):
    assert marker in pending, f"Pending reservation safety missing: {marker}"

# The fresh ABSENT check and exact token release remain in one Engine FIFO operation.
release_start = pending.index("    private void confirmAndRelease(")
release_end = pending.index("    private android.graphics.drawable.GradientDrawable statusSurface()", release_start)
confirm_release = pending[release_start:release_end]
assert "EngineOperationQueue.execute(() ->" in confirm_release
assert confirm_release.index("Engine.getCloneInstallState(") < confirm_release.index(
    "if (latest != Engine.CloneInstallState.ABSENT)"
) < confirm_release.index("repository.releaseReservationAfterEngineAbsenceOnEngineQueue(")
release_call = confirm_release.index("repository.releaseReservationAfterEngineAbsenceOnEngineQueue(")
assert "reservation, true);" in confirm_release[release_call:release_call + 180]

# Pending reservation state chips are visual-only and preserve the three truthful Engine states.
chip_start = pending.index("    private TextView buildStateChip(Engine.CloneInstallState state)")
chip_end = pending.index("    private void confirmAndRelease", chip_start)
chip_renderer = pending[chip_start:chip_end]
for marker in (
    'label = fa ? "تأیید شد: نصب نیست" : "CONFIRMED ABSENT";',
    "foreground = UiPalette.success(this);",
    "backgroundColor = UiPalette.successSurface(this);",
    'label = fa ? "نصب‌شده؛ رزرو حفظ می‌شود" : "INSTALLED — RESERVED";',
    'label = fa ? "نامشخص؛ رزرو مسدود است" : "UNKNOWN — BLOCKED";',
    "foreground = UiPalette.warning(this);",
    "backgroundColor = UiPalette.warningSurface(this);",
    "surface.setCornerRadius(dp(12));",
    "surface.setStroke(dp(1), UiPalette.border(this));",
    "chip.setClickable(false);",
    "chip.setFocusable(false);",
):
    assert marker in chip_renderer, f"Pending reservation state chip contract missing: {marker}"
row_start = pending.index("    private void addReservationRow(ReservationState item)")
row_end = pending.index("    private TextView buildStateChip", row_start)
reservation_row = pending[row_start:row_end]
assert reservation_row.index("card.addView(identity)") < reservation_row.index("card.addView(stateChip, chipParams)") < reservation_row.index("card.addView(detail)"), "State chip must sit between exact identity and explanatory copy."
assert "TextView stateChip = buildStateChip(item.engineState);" in reservation_row
assert "if (item.engineState == Engine.CloneInstallState.ABSENT)" in reservation_row

# Clone identity audit remains numeric-only, read-only and fail-closed on partial inventories.
assert "createVeyraDetailHeader(fa," in identity
assert "repository.loadClones(result ->" in identity
assert "EngineOperationQueue.submit(" in identity
assert "Engine.getKnownVirtualUserIds()" in identity
assert "Engine.getKnownAccountUserIds()" in identity
for marker in (
    "numeric userId",
    "Missing IDs must not be assumed safe to reuse",
    "renderPartialInventory(",
    "renderRegistryOnly(",
    "CloneIdentityAudit.auditInventory(",
    "generation == refreshGeneration",
):
    assert marker in identity, f"Identity audit limitation/coverage missing: {marker}"
for forbidden in (
    "AccountManager.getAccounts(",
    "getAuthToken(",
    "getPassword(",
    "CloneStore.remove",
    "CloneStore.save",
    "Engine.clearCloneData(",
    "Engine.uninstallClone(",
):
    assert forbidden not in identity, f"Identity audit must remain read-only: {forbidden}"

# Per-Clone app diagnostics retain exact registry selection, Engine-queued snapshot and Share action.
assert "createVeyraDetailHeader(fa," in app_diag
assert "AsyncCloneRepository.getInstance(getApplicationContext()).loadClones(result ->" in app_diag
assert "item.setOnClickListener(v -> createSnapshot(clone))" in app_diag
assert "CompatibilityManager.formatCloneReport(getApplicationContext(), clone)" in app_diag
assert "EngineOperationQueue.submit(" in app_diag
assert "Intent.ACTION_SEND" in app_diag
assert "Intent.EXTRA_TEXT" in app_diag
assert "private void createSnapshot(CloneStore.CloneEntry clone)" in app_diag
assert "CompatibilityManager.formatCloneReport(getApplicationContext(), clone)" in app_diag
assert "public static String formatCloneReport(Context context, CloneStore.CloneEntry clone)" in compatibility_manager
assert "collectClone(context, clone)" in compatibility_manager
assert "Engine.getCloneInstallState(clone.packageName, clone.userId)" in compatibility_manager
assert "GmsSupportManager.getGmsState(clone.userId)" in compatibility_manager
assert "getPackageInfo(app.getPackageManager(), clone.packageName)" in compatibility_manager

# General Compatibility Report remains read-only and preserves explicit limitations.
assert "createVeyraDetailHeader(fa," in compat
assert "CompatibilityManager.collect(getApplicationContext())" in compat
assert "EngineOperationQueue.submit(" in compat
assert "item.status.name()" in compat
assert "AppCompatibilityDiagnosticsActivity.class" in compat
assert "does not certify compatibility" in compat
assert "Compatibility diagnostics could not be read" in compat


# Compatibility report status is presented as a semantic, accessible information card.
compat_card_start = compat.index("private void addCompatibilityStatusCard(CompatibilityManager.CheckItem item)")
compat_card_end = compat.index("private void loadCompatibilitySnapshot(", compat_card_start)
compat_card = compat[compat_card_start:compat_card_end]
for marker in (
    "LinearLayout card = new LinearLayout(this)",
    "card.setOrientation(LinearLayout.VERTICAL)",
    "card.setFocusable(true)",
    "card.setClickable(false)",
    "View.IMPORTANT_FOR_ACCESSIBILITY_YES",
    'card.setContentDescription(key + ", " + status + ". " + item.detail);',
    "TextView title = new TextView(this)",
    "title.setTypeface(Typeface.DEFAULT_BOLD)",
    "TextView statusChip = new TextView(this)",
    "statusChip.setClickable(false)",
    "statusChip.setFocusable(false)",
    "chipParams.setMarginStart(dp(8))",
    "TextView detail = new TextView(this)",
    "detail.setText(item.detail)",
    "detail.setLineSpacing(dp(2), 1f)",
    "View.IMPORTANT_FOR_ACCESSIBILITY_NO",
    "case OK:",
    "UiPalette.success(this)",
    "UiPalette.successSurface(this)",
    "case INFO:",
    "UiPalette.accent(this)",
    "UiPalette.accentSurface(this)",
    "case WARNING:",
    "UiPalette.warning(this)",
    "UiPalette.warningSurface(this)",
    "chipSurface.setCornerRadius(dp(12))",
    "chipSurface.setStroke(dp(1), UiPalette.border(this))",
    "diagnosticsRows.addView(card, cardParams)",
):
    assert marker in compat_card, f"Compatibility status-card contract missing: {marker}"
assert 'String status = item.status.name();' in compat_card
assert "TextView row = new TextView(this)" not in compat_card
assert "addCompatibilityStatusCard(item);" in compat
assert "CompatibilityManager.collect(getApplicationContext())" in compat
assert "EngineOperationQueue.submit(" in compat
assert "AppCompatibilityDiagnosticsActivity.class" in compat
assert "does not certify compatibility" in compat

# Launcher identity selector uses only the five real manifest-backed aliases.
assert "createVeyraDetailHeader(fa," in launcher
assert "searchInput.setMinHeight(dp(48));" in launcher
assert "private static final int[] ICONS" in launcher
assert "R.drawable.ic_launcher_vault" in launcher
assert "R.drawable.ic_disguise_calc" in launcher
assert "R.drawable.ic_disguise_calendar" in launcher
assert "R.drawable.ic_disguise_notes" in launcher
assert "R.drawable.ic_disguise_weather" in launcher
assert "private static final String[] ENGLISH_LABELS" in launcher
assert "private static final String[] PERSIAN_LABELS" in launcher
assert "AppDisguiseManager.applyDisguise(AppIconNameActivity.this, index)" in launcher
assert "renderOptions(text == null ? \"\" : text.toString())" in launcher
assert "No available launcher option matches this search." in launcher

# About page uses live package metadata and truthful feature status/support actions.
assert "createVeyraDetailHeader(fa," in about
for marker in (
    "getPackageName()",
    "Build.VERSION.RELEASE",
    "getApplicationInfo().targetSdkVersion",
    "featureStatus(fa)",
    "does not currently provide its own VPN server or tunnel",
    "Backup & Restore: not implemented yet.",
    "https://t.me/VaultVeyra",
    "mailto:Vaultveyra@gmail.com",
    "CompatibilityReportActivity.class",
):
    assert marker in about, f"About page missing truthful product information/action: {marker}"
for forbidden in (
    "VPN connected",
    "session isolation complete",
    "Backup & Restore is ready",
    "all apps are compatible",
):
    assert forbidden.lower() not in about.lower(), f"Unsupported product claim added to About: {forbidden}"

print("PASS: Pending Reservations keeps tri-state Engine reporting and fresh manual-release guard.")
print("PASS: Clone Identity Audit remains numeric-only, immutable and fail-closed on unavailable inventories.")
print("PASS: App/Compatibility reports retain strict async/queued read-only generation and sharing.")
print("PASS: Launcher options remain the five real available manifest aliases with real apply action.")
print("PASS: About shows installed build information and honest capability/support status.")

# All remaining Clone/detail-sheet geometry uses density-independent spacing.
for marker in (
    "root.setPadding(dp(20), dp(16), dp(20), dp(24));",
    "btnSetLoc.setPadding(dp(16), dp(10), dp(16), dp(10));",
    "btnSetLoc.setMinHeight(dp(48));",
    "infoCol.setPaddingRelative(dp(12), 0, dp(8), 0);",
    "new LinearLayout.LayoutParams(dp(64), dp(64))",
    "identityRow.setGravity(Gravity.CENTER_VERTICAL);",
    "int availableWidth = Math.max(dp(1), getAvailableSpacesContentWidth(48));",
    "wrap.setPadding(dp(6), dp(8), dp(6), dp(8));",
    "new LinearLayout.LayoutParams(dp(54), dp(54))",
    "tv.setPadding(dp(3), dp(6), dp(3), 0);",
    "inputSurface.setPadding(dp(20), dp(12), dp(20), dp(8));",
    "lp.topMargin = dp(10);",
):
    assert marker in main, f"Spaces Clone configuration sheet dimension must use dp: {marker}"
for old in (
    "root.setPadding(42, 32, 42, 48)",
    "btnSetLoc.setPadding(42, 22, 42, 22)",
    "new LinearLayout.LayoutParams(120, 120)",
    "new LinearLayout.LayoutParams(144, 144)",
    "box.setPadding(48, 32, 48, 16)",
):
    assert old not in main, f"Raw pixel-like Clone sheet dimension remains: {old}"

# Clone configuration sheet remains reachable on short windows and constrains header geometry.
clone_sheet_start = main.index("    private void showCloneConfigBottomSheet")
clone_sheet_end = main.index("    private void duplicateCloneWithPreflight", clone_sheet_start)
clone_sheet = main[clone_sheet_start:clone_sheet_end]
assert "ScrollView sheetScroll = new ScrollView(this);" in clone_sheet
assert "sheetScroll.setFillViewport(true);" in clone_sheet
assert "sheetScroll.setClipToPadding(false);" in clone_sheet
assert "sheetScroll.addView(root, new ScrollView.LayoutParams(" in clone_sheet
assert "sheet.setContentView(sheetScroll);" in clone_sheet
assert "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in clone_sheet
assert "titleTv.setLineSpacing(dp(1), 1f);" in clone_sheet
assert "titleTv.setGravity(fa ? Gravity.RIGHT : Gravity.LEFT);" in clone_sheet
assert "btnSetLoc.setMinHeight(dp(48));" in clone_sheet
for marker in (
    "addSheetActionSection(root, R.string.clone_options_management,",
    "addSheetActionSection(root, R.string.clone_options_profile_access,",
    "addSheetActionSection(root, R.string.clone_options_caution,",
    "int availableWidth = Math.max(dp(1), getAvailableSpacesContentWidth(48));",
    "int minimumActionTileWidth = dp(136);",
    "Math.max(1, Math.min(3, availableWidth / minimumActionTileWidth))",
    "grid.addView(action);",
    "parent.addView(grid, new LinearLayout.LayoutParams(",
):
    assert marker in clone_sheet, f"Responsive Clone section layout missing: {marker}"

# Responsive Clone action sheet: adaptive columns, semantic warning tiles, and exact Clone identity.
assert "int minimumActionTileWidth = dp(136);" in main
assert "Math.max(1, Math.min(3, availableWidth / minimumActionTileWidth))" in main
assert "GridLayout.LayoutParams tileParams" in main
assert "GridLayout.spec(GridLayout.UNDEFINED)," in main
assert "GridLayout.spec(GridLayout.UNDEFINED, 1f)" in main
assert main.count("makeSheetActionBtn(item, R.drawable.") == 10

assert "wrap.setContentDescription(label +" in main
assert "item.getSpaceNumber()" in main
assert "warning ? UiPalette.errorSurface(this) : UiPalette.surfaceElevated(this)" in main
assert "warning ? UiPalette.error(this) : UiPalette.textPrimary(this)" in main

# The action sheet uses bundled 24dp vectors, not device-dependent emoji glyphs.
action_sheet_start = main.index("    private void showCloneConfigBottomSheet")
action_sheet_end = main.index("    private void duplicateCloneWithPreflight", action_sheet_start)
action_sheet = main[action_sheet_start:action_sheet_end]
caution_start = action_sheet.index("addSheetActionSection(root, R.string.clone_options_caution,")
caution_end = action_sheet.index("sheetScroll.addView(root,", caution_start)
caution_section = action_sheet[caution_start:caution_end]
warning_actions = (
    "makeSheetActionBtn(item, R.drawable.ic_vv_action_stop",
    "makeSheetActionBtn(item, R.drawable.ic_vv_action_clear",
    "makeSheetActionBtn(item, R.drawable.ic_vv_action_delete",
    "makeSheetActionBtn(item, R.drawable.ic_vv_action_batch_delete",
)
for warning_marker in warning_actions:
    warning_start = caution_section.index(warning_marker)
    next_warning = caution_section.find("makeSheetActionBtn(item,", warning_start + len(warning_marker))
    warning_end = len(caution_section) if next_warning < 0 else next_warning
    assert "}, true)" in caution_section[warning_start:warning_end], (
        f"Caution action must retain warning styling: {warning_marker}"
    )
action_icons = (
    "ic_vv_action_home.xml",
    "ic_vv_action_edit.xml",
    "ic_vv_action_duplicate.xml",
    "ic_vv_action_device.xml",
    "ic_vv_action_environment.xml",
    "ic_vv_action_permissions.xml",
    "ic_vv_action_stop.xml",
    "ic_vv_action_clear.xml",
    "ic_vv_action_delete.xml",
    "ic_vv_action_batch_delete.xml",
)
for filename in action_icons:
    vector = ET.parse(root / "app/src/main/res/drawable" / filename).getroot()
    assert vector.tag == "vector", f"Action icon must be a VectorDrawable: {filename}"
    assert vector.attrib.get("{http://schemas.android.com/apk/res/android}width") == "24dp"
    assert vector.attrib.get("{http://schemas.android.com/apk/res/android}height") == "24dp"
    assert vector.attrib.get("{http://schemas.android.com/apk/res/android}viewportWidth") == "24"
    assert vector.attrib.get("{http://schemas.android.com/apk/res/android}viewportHeight") == "24"
    assert vector.findall("path"), f"Action vector has no path: {filename}"
for drawable in (
    "ic_vv_action_home", "ic_vv_action_edit", "ic_vv_action_duplicate",
    "ic_vv_action_device", "ic_vv_action_environment", "ic_vv_action_permissions",
    "ic_vv_action_stop", "ic_vv_action_clear", "ic_vv_action_delete",
    "ic_vv_action_batch_delete",
):
    assert f"R.drawable.{drawable}" in action_sheet, f"Clone action does not use native vector: {drawable}"
assert 'private View makeSheetActionBtn(CloneStore.CloneEntry item, int iconResource' in action_sheet
assert "ImageView icon = new ImageView(this);" in action_sheet
assert "icon.setImageResource(iconResource);" in action_sheet
assert "icon.setColorFilter(warning ? UiPalette.error(this) : UiPalette.accent(this));" in action_sheet
assert "icon.setBackground(iconSurface);" in action_sheet
for emoji in ("🏠", "✏️", "⊞+", "📱", "🌐", "🛡️", "⏻", "🧹", "🗑️", "📦"):
    assert emoji not in action_sheet, f"Device-dependent emoji remains in Clone action sheet: {emoji}"


# Global Environment input hints are bilingual while preserving canonical examples.
for marker in (
    'brandEt.setHint(fa ? "برند (مثلاً samsung)" : "Brand (e.g. samsung)");',
    'modelEt.setHint(fa ? "مدل دستگاه (مثلاً SM-S928B)" : "Model (e.g. SM-S928B)");',
    'countryEt.setHint(fa ? "کد کشور ISO (us, de, ae, tr, gb)" : "Country ISO (us, de, ae, tr, gb)");',
    'simOpEt.setHint(fa ? "کد اپراتور سیم‌کارت MCC/MNC (مثلاً 310260)" : "SIM MCC/MNC (e.g. 310260 for US T-Mobile)");',
    'globalLatitudeEt.setHint(fa ? "عرض جغرافیایی سراسری (از ‎-90 تا 90)" : "Global latitude (-90 to 90)");',
    'globalLongitudeEt.setHint(fa ? "طول جغرافیایی سراسری (از ‎-180 تا 180)" : "Global longitude (-180 to 180)");',
    'fa ? "نمونه برچسب زبان: en-US، fa-IR، de-DE" : "e.g. en-US, fa-IR, de-DE"',
    'fa ? "نمونه منطقه زمانی IANA: America/New_York، Asia/Tehran، UTC"',
    '"e.g. America/New_York, Asia/Tehran, UTC"',
):
    assert marker in global_environment, f"Global Environment bilingual hint missing: {marker}"

# Global location switches have explicit 48dp targets without changing listeners.
for marker in (
    "masterGps.setMinHeight(dp(48));",
    "globalLocationInherit.setMinHeight(dp(48));",
    "globalLocationEnabled.setMinHeight(dp(48));",
    "(button, checked) -> updateGlobalLocationControls()",
    "if (checked && globalLocationInherit.isChecked())",
    "globalLocationInherit.setChecked(false);",
):
    assert marker in global_environment, f"Global Environment switch contract missing: {marker}"

for source, markers in (
    (global_environment, (
        "presetTitle.setPadding(0, dp(18), 0, dp(8));",
        "masterGps.setPadding(0, dp(8), 0, dp(8));",
        "addEnvironmentCardHeading(locationCard,",
        "title.setText(titleText);",
        "subtitle.setText(subtitleText);",
        "title.setTextColor(UiPalette.textPrimary(this));",
        "subtitle.setTextColor(UiPalette.textSecondary(this));",
        "resetGlobalLocationButton.setPadding(dp(10), dp(8), dp(10), dp(8));",
        "section.setPadding(0, 0, 0, dp(16));",
        "description.setPadding(0, dp(8), 0, dp(12));",
        "card.setPadding(dp(16), dp(12), dp(16), dp(16));",
        "effective.setPadding(0, dp(6), 0, dp(8));",
        "cardParams.bottomMargin = dp(12);",
    )),
    (security_settings, ("antiDesc.setPadding(0, dp(10), 0, dp(16));",)),
    (pending, (
        "rowsParams.topMargin = dp(16);",
        "cardParams.bottomMargin = dp(16);",
        "detail.setPadding(0, dp(12), 0, dp(8));",
    )),
    (compat, (
        "footer.setPadding(0, dp(8), 0, dp(8));",
        "cardParams.bottomMargin = dp(12);",
    )),
):
    for marker in markers:
        assert marker in source, f"Detail page spacing is not density-independent: {marker}"


# Set Location uses the shared branded detail shell while keeping the map dominant.
location = (ui / "SetLocationActivity.java").read_text(encoding="utf-8")
assert "createVeyraDetailHeader(" in location
assert "getString(R.string.set_location)" in location
assert "cloneEntry.displayName" in location
assert "cloneEntry.packageName" in location
assert "cloneEntry.getSpaceNumber()" in location
assert "cloneHeaderContext" in location
assert "root.addView(detailHeader, headerParams);" in location
assert "root.addView(locationContent, new LinearLayout.LayoutParams(" in location
assert "ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));" in location
assert "mapFrame.addView(mapView);" in location
assert "mapView.setTileSource(TileSourceFactory.MAPNIK);" in location
assert "mapView.setMultiTouchControls(true);" in location
assert "repository.loadCloneProfile(cloneEntry.packageName, cloneEntry.userId" in location
assert "repository.loadGlobalProfile(result ->" in location
assert "repository.saveCloneProfileFields(cloneEntry.packageName, cloneEntry.userId" in location
assert "repository.clearCloneLocationOverrides(cloneEntry.packageName, cloneEntry.userId" in location
assert "hookRepository.syncCloneLocationHook(cloneEntry.packageName, cloneEntry.userId" in location
assert "Engine result verified:" in location
for obsolete in ("LinearLayout brandBar =", "new LinearLayout.LayoutParams(dp(32), dp(36))",
                 'back.setText(fa ? "→" : "←")', "LinearLayout utilityRow ="):
    assert obsolete not in location, f"Set Location still has bespoke header/duplicate controls: {obsolete}"

# Spaces grids must use the measured app window width in multi-window mode.
width_helper = main.split("private int getAvailableSpacesContentWidth(", 1)[1].split(
    "private View buildCloneCell(", 1
)[0]
assert "spacesScrollView == null ? 0 : spacesScrollView.getWidth()" in width_helper
assert "if (windowWidth <= 0)" in width_helper
assert "getResources().getDisplayMetrics().widthPixels" in width_helper
assert "windowWidth - dp(horizontalInsetDp)" in width_helper
space_grid = main.split("GridLayout grid = new GridLayout(this);", 1)[1].split(
    "return new SpaceCardRender(card, grid", 1
)[0]
assert "getAvailableSpacesContentWidth(68)" in space_grid
assert "int minimumTileWidth = dp(60);" in space_grid
assert "Math.min(4, availableWidth / minimumTileWidth)" in space_grid
assert "ViewGroup.LayoutParams.MATCH_PARENT" in space_grid
assert "CLONE_TILES_PER_BATCH = 8" in main
assert "renderCloneTilesBatch(rendered, 0, request" in main
# Add App grid sizes itself from its measured app viewport and reflows after window resize.
assert "private ScrollView appScrollView;" in add_app
assert "appScrollView = sv;" in add_app
assert "sv.addOnLayoutChangeListener(" in add_app
assert "right - left == oldRight - oldLeft || allApps.isEmpty()" in add_app
assert "renderGrid(currentQuery);" in add_app
app_width_start = add_app.index("    private int calculateAppGridAvailableWidth()")
app_width_end = add_app.index("    private int calculateAppGridColumnCount()", app_width_start)
app_width = add_app[app_width_start:app_width_end]
assert "appScrollView == null ? 0 : appScrollView.getWidth()" in app_width
assert "if (viewportWidth <= 0)" in app_width
assert "getResources().getDisplayMetrics().widthPixels" in app_width
assert "viewportWidth - dp(28)" in app_width
app_columns_start = add_app.index("    private int calculateAppGridColumnCount()")
app_columns_end = add_app.index("\nprivate void renderGrid(", app_columns_start)
app_columns = add_app[app_columns_start:app_columns_end]
assert "int minimumTileWidth = dp(72);" in app_columns
assert "Math.min(4, columns)" in app_columns
assert "startIndex + 18" in add_app
assert "batchSelected.contains(app.pkg)" in add_app
assert "provisionRepository.createClone(app.pkg, app.label, fa, outcome ->" in add_app

# Space card headers compact decorative previews on narrow windows / enlarged system fonts.
space_header_start = main.index("    private SpaceCardRender buildSpaceCard(")
space_header_end = main.index("\n    private ", space_header_start + 30)
space_header = main[space_header_start:space_header_end]
assert "final boolean compactHeader = getAvailableSpacesContentWidth(68) <= dp(320)" in space_header
assert "getResources().getConfiguration().fontScale >= 1.25f" in space_header
assert "if (!compactHeader) {" in space_header
assert "int maxIcons = Math.min(3, clones.size());" in space_header
assert "TextView countPill = makePillChip(clones.size() + \"+\"," in space_header
assert "if (compactHeader) {" in space_header
assert "countPill.setTextSize(11f);" in space_header
assert "countPill.setPadding(dp(6), dp(4), dp(6), dp(4));" in space_header
assert "int gmsMargin = compactHeader ? dp(4) : dp(8);" in space_header
assert "badge.setTextSize(11f);" in space_header
assert "badge.setPadding(dp(6), dp(4), dp(6), dp(4));" in space_header
assert "spaceTitle.setTextSize(compactHeader ? 15f : 17f);" in space_header
assert "spaceTitle.setSingleLine(true);" in space_header
assert "Engine.isGmsInstalled(uid)" in space_header
assert "Engine.setGmsEnabled(uid, next)" in space_header
assert "repository.setSpaceCollapsed(spaceNum, !collapsed, result ->" in space_header

# Clone tile labels stay inside each responsive cell, including narrow 5-column grids.
clone_cell_start = main.index("    private View buildCloneCell(")
clone_cell_end = main.index("\n    private ", clone_cell_start + 30)
clone_cell = main[clone_cell_start:clone_cell_end]
assert "labelRow.setGravity(Gravity.CENTER_VERTICAL);" in clone_cell
assert "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in clone_cell
assert "overflowTarget.setMinimumWidth(dp(32));" in clone_cell
assert "overflowTarget.setMinimumHeight(dp(48));" in clone_cell
assert "new FrameLayout.LayoutParams(dp(24), dp(24), Gravity.CENTER)" in clone_cell
assert "nameTv.setMinWidth(0);" in clone_cell
assert "nameTv.setMaxLines(2);" in clone_cell
assert "nameTv.setEllipsize(TextUtils.TruncateAt.END);" in clone_cell
assert "nameTv.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);" in clone_cell
assert "new LinearLayout.LayoutParams(\n                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)" in clone_cell
assert "nameTv.setSingleLine(true);" not in clone_cell
assert "labelRow.setOnClickListener" in clone_cell
# Overflow always honors the exact Clone cleanup journal before opening ordinary options.
overflow_handler_start = clone_cell.index("overflowTarget.setOnClickListener(v -> {")
overflow_handler_end = clone_cell.index("labelRow.addView(overflowTarget", overflow_handler_start)
overflow_handler = clone_cell[overflow_handler_start:overflow_handler_end]
assert "if (cleanupJournalUnavailable) showCleanupJournalUnavailable(item);" in overflow_handler
assert "CloneStore.CleanupStage currentCleanupStage = getCloneCleanupStage(item);" in overflow_handler
assert "if (currentCleanupStage != null) showPendingCleanupDialog(item, currentCleanupStage);" in overflow_handler
assert "else showCloneConfigBottomSheet(item);" in overflow_handler
assert overflow_handler.index("cleanupJournalUnavailable") < overflow_handler.index("getCloneCleanupStage(item)") < overflow_handler.index("showPendingCleanupDialog(item, currentCleanupStage)") < overflow_handler.index("showCloneConfigBottomSheet(item)")
assert "launchRepository.launchClone(item.packageName, item.userId, outcome ->" in clone_cell

# Shared detail-header back affordance is a bundled vector in a 48dp accessible target.
assert "ImageView back = new ImageView(this);" in base
assert "R.drawable.ic_vv_nav_chevron_right" in base
assert "back.setRotation(fa ? 0f : 180f);" in base
assert "back.setMinimumWidth(lockActionDp(48));" in base
assert "back.setMinimumHeight(lockActionDp(48));" in base
assert "back.setClickable(true);" in base
assert "back.setFocusable(true);" in base
assert "back.setContentDescription(fa ? \"بازگشت به صفحه قبل\" : \"Back to previous screen\");" in base
assert "back.setOnClickListener(v -> finish());" in base
assert "new LinearLayout.LayoutParams(\n                lockActionDp(48), lockActionDp(48))" in base
assert 'back.setText(fa ? "→" : "←")' not in base
back_vector = ET.parse(root / "app/src/main/res/drawable/ic_vv_nav_chevron_right.xml").getroot()
assert back_vector.tag == "vector"
assert back_vector.attrib.get("{http://schemas.android.com/apk/res/android}width") == "24dp"
assert back_vector.attrib.get("{http://schemas.android.com/apk/res/android}height") == "24dp"
assert back_vector.findall("path")
