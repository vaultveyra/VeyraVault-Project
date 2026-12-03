from pathlib import Path
import re
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
ui = root / "app/src/main/java/com/veyravault/space/ui"
base = (ui / "BaseActivity.java").read_text(encoding="utf-8")
hub = (ui / "SettingsHubActivity.java").read_text(encoding="utf-8")
global_env = (ui / "GlobalEnvironmentActivity.java").read_text(encoding="utf-8")
security = (ui / "SecuritySettingsActivity.java").read_text(encoding="utf-8")
permissions = (ui / "PermissionsActivity.java").read_text(encoding="utf-8")
palette = (ui / "UiPalette.java").read_text(encoding="utf-8")
main = (ui / "MainActivity.java").read_text(encoding="utf-8")
add = (ui / "AddAppActivity.java").read_text(encoding="utf-8")
location = (ui / "SetLocationActivity.java").read_text(encoding="utf-8")
pending = (ui / "PendingReservationsActivity.java").read_text(encoding="utf-8")
identity = (ui / "CloneIdentityDiagnosticsActivity.java").read_text(encoding="utf-8")
app_diag = (ui / "AppCompatibilityDiagnosticsActivity.java").read_text(encoding="utf-8")
dashboard_ui = (ui / "DashboardActivity.java").read_text(encoding="utf-8")
launcher_ui = (ui / "AppIconNameActivity.java").read_text(encoding="utf-8")
profile_editor_ui = (ui / "ProfileDocumentEditorActivity.java").read_text(encoding="utf-8")
vpn_ui = (ui / "VpnStatusActivity.java").read_text(encoding="utf-8")
about = (ui / "AboutActivity.java").read_text(encoding="utf-8")

# Shared detail shell reuses real language/lock authorities and only finishes the current detail page.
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

# Shared language and immediate-lock controls meet the 48dp target without changing authority.
language_start = base.index("protected TextView createLanguageAction(boolean fa)")
language_end = base.index("protected SwitchCompat createImmediateLockSwitch(boolean fa)", language_start)
language_control = base[language_start:language_end]
assert "action.setMinimumHeight(lockActionDp(48));" in language_control
assert "LocaleHelper.toggleLanguage(BaseActivity.this);" in language_control
assert "recreate();" in language_control
assert "Change language; Persian and English" in language_control

lock_switch_start = base.index("protected SwitchCompat createImmediateLockSwitch(boolean fa)")
lock_switch_end = base.index("private void setImmediateLockSwitchChecked", lock_switch_start)
lock_switch = base[lock_switch_start:lock_switch_end]
assert "toggle.setMinimumHeight(lockActionDp(48));" in lock_switch
assert "SecurityManager.isSessionUnlocked(BaseActivity.this)" in lock_switch
assert "if (!isChecked)" in lock_switch
assert "SecurityManager.lockSession();" in lock_switch
assert "new Intent(BaseActivity.this, SecurityLockActivity.class)" in lock_switch
assert "Enter your PIN or Pattern to unlock." in lock_switch

# The secure lock gate and custom Pattern canvas are responsive and dual-theme,
# while the authentication authority and Back behavior remain unchanged.
lock = (ui / "SecurityLockActivity.java").read_text(encoding="utf-8")
pattern = (ui / "PatternLockView.java").read_text(encoding="utf-8")
for marker in (
    "UiPalette.page(this)",
    "UiPalette.surfaceElevated(this)",
    "UiPalette.textPrimary(this)",
    "UiPalette.textSecondary(this)",
    "UiPalette.accent(this)",
    "Math.min(dp(320), availableWidth)",
    "securityCard.addOnLayoutChangeListener(",
    "if ((right - left) == (oldRight - oldLeft)) return;",
    "int measuredAvailableWidth = securityCard.getWidth()",
    "securityCard.getPaddingLeft() - securityCard.getPaddingRight()",
    "Math.min(dp(320), measuredAvailableWidth)",
    "ViewGroup.LayoutParams currentParams = patternView.getLayoutParams();",
    "currentParams.width = desiredPatternSize;",
    "currentParams.height = desiredPatternSize;",
    "patternView.setLayoutParams(currentParams);",
    "SecurityManager.getLockMode(this)",
    "styleVeyraPrimaryAction(btn)",
    "SecurityManager.setLockCredential(",
    "SecurityManager.verifyCredential(",
    "SecurityManager.getCredentialLockoutRemainingMillis(appContext)",
    "if (getIntent().getIntExtra(\"setup_mode\", -1) != -1)",
    "moveTaskToBack(true)",
):
    assert marker in lock, f"Secure lock screen missing required presentation/auth marker: {marker}"

