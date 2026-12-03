from pathlib import Path

root = Path("app/src/main")
appearance = (root / "java/com/veyravault/space/core/AppearanceManager.java").read_text(encoding="utf-8")
palette = (root / "java/com/veyravault/space/ui/UiPalette.java").read_text(encoding="utf-8")
base = (root / "java/com/veyravault/space/ui/BaseActivity.java").read_text(encoding="utf-8")
app = (root / "java/com/veyravault/space/VaultApp.java").read_text(encoding="utf-8")
settings = (root / "java/com/veyravault/space/ui/SettingsHubActivity.java").read_text(encoding="utf-8")
app_icon = (root / "java/com/veyravault/space/ui/AppIconNameActivity.java").read_text(encoding="utf-8")
about = (root / "java/com/veyravault/space/ui/AboutActivity.java").read_text(encoding="utf-8")
main = (root / "java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
dashboard = (root / "java/com/veyravault/space/ui/DashboardActivity.java").read_text(encoding="utf-8")
profile = (root / "java/com/veyravault/space/ui/ProfileDocumentEditorActivity.java").read_text(encoding="utf-8")
security = (root / "java/com/veyravault/space/security/SecurityManager.java").read_text(encoding="utf-8")
lock_activity = (root / "java/com/veyravault/space/ui/SecurityLockActivity.java").read_text(encoding="utf-8")
styles = (root / "res/values/styles.xml").read_text(encoding="utf-8")
night_colors = (root / "res/values-night/colors.xml").read_text(encoding="utf-8")
card_drawable = (root / "res/drawable/bg_card_rounded.xml").read_text(encoding="utf-8")
workflow = Path(".github/workflows/build-and-audit.yml").read_text(encoding="utf-8")

for marker in ('private static final String PREFS = "veyra_appearance_prefs"',
               'private static final String KEY_THEME_MODE = "theme_mode"',
               'public static final String MODE_SYSTEM = "system"',
               'public static final String MODE_LIGHT = "light"',
               'public static final String MODE_DARK = "dark"',
               "AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM","AppCompatDelegate.MODE_NIGHT_NO",
               "AppCompatDelegate.MODE_NIGHT_YES",".putString(KEY_THEME_MODE, mode)",".commit()"):
    assert marker in appearance, f"Missing persisted appearance behavior: {marker}"
assert "AppearanceManager.apply(this);" in base
assert base.index("AppearanceManager.apply(this);") < base.index("super.onCreate(savedInstanceState)")
assert "AppearanceManager.apply(this);" in app
assert "AppearanceManager.getThemeMode(this)" in settings
assert "AppearanceManager.setThemeMode(SettingsHubActivity.this, mode)" in settings
for mode in ("MODE_SYSTEM","MODE_LIGHT","MODE_DARK"):
    assert f"AppearanceManager.{mode}" in settings
assert "Theme.AppCompat.DayNight.NoActionBar" in styles
for name in ("bg_page","bg_card","bg_surface_secondary","primary_blue","primary_blue_light","text_primary","text_secondary"):
    assert f'name="{name}"' in night_colors
assert "@color/bg_card" in card_drawable
for method_name in ("page(","surface(","textPrimary(","textSecondary(","muted(","accent(","accentSurface(","success(","warning(","error("):
    assert method_name in palette

# Language control uses visible, high-contrast theme-aware colors and preserves locale recreation.
language=base.split("protected TextView createLanguageAction(boolean fa)",1)[1].split(
    "protected SwitchCompat createImmediateLockSwitch",1)[0]
assert 'fa ? "فارسی  /  English" : "English  /  فارسی"' in language
assert "UiPalette.textPrimary(this)" in language
assert "UiPalette.accentSurface(this)" in language
assert "UiPalette.border(this)" in language
assert "LocaleHelper.toggleLanguage(BaseActivity.this)" in language

# Quick Lock is a styled real switch backed by the existing authenticated lock state.
assert "protected View createQuickLockControl(boolean fa)" in base
assert "createImmediateLockSwitch(fa)" in base
quick_lock_control = base.split("protected View createQuickLockControl(boolean fa)", 1)[1].split(
    "protected View createVeyraBottomNavigation", 1)[0]
assert "ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT" in quick_lock_control
assert "new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)" not in quick_lock_control
assert 'fa ? "قفل فوری" : "Instant Lock"' in base
assert "setShowText(false)" in base and "setTrackTintList" in base and "setThumbTintList" in base
assert "new int[] { UiPalette.onAccent(this), UiPalette.surface(this) }" in base
assert "new int[] { Color.WHITE, UiPalette.surface(this) }" not in base
assert "SecurityManager.lockSession();" in base
assert "new Intent(BaseActivity.this, SecurityLockActivity.class)" in base
assert "new Intent(BaseActivity.this, SecuritySettingsActivity.class)" in base
assert "SecurityManager.isSessionUnlocked(this)" in base
assert "if (!(this instanceof SecurityLockActivity) && !SecurityManager.isSessionUnlocked(this))" in base
assert "public static void lockSession()" in security
assert "SecurityManager.verifyCredential" in lock_activity

# Shared primary navigation has all five routes and selected-state styling.
for icon,screen in (("ic_vv_nav_dashboard","DashboardActivity.class"),("ic_vv_nav_spaces","MainActivity.class"),
                    ("ic_vv_nav_add","AddAppActivity.class"),("ic_vv_nav_vpn","VpnStatusActivity.class"),
                    ("ic_vv_nav_settings","SettingsHubActivity.class")):
    assert icon in base and screen in base
assert "createVeyraBottomNavigation(boolean fa, String selectedTab)" in base
assert 'createVeyraBottomNavigation(fa, "dashboard")' in dashboard
assert 'createVeyraBottomNavigation(fa, "spaces")' in main
assert 'createVeyraBottomNavigation(fa, "settings")' in settings
assert 'createVeyraBottomNavigation(fa, "settings")' in profile
assert "setContentDescription(label" in base and "setSelected(selected)" in base
assert "setFocusable(true)" in base and "setClickable(true)" in base

# Settings categories are real independent expand/collapse containers.
for marker in ("Personalization","Environment Profiles","Security & Privacy","Tools & Diagnostics"):
    assert marker in settings
assert "private void addCollapsibleSection" in settings
assert "header.setOnClickListener" in settings
assert "content.setVisibility(expanded ? View.VISIBLE : View.GONE)" in settings
assert "content.setImportantForAccessibility" in settings
assert "chevron.setRotation(fa" in settings
assert "ic_vv_nav_chevron_right" in settings
assert "addFutureBackupSection(section, fa)" in settings
# Settings header backdrop is currently built from the semantic Day/Night palette.
header_backdrop_start = settings.index("private android.graphics.drawable.Drawable headerBackdrop()")
header_backdrop_end = settings.index("private android.graphics.drawable.Drawable rowSurface(", header_backdrop_start)
header_backdrop = settings[header_backdrop_start:header_backdrop_end]
for marker in (
    "android.graphics.drawable.GradientDrawable.Orientation.BL_TR",
    "UiPalette.accentSurface(this)",
    "UiPalette.surface(this)",
    "UiPalette.surfaceSecondary(this)",
    "backdrop.setCornerRadius(dp(22));",
    "backdrop.setStroke(dp(1), UiPalette.border(this));",
):
    assert marker in header_backdrop, f"Missing semantic Settings header backdrop marker: {marker}"
assert "header.setBackground(headerBackdrop());" in settings
settings_header_start = settings.index("private void addBrandHeader(LinearLayout root, boolean fa)")
settings_header_end = settings.index("private interface SectionContentBuilder", settings_header_start)
settings_header = settings[settings_header_start:settings_header_end]
assert "populateResponsiveHeaderActions(actions, fa)" in settings_header
assert "createLanguageAction(fa)" not in settings_header
assert "createQuickLockControl(fa)" not in settings_header
shared_header_start = base.index("protected void populateResponsiveHeaderActions(LinearLayout actions, boolean fa)")
shared_header_end = base.index("protected View createVeyraBottomNavigation", shared_header_start)
shared_header = base[shared_header_start:shared_header_end]
assert "createLanguageAction(fa)" in shared_header
assert "createQuickLockControl(fa)" in shared_header
assert "useHorizontalLayout.run();" in shared_header
assert "useCompactLayout.run();" in shared_header
assert "ic_veyra_shield_mark" in settings
assert "AboutActivity.class" in settings
assert "repository." not in settings and "CloneStore." not in settings and "Engine." not in settings
assert "CloneStore." not in base and "Engine." not in base

instrumentation=Path("app/src/androidTest/java/com/veyravault/space/core/AppearanceManagerInstrumentationTest.java").read_text(encoding="utf-8")
for marker in ("missingPreferenceDefaultsToSystem","lightAndDarkModesAreCommittedAndApplied","systemModeIsPersistedAndApplied",
               "invalidModeIsRejectedWithoutOverwritingSavedPreference","malformedPreferenceTypeFallsBackToSystem",
               "Appearance test preference restoration failed"):
    assert marker in instrumentation
for icon in ("ic_vv_nav_dashboard.xml","ic_vv_nav_spaces.xml","ic_vv_nav_add.xml","ic_vv_nav_vpn.xml",
             "ic_vv_nav_settings.xml","ic_vv_nav_lock.xml","ic_vv_nav_chevron_right.xml","ic_vv_settings_launcher.xml",
             "ic_vv_settings_global.xml","ic_vv_settings_clone.xml","ic_vv_settings_location.xml",
             "ic_vv_settings_security.xml","ic_vv_settings_permissions.xml","ic_vv_settings_about.xml",
             "ic_vv_settings_pending.xml","ic_vv_settings_audit.xml","ic_vv_settings_backup.xml"):
    xml=(root/"res/drawable"/icon).read_text(encoding="utf-8")
    assert "<vector " in xml and 'android:width="24dp"' in xml and "android:pathData=" in xml
assert "scripts/test_appearance_preferences_quick_lock_contract.py" in workflow
print("PASS: persisted themes, language contrast, secure quick lock with intrinsic localized label sizing, collapsible Settings and shared five-destination navigation.")
