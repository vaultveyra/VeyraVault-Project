from pathlib import Path

source = Path("app/src/main/java/com/veyravault/space/ui/SetLocationActivity.java").read_text(encoding="utf-8")
assert "import android.widget.ScrollView;" in source
assert "AsyncCloneRepository.getInstance(getApplicationContext())" in source
assert "repository.saveCloneProfileFields(cloneEntry.packageName, cloneEntry.userId, fields" in source
assert "LocationProfileCatalog.resolveCoordinates" in source
assert "LocationProfileCatalog.all()" in source
assert "selectedLocationFields" in source
assert "repository.clearCloneLocationOverrides(cloneEntry.packageName, cloneEntry.userId" in source
assert "repository.loadCloneProfile(cloneEntry.packageName, cloneEntry.userId" in source
assert "repository.loadGlobalProfile" in source
assert "ProfileResolver.resolve(" in source
assert "effective.locationEnabledSource" in source
assert "effective.latitudeSource" in source and "effective.longitudeSource" in source
assert "CloneStore.upsertClone" not in source
assert "upsertClone(cloneEntry" not in source
assert "cloneEntry.mockGpsEnabled =" not in source
assert "cloneEntry.latitude =" not in source
assert "cloneEntry.longitude =" not in source
assert "A valid target clone is required." in source
assert "Clone not found or stored data is unreadable." in source
assert "locationPointSelected" in source
assert "saveButton.setEnabled(locationPointSelected)" in source
assert "No effective coordinates configured" in source
assert "hookRepository.syncCloneLocationHook(cloneEntry.packageName, cloneEntry.userId" in source
assert "Engine result verified:" in source
assert "Profile saved, but engine application was not verified:" in source

save_start = source.index("repository.saveCloneProfileFields(")
save_success = source.index("if (!result.isSuccess() || !Boolean.TRUE.equals(result.getValue()))", save_start)
save_hook = source.index("syncSavedCloneLocation();", save_success)
assert save_start < save_success < save_hook

reset_start = source.index("repository.clearCloneLocationOverrides(")
reset_success = source.index("if (!result.isSuccess())", reset_start)
reset_hook = source.index("syncSavedCloneLocation();", reset_success)
assert reset_start < reset_success < reset_hook

store = Path("app/src/main/java/com/veyravault/space/core/ProfileStore.java").read_text(encoding="utf-8")
assert "clearCloneLocationOverrides(" in store
assert "KEY_LEGACY_LOCATION_CLEARED" in store
assert "legacyLocationCleared" in store
assert "KEY_LEGACY_LOCATION_CLEARED" in store[store.index("migrateLegacyLocationSettings"):]

repository = Path("app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java").read_text(encoding="utf-8")
assert "clearCloneLocationOverrides(" in repository
assert "saveCloneProfileFields(" in repository
assert "ProfileDocumentStore.saveCloneFields" in repository
assert "Typed Clone profile was saved, but its legacy runtime mirror failed" in repository


# The map and control panel must remain reachable in short, resized and large-font windows.
assert "LinearLayout locationContent = new LinearLayout(this);" in source
assert "locationContent.addView(mapFrame, mapParams);" in source
assert "ScrollView controlsScroll = new ScrollView(this);" in source
assert "controlsScroll.setFillViewport(false);" in source
assert "controlsScroll.setVerticalScrollBarEnabled(true);" in source
assert "controlsScroll.addView(bottomCard, new ScrollView.LayoutParams(" in source
assert "locationContent.addView(controlsScroll, new LinearLayout.LayoutParams(" in source
assert "locationContent.addOnLayoutChangeListener(" in source
assert "int usableWidth = right - left" in source
assert "int oldUsableWidth = oldRight - oldLeft" in source
assert "usableWidth > 0 && usableWidth != oldUsableWidth" in source
assert "applyResponsiveLocationContentLayout(" in source
responsive_start = source.index("private void applyResponsiveLocationContentLayout(")
responsive_end = source.index("private android.graphics.drawable.GradientDrawable locationSurface()", responsive_start)
responsive = source[responsive_start:responsive_end]
for marker in (
    "getResources().getConfiguration().fontScale >= 1.25f",
    "dp(largeFont ? 760 : 600)",
    "content.removeView(mapFrame)",
    "content.removeView(controlsScroll)",
    "content.setOrientation(targetOrientation)",
    "content.addView(mapFrame, mapParams)",
    "content.addView(controlsScroll,",
    "0, ViewGroup.LayoutParams.MATCH_PARENT, 1.25f",
    "ViewGroup.LayoutParams.MATCH_PARENT, 0, 1.10f",
    "mapFrame.setMinimumHeight(dp(150))",
):
    assert marker in responsive, f"Location responsive layout contract missing: {marker}"
assert "controlsScroll.addView(mapView)" not in source, "Map must remain outside the controls ScrollView."
assert "mapFrame.addView(mapView);" in source, "MapView must remain inside its map frame."
assert "targetTv.setText(cloneDisplayName +" in source
assert '" (Space "' in source
assert 'cloneEntry.getSpaceNumber() + ")");' in source
display_name_start = source.index("String cloneDisplayName =")
display_name_end = source.index("String cloneHeaderContext =", display_name_start)
display_name = source[display_name_start:display_name_end]
assert "cloneEntry.displayName == null" in display_name
assert "cloneEntry.displayName.trim().isEmpty()" in display_name
assert "? cloneEntry.packageName : cloneEntry.displayName.trim();" in display_name

header_context_start = source.index("String cloneHeaderContext =")
header_context_end = source.index("View detailHeader =", header_context_start)
header_context = source[header_context_start:header_context_end]
assert "cloneDisplayName +" in header_context
assert "cloneEntry.packageName" in header_context
assert "cloneEntry.getSpaceNumber()" in header_context
assert "createVeyraDetailHeader(" in source[header_context_end:header_context_end + 300]

assert "targetTv.setText(cloneDisplayName + \\" (Space \\" + cloneEntry.getSpaceNumber() + \\")\\");" in source

print("PASS: Clone location UI uses isolated profile persistence, field-source resolution, and explicit reset-to-Global tombstone.")


# The location picker must start from the canonical New York safe-default catalog
# entry, then let the effective Clone -> Global -> Safe Default resolver replace it.
initial_city_call = source.index("LocationProfileCatalog.CityProfile initialMapCity = initialMapCity();")
map_creation = source.index("mapView = new MapView(this);")
assert initial_city_call < map_creation, (
    "The New York catalog point must be selected before the first map center/marker is created."
)
assert "selectedLat = initialMapCity.latitude;" in source
assert "selectedLng = initialMapCity.longitude;" in source
initial_city_method = source.split("static LocationProfileCatalog.CityProfile initialMapCity()", 1)[1].split(
    "private void loadLocationProfiles()", 1
)[0]
assert 'LocationProfileCatalog.findById("new-york")' in initial_city_method
assert "35.6892" not in source and "51.3890" not in source, (
    "The picker must not initialize its map from the former Tehran hard-coded point."
)
assert "ProfileResolver.resolve(" in source[source.index("private void applyLoadedProfilesIfReady()"):]
assert "ProfileRuntimeApplier.systemFallback()" in source[source.index("private void applyLoadedProfilesIfReady()"):]
assert "saveButton.setEnabled(false);" in source
assert "saveButton.setEnabled(true);" not in source[source.index("private void loadLocationProfiles()"):source.index("private void applyLoadedProfilesIfReady()")], (
    "Loading profile values must not enable saving without explicit point selection."
)