# PBKDF/credential SharedPreferences operations must run on one worker, not UI callbacks.
worker_start = lock.index("credentialExecutor.execute(() ->")
worker_end = lock.index("mainHandler.post(() ->", worker_start)
worker = lock[worker_start:worker_end]
for marker in (
    "SecurityManager.setLockCredential(appContext, mode, rawSecret)",
    "SecurityManager.verifyCredential(appContext, rawSecret)",
    "SecurityManager.getCredentialLockoutRemainingMillis(appContext)",
):
    assert marker in worker, f"Credential operation is not on the worker: {marker}"
assert "Executors.newSingleThreadExecutor" in lock
assert "getApplicationContext()" in lock
assert "pinInput.setEnabled(false)" in lock
assert "submitButton.setEnabled(false)" in lock
assert "patternView.setEnabled(false)" in lock
assert "operationStatus.setVisibility(TextView.VISIBLE)" in lock
assert "mainHandler.post(() ->" in lock
assert "generation != credentialGeneration" in lock
assert "credentialExecutor.shutdownNow()" in lock
assert "mainHandler.removeCallbacksAndMessages(null)" in lock
for marker in (
    "UiPalette.border(context)",
    "UiPalette.accent(context)",
    "UiPalette.accentSecondary(context)",
    "linePaint.setStrokeWidth(dp(4))",
    "float normalRadius = dp(10)",
    "float selectedRadius = dp(14)",
    "MotionEvent.ACTION_DOWN",
    "MotionEvent.ACTION_MOVE",
    "MotionEvent.ACTION_UP",
    "MotionEvent.ACTION_CANCEL",
    "for (int dot : selectedDots) sequence.append(dot)",
    "float radius = Math.min(getWidth(), getHeight()) / 8f;",
):
    assert marker in pattern, f"Pattern canvas missing required theme/scaling marker: {marker}"
for forbidden in (
    "#1E293B",
    "Color.WHITE",
    "Color.GRAY",
    "720, 720",
    "btn.setBackgroundResource(R.drawable.bg_pill_blue);",
):
    assert forbidden not in lock, f"Fixed lock-screen presentation value remains: {forbidden}"
for forbidden in ("#CBD5E1", "#2563EB", "#60A5FA"):
    assert forbidden not in pattern, f"Fixed Pattern color remains: {forbidden}"

# Settings Hub background must be semantic in both themes, while its four operational disclosures remain.
header_start = hub.index("private android.graphics.drawable.Drawable headerBackdrop()")
header_end = hub.index("private int dp(int value)", header_start)
header = hub[header_start:header_end]
assert "UiPalette.accentSurface(this)" in header
assert "UiPalette.surface(this)" in header
assert "UiPalette.surfaceSecondary(this)" in header
assert "UiPalette.border(this)" in header
assert "bg_settings_wave" not in header
assert "addBrandHeader(root, fa)" in hub
assert "createBottomNavigation(fa)" in hub
assert "header.setOnClickListener" in hub
assert "content.setVisibility(expanded ? View.VISIBLE : View.GONE)" in hub
assert "content.setImportantForAccessibility" in hub
for category in ("Personalization", "Environment Profiles", "Security & Privacy", "Tools & Diagnostics"):
    assert category in hub

# Appearance choice radios keep their saved state and reflow for narrow windows / large fonts.
appearance_start = hub.index("private void addAppearanceSection(LinearLayout root, boolean fa)")
appearance_end = hub.index("private void addFutureBackupSection", appearance_start)
appearance_builder = hub[appearance_start:appearance_end]
for marker in (
    "RadioButton[] options = new RadioButton[] {system, light, dark};",
    "choices.setLayoutParams(new LinearLayout.LayoutParams(",
    "choices.addOnLayoutChangeListener(",
    "right - left",
    "choices.getPaddingLeft()",
    "choices.getPaddingRight()",
    "availableWidth <= dp(300)",
    "getResources().getConfiguration().fontScale >= 1.25f",
    "choices.getOrientation() == RadioGroup.VERTICAL",
    "applyAppearanceChoiceLayout(choices, options, compact);",
    "AppearanceManager.getThemeMode(this)",
    "choices.check(light.getId())",
    "choices.check(dark.getId())",
    "choices.check(system.getId())",
    "AppearanceManager.setThemeMode(SettingsHubActivity.this, mode)",
):
    assert marker in appearance_builder, f"Responsive Appearance selector contract missing: {marker}"
assert "card.addView(choices, new LinearLayout.LayoutParams(" in appearance_builder
assert "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in appearance_builder

layout_start = hub.index("private void applyAppearanceChoiceLayout(")
layout_end = hub.index("private RadioButton makeRadio(String text)", layout_start)
layout_builder = hub[layout_start:layout_end]
for marker in (
    "choices.setOrientation(compact ? RadioGroup.VERTICAL : RadioGroup.HORIZONTAL);",
    "for (RadioButton option : options)",
    "new RadioGroup.LayoutParams(",
    "ViewGroup.LayoutParams.MATCH_PARENT",
    "0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f",
):
    assert marker in layout_builder, f"Appearance selector layout helper missing: {marker}"
