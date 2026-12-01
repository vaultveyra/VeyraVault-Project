from pathlib import Path

source = Path("app/src/main/java/com/veyravault/space/ui/GlobalEnvironmentActivity.java").read_text(encoding="utf-8")

assert "AsyncCloneRepository.getInstance(getApplicationContext())" in source
assert "repository.loadGlobalEnvironment" in source
assert "repository.loadGlobalProfile" in source
assert "repository.loadMasterMockGpsEnabled" in source
assert "repository.saveGlobalEnvironment" in source
assert "repository.saveGlobalLocationProfile" in source
assert "repository.clearGlobalLocationOverrides" in source
assert "repository.setMasterMockGpsEnabled" in source
assert "CloneStore.getGlobalEnv" not in source
assert "CloneStore.isMasterMockGpsEnabled" not in source
assert "CloneStore.saveGlobalEnv" not in source
assert "CloneStore.setMasterMockGpsEnabled" not in source
assert "hookRepository.syncAllCloneLocationHooks((summary, error) ->" in source
assert "formatSyncSummary(summary)" in source
assert "summary.registryReadable" in source
assert "summary.unsupported" in source and "summary.failed" in source
assert "profileLoaded && locationProfileLoaded && masterGpsLoaded && !loadFailed" in source
assert "Both global coordinates are required when global location is enabled." in source
assert "parseOptionalCoordinate" in source
assert "Clear Global location defaults (inherit Safe Isolated Default)" in source
assert "Inherit Safe Isolated Default (no Global override)" in source
assert "globalProfile.locationEnabled == null" in source
assert "globalLocationInherit.isChecked()" in source
assert "Boolean.TRUE.equals(locationEnabled)" in source

profile_save = source.index("repository.saveGlobalEnvironment(updated, profileResult ->")
profile_success = source.index("if (!profileResult.isSuccess())", profile_save)
location_save = source.index("repository.saveGlobalLocationProfile(locationEnabled, latitude, longitude", profile_success)
location_failure = source.index("if (!locationResult.isSuccess())", location_save)
gps_save = source.index("repository.setMasterMockGpsEnabled(masterGpsEnabled, gpsResult ->", location_failure)
gps_failure = source.index("if (!gpsResult.isSuccess())", gps_save)
sync = source.index("hookRepository.syncAllCloneLocationHooks((summary, error) ->", gps_failure)
assert profile_save < profile_success < location_save < location_failure < gps_save < gps_failure < sync

location_partial_failure = source[location_failure:gps_save]
assert "Device metadata was saved, but Global location profile was not" in location_partial_failure
gps_partial_failure = source[gps_failure:sync]
assert "Master GPS was not" in gps_partial_failure
assert "hooks were not synchronized" in gps_partial_failure
assert "setControlsEnabled(false)" in source

profile_store = Path("app/src/main/java/com/veyravault/space/core/ProfileStore.java").read_text(encoding="utf-8")
repository = Path("app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java").read_text(encoding="utf-8")

# Global Locale/Time Zone defaults are independent profile fields, not device or GPS metadata.
for marker in (
    "buildGlobalLocaleTimeZoneSection()",
    "buildGlobalProfileField(true)",
    "buildGlobalProfileField(false)",
    "repository.saveGlobalProfile(update, result ->",
    "repository.clearGlobalProfileField(field, result ->",
    "ProfileResolver.resolve(",
    "ProfileRuntimeApplier.systemFallback()",
    "ProfileSettings.isLocaleTagValid(value)",
    "ProfileSettings.isTimeZoneIdValid(value)",
    "next clone launch",
    "Clone-specific values always take precedence",
    "Reset to Safe Default",
):
    assert marker in source, f"Missing Global Locale/Time Zone UI behavior: {marker}"