assert "new RadioButton(" not in layout_builder
assert "choices.check(" not in layout_builder
assert "choices.removeAllViews()" not in layout_builder

radio_start = hub.index("private RadioButton makeRadio(String text)")
radio_end = hub.index("private void addFutureBackupSection", radio_start)
radio_builder = hub[radio_start:radio_end]
assert "button.setButtonTintList(veyraSelectionTint());" in radio_builder
assert "button.setMinHeight(dp(48));" in radio_builder

# Horizontal Settings copy uses logical start/end padding so Persian RTL and English LTR
# retain the intended gap next to the leading icon/marker.
brand_start = hub.index("private void addBrandHeader(LinearLayout root, boolean fa)")
brand_end = hub.index("private interface SectionContentBuilder", brand_start)
brand_builder = hub[brand_start:brand_end]
assert "brandText.setPaddingRelative(dp(12), 0, dp(8), 0);" in brand_builder
assert "brandText.setPadding(dp(12), 0, dp(8), 0);" not in brand_builder

section_start = hub.index("private void addCollapsibleSection(")
section_end = hub.index("private void addSectionTitle(", section_start)
section_builder = hub[section_start:section_end]
assert "title.setPaddingRelative(dp(11), 0, 0, 0);" in section_builder
assert "title.setPadding(dp(11), 0, 0, 0);" not in section_builder

small_heading_start = hub.index("private void addSectionTitle(")
small_heading_end = hub.index("private void addAppearanceSection(", small_heading_start)
small_heading_builder = hub[small_heading_start:small_heading_end]
assert "title.setPaddingRelative(dp(10), 0, 0, 0);" in small_heading_builder
assert "title.setPadding(dp(10), 0, 0, 0);" not in small_heading_builder

backup_start = hub.index("private void addFutureBackupSection(LinearLayout root, boolean fa)")
backup_end = hub.index("private void addRow(LinearLayout root, int iconResource, String heading, String detail,", backup_start)
backup_builder = hub[backup_start:backup_end]
assert "copy.setPaddingRelative(dp(12), 0, 0, 0);" in backup_builder
assert "copy.setPadding(dp(12), 0, 0, 0);" not in backup_builder

# Settings row layout remains navigable and directional spacing follows logical START/END.
row_scope_start = hub.index("boolean featured)", hub.index("private void addRow("))
row_scope_end = hub.index("private LinearLayout createCard()", row_scope_start)
row_scope = hub[row_scope_start:row_scope_end]
assert "copy.setPaddingRelative(dp(12), 0, dp(8), 0);" in row_scope
assert "copy.setPadding(dp(12), 0, dp(8), 0);" not in row_scope
assert "card.setOnClickListener(v -> startActivity(new Intent(SettingsHubActivity.this, target)));" in row_scope

# Shared horizontal copy spacing follows logical START/END across the complete primary UI family.
cross_screen_spacing = (
    (main, "brandCopy.setPaddingRelative(dp(9), 0, dp(8), 0);",
     "brandCopy.setPadding(dp(9), 0, dp(8), 0);"),
    (main, "globalCopy.setPaddingRelative(dp(12), 0, dp(8), 0);",
     "globalCopy.setPadding(dp(12), 0, dp(8), 0);"),
    (add, "brandCopy.setPaddingRelative(dp(9), 0, dp(8), 0);",
     "brandCopy.setPadding(dp(9), 0, dp(8), 0);"),
    (base, "identity.setPaddingRelative(lockActionDp(9), 0, lockActionDp(8), 0);",
     "identity.setPadding(lockActionDp(9), 0, lockActionDp(8), 0);"),
    (dashboard_ui, "title.setPaddingRelative(dp(9), 0, dp(4), 0);",
     "title.setPadding(dp(9), 0, dp(4), 0);"),
    (dashboard_ui, "copy.setPaddingRelative(dp(12), 0, dp(8), 0);",
     "copy.setPadding(dp(12), 0, dp(8), 0);"),
    (launcher_ui, "labels.setPaddingRelative(dp(14), 0, dp(8), 0);",
     "labels.setPadding(dp(14), 0, dp(8), 0);"),
    (profile_editor_ui, "brandCopy.setPaddingRelative(dp(12), 0, dp(8), 0);",
     "brandCopy.setPadding(dp(12), 0, dp(8), 0);"),
    (profile_editor_ui, "heading.setPaddingRelative(dp(10), 0, dp(4), 0);",
     "heading.setPadding(dp(10), 0, dp(4), 0);"),
    (vpn_ui, "brandCopy.setPaddingRelative(dp(10), 0, dp(8), 0);",
     "brandCopy.setPadding(dp(10), 0, dp(8), 0);"),
)
for source, relative_marker, obsolete_marker in cross_screen_spacing:
    assert relative_marker in source, f"Cross-screen RTL relative spacing missing: {relative_marker}"
    assert obsolete_marker not in source, f"Absolute directional padding remains: {obsolete_marker}"

# Retain the interactive behavior adjacent to the text containers whose spacing changed.
assert "banner.setOnClickListener(v ->" in main
assert "startActivity(new Intent(MainActivity.this, ProfileDocumentEditorActivity.class))" in main
assert "card.setOnClickListener(click);" in dashboard_ui
assert "selected.setClickable(false);" in launcher_ui
assert "help.setOnClickListener(v -> showFieldHelp(field, effective, displayStatus));" in profile_editor_ui
assert "populateResponsiveHeaderActions(actions, fa);" in vpn_ui
assert "private enum VpnObservation { ACTIVE, INACTIVE, UNKNOWN }" in vpn_ui

# Global Locale and Time Zone Save/Reset pairs reflow without replacing their controls/listeners.
global_profile_action_scope = global_env.split("private View buildGlobalProfileField(boolean locale)", 1)[1].split(
    "private void setGlobalProfileControlsEnabled", 1
)[0]
for marker in (
    "applyGlobalProfileActionLayout(actions, save, reset,",
    "actions.addOnLayoutChangeListener(",
    "if ((right - left) == (oldRight - oldLeft)) return;",
    "int availableWidth = actions.getWidth()",
    "availableWidth <= dp(360)",
    "getResources().getConfiguration().fontScale >= 1.25f",
    "actions.getOrientation() == LinearLayout.VERTICAL",
    "save.setOnClickListener(v -> saveGlobalProfileField(locale));",
    "reset.setOnClickListener(v -> resetGlobalProfileField(locale));",
):
    assert marker in global_profile_action_scope, f"Responsive Global profile action pair missing: {marker}"
global_action_helper = global_env.split("private void applyGlobalProfileActionLayout(", 1)[1].split(
    "private void setGlobalProfileControlsEnabled", 1
)[0]
for marker in (
    "int wantedOrientation = compact ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL;",
    "if (actions.getOrientation() == wantedOrientation && actions.getChildCount() == 2) return;",
    "actions.removeAllViews();",
    "actions.addView(save,",
    "actions.addView(reset,",
    "resetParams.topMargin = dp(8);",
    "resetParams.setMarginStart(dp(8));",
):
    assert marker in global_action_helper, f"Global profile action reflow helper missing: {marker}"
assert 'save.setText(fa ? "ذخیره پیش‌فرض" : "Save Global default");' in global_env
assert 'reset.setText(fa ? "بازگشت به سیستم" : "Reset to Safe Default");' in global_env

# Global Environment is visibly disclosed as a legacy/Master GPS surface, not the canonical profile editor.
assert "createVeyraDetailHeader(fa," in global_env
assert "Advanced Location & Legacy Metadata" in global_env
for marker in (
    "repository.loadGlobalProfile(",
    "repository.saveGlobalProfile(update, result ->",
    "repository.clearGlobalProfileField(field, result ->",
    "repository.loadGlobalEnvironment(result ->",
    "repository.saveGlobalEnvironment(updated, profileResult ->",
    "repository.saveGlobalLocationProfile(locationEnabled, latitude, longitude, locationResult ->",
    "repository.setMasterMockGpsEnabled(masterGpsEnabled, gpsResult ->",
    "hookRepository.syncAllCloneLocationHooks(",
    "Could not clear Global location defaults",
):
    assert marker in global_env, f"Global Environment async/data contract missing: {marker}"

# Global Environment presents its independent concepts as premium semantic cards.
for marker in (
    "createEnvironmentCard()",
    "addEnvironmentCardHeading(metadataCard,",
    "addEnvironmentCardHeading(masterCard,",
    "addEnvironmentCardHeading(locationCard,",
    "styleEnvironmentInput(brandEt)",
    "styleEnvironmentInput(modelEt)",
    "styleEnvironmentInput(countryEt)",
    "styleEnvironmentInput(simOpEt)",
    "styleEnvironmentInput(globalLatitudeEt)",
    "styleEnvironmentInput(globalLongitudeEt)",
    "roundEnvironmentSurface(",
    "saveButton.setOnClickListener(v -> saveSettings())",
    "resetGlobalLocationButton.setOnClickListener(v -> resetGlobalLocation())",
    "globalLocationInherit.setOnCheckedChangeListener(",
    "globalLocationEnabled.setOnCheckedChangeListener(",
    "UiPalette.surfaceElevated(this)",
    "UiPalette.border(this)",
):
    assert marker in global_env, f"Global Environment card layout/behavior missing: {marker}"
assert re.search(
    r"roundEnvironmentSurface\(\s*UiPalette\.surfaceSecondary\(this\),\s*UiPalette\.border\(this\)\)",
    global_env,
), "Global Environment inputs must use a semantic surface fill and border."
for marker in (
    "metadataCard.addView(enableGlobal)",
    "metadataCard.addView(brandEt, environmentInputParams())",
    "metadataCard.addView(modelEt, environmentInputParams())",
    "metadataCard.addView(countryEt, environmentInputParams())",
    "metadataCard.addView(simOpEt, environmentInputParams())",
    "masterCard.addView(masterGps)",
    "locationCard.addView(globalLocationInherit)",
    "locationCard.addView(globalLocationEnabled)",
    "locationCard.addView(globalLatitudeEt, environmentInputParams())",
    "locationCard.addView(globalLongitudeEt, environmentInputParams())",
    "locationCard.addView(saveButton, saveParams)",
):
    assert marker in global_env, f"Global Environment controls are outside their intended card: {marker}"