assert "repository.saveCloneProfile" not in source, "Global defaults UI must not write clone overrides"
assert "repository.clearCloneProfileField" not in source, "Global defaults UI must not clear clone overrides"
assert "repository.setMasterMockGpsEnabled" not in source[source.index("private void saveGlobalProfileField"):source.index("private void showGlobalProfilePresets")], \
    "Locale/Time Zone save must not change Master GPS"
assert "hookRepository.syncAllCloneLocationHooks" not in source[source.index("private void saveGlobalProfileField"):source.index("private void showGlobalProfilePresets")], \
    "Locale/Time Zone changes must not trigger location hook synchronization"

assert "ProfileStore.clearGlobalField(appContext, field)" in repository
assert 'return "localeTag".equals(field) || "timeZoneId".equals(field)' in repository
assert 'if (settings.localeTag != null) out.put("localeTag", settings.localeTag);' in profile_store
assert 'if (settings.timeZoneId != null) out.put("timeZoneId", settings.timeZoneId);' in profile_store
assert "public static synchronized boolean clearGlobalField" in profile_store
assert "if (settings.localeTag != null) out.put" in profile_store, \
    "Partial Global profile saves must preserve unspecified sibling fields"

print("PASS: Global metadata/location persistence remains safe; independent Global Locale/Time Zone defaults use validated async field-level save/reset and preserve clone overrides.")


# Global Locale and Time Zone fields share the page's theme-aware input treatment.
field_builder_start = source.index("private View buildGlobalProfileField(boolean locale)")
field_builder_end = source.index("private void setGlobalProfileControlsEnabled", field_builder_start)
global_field_builder = source[field_builder_start:field_builder_end]
assert global_field_builder.count("styleEnvironmentInput(input);") == 1, \
    "Locale and Time Zone must share one input-style call site in their common builder"
assert "buildGlobalProfileField(true)" in source
assert "buildGlobalProfileField(false)" in source
assert global_field_builder.index("input.setHint(locale ?") < global_field_builder.index("styleEnvironmentInput(input);")
assert global_field_builder.index("styleEnvironmentInput(input);") < global_field_builder.index("card.addView(input);")
assert "private void styleEnvironmentInput(EditText input)" in source
assert "UiPalette.textPrimary(this)" in source[source.index("private void styleEnvironmentInput(EditText input)"):source.index("private LinearLayout.LayoutParams environmentInputParams")]
assert "UiPalette.surfaceSecondary(this)" in source[source.index("private void styleEnvironmentInput(EditText input)"):source.index("private LinearLayout.LayoutParams environmentInputParams")]
assert "globalLocaleEt = input;" in global_field_builder
assert "globalTimeZoneEt = input;" in global_field_builder
assert "saveGlobalLocaleButton = save;" in global_field_builder
assert "resetGlobalLocaleButton = reset;" in global_field_builder
assert "saveGlobalTimeZoneButton = save;" in global_field_builder
assert "resetGlobalTimeZoneButton = reset;" in global_field_builder


# Global Environment inputs share the explicit 48dp touch/readability baseline.
input_style_start = source.index("private void styleEnvironmentInput(EditText input)")
input_style_end = source.index("private LinearLayout.LayoutParams environmentInputParams", input_style_start)
input_style = source[input_style_start:input_style_end]
assert input_style.count("input.setMinHeight(dp(48));") == 1, \
    "All Global Environment inputs must receive one explicit 48dp minimum height"
assert "input.setTextColor(UiPalette.textPrimary(this));" in input_style
assert "input.setHintTextColor(UiPalette.muted(this));" in input_style
assert "input.setTextSize(14f);" in input_style
assert "input.setPadding(dp(14), dp(10), dp(14), dp(10));" in input_style
assert "UiPalette.surfaceSecondary(this)" in input_style
assert source.count("styleEnvironmentInput(brandEt);") == 1
assert source.count("styleEnvironmentInput(modelEt);") == 1
assert source.count("styleEnvironmentInput(countryEt);") == 1
assert source.count("styleEnvironmentInput(simOpEt);") == 1
assert source.count("styleEnvironmentInput(input);") == 1