# Location quick-cities action is accessible and keeps its existing readiness gate and dialog route.
city_start = location.index("citiesButton = new TextView(this);")
city_end = location.index("LinearLayout.LayoutParams cityParams", city_start)
city_button = location[city_start:city_end]
for marker in (
    'citiesButton.setText(fa ? "انتخاب سریع شهر / مختصات" : "Quick Cities / Coordinates");',
    "citiesButton.setMinHeight(dp(48));",
    "citiesButton.setEnabled(false);",
    'citiesButton.setContentDescription(fa ? "انتخاب شهر یا ورود مختصات" : "Choose city or enter coordinates");',
    "citiesButton.setOnClickListener(v -> showCitiesDialog());",
):
    assert marker in city_button, f"Location quick-cities action contract missing: {marker}"
assert "citiesButton.setEnabled(true);" in location, "Quick-cities action must be enabled only by the existing readiness path."

# Security presentation retains the existing credential, Device Admin and timeout actions.
assert "createVeyraDetailHeader(fa," in security
# Automatic-lock timing uses accessible full-width semantic choice cards with selected/ripple feedback.
for marker in (
    "option.setMinHeight(dp(52));",
    "option.setPadding(dp(12), dp(6), dp(12), dp(6));",
    "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT",
    "optionParams.bottomMargin = dp(6);",
    "private void styleTimeoutOptionBackgrounds()",
    "private RippleDrawable timeoutOptionBackground(boolean selected)",
    "selected ? UiPalette.accentSurface(this)",
    "UiPalette.surfaceSecondary(this)",
    "selected ? UiPalette.accent(this) : UiPalette.border(this)",
    "ColorStateList.valueOf(UiPalette.accentSurface(this))",
    "new RippleDrawable(",
):
    assert marker in security, f"Automatic-lock option presentation missing: {marker}"
timeout_listener_start = security.index("backgroundTimeoutChoices.setOnCheckedChangeListener")
timeout_listener_end = security.index("refreshBackgroundTimeoutChoices();", timeout_listener_start)
timeout_listener = security[timeout_listener_start:timeout_listener_end]
assert "styleTimeoutOptionBackgrounds();" in timeout_listener
assert "AppLockPolicy.setBackgroundTimeoutSeconds(" in timeout_listener
timeout_refresh_start = security.index("private void refreshBackgroundTimeoutChoices()")
timeout_refresh_end = security.index("private void styleTimeoutOptionBackgrounds()", timeout_refresh_start)
assert "backgroundTimeoutChoices.check(selectedId);" in security[timeout_refresh_start:timeout_refresh_end]
assert "styleTimeoutOptionBackgrounds();" in security[timeout_refresh_start:timeout_refresh_end]

# PIN entry and secure-operation feedback share the semantic rounded control system.
for marker in (
    "pinInput.setMinHeight(dp(60));",
    "inputSurface.setColor(UiPalette.surfaceSecondary(this));",
    "inputSurface.setCornerRadius(dp(16));",
    "inputSurface.setStroke(dp(1), UiPalette.border(this));",
    "operationStatus.setTextColor(UiPalette.accent(this));",
    "statusSurface.setColor(UiPalette.accentSurface(this));",
    "statusSurface.setCornerRadius(dp(12));",
    "statusSurface.setStroke(dp(1), UiPalette.border(this));",
    "operationStatus.setPadding(dp(12), dp(8), dp(12), dp(8));",
    "operationStatus.setVisibility(TextView.GONE);",
    "TextView.ACCESSIBILITY_LIVE_REGION_POLITE",
):
    assert marker in lock, f"PIN/status presentation contract missing: {marker}"

for marker in (
    "SecurityManager.MODE_PATTERN",
    "SecurityManager.MODE_PIN",
    "SecurityManager.setLockCredential(",
    "VaultDeviceAdminReceiver.setAntiUninstallEnabled(",
    "VaultDeviceAdminReceiver.isAntiUninstallActive(this)",
    "AppLockPolicy.setBackgroundTimeoutSeconds(",
    "AppLockPolicy.getBackgroundTimeoutSeconds(this)",
    "protected void onResume()",
    "UiPalette.surfaceElevated(this)",
    "UiPalette.border(this)",
):
    assert marker in security, f"Security Settings behavior missing: {marker}"

# Permissions: Settings Hub host view vs exact Clone view is explicit and strictly read-only.
for marker in (
    "getIntent().hasExtra(\"pkg\") || getIntent().hasExtra(\"uid\")",
    "AsyncCloneRepository.getInstance(getApplicationContext()).loadClones(result ->",
    "requestedPackage.equals(entry.packageName)",
    "requestedUserId == entry.userId",
    "matches != 1",
    "if (!cloneContext)",
    "loadPermissionRows(getPackageName(), false, new HashSet<String>(), status, rows)",
    "loadPermissionRows(requestedPackage, true, savedDenied, status, rows)",
    "PackageManager.GET_PERMISSIONS",
    "manager.checkPermission(permission, target)",
    "savedDenied.contains(permission)",
    "Saved Clone flag: Allowed (metadata only)",
    "Android state: Granted",
    "permissionExecutor.execute(() ->",
    "generation != permissionLoadGeneration",
    "LinearLayout row = new LinearLayout(this);",
    "row.setOrientation(LinearLayout.VERTICAL);",
    "row.setBackground(permissionSurface());",
    "row.setMinimumHeight(dp(68));",
    "row.setPadding(dp(12), dp(12), dp(12), dp(12));",
    "row.setFocusable(true);",
    "row.setClickable(false);",
    "row.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);",
    "row.setContentDescription(item.contentDescription);",
    'final String androidPermissionPrefix = "android.permission.";',
    "displayName.startsWith(androidPermissionPrefix)",
    "displayName.substring(androidPermissionPrefix.length())",
    "permissionName.setText(displayName);",
    "state.setText(item.stateLabel);",
    "stylePermissionStateChip(state, exactClone, item.checked);",
    "permissionExecutor.shutdownNow()",
    "createVeyraDetailHeader(fa, title, subtitle)",
):
    assert marker in permissions, f"Permissions context/read-only contract missing: {marker}"

# Permission results are informational cards, never disabled checkbox controls.
for marker in (
    "private void stylePermissionStateChip(TextView chip, boolean exactClone, boolean granted)",
    "exactClone ? UiPalette.accent(this)",
    "granted ? UiPalette.success(this) : UiPalette.textSecondary(this)",
    "exactClone ? UiPalette.accentSurface(this)",
    "granted ? UiPalette.successSurface(this) : UiPalette.surfaceSecondary(this)",
    "surface.setCornerRadius(dp(12));",
    "rowParams.topMargin = dp(6);",
):
    assert marker in permissions, f"Permission card hierarchy/palette missing: {marker}"
for forbidden_presentation in (
    "CheckBox row = new CheckBox(this);",
    "row.setEnabled(false);",
    "row.setChecked(item.checked);",
    "row.setButtonTintList(veyraSelectionTint());",
):
    assert forbidden_presentation not in permissions, (
        f"Read-only permission item still looks like a disabled control: {forbidden_presentation}"
    )

for forbidden in (
    "requestPermissions(",
    "revokeRuntimePermission(",
    "setPermission(",
    "deniedPermissions.add(",
    "deniedPermissions.remove(",
    "deniedPermissions.clear(",
    "CloneStore.save",
    "CloneStore.upsert",
    "CloneStore.remove",
    "CloneStore.getClone(",
):
    assert forbidden not in permissions, f"Permissions Activity must not mutate OS or Clone permission state: {forbidden}"

print("PASS: Settings Hub header follows the semantic Light/Dark palette and all four disclosures remain operational.")
print("PASS: Global Environment keeps asynchronous separate profile/location/Master GPS commits and hook ordering.")
print("PASS: Security Settings retains the existing PIN/Pattern, Device Admin and timeout authorities.")
print("PASS: Permissions distinguishes host Android grants from exact-Clone saved metadata and remains read-only.")

# All primary-accent controls share one theme-aware foreground instead of fixed white.
assert "public static int onAccent(Context context)" in palette
assert "return isDark(context) ? 0xFF080D2B : Color.WHITE;" in palette
for source, control in (
    (base, "icon.setColorFilter(UiPalette.onAccent(this));"),
    (main, "spaceBadge.setTextColor(UiPalette.onAccent(this));"),
    (main, "btnSetLoc.setTextColor(UiPalette.onAccent(this));"),
    (add, "styleVeyraPrimaryAction(batchConfirmBtn);"),
    (global_env, "styleVeyraPrimaryAction(saveButton);"),
    (location, "styleVeyraPrimaryAction(saveButton);"),
    (pending, "styleVeyraSecondaryAction(refresh);"),
    (identity, "styleVeyraSecondaryAction(refresh);"),
    (app_diag, "styleVeyraPrimaryAction(shareButton);"),
):
    assert control in source, f"Primary accent control is not theme-aware: {control}"

# Profile Editor's shared wave header resolves all visual layers through Light/Dark resources.
res = root / "app/src/main/res"
light_colors = ET.parse(res / "values/colors.xml").getroot()
dark_colors = ET.parse(res / "values-night/colors.xml").getroot()
light_names = {item.attrib["name"] for item in light_colors.findall("color")}
dark_names = {item.attrib["name"] for item in dark_colors.findall("color")}
wave_names = (
    "settings_wave_start", "settings_wave_center", "settings_wave_end",
    "settings_wave_layer_1", "settings_wave_layer_2",
    "settings_wave_layer_3", "settings_wave_layer_4",
)
for name in wave_names:
    assert name in light_names, f"Light theme wave color missing: {name}"
    assert name in dark_names, f"Dark theme wave color missing: {name}"
wave_background = (res / "drawable/bg_settings_wave.xml").read_text(encoding="utf-8")
wave_overlay = (res / "drawable/veyra_settings_wave_overlay.xml").read_text(encoding="utf-8")
profile_editor = (ui / "ProfileDocumentEditorActivity.java").read_text(encoding="utf-8")
assert 'android:startColor="@color/settings_wave_start"' in wave_background
assert 'android:centerColor="@color/settings_wave_center"' in wave_background
assert 'android:endColor="@color/settings_wave_end"' in wave_background
for index in range(1, 5):
    assert f'android:fillColor="@color/settings_wave_layer_{index}"' in wave_overlay
assert "#" not in wave_background and "#" not in wave_overlay
assert "R.drawable.bg_settings_wave" in profile_editor

# The Android status bar follows the same semantic page surface in Light and Dark.
theme_styles = ET.parse(res / "values/styles.xml").getroot()
app_theme = next(style for style in theme_styles.findall("style")
                 if style.attrib.get("name") == "AppTheme")
theme_items = {item.attrib.get("name"): item.text for item in app_theme.findall("item")}
assert theme_items.get("colorPrimaryDark") == "@color/bg_page"
assert app_theme.attrib.get("parent") == "Theme.AppCompat.DayNight.NoActionBar"
assert "bg_page" in light_names and "bg_page" in dark_names

# Product microcopy must not promise unlimited capacity or unverified complete isolation.
truthful_tagline = 'tagline.setText(fa ? "مدیریت چندفضایی · حریم خصوصی · کنترل" : "Multi-space · privacy · control");'
assert truthful_tagline in hub
assert truthful_tagline in profile_editor
for source in (hub, profile_editor):
    assert "Secure · Isolated · Unlimited" not in source
    assert "امن · ایزوله · نامحدود" not in source

# Security Settings uses shared semantic primary/secondary/warning actions.
for marker in (
    "protected void styleVeyraPrimaryAction(Button button)",
    "protected void styleVeyraSecondaryAction(Button button)",
    "protected void styleVeyraWarningAction(Button button)",
    "protected ColorStateList veyraSelectionTint()",
    "UiPalette.onAccent(this)",
    "UiPalette.errorSurface(this)",
    "button.setMinHeight(lockActionDp(48))",
):
    assert marker in base, f"Shared detail action style missing: {marker}"
for marker in (
    "styleVeyraPrimaryAction(btnPattern)",
    "styleVeyraSecondaryAction(btnPin)",
    "styleVeyraWarningAction(btnDisableLock)",
    "styleVeyraSecondaryAction(openLauncherOptions)",
    "antiUninstallSwitch.setButtonTintList(veyraSelectionTint())",
    "option.setButtonTintList(veyraSelectionTint())",
    "AppLockPolicy.setBackgroundTimeoutSeconds(",
    "VaultDeviceAdminReceiver.setAntiUninstallEnabled(SecuritySettingsActivity.this, isChecked, 901)",
    "SecurityManager.setLockCredential(SecuritySettingsActivity.this, SecurityManager.MODE_NONE, \"\")",
):
    assert marker in security, f"Security Settings action/selection styling missing: {marker}"

# Shared detail action roles and read-only state tint are adopted without changing listeners.
for source, marker in (
    (global_env, "styleVeyraPrimaryAction(saveButton);"),
    (global_env, "styleVeyraPrimaryAction(save);"),
    (global_env, "styleVeyraSecondaryAction(reset);"),
    (global_env, "styleVeyraSecondaryAction(presets);"),
    (pending, "styleVeyraSecondaryAction(refresh);"),
    (pending, "styleVeyraWarningAction(release);"),
    (app_diag, "styleVeyraPrimaryAction(shareButton);"),
    (app_diag, "styleVeyraSecondaryAction(item);"),
    (identity, "styleVeyraSecondaryAction(refresh);"),
    (about, "styleAboutAction(telegram);"),
    (launcher_ui, "selected.setButtonTintList(veyraSelectionTint());"),
    (location, "styleVeyraPrimaryAction(saveButton);"),
):
    assert marker in source, f"Missing semantic action role: {marker}"

# Permission rows remain non-interactive and the launcher option indicator remains non-clickable except for its existing parent route.
assert "row.setClickable(false);" in permissions
assert "row.setFocusable(true);" in permissions
assert "selected.setClickable(false);" in launcher_ui
assert "selected.setFocusable(false);" in launcher_ui
assert "VaultDeviceAdminReceiver.isAntiUninstallActive(this)" in security
assert "AppLockPolicy.getBackgroundTimeoutSeconds(this)" in security


# Remaining detail/location labels use bundled vector iconography or clean semantic text, not emoji glyphs.
assert "R.drawable.ic_vv_settings_security" in security
assert "getString(R.string.anti_uninstall_title)" in security
assert "R.drawable.ic_vv_nav_lock" in security
assert "setMinimumHeight(dp(48))" in security
for source, forbidden in (
    (security, ("🛡️", "🔒")),
    (main, ("📍", "📱")),
    (location, ("🌍", "📍")),
):
    for glyph in forbidden:
        assert glyph not in source, f"Device-dependent emoji remains in UI: {glyph}"
assert 'fa ? "انتخاب سریع شهر / مختصات" : "Quick Cities / Coordinates"' in location
assert 'String.format("%.4f, %.4f", selectedLat, selectedLng)' in location
# Spaces Clone cards render the saved-location label through the localized resource.
saved_location_start = main.index("String savedLocationValue = item.mockGpsEnabled")
saved_location_end = main.index("locSub.setLineSpacing", saved_location_start)
saved_location = main[saved_location_start:saved_location_end]
assert "String.format(java.util.Locale.US, \"%.4f, %.4f\", item.latitude, item.longitude)" in saved_location
assert "getString(R.string.no_location_set)" in saved_location
assert "locSub.setText(getString(R.string.clone_saved_location, savedLocationValue));" in saved_location
assert saved_location.index("String savedLocationValue = item.mockGpsEnabled") < saved_location.index(
    "locSub.setText(getString(R.string.clone_saved_location, savedLocationValue));"
)
assert "private void styleAboutAction(Button button)" in about
assert "styleVeyraSecondaryAction(button);" in about
assert "styleAboutAction(diagnostics);" in about
assert "styleAboutAction(telegram);" in about
assert "styleAboutAction(email);" in about
print("PASS: security card headings use bundled vector icons; Spaces and Location metadata labels remain clean and behavior-preserving.")


# Backup & Restore remains a passive future placeholder with a distinct localized status.
backup_start = hub.index("private void addFutureBackupSection(LinearLayout root, boolean fa)")
backup_end = hub.index("private void addRow(LinearLayout root, int iconResource, String heading, String detail,", backup_start)
backup = hub[backup_start:backup_end]
for marker in (
    'futureStatus.setText(fa ? "به‌زودی" : "Coming soon");',
    "UiPalette.textSecondary(this)",
    "UiPalette.surfaceSecondary(this)",
    "futureStatus.setClickable(false);",
    "futureStatus.setFocusable(false);",
    "Reserved for a future release",
    "پشتیبان‌گیری یا بازیابی انجام نمی‌شود",
    'card.setContentDescription(fa ? "پشتیبان‌گیری و بازیابی؛ قابلیت آینده و غیرفعال"',
):
    assert marker in backup, f"Backup placeholder status/behavior missing: {marker}"
assert "setOnClickListener" not in backup, "Future backup placeholder must not navigate or imply active behavior"

# Settings Hub navigation rows use theme-aware pressed feedback and explicit keyboard focus.
row_surface_start = hub.index("private android.graphics.drawable.Drawable rowSurface(boolean featured)")
row_surface_end = hub.index("private int dp(int value)", row_surface_start)
row_surface = hub[row_surface_start:row_surface_end]
for marker in (
    "featured ? UiPalette.accentSurface(this) : UiPalette.surface(this)",
    "featured ? UiPalette.accent(this) : UiPalette.border(this)",
    "new android.graphics.drawable.RippleDrawable(",
    "ColorStateList.valueOf(UiPalette.accentSurface(this))",
    "roundFill(android.graphics.Color.WHITE, dp(18))",
):
    assert marker in row_surface, f"Settings row ripple/surface contract missing: {marker}"

row_builder_start = hub.index("private void addRow(LinearLayout root, int iconResource, String heading, String detail,")
row_builder_start = hub.index("boolean featured)", row_builder_start)
row_builder_end = hub.index("private LinearLayout createCard()", row_builder_start)
row_builder = hub[row_builder_start:row_builder_end]
for marker in (
    "card.setBackground(rowSurface(featured));",
    "card.setClickable(true);",
    "card.setFocusable(true);",
    "card.setMinimumHeight(dp(76));",
    "card.setContentDescription(heading + \". \" + detail);",
    "card.setOnClickListener(v -> startActivity(new Intent(SettingsHubActivity.this, target)));",
):
    assert marker in row_builder, f"Settings row interaction contract missing: {marker}"
assert "if (featured)" not in row_builder, "Featured row surface must be selected before attachment, not overwritten later"
assert "addRow(section, com.veyravault.space.R.drawable.ic_vv_settings_global" in hub
assert "ProfileDocumentEditorActivity.class, true);" in hub
