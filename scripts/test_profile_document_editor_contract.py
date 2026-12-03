from pathlib import Path
import re

root = Path("app/src/main")
editor = (root / "java/com/veyravault/space/ui/ProfileDocumentEditorActivity.java").read_text(encoding="utf-8")
clone_entry = (root / "java/com/veyravault/space/ui/CloneEnvironmentProfileActivity.java").read_text(encoding="utf-8")
settings = (root / "java/com/veyravault/space/ui/SettingsHubActivity.java").read_text(encoding="utf-8")
spaces = (root / "java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
manifest = (root / "AndroidManifest.xml").read_text(encoding="utf-8")
repository = (root / "java/com/veyravault/space/core/AsyncCloneRepository.java").read_text(encoding="utf-8")
lazy_test = Path("app/src/androidTest/java/com/veyravault/space/ui/ProfileDocumentEditorLazyMaterializationInstrumentationTest.java").read_text(encoding="utf-8")
registry = (root / "java/com/veyravault/space/core/ProfileFieldRegistry.java").read_text(encoding="utf-8")

assert "ProfileFieldRegistry.all()" in editor
# Every async callback from the current Profile Editor load must ignore stale generations.
load_documents = editor.split("private void loadDocuments()", 1)[1].split(
    "private void finishLoadIfReady()", 1
)[0]
registry_load_callback = load_documents.split("repository.loadClones(result ->", 1)[1].split(
    "repository.loadCloneProfileDocument(", 1
)[0]
clone_document_callback = load_documents.split("repository.loadCloneProfileDocument(", 1)[1].split(
    "repository.loadCloneRuntimeStatus(", 1
)[0]
runtime_status_callback = load_documents.split("repository.loadCloneRuntimeStatus(", 1)[1].split(
    "// Reconcile only this exact Clone", 1
)[0]
location_hook_callback = load_documents.split("syncCloneLocationHook(", 1)[1].split(
    "} else {", 1
)[0]
global_document_callback = load_documents.split("repository.loadGlobalProfileDocument(", 1)[1]
for callback_name, callback_source in (
    ("Clone registry", registry_load_callback),
    ("Clone document", clone_document_callback),
    ("Clone runtime status", runtime_status_callback),
    ("Engine location hook", location_hook_callback),
    ("Global document", global_document_callback),
):
    assert "generation != loadGeneration" in callback_source, (
        f"{callback_name} callback must ignore results from stale editor load generations."
    )
assert load_documents.count("generation != loadGeneration") == 5, (
    "All five asynchronous Profile Editor load callbacks must be generation-guarded exactly once."
)

# Global location edits must reconcile Engine location hooks only after persistence succeeds.
global_location_reset = editor.split("private Button locationResetButton()", 1)[1].split(
    "private void saveLocationFields", 1
)[0]
global_location_save = editor.split("private void saveLocationFields(Map<String, ?> fields, View actionView)", 1)[1].split(
    "private boolean isLocationIdentityField", 1
)[0]
default_mutation = editor.split("private void performMutation(View card, Mutation mutation)", 1)[1].split(
    "private void performMutation(View card, Mutation mutation, boolean reconcileGlobalLocationHooks)", 1
)[0]
global_mutation = editor.split(
    "private void performMutation(View card, Mutation mutation, boolean reconcileGlobalLocationHooks)", 1
)[1].split("private void showGlobalLocationHookSyncResult", 1)[0]
global_hook_result = editor.split("private void showGlobalLocationHookSyncResult", 1)[1].split(
    "private void setCardEnabled", 1
)[0]
assert "resetGlobalLocationProfileToSafeDefaults(callback)" in global_location_reset
assert "}, true));" in global_location_reset, (
    "Complete Global location reset must explicitly request post-commit all-Clone Hook reconciliation."
)
assert "saveGlobalProfileFields(fields, callback)" in global_location_save
assert "}, true);" in global_location_save, (
    "Global curated-location/coordinate saves must explicitly request post-commit Hook reconciliation."
)
assert "performMutation(card, mutation, false)" in default_mutation, (
    "Metadata-only mutations must keep the no-global-Hook-sync default."
)
assert "if (!cloneMode && reconcileGlobalLocationHooks)" in global_mutation, (
    "All-Clone Hook synchronization is allowed only for explicitly flagged Global location changes."
)
assert global_mutation.index("mutation.run(result ->") < global_mutation.index(
    "if (!result.isSuccess() || !Boolean.TRUE.equals(result.getValue()))"
) < global_mutation.index("syncAllCloneLocationHooks("), (
    "Global Engine Hook reconciliation must start only after the persistence callback succeeds."
)
assert global_mutation.count("syncAllCloneLocationHooks(") == 1
assert "showGlobalLocationHookSyncResult(summary, error)" in global_mutation
global_sync_callback = global_mutation.split("syncAllCloneLocationHooks(", 1)[1].split("});", 1)[0]
assert global_sync_callback.index("showGlobalLocationHookSyncResult(summary, error)") < global_sync_callback.index(
    "showLoading();"
) < global_sync_callback.index("loadDocuments();"), (
    "Refresh the editor after the truthful Hook sync outcome is presented."
)
assert "if (error != null || summary == null)" in global_hook_result
assert "summary.registryReadable" in global_hook_result
assert "summary.unsupported > 0 || summary.failed > 0" in global_hook_result
assert "summary.applied" in global_hook_result and "summary.disabled" in global_hook_result
assert editor.count("syncAllCloneLocationHooks(") == 1, (
    "The full Profile Editor must keep one explicit, gated all-Clone Hook reconciliation path."
)
lazy_builder = editor.split("private void buildEditor()", 1)[1].split(
    "private void prepareFieldPresentationIndex", 1
)[0]
lazy_materializer = editor.split("private void materializeCategory", 1)[1].split(
    "private void scheduleCategoryRenderBatch", 1
)[0]
lazy_search = editor.split("private void filterFields", 1)[1].split(
    "private void updateSearchCount", 1
)[0]
lazy_lifecycle = editor.split("private void attachViewportListeners", 1)[1].split(
    "private void updateCategoryHeader", 1
)[0]
assert "prepareFieldPresentationIndex(resolved, displayStatuses)" in lazy_builder
assert "addSearchControls(fieldIndex.size())" in lazy_builder
assert "fieldsByCategory.entrySet()" in lazy_builder
assert "categoryExpanded.put(categoryKey, Boolean.TRUE)" in lazy_builder
assert "CATEGORY_HEADER_TAG_PREFIX + categoryKey" in lazy_builder
assert "CATEGORY_CONTENT_TAG_PREFIX + categoryKey" in lazy_builder
assert "buildFieldCard(" not in lazy_builder, "Initial buildEditor must not eagerly construct field-card Views."
assert "fieldIndex.put(field.key, presentation)" in editor
assert "fieldsByCategory.put(field.category, categoryFields)" in editor
assert "field.capability" in editor and "field.readbackMethod" in editor
assert "materializedCategories.contains(categoryKey)" in lazy_materializer
assert "materializingCategories.contains(categoryKey)" in lazy_materializer
assert "materializingCategories.add(categoryKey)" in lazy_materializer
assert "pendingCategoryRenders.add(categoryKey)" in lazy_materializer
assert "scheduleCategoryRenderBatch()" in lazy_materializer
assert "buildFieldCard(" not in lazy_materializer, "Category request must enqueue; it must not build all field cards synchronously."

# All profile cards are built through one fair, frame-paced queue with a global cap.
category_renderer = editor.split("private void renderPendingCategoryBatch()", 1)[1].split(
    "private void toggleCategory", 1
)[0]
assert "FIELD_CARDS_PER_BATCH = 4" in editor
assert "FIELD_RENDER_FRAME_DELAY_MS = 16L" in editor
assert "cardsBuilt < FIELD_CARDS_PER_BATCH" in category_renderer
assert "content.addView(card)" in category_renderer
assert "presentation.card = card" in category_renderer
assert "FIELD_VIEW_TAG_PREFIX + presentation.field.key" in category_renderer
assert "materializedCategories.add(categoryKey)" in category_renderer
assert "pendingCategoryRenders.add(categoryKey)" in category_renderer
assert "categoryRenderPositions.put(categoryKey, position)" in category_renderer
assert "categoryStillNeeded(categoryKey)" in category_renderer
assert "cancelCategoryMaterialization(categoryKey)" in category_renderer
assert "round-robin" in category_renderer.lower()
assert "postDelayed(categoryRenderBatch, FIELD_RENDER_FRAME_DELAY_MS)" in editor
assert "categoryRenderPositions.clear()" in editor
assert "pendingCategoryRenders.clear()" in editor
assert "removeCallbacks(categoryRenderBatch)" in editor
assert "presentation.searchableText.contains(normalized)" in lazy_search
assert "fieldIndex.values()" in lazy_search
assert "materializeCategory(categoryKey)" in lazy_search
assert "cancelCategoryMaterialization(categoryKey)" in lazy_search
assert "matchingCategories.contains(categoryKey)" in lazy_search
assert "buildFieldCard(" not in lazy_search, "Search must enqueue matches instead of synchronously materializing multiple categories."
assert "updateSearchCount(matchedCount, fieldIndex.size())" in lazy_search
assert "searchEmpty.setVisibility(searching && matchedCount == 0 ? View.VISIBLE : View.GONE)" in lazy_search
assert "viewportScrollListener = this::scheduleViewportMaterialization" in lazy_lifecycle
assert "viewportLayoutListener = this::scheduleViewportMaterialization" in lazy_lifecycle
assert "removeOnScrollChangedListener" in lazy_lifecycle
assert "removeOnGlobalLayoutListener" in lazy_lifecycle
assert "mainHandler.removeCallbacks(viewportMaterializationCheck)" in editor
assert "mainHandler.removeCallbacks(categoryRenderBatch)" in editor
reload_cleanup = editor.split("private void showLoading()", 1)[1].split(
    "private void buildEditor()", 1
)[0]
for marker in (
    "mainHandler.removeCallbacks(categoryRenderBatch)",
    "categoryRenderBatchPosted = false",
    "pendingCategoryRenders.clear()",
    "materializingCategories.clear()",
    "categoryRenderPositions.clear()",
    "materializedCategories.clear()",
):
    assert marker in reload_cleanup, f"Profile reload must cancel stale field-card rendering: {marker}"
assert "protected void onDestroy()" in editor
assert "searchableCards" not in editor
assert "private final Map<View, String> searchableText" not in editor
assert "searchableCategories" not in editor
attach_order = editor.split("editorScrollView = scroll", 1)[1].split("private void prepareFieldPresentationIndex", 1)[0]
assert attach_order.index("setContentView(page)") < attach_order.index("attachViewportListeners()"), (
    "Viewport listeners must attach after the ScrollView is nested in the page and connected to the Window."
)
assert "page.addView(scroll," in attach_order and "page.addView(createEditorBottomNavigation())" in attach_order
isolation_panel = editor.split("private View buildIsolationBoundaryPanel()", 1)[1].split(
    "private void addIsolationBoundaryText", 1
)[0]
assert "root.addView(buildIsolationBoundaryPanel());" in editor
build_editor = editor.split("private void buildEditor()", 1)[1].split(
    "private View buildIsolationBoundaryPanel()", 1
)[0]
panel_insert = "root.addView(buildIsolationBoundaryPanel());"
assert build_editor.count(panel_insert) == 1, "Isolation panel must be attached exactly once by the shared editor builder."
assert build_editor.index(panel_insert) < build_editor.index("if (cloneMode) {"), (
    "Isolation panel insertion must not be inside the Clone-only UI branch."
)
assert "Isolation Boundary / Runtime Capability Status" in isolation_panel
assert "مرز ایزوله‌سازی / وضعیت واقعی قابلیت‌ها" in isolation_panel
assert "PARTIAL / NOT FULLY VERIFIED" in isolation_panel
assert "PARTIAL / NOT FULLY VERIFIED" in isolation_panel
assert "ProfileFieldRegistry.all()" in isolation_panel
assert "field.capability.ordinal()" in isolation_panel
assert "PROCESS_SCOPED" not in isolation_panel or "processScoped" in isolation_panel
assert "ENGINE_SCOPED" not in isolation_panel or "engineScoped" in isolation_panel
assert "networkRequired" in isolation_panel and "observedOnly" in isolation_panel
assert "platformRestricted" in isolation_panel and "serviceOwned" in isolation_panel
assert "profile value" in isolation_panel.lower() or "Safe Default is only the final profile value" in isolation_panel
assert "does not block every Android API" in isolation_panel
assert "real GPS, public IP, VPN route, DNS" in isolation_panel
assert "packageName, virtualUserId" in isolation_panel
assert "numeric virtualUserId" in isolation_panel
assert "full account/token isolation is NOT VERIFIED" in isolation_panel
assert "محدودیت مهم حساب‌ها و Tokenها" in isolation_panel
assert "رمز عبور و Token" in isolation_panel
assert "host-derived or fixed values" in isolation_panel
assert "Hardware identifiers" in isolation_panel
assert "Protected" not in isolation_panel
assert "FULLY PROTECTED" not in isolation_panel
assert "addEditorHeader();" in editor
assert "VeyraVault Global App Settings" in editor and "App-specific Clone Settings" in editor
assert "createEditorBottomNavigation()" in editor
assert "page.addView(createEditorBottomNavigation())" in editor
assert "metricCard(saved" in editor and "metricCard(configurable" in editor
assert "metricCard(review" in editor
assert "current.contains(field.key)" in editor, "Saved count must include explicit stored values as well as state markers."
assert "editorSurface(UiPalette.accentSurface(this))" in editor
assert "addSearchControls(fieldIndex.size())" in editor
assert "filterFields(s == null ? \"\" : s.toString())" in editor
assert "fieldIndex.put(field.key, presentation)" in editor
assert "presentation.searchableText" in editor
assert "categoryHeaders.put(categoryKey, category)" in editor
assert "categoryContents.put(categoryKey, section)" in editor
assert "categoryExpanded.put(categoryKey, Boolean.TRUE)" in editor
assert "updateCategoryHeader(categoryKey)" in editor
assert "category.setOnClickListener(v -> toggleCategory(categoryKey))" in editor
assert "content.setVisibility(hasMatches && expanded ? View.VISIBLE : View.GONE)" in editor or "section.setVisibility(hasMatches && expanded ? View.VISIBLE : View.GONE)" in editor
assert "new AlertDialog.Builder(this)" in editor
assert "showFieldHelp(field, effective, displayStatus)" in editor
assert 'details.append(fa ? "روش بازخوانی: " : "Readback method: ")' in editor
assert "field.note" in editor
assert "field.editable" in editor
assert 'fa ? "شماره فضا: " : "Space: "' in editor
assert "cloneDisplayName = entry.displayName" in editor
assert "cloneSpaceNumber = entry.getSpaceNumber()" in editor
assert "cloneSpaceNumber > 0" in editor
assert "userId + 1" not in editor
assert "تنظیمات اصلی VeyraVault" in editor
assert "App-specific Clone Settings" in editor
assert "No fields match this search and category. Clear the query or select All." in editor
assert "فیلدی با این عبارت و فیلتر انتخاب‌شده پیدا نشد. عبارت را پاک کنید یا «همه» را انتخاب کنید." in editor
assert "Search status: no profile fields match the entered query" in editor
assert "نمایش " in editor
assert 'case STORED_ONLY: return "فقط ذخیره‌شده"' in editor
assert "String statusText = displayStatus(status);" in editor
assert "card.addView(buildFieldStatusChip(field, displayStatus));" in editor, "Field rows must render the localized runtime-application status."
assert "field.category" in editor
assert "field.label" in editor
assert "field.validationRule" in editor
assert "field.capability" in editor
assert "field.unsupportedReason" in editor
assert "field.adapterId" in editor
assert "field.apiSupport" in editor
assert "field.privacyClass" in editor
assert "field.readbackMethod" in editor
assert "displayPrivacyClass(field.privacyClass)" in editor
assert "displayReadbackMethod(field.readbackMethod)" in editor
assert "displayApiSupport(field.apiSupport)" in editor
assert "displayAdapter(field.adapterId)" in editor
label_method = editor.split("private String displayFieldLabel", 1)[1].split("private String displayCapability", 1)[0]
registry_keys = re.findall(r'add\(fields,\s*"([^"]+)"', registry)
localized_keys = re.findall(r'case "([^"]+)":', label_method)
assert len(registry_keys) == 105
assert "locationResolution" in registry_keys
assert set(registry_keys) == set(localized_keys), "Every canonical profile field must have a Persian label"
assert "displayFieldLabel(field)" in editor
assert "case \"localeTag\": return \"زبان برنامه\"" in editor
assert "case \"tlsNetworkStackProfile\": return \"پروفایل پشته شبکه TLS\"" in editor
assert "displayCapability(field.capability)" in editor
assert "displaySource(effective.source)" in editor
assert 'details.append(fa ? "وضعیت: " : "Status: ").append(displayStatus(status)).append("\\n");' in editor
assert "displayValidation(field)" in editor
assert "displayPrivacyClass(field.privacyClass)" in editor
assert "displayReadbackMethod(field.readbackMethod)" in editor
assert "displayUnsupportedReason(field)" in editor
assert "displayFieldState(state)" in editor
assert "Adapter:" in editor
assert "API support:" in editor
assert "Privacy class:" in editor
assert "Readback method:" in editor
assert "if (!field.editable || isLocationIdentityField(field.key))" in editor
assert "ProfileDocumentResolver.resolveAll(cloneDocument, globalDocument)" in editor
assert "effective.source" in editor
assert "Object editorValue = storedValue != null ? storedValue : effective.value;" in editor
assert "check.setChecked(Boolean.TRUE.equals(editorValue));" in editor
assert 'edit.setText(editorValue == null ? "" : String.valueOf(editorValue));' in editor
assert "The value below previews the current effective profile." in editor
assert "فقط با زدن" in editor
assert "displayStatuses.get(field.key)" in editor
assert "repository.loadGlobalProfileDocument" in editor
assert "repository.loadCloneProfileDocument" in editor
assert "repository.loadCloneRuntimeStatus" in editor
assert "runtimeStatus.current" in editor
assert "Last verified readback:" in editor
assert "not proof that the process is still alive" in editor
assert "repository.saveGlobalProfileField" in editor
assert "repository.saveCloneProfileField" in editor
assert "repository.clearGlobalProfileDocumentField" in editor
assert "repository.clearCloneProfileDocumentField" in editor
assert "repository.setCloneProfileFieldSafeDefault" in editor
assert "if (isCoordinateCriticalField(field.key))" in editor
assert "Location fields are managed as one tuple" in editor
assert "validLocationConfiguration" not in editor
assert "ProfileFieldRegistry.isValidValue(field, value)" in editor
assert "locationPresetButton()" in editor
assert "locationResetButton()" in editor
assert "LocationProfileCatalog.resolveCoordinates" in editor
assert "repository.saveGlobalProfileFields" in editor
assert "repository.saveCloneProfileFields" in editor
assert "repository.clearCloneLocationOverrides" in editor
assert "repository.resetGlobalLocationProfileToSafeDefaults" in editor
assert "ProfileDocumentStore" not in editor
assert "ProfileStore" not in editor
assert "ProfileDocumentEditorActivity.class" in settings
assert "Advanced Location & Legacy Controls" in settings
assert "Advanced Location & Legacy Controls" in settings
assert "Clone Settings" in settings
assert "CloneEnvironmentProfileActivity.class" not in settings, "Clone profile entry must route through the validated Spaces selection flow."
global_legacy = (root / "java/com/veyravault/space/ui/GlobalEnvironmentActivity.java").read_text(encoding="utf-8")
assert "Advanced Location & Legacy Metadata" in global_legacy
assert "use Complete Environment Profile for the full Global field registry" in global_legacy
assert "ProfileDocumentEditorActivity.class" in spaces
assert "repository.loadGlobalProfileDocument" in spaces
assert "ProfileDocumentResolver.resolveAll" in spaces
assert "ProfileDocumentEditorActivity.class" in clone_entry
assert 'android:name=".ui.ProfileDocumentEditorActivity" android:exported="false"' in manifest
assert "setCloneProfileFieldSafeDefault" in repository
assert "clearCloneOverrideField" in repository
assert "clearGlobalField" in repository

for field in ("altitude", "ipv6LeakStatus", "cameraPolicy", "webViewLocalStorageIsolation"):
    assert f'"{field}"' in registry

assert "globalEditorBuildsCategoriesOnDemandAndEventuallyRendersAll105Fields" in lazy_test
assert "@Test(timeout = 150000L)" in lazy_test
assert "Initial screen must not eagerly build all 105 field cards" in lazy_test
assert "Every registry category header must exist immediately" in lazy_test
assert "Searching an unbuilt field must materialize its canonical card" in lazy_test
assert "No-match query must report zero results" in lazy_test
assert "Clearing search must restore all category headers" in lazy_test
assert "Collapse/re-expand must not add duplicate field cards" in lazy_test
assert "Scrolling through the complete editor must materialize all 105 fields" in lazy_test
assert "canonical registry order within each category" in lazy_test
assert "first-appearance order" in lazy_test
assert "waitForIdleSync" not in lazy_test and "runOnMainSync" not in lazy_test
assert "saveGlobalProfile" not in lazy_test and "saveCloneProfile" not in lazy_test
assert "saveLocationFields" not in lazy_test and "setCloneSafeDefault" not in lazy_test
assert "performClick()" in lazy_test and "scroll.scrollBy(0, step)" in lazy_test
assert "scrollUntilFirstCategoryMaterialized(activity)" in lazy_test
assert "Zero" in lazy_test and "prefetch window." in lazy_test
assert "ProfileFieldRegistry.all()" in lazy_test
assert "veyra.profile.field:" in lazy_test and "veyra.profile.category:" in lazy_test


# Persian field-help explanations are exhaustive against the live canonical registry.
note_method = editor.split("private String displayFieldNote", 1)[1].split(
    "private String displayFieldLabel", 1
)[0]
canonical_notes = set(re.findall(
    r'add\(fields,\s*"[^"]+",\s*ValueType\.\w+,\s*Capability\.\w+,\s*[^,]+,\s*"[^"]*",\s*"([^"]*)"\);',
    registry,
))
canonical_notes = {note for note in canonical_notes if note}
localized_notes = set(re.findall(r'case "([^"]+)":\s*return "', note_method))
assert len(canonical_notes) >= 80, (
    f"Expected the full current set of unique field-note explanations, found {len(canonical_notes)}"
)
assert canonical_notes == localized_notes, (
    "Every distinct canonical ProfileFieldRegistry note must have exactly one explicit Persian mapping; "
    f"missing={sorted(canonical_notes - localized_notes)!r}, "
    f"stale={sorted(localized_notes - canonical_notes)!r}"
)
assert "if (!fa) return field.note;" in note_method, (
    "English Help must retain the exact canonical field.note explanation."
)
assert "توضیح فارسی این فیلد هنوز" in note_method, (
    "Unknown future notes must fail visibly rather than silently leaking English into Persian UI."
)
search_index = editor.split("private void prepareFieldPresentationIndex", 1)[1].split(
    "private void materializeCategory", 1
)[0]
help_dialog = editor.split("private void showFieldHelp", 1)[1].split(
    "private void addSearchControls", 1
)[0]
assert "displayFieldNote(field)" in search_index and "field.note" not in search_index, (
    "Persian search must index the localized field explanation."
)
assert "displayFieldNote(field)" in help_dialog and ".append(field.note)" not in help_dialog, (
    "The Help dialog must display the localized field explanation."
)

# The Clone header must use a validated composite identity and CloneStore's canonical Space helper.
assert "packageName.equals(entry.packageName) && userId == entry.userId" in editor
assert "cloneSpaceNumber = entry.getSpaceNumber();" in editor
identity_block = editor.split("TextView identity = new TextView(this);", 1)[1]
identity_add = re.search(r"root\.addView\(identity(?:\s*,\s*[^;]+)?\);", identity_block)
assert identity_add, "The Clone identity card must be attached to the editor root."
identity_header = identity_block[:identity_add.start()]
assert "cloneDisplayName" in identity_header and "cloneSpaceNumber" in identity_header
assert "packageName" in identity_header
assert "userId + 1" not in editor, "Do not duplicate canonical Space-number arithmetic in the editor."

editor_header = editor.split("private void addEditorHeader()", 1)[1].split(
    "private android.graphics.drawable.GradientDrawable editorSurface", 1
)[0]
assert "R.drawable.bg_settings_wave" in editor_header
assert "R.drawable.ic_veyra_shield_mark" in editor_header
assert '"GLOBAL APP SETTINGS"' in editor_header
assert '"CLONE-SPECIFIC SETTINGS"' in editor_header
assert "cloneDisplayName" in editor_header and "packageName" in editor_header
assert "cloneSpaceNumber" in editor_header
assert "addEditorHeader();" in editor.split("private void buildEditor()", 1)[1].split(
    "private void prepareFieldPresentationIndex", 1
)[0]
assert re.search(r"root\.addView\(explanation(?:\s*,\s*[^;]+)?\);", editor), (
    "The fallback explanation card must be attached to the editor root."
)
assert "buildFieldCard(" not in editor.split("private void buildEditor()", 1)[1].split(
    "private void prepareFieldPresentationIndex", 1
)[0], "Branding must not regress lazy 105-field materialization."


base_ui = (root / "java/com/veyravault/space/ui/BaseActivity.java").read_text(encoding="utf-8")
assert 'createVeyraBottomNavigation(fa, "settings")' in editor
assert "private View createEditorBottomNavigation()" in editor
for target in ("DashboardActivity.class", "MainActivity.class", "AddAppActivity.class",
               "VpnStatusActivity.class", "SettingsHubActivity.class"):
    assert target in base_ui, f"Missing common destination in BaseActivity: {target}"
assert "addVeyraNavItem(nav" in base_ui
assert "setContentDescription(label" in base_ui
assert "glyph.setText(glyphText)" not in editor
assert "populateResponsiveHeaderActions(headerActions, fa);" in editor
shared_header = base_ui.split("protected void populateResponsiveHeaderActions", 1)[1].split(
    "protected View createVeyraDetailHeader", 1
)[0]
assert "createLanguageAction(fa)" in shared_header
assert "createQuickLockControl(fa)" in shared_header
assert "headerActions.addView(createLanguageAction" not in editor
assert "headerActions.addView(createQuickLockControl" not in editor
assert 'categoryIconResource(categoryKey)' in editor
assert 'categoryIconResource(field.category)' in editor
assert 'setCompoundDrawablesRelative(' in editor
assert 'ic_vv_nav_chevron_down' in editor and 'ic_vv_nav_chevron_right' in editor
assert '🌐' not in editor and '📍' not in editor and '📱' not in editor and '🔒' not in editor
assert '((TextView) view).setText((expanded ?' not in editor


vector_root = Path("app/src/main/res/drawable")
for icon in (
    "ic_vv_settings_global.xml", "ic_vv_settings_location.xml",
    "ic_vv_settings_launcher.xml", "ic_vv_category_network.xml",
    "ic_vv_category_identity.xml", "ic_vv_category_browser.xml",
    "ic_vv_category_privacy.xml", "ic_vv_settings_security.xml",
    "ic_vv_nav_dashboard.xml", "ic_vv_nav_spaces.xml", "ic_vv_nav_add.xml",
    "ic_vv_nav_vpn.xml", "ic_vv_nav_settings.xml",
    "ic_vv_nav_chevron_down.xml", "ic_vv_nav_chevron_right.xml",
):
    xml = (vector_root / icon).read_text(encoding="utf-8")
    assert "<vector " in xml and 'android:width="24dp"' in xml and "android:pathData=" in xml, (
        f"Invalid or incomplete Profile Editor VectorDrawable: {icon}"
    )


# Configured, resolved and observed-result evidence are separate presentation layers.
assert 'fa ? "مقدار حل‌شده: " : "Resolved: "' in editor
assert "configuredLayerSummary(field, current, storedValue, state)" in editor
assert "observedRuntimeResultSummary(field.key)" in editor
observed_method = editor.split("private String observedRuntimeResultSummary", 1)[1].split(
    "private TextView runtimeStatusSummary()", 1
)[0]
assert "runtimeStatusUnavailable" in observed_method
assert "runtimeStatus == null || !runtimeStatus.exists" in observed_method
assert "!runtimeStatus.current" in observed_method
assert "runtimeStatus.statuses.get(fieldKey)" in observed_method
assert "NOT_TESTED" in observed_method
assert "STALE / NOT_TESTED" in observed_method
assert "UNAVAILABLE" in observed_method
assert "runtimeStatus.updatedAt" in observed_method
assert "runtimeStatus.processName" in observed_method
assert "Historical:" in observed_method
assert "سابقه تاریخی" in observed_method
assert "raw observed values are not stored" in observed_method
assert "مقدار خام مشاهده‌شده ذخیره نشده است" in observed_method
observed_render = editor.split("if (cloneMode && field.capability == ProfileFieldRegistry.Capability.PROCESS_SCOPED)", 1)[1].split(
    "if (state != null)", 1
)[0]
assert "observedRuntimeResultSummary(field.key)" in observed_render
assert "runtimeStatus.statuses.get(fieldKey)" in observed_method
assert "runtimeStatus.current" in observed_method
assert 'effectiveText.setText((fa ? "مقدار مؤثر: " : "Effective: ")' not in editor
assert 'effectiveText.setText((fa ? "مقدار حل‌شده: " : "Resolved: ")' in editor

print("PASS: Global and per-Clone editor is generated from the canonical registry.")
print("PASS: Effective source, capability, validation and status are displayed per field.")
print("PASS: Adapter mapping, API support, privacy class and readback method are visible for every registry-generated field.")
print("PASS: Clone editor displays only profile-fresh last-readback metadata and labels it as historical, not live-process proof.")
print("PASS: Restricted and observed-only fields are read-only; editable writes are validated and asynchronous.")
print("PASS: Reset-to-Global and explicit Clone Safe Default use field-scoped persistence.")
print("PASS: Settings and Clone profile entry points open the complete editor.")


# Exact Clone profile cleanup is ordered before CloneStore identity release.
legacy_profile_store = (root / "java/com/veyravault/space/core/ProfileStore.java").read_text(encoding="utf-8")
runtime_status_store = (root / "java/com/veyravault/space/core/ProfileRuntimeStatusStore.java").read_text(encoding="utf-8")
cleanup_resume = repository.split("public void resumeCloneCleanup(", 1)[1].split(
    "@Deprecated", 1
)[0]
compat_start = repository.index("@Deprecated", repository.index("public void resumeCloneCleanup("))
remove_clone_compat = repository[compat_start:repository.index("public void loadCollapsedSpaces", compat_start)]
assert "this(context, Engine::isCloneConfirmedAbsent)" in repository
assert "boolean engineAbsenceAcknowledged" in remove_clone_compat
assert "if (!engineAbsenceAcknowledged)" in remove_clone_compat
assert "resumeCloneCleanup(packageName, userId, callback)" in remove_clone_compat
assert "CloneStore.beginCloneCleanup(appContext, packageName, userId)" in cleanup_resume
assert "CloneStore.getCloneCleanup(appContext, packageName, userId)" in cleanup_resume
engine_proof = "engineAbsenceVerifier.isConfirmedAbsent(packageName, userId)"
assert "if (!" + engine_proof + ")" in cleanup_resume
assert "synchronized (CloneStore.class)" in cleanup_resume
assert cleanup_resume.index("synchronized (CloneStore.class)") < cleanup_resume.index(engine_proof)
assert cleanup_resume.index(engine_proof) < cleanup_resume.rindex("synchronized (CloneStore.class)")
assert "initialStage == CloneStore.CleanupStage.REGISTRY_RETIRED" in cleanup_resume
assert "initialStage == CloneStore.CleanupStage.COMPLETE" in cleanup_resume
assert cleanup_resume.index("ProfileDocumentStore.removeCloneDocument") < cleanup_resume.index(
    "ProfileStore.removeCloneOverride"
)
assert cleanup_resume.index("ProfileStore.removeCloneOverride") < cleanup_resume.index(
    "ProfileRuntimeStatusStore.remove"
)
assert cleanup_resume.index("ProfileRuntimeStatusStore.remove") < cleanup_resume.index(
    "CloneStore.finalizeCloneCleanup"
)
assert "removeCloneDocument" in (root / "java/com/veyravault/space/core/ProfileDocumentStore.java").read_text(encoding="utf-8")
document_store = (root / "java/com/veyravault/space/core/ProfileDocumentStore.java").read_text(encoding="utf-8")
remove_clone_document = document_store.split("public static synchronized boolean removeCloneDocument(", 1)[1].split(
    "private static boolean commitProfile", 1
)[0]
assert "isCompatibleRoot" not in document_store, "ProfileDocumentStore must not reference an undefined root validator."
assert "readRoot(context)" in remove_clone_document
assert "parseDocument((JSONObject) raw, true)" in remove_clone_document
document_root_reader = document_store.split("private static JSONObject readRoot(", 1)[1].split(
    "private static JSONObject readProfileObject", 1
)[0]
assert "schemaVersion instanceof Number" in document_root_reader
assert "revision instanceof Number" in document_root_reader
assert "updatedAt instanceof Number" in document_root_reader
assert "clones instanceof JSONObject" in document_root_reader
assert "removeCloneOverride" in legacy_profile_store
assert "remove(Context context, String packageName, int userId)" in runtime_status_store
single_uninstall = spaces.split("private void confirmUninstallClone", 1)[1].split(
    "private void confirmBatchUninstall", 1
)[0]
batch_uninstall = spaces.split("private void runBatchUninstall", 1)[1].split(
    "private void confirmClearCloneData", 1
)[0]
request_uninstall = spaces.split("private CloneUninstallDispatch requestExactCloneUninstall(", 1)[1].split(
    "private String formatCloneTargetIdentity", 1
)[0]
assert "requestExactCloneUninstall(item)" in single_uninstall
assert "repository.resumeCloneCleanup(item.packageName, item.userId, result ->" in single_uninstall
assert single_uninstall.index("requestExactCloneUninstall(item)") < single_uninstall.index(
    "repository.resumeCloneCleanup(item.packageName, item.userId, result ->"
)
assert "requestExactCloneUninstall(entry)" in batch_uninstall
assert "repository.resumeCloneCleanup(entry.packageName, entry.userId, result ->" in batch_uninstall
assert batch_uninstall.index("requestExactCloneUninstall(entry)") < batch_uninstall.index(
    "repository.resumeCloneCleanup(entry.packageName, entry.userId, result ->"
)
assert "CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)" in request_uninstall
assert "Engine.getCloneInstallState(item.packageName, item.userId)" in request_uninstall
assert "if (state == Engine.CloneInstallState.UNKNOWN)" in request_uninstall
assert "if (state == Engine.CloneInstallState.ABSENT)" in request_uninstall
assert "Engine.uninstallClone(item.packageName, item.userId)" in request_uninstall
assert "Engine.isCloneConfirmedAbsent" not in request_uninstall

# The partial-cleanup retry test proves that the registry identity is retained
# until typed, legacy, and readback cleanup all succeed on a later attempt.
retry_test = Path("app/src/androidTest/java/com/veyravault/space/core/AsyncCloneRepositoryInstrumentationTest.java").read_text(encoding="utf-8")
retry_start = retry_test.index("failedLegacyCleanupRetainsIdentityAndRetryCompletesAfterStoreRepair")
retry_end = retry_test.index("@Test", retry_start)
retry_test = retry_test[retry_start:retry_end]
assert retry_test.count("repository.resumeCloneCleanup(") == 2
assert "Retry should finish the earlier partial cleanup" in retry_test
assert "CloneStore.nextFreeUserIdForPackage(context, packageName)" in retry_test
assert "ProfileRuntimeStatusStore.read(context, packageName, userId).exists" in retry_test

# Profile controls are rendered from explicit semantic tokens in Light and Dark themes.
field_card = editor.split("private View buildFieldCard(", 1)[1].split(
    "private Button locationPresetButton()", 1
)[0]
configured_layer = editor.split("private String configuredLayerSummary(", 1)[1].split(
    "private Button locationPresetButton()", 1
)[0]
for marker in (
    "This Clone setting: Explicit Safe Default",
    "This Clone setting: No override; inherits Global or Safe Default",
    "This Clone setting: Clone override",
    "Configured Global setting: Not configured; Safe Default is used.",
    "Configured Global setting: Explicit Safe Default",
    "Configured Global setting: ",
    "current.isInvalid(field.key)",
    "Invalid Clone value is ignored",
    "Invalid Global value is ignored",
):
    assert marker in configured_layer, f"Configured-layer source label missing: {marker}"
assert "configuredLayerSummary(field, current, storedValue, state)" in field_card
assert "card.addView(configuredLayer)" in field_card
assert (("Resolved: " in field_card or "مقدار حل‌شده: " in field_card)
        and ("Source: " in field_card or "منبع: " in field_card)), (
    "The independently displayed effective value and source must remain visible."
)

# Effective value and truthful resolver source are separate, readable rows.
value_source_rows = field_card.split("TextView effectiveText =", 1)[1].split(
    "TextView configuredLayer =", 1
)[0]
assert 'valueTextForField(field.key, effective.value)' in value_source_rows
assert 'displaySource(effective.source)' in value_source_rows
assert 'fa ? "مقدار حل‌شده: " : "Resolved: "' in value_source_rows
assert 'fa ? "منبع مقدار: " : "Value source: "' in value_source_rows
assert "TextView sourceText = new TextView(this);" in value_source_rows
assert "effectiveText.setTextSize(12.5f);" in value_source_rows
assert "sourceText.setTextSize(11.5f);" in value_source_rows
assert "effectiveText.setTextColor(UiPalette.textPrimary(this));" in value_source_rows
assert "sourceText.setTextColor(UiPalette.textSecondary(this));" in value_source_rows
assert "styleProfileValuePanel(effectiveText, true);" in value_source_rows
assert "sourceText.setPadding(0, 0, 0, dp(8));" in value_source_rows
assert "card.addView(effectiveText);" in value_source_rows
assert "card.addView(sourceText);" in value_source_rows
assert "styleProfileValuePanel(effectiveText, true);" in value_source_rows
assert "styleProfileValuePanel(configuredLayer, false);" in field_card
assert "private void styleProfileValuePanel(TextView text, boolean emphasized)" in editor
assert "UiPalette.accentSurface(this)" in editor.split(
    "private void styleProfileValuePanel(", 1
)[1].split("private void styleProfileInput", 1)[0]
assert "UiPalette.surfaceSecondary(this)" in editor.split(
    "private void styleProfileValuePanel(", 1
)[1].split("private void styleProfileInput", 1)[0]
value_panel_helper = editor.split("private void styleProfileValuePanel(", 1)[1].split(
    "private void styleProfileInput(", 1
)[0]
assert "text.setHorizontallyScrolling(false);" in value_panel_helper
assert "text.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_SIMPLE);" in value_panel_helper
assert "text.setHyphenationFrequency(android.text.Layout.HYPHENATION_FREQUENCY_NONE);" in value_panel_helper
assert "ViewGroup.LayoutParams.WRAP_CONTENT" in value_panel_helper
assert "setMaxLines(" not in value_panel_helper
assert "setEllipsize(" not in value_panel_helper
assert "setContentDescription(" not in value_panel_helper
assert "text.setContentDescription(text.getText());" not in editor
assert "edit.setSingleLine(true);" in field_card
assert "Editable value — changes are not saved until you select Save Override." in field_card
assert "مقدار قابل ویرایش — تغییرات تا انتخاب «ذخیره Override» ذخیره نمی‌شوند." in field_card
assert "card.addView(editorValueLabel, editorLabelParams);" in field_card
assert "editorValueLabel.setContentDescription(fa" in field_card
assert "if (!field.editable || isLocationIdentityField(field.key))" in field_card
assert field_card.index("if (!field.editable || isLocationIdentityField(field.key))") < field_card.index("TextView editorValueLabel =")
assert "FIELD_CARDS_PER_BATCH = 4" in editor
assert "FIELD_RENDER_FRAME_DELAY_MS = 16L" in editor

assert "saveField(field, input, card)" in field_card, "Saving must remain the only Clone override mutation."
assert "setCloneSafeDefault(field, card)" in field_card, "Explicit Clone Safe Default action must remain intact."

for marker in (
    "private void styleProfileInput(EditText input)",
    "private void styleProfileCheckBox(CheckBox check)",
    "check.setButtonTintList(veyraSelectionTint());",
    "private void styleProfileAction(Button button, ProfileActionStyle style)",
    "UiPalette.surfaceSecondary(this)",
    "UiPalette.textPrimary(this)",
    "UiPalette.muted(this)",
    "UiPalette.accent(this)",
    "UiPalette.onAccent(this)",
    "UiPalette.accentSecondarySurface(this)",
    "button.setMinHeight(dp(48))",
    "input.setMinHeight(dp(48))",
):
    assert marker in editor, f"Profile control design token/helper missing: {marker}"
assert "card.setBackground(editorSurface(UiPalette.surface(this)))" in field_card
assert "styleProfileInput(edit)" in field_card
assert "styleProfileInput(searchInput)" in editor
assert "styleProfileCheckBox(check)" in field_card
assert "styleProfileAction(save, ProfileActionStyle.PRIMARY)" in field_card
assert "styleProfileAction(reset, ProfileActionStyle.SECONDARY)" in field_card
assert "styleProfileAction(safeDefault, ProfileActionStyle.TERTIARY)" in field_card
assert 'help.setOnClickListener(v -> showFieldHelp(field, effective, displayStatus))' in field_card
assert "save.setOnClickListener(v -> saveField(field, input, card))" in field_card
assert "reset.setOnClickListener(v -> resetField(field, card))" in field_card
assert "safeDefault.setOnClickListener(v -> setCloneSafeDefault(field, card))" in field_card
assert "edit.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_SIGNED)" in field_card
assert "edit.setInputType(InputType.TYPE_CLASS_TEXT)" in field_card
location_preset = editor.split("private Button locationPresetButton()", 1)[1].split(
    "private Button locationResetButton()", 1
)[0]
location_reset = editor.split("private Button locationResetButton()", 1)[1].split(
    "private void saveLocationFields", 1
)[0]
assert "styleProfileAction(button, ProfileActionStyle.PRIMARY)" in location_preset
assert "saveLocationFields(cities.get(which).fields(), button)" in location_preset
assert "styleProfileAction(button, ProfileActionStyle.SECONDARY)" in location_reset
assert "performMutation(button, callback ->" in location_reset


# Field action buttons adapt to narrow screens and larger system font scales.
field_action_row = field_card.split("android.content.res.Configuration configuration =", 1)[1].split(
    "card.addView(actions);", 1
)[0]
assert "configuration.screenWidthDp <= 360" in field_action_row
assert "configuration.fontScale >= 1.25f" in field_action_row
assert "actions.setOrientation(stackFieldActions" in field_action_row
assert "? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL" in field_action_row
assert "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in field_action_row
assert "resetParams.topMargin = dp(6);" in field_action_row
assert "0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f" in field_action_row
assert 'save.setText(fa ? "ذخیره Override" : "Save Override");' in field_action_row
assert 'fa ? "استفاده از Global" : "Use Global"' in field_action_row
assert 'fa ? "پیش‌فرض امن" : "Safe Default"' in field_action_row
assert "save.setOnClickListener(v -> saveField(field, input, card));" in field_action_row
assert "reset.setOnClickListener(v -> resetField(field, card));" in field_action_row
assert "styleProfileAction(save, ProfileActionStyle.PRIMARY);" in field_action_row
assert "styleProfileAction(reset, ProfileActionStyle.SECONDARY);" in field_action_row
assert "button.setMinHeight(dp(48))" in editor


# Profile card controls have deliberate vertical breathing room on compact layouts.
field_control_spacing = field_card.split("LinearLayout.LayoutParams inputParams =", 1)[1].split(
    "android.content.res.Configuration configuration =", 1
)[0]
assert "inputParams.topMargin = dp(6);" in field_control_spacing
assert "inputParams.bottomMargin = dp(8);" in field_control_spacing
assert "card.addView(input, inputParams);" in field_control_spacing
field_actions_spacing = field_card.split("LinearLayout.LayoutParams actionsParams =", 1)[1].split(
    "if (cloneMode && field.safeDefault != null)", 1
)[0]
assert "actionsParams.topMargin = dp(8);" in field_actions_spacing
assert "card.addView(actions, actionsParams);" in field_actions_spacing
safe_default_spacing = field_card.split("if (cloneMode && field.safeDefault != null)", 1)[1].split(
    "return card;", 1
)[0]
assert "safeDefaultParams.topMargin = dp(6);" in safe_default_spacing
assert "card.addView(safeDefault, safeDefaultParams);" in safe_default_spacing
assert "input.setMinHeight(dp(48));" in editor
assert "check.setMinHeight(dp(48));" in editor
assert "button.setMinHeight(dp(48))" in editor


# Profile card rows use component-specific full-width wrapping helpers.
metadata_helper = editor.split("private void styleProfileMetadataText(TextView text)", 1)[1].split(
    "private void styleProfileInput(EditText input)", 1
)[0]
assert "ViewGroup.LayoutParams.MATCH_PARENT" in metadata_helper
assert "ViewGroup.LayoutParams.WRAP_CONTENT" in metadata_helper
assert "text.setLineSpacing(dp(2), 1f);" in metadata_helper
for metadata_view in ("sourceText", "capability", "stateText", "inheritanceHint"):
    assert f"styleProfileMetadataText({metadata_view});" in field_card, (
        f"Descriptive metadata row is missing wrapping style: {metadata_view}"
    )

value_panel_helper = editor.split("private void styleProfileValuePanel(TextView text, boolean emphasized)", 1)[1].split(
    "private void styleProfileInput(EditText input)", 1
)[0]
assert "ViewGroup.LayoutParams.MATCH_PARENT" in value_panel_helper
assert "ViewGroup.LayoutParams.WRAP_CONTENT" in value_panel_helper
assert "text.setLineSpacing(dp(2), 1f);" in value_panel_helper
assert "text.setPadding(dp(12), dp(10), dp(12), dp(10));" in value_panel_helper
assert "text.setHorizontallyScrolling(false);" in value_panel_helper
assert "text.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_SIMPLE);" in value_panel_helper
assert "styleProfileValuePanel(effectiveText, true);" in field_card
assert "styleProfileValuePanel(configuredLayer, false);" in field_card

runtime_status_helper = editor.split("private void styleRuntimeStatusCard(TextView view, String message", 1)[1].split(
    "private TextView runtimeStatusSummary()", 1
)[0]
assert "ViewGroup.LayoutParams.MATCH_PARENT" in runtime_status_helper
assert "ViewGroup.LayoutParams.WRAP_CONTENT" in runtime_status_helper
assert "view.setLineSpacing(dp(3), 1f);" in runtime_status_helper
assert "styleRuntimeStatusCard(observedResult, observedMessage, 56," in field_card

read_only = field_card.split("if (!field.editable || isLocationIdentityField(field.key))", 1)[1].split(
    "return card;", 1
)[0]
assert "readOnly.setLineSpacing(dp(2), 1f);" in read_only
assert "ViewGroup.LayoutParams.MATCH_PARENT" in read_only
assert "ViewGroup.LayoutParams.WRAP_CONTENT" in read_only
assert "readOnly.setContentDescription(" in read_only


# Category headers retain their visual identity and expose current expansion state accessibly.
category_creation = editor.split("for (Map.Entry<String, List<FieldPresentation>> entry : fieldsByCategory.entrySet())", 1)[1].split(
    "searchEmpty = new TextView(this)", 1
)[0]
category_update = editor.split("private void updateCategoryHeader(String categoryKey)", 1)[1].split(
    "private android.graphics.drawable.Drawable tintedDrawable", 1
)[0]
assert "category.setMinHeight(dp(64));" in category_creation
assert "category.setPadding(dp(16), dp(10), dp(16), dp(10));" in category_creation
assert "category.setFocusable(true);" in category_creation
assert "category.setClickable(true);" in category_creation
assert "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in category_creation
assert "headerParams.topMargin = dp(14);" in category_creation
assert "header.setText(displayCategory(categoryKey) + \"  ·  \" + fieldCount);" in category_update
assert "header.setFocusable(true);" in category_update
assert "header.setClickable(true);" in category_update
assert "شامل \" + fieldCount + \" فیلد" in category_update
assert "باز است؛ برای بستن لمس کنید." in category_update
assert "بسته است؛ برای باز کردن لمس کنید." in category_update
assert "\" fields; \"" in category_update
assert "expanded; tap to collapse." in category_update
assert "collapsed; tap to expand." in category_update


# Summary metric cards remain semantically accurate and adapt to compact / large-font layouts.
summary_metrics = editor.split("private void addSummary(", 1)[1].split(
    "private View metricCard(", 1
)[0]
metric_card = editor.split("private View metricCard(", 1)[1].split(
    "private View buildFieldCard(", 1
)[0]
assert "configuration.screenWidthDp <= 360" in summary_metrics
assert "configuration.fontScale >= 1.25f" in summary_metrics
assert "stackMetrics ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL" in summary_metrics
assert summary_metrics.count("ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT") >= 3
assert "0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f" in summary_metrics
assert "UiPalette.success(this)" in summary_metrics
assert "UiPalette.accent(this)" in summary_metrics
assert "UiPalette.warning(this)" in summary_metrics
assert "saved++" in summary_metrics and "configurable++" in summary_metrics and "review++" in summary_metrics
assert "ProfileFieldRegistry.ApplyStatus.NOT_TESTED" in summary_metrics
assert "ProfileFieldRegistry.ApplyStatus.UNSUPPORTED" in summary_metrics
assert "ProfileFieldRegistry.ApplyStatus.FAILED" in summary_metrics
assert "card.setMinimumHeight(dp(76));" in metric_card
assert "card.setPadding(dp(8), dp(12), dp(8), dp(12));" in metric_card
assert "caption.setTextSize(11f);" in metric_card
assert "card.setContentDescription(accessibilityDescription);" in metric_card
assert "saved does not mean applied or verified." in summary_metrics
assert "ذخیره‌شدن به معنی اعمال یا تأیید نیست." in summary_metrics
assert "این عدد تأیید Runtime نیست." in summary_metrics


# Field-card metadata uses a clear hierarchy without changing its semantic content.
effective_row = field_card.split("TextView effectiveText = new TextView(this);", 1)[1].split(
    "card.addView(effectiveText);", 1
)[0]
source_row = field_card.split("TextView sourceText = new TextView(this);", 1)[1].split(
    "card.addView(sourceText);", 1
)[0]
configured_row = field_card.split("TextView configuredLayer = new TextView(this);", 1)[1].split(
    "card.addView(configuredLayer);", 1
)[0]
capability_row = field_card.split("TextView capability = new TextView(this);", 1)[1].split(
    "card.addView(capability);", 1
)[0]
assert "effectiveText.setTextSize(12.5f);" in effective_row
assert "effectiveText.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);" in effective_row
assert "effectiveText.setTextColor(UiPalette.textPrimary(this));" in effective_row
assert "styleProfileValuePanel(effectiveText, true);" in effective_row
assert "sourceText.setTextSize(11.5f);" in source_row
assert "sourceText.setTextColor(UiPalette.textSecondary(this));" in source_row
assert "sourceText.setPadding(0, 0, 0, dp(8));" in source_row
assert "configuredLayer.setTextSize(11.5f);" in configured_row
assert "configuredLayer.setTextColor(UiPalette.textSecondary(this));" in configured_row
assert "styleProfileValuePanel(configuredLayer, false);" in configured_row
assert "capability.setTextSize(11.5f);" in capability_row
assert "capability.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);" in capability_row
assert "capability.setTextColor(UiPalette.textPrimary(this));" in capability_row
assert "capability.setPadding(0, dp(4), 0, dp(6));" in capability_row
assert "styleProfileValuePanel(effectiveText, true);" in effective_row
assert "styleProfileMetadataText(sourceText);" in source_row
assert "styleProfileValuePanel(configuredLayer, false);" in configured_row
assert "styleProfileMetadataText(capability);" in capability_row


# Field actions expose localized, field-aware accessibility descriptions.
save_action = field_card.split("Button save = new Button(this);", 1)[1].split(
    "if (stackFieldActions)", 1
)[0]
reset_action = field_card.split("Button reset = new Button(this);", 1)[1].split(
    "if (stackFieldActions)", 1
)[0]
safe_default_action = field_card.split("Button safeDefault = new Button(this);", 1)[1].split(
    "card.addView(safeDefault", 1
)[0]
assert "save.setContentDescription(fa" in save_action
assert "ذخیره مقدار به‌صورت Override برای فیلد " in save_action
assert "Save an override for the " in save_action
assert "reset.setContentDescription(cloneMode" in reset_action
assert "حذف Override و پیروی از تنظیم Global برای فیلد " in reset_action
assert "Remove the Clone override and use the Global setting for " in reset_action
assert "بازنشانی فیلد " in reset_action
assert "safeDefault.setContentDescription(fa" in safe_default_action
assert "تنظیم Safe Default اختصاصی همین کلون برای فیلد " in safe_default_action
assert "Set the Clone-only Safe Default for the " in safe_default_action
assert "saveParams.setMargins(dp(2), 0, dp(2), 0);" in field_card
assert "resetRowParams.setMargins(dp(2), 0, dp(2), 0);" in field_card
assert "0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f" in field_card
assert "configuration.screenWidthDp <= 360" in field_card
assert "configuration.fontScale >= 1.25f" in field_card
assert "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in field_card
assert "resetParams.topMargin = dp(6);" in field_card
assert "actionsParams.topMargin = dp(8);" in field_card


# Field help preserves its complete diagnostic payload in a bounded accessible scroll surface.
field_help = editor.split("private void showFieldHelp(", 1)[1].split(
    "private void addSearchControls(", 1
)[0]
for detail_label in (
    "Meaning:", "Effective value:", "Value source:", "Status:", "Capability:",
    "Validation:", "Field key:", "Adapter:", "API support:", "Privacy class:",
    "Readback method:", "Limitation:", "Editable:", "Clone scope:",
    "Scope: VeyraVault Global Settings",
):
    assert detail_label in field_help
assert "details.append(displayFieldLabel(field))" in field_help
assert "details.append(fa ? \"معنی فیلد: \" : \"Meaning: \" )" not in field_help
assert "ScrollView helpScroll = new ScrollView(this);" in field_help
assert "helpScroll.setFillViewport(true);" in field_help
assert "helpScroll.setFocusable(true);" in field_help
assert "helpScroll.setFocusableInTouchMode(true);" in field_help
assert "helpScroll.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));" in field_help
assert "TextView helpBody = new TextView(this);" in field_help
assert "helpBody.setText(details.toString());" in field_help
assert "helpBody.setTextSize(13f);" in field_help
assert "helpBody.setTextColor(UiPalette.textPrimary(this));" in field_help
assert "helpBody.setLineSpacing(dp(3), 1.15f);" in field_help
assert "helpBody.setPadding(dp(12), dp(12), dp(12), dp(12));" in field_help
assert "helpBody.setFocusable(true);" in field_help
assert "helpBody.setFocusableInTouchMode(true);" in field_help
assert "جزئیات و مشخصات راهنمای فیلد" in field_help
assert "Detailed profile field help and diagnostics" in field_help
assert "Math.max(240, Math.min(520, Math.round(screenHeightDp * 0.62f)))" in field_help
assert "dp(helpHeightDp)" in field_help
assert ".setView(helpContainer)" in field_help
assert '.setTitle(fa ? "راهنمای فیلد" : "Field help")' in field_help
assert '.setPositiveButton(fa ? "متوجه شدم" : "Close", null)' in field_help


# Profile search controls have accessible semantic surfaces without changing search behavior.
search_controls = editor.split("private void addSearchControls(", 1)[1].split(
    "private void filterFields(", 1
)[0]
search_count_update = editor.split("private void updateSearchCount(", 1)[1].split(
    "private Map<String, ProfileFieldRegistry.ApplyStatus> displayStatuses(", 1
)[0]
empty_state_setup = editor.split("searchEmpty = new TextView(this);", 1)[1].split(
    "scroll.setTag(SCROLL_VIEW_TAG);", 1
)[0]
assert "searchInput.setContentDescription(fa" in search_controls
assert "جست‌وجو در نام، دسته، قابلیت و توضیحات فیلدهای پروفایل" in search_controls
assert "Search profile field names, categories, capabilities and descriptions" in search_controls
assert "tintedDrawable(android.R.drawable.ic_menu_search, UiPalette.textSecondary(this), 20)" in search_controls
assert "searchInput.setCompoundDrawablePadding(dp(10));" in search_controls
assert "searchInput.setSingleLine(true);" in search_controls
assert "searchCount.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));" in search_controls
assert "searchCount.setTextSize(11f);" in search_controls
assert "searchCount.setPadding(dp(8), dp(6), dp(8), dp(6));" in search_controls
assert "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in search_controls
assert "searchCount.setContentDescription(fa" in search_controls
assert "searchCount.setContentDescription((fa" in search_count_update
assert '"نمایش " + visible + " از " + total + " فیلد"' in search_count_update
assert '"Showing " + visible + " of " + total + " fields"' in search_count_update
assert "فیلدی با این عبارت و فیلتر انتخاب‌شده پیدا نشد. عبارت را پاک کنید یا «همه» را انتخاب کنید." in empty_state_setup
assert "No fields match this search and category. Clear the query or select All." in empty_state_setup
assert "وضعیت جست‌وجو: هیچ فیلدی با عبارت واردشده پیدا نشد" in empty_state_setup
assert "Search status: no profile fields match the entered query" in empty_state_setup
assert "searchEmpty.setTextColor(UiPalette.textPrimary(this));" in empty_state_setup
assert "searchEmpty.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));" in empty_state_setup
assert "searchEmpty.setTextSize(13f);" in empty_state_setup
assert "searchEmpty.setPadding(dp(12), dp(14), dp(12), dp(14));" in empty_state_setup
assert "searchEmpty.setLineSpacing(dp(2), 1f);" in empty_state_setup
assert "searchEmpty.setContentDescription(fa" in empty_state_setup
assert "searchEmpty.setVisibility(View.GONE);" in empty_state_setup
assert "searchEmptyParams.topMargin = dp(8);" in empty_state_setup

# Search matching and lazy materialization invariants remain unchanged.
assert "presentation.searchableText.contains(normalized)" in lazy_search
assert "fieldIndex.values()" in lazy_search
assert "materializeCategory(categoryKey)" in lazy_search
assert "cancelCategoryMaterialization(categoryKey)" in lazy_search
assert "updateSearchCount(matchedCount, fieldIndex.size())" in lazy_search
assert "searchEmpty.setVisibility(searching && matchedCount == 0 ? View.VISIBLE : View.GONE)" in lazy_search
assert "FIELD_CARDS_PER_BATCH = 4" in editor
assert "FIELD_RENDER_FRAME_DELAY_MS = 16L" in editor


# Profile editor loading, scope header and summary panel remain truthful and theme-aware.
loading_surface = editor.split("private void showLoading()", 1)[1].split(
    "private void addEditorHeader()", 1
)[0]
assert "LinearLayout loadingPanel = new LinearLayout(this);" in loading_surface
assert "loadingPanel.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));" in loading_surface
assert "loadingPanel.setContentDescription(fa" in loading_surface
assert "android.widget.ProgressBar loadingProgress = new android.widget.ProgressBar(this);" in loading_surface
assert "loadingProgress.setIndeterminate(true);" in loading_surface
assert "در حال خواندن و اعتبارسنجی تنظیمات…" in loading_surface
assert "Loading and validating profile fields…" in loading_surface
assert "loadingPanel.addView(loadingProgress" in loading_surface
assert "loadingParams.topMargin = dp(8);" in loading_surface

profile_header = editor.split("private void addEditorHeader()", 1)[1].split(
    "private enum ProfileActionStyle", 1
)[0]
assert "VeyraVault" in profile_header
assert "populateResponsiveHeaderActions(headerActions, fa);" in profile_header
assert "scope.setContentDescription(cloneMode" in profile_header
assert "تنظیمات اختصاصی Clone" in profile_header
assert "VeyraVault Global Settings" in profile_header
assert "TextView readyStatus = new TextView(this);" in profile_header
assert "اطلاعات پروفایل آماده ویرایش است؛ اعمال Runtime جداگانه بررسی می‌شود." in profile_header
assert "Profile data is ready to edit; Runtime application is verified separately." in profile_header
assert "این وضعیت تأیید اعمال Runtime نیست." in profile_header
assert "this does not verify Runtime application." in profile_header
assert "locationHookLoaded" not in profile_header

# The ready state is gated by the existing required asynchronous profile loads.
load_gate = editor.split("private void finishLoadIfReady()", 1)[1].split(
    "private void buildEditor()", 1
)[0]
assert "!cloneLoaded || !globalLoaded || !registryLoaded || !runtimeStatusLoaded" in load_gate

profile_summary = editor.split("private void addSummary(", 1)[1].split(
    "private View metricCard(", 1
)[0]
assert "LinearLayout summaryPanel = new LinearLayout(this);" in profile_summary
assert "summaryPanel.setBackground(editorSurface(UiPalette.surface(this)));" in profile_summary
assert 'fa ? "خلاصه تنظیمات پروفایل" : "Profile configuration summary"' in profile_summary
assert "نمای کلی مقادیر ذخیره‌شده و فیلدهای قابل تنظیم؛ نه تأیید اعمال Runtime." in profile_summary
assert "Overview of saved values and configurable fields; not Runtime verification." in profile_summary
assert "summaryPanel.addView(summaryTitle);" in profile_summary
assert "summaryPanel.addView(summarySubtitle);" in profile_summary
assert "summaryPanel.addView(metrics);" in profile_summary
assert "root.addView(summaryPanel, summaryParams);" in profile_summary
assert "configuration.screenWidthDp <= 360" in profile_summary
assert "configuration.fontScale >= 1.25f" in profile_summary
assert "saved++" in profile_summary and "configurable++" in profile_summary and "review++" in profile_summary
assert "ProfileFieldRegistry.ApplyStatus.NOT_TESTED" in profile_summary
assert "ProfileFieldRegistry.ApplyStatus.UNSUPPORTED" in profile_summary
assert "ProfileFieldRegistry.ApplyStatus.FAILED" in profile_summary
assert "card.setMinimumHeight(dp(76));" in editor
assert "FIELD_CARDS_PER_BATCH = 4" in editor
assert "FIELD_RENDER_FRAME_DELAY_MS = 16L" in editor


# Runtime and location readback cards are accessible, theme-aware and remain Clone-scoped.
runtime_card_style = editor.split("private void styleRuntimeStatusCard(", 1)[1].split(
    "private TextView runtimeStatusSummary()", 1
)[0]
assert "view.setText(message);" in runtime_card_style
assert "view.setTextSize(12f);" in runtime_card_style
assert "view.setTextColor(UiPalette.textPrimary(this));" in runtime_card_style
assert "view.setLineSpacing(dp(3), 1f);" in runtime_card_style
assert "view.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));" in runtime_card_style
assert "view.setFocusable(true);" in runtime_card_style
assert "view.setFocusableInTouchMode(true);" in runtime_card_style
assert "view.setContentDescription(accessibilityLabel + message);" in runtime_card_style
assert "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in runtime_card_style

runtime_summary = editor.split("private TextView runtimeStatusSummary()", 1)[1].split(
    "private TextView locationRuntimeStatusSummary()", 1
)[0]
assert "runtimeStatusUnavailable" in runtime_summary
assert "runtimeStatus == null || !runtimeStatus.exists" in runtime_summary
assert "!runtimeStatus.current" in runtime_summary
assert "Last verified readback:" in runtime_summary
assert "این سابقه، زنده‌بودن فعلی پردازه را ثابت نمی‌کند." in runtime_summary
assert "styleRuntimeStatusCard(info, message, 68" in runtime_summary
assert "خلاصه وضعیت بازخوانی Runtime: " in runtime_summary

location_summary = editor.split("private void updateLocationHookStatusView()", 1)[1].split(
    "private void addSummary(", 1
)[0]
assert "!locationHookLoaded" in location_summary
assert "locationHookUnavailable" in location_summary
assert "!locationHookResult.belongsTo(packageName, userId)" in location_summary
assert "VirtualHookManager.LocationStatus.APPLIED" in location_summary
assert "VirtualHookManager.LocationStatus.DISABLED" in location_summary
assert "VirtualHookManager.LocationStatus.UNSUPPORTED" in location_summary
assert "locationHookResult.verifiedAt" in location_summary
assert "locationHookResult.enabledSource" in location_summary
assert "locationHookResult.latitudeSource" in location_summary
assert "locationHookResult.longitudeSource" in location_summary
assert "locationHookResult.detail" in location_summary
assert "styleRuntimeStatusCard(locationHookStatusView, message, 76" in location_summary
assert "وضعیت Hook موقعیت مکانی همین Clone: " in location_summary

observed_card = editor.split(
    "if (cloneMode && field.capability == ProfileFieldRegistry.Capability.PROCESS_SCOPED)", 1
)[1].split("if (state != null)", 1)[0]
assert "String observedMessage = observedRuntimeResultSummary(field.key);" in observed_card
assert "styleRuntimeStatusCard(observedResult, observedMessage, 56" in observed_card
assert "نتیجه بازخوانی Runtime برای همین Clone و همین فیلد: " in observed_card
assert "observedRuntimeResultSummary(field.key)" in observed_card
assert "runtimeStatus.statuses.get(fieldKey)" in observed_method
assert "FIELD_CARDS_PER_BATCH = 4" in editor
assert "FIELD_RENDER_FRAME_DELAY_MS = 16L" in editor


# Profile category and field-card visual hierarchy remains semantic, bilingual and behavior-preserving.
category_header = editor.split("for (Map.Entry<String, List<FieldPresentation>> entry : fieldsByCategory.entrySet())", 1)[1].split(
    "searchEmpty = new TextView(this);", 1
)[0]
assert "category.setMinHeight(dp(64));" in category_header
assert "category.setBackground(editorSurface(UiPalette.surface(this)));" in category_header
assert "category.setOnClickListener(v -> toggleCategory(categoryKey));" in category_header
assert "categoryHeaders.put(categoryKey, category);" in category_header
assert "categoryContents.put(categoryKey, section);" in category_header
assert "categoryExpanded.put(categoryKey, Boolean.TRUE);" in category_header

field_status_chip = editor.split("private View buildFieldStatusChip(", 1)[1].split(
    "private View buildFieldCard(", 1
)[0]
assert "displayStatus(status)" in field_status_chip
assert "chip.setBackground(editorSurface(UiPalette.accentSurface(this)));" in field_status_chip
assert "chip.setContentDescription(fa" in field_status_chip
assert "وضعیت اعمال فیلد " in field_status_chip
assert "Apply status for " in field_status_chip
assert "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in field_status_chip

field_card = editor.split("private View buildFieldCard(", 1)[1].split(
    "private " , 1
)[0]
assert "card.setBackground(editorSurface(UiPalette.surface(this)));" in field_card
assert "headingRow.setContentDescription(fa" in field_card
assert "displayFieldLabel(field)" in field_card
assert "displayCategory(field.category)" in field_card
assert "capability.setText(displayCapability(field.capability));" in field_card
assert "if (field.capability != ProfileFieldRegistry.Capability.PROCESS_SCOPED)" in field_card
assert "card.addView(buildFieldStatusChip(field, displayStatus));" in field_card
assert "if (cloneMode && field.capability == ProfileFieldRegistry.Capability.PROCESS_SCOPED)" in field_card
assert "readOnly.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));" in field_card
assert "readOnly.setContentDescription(fa" in field_card
assert "Managed by the curated city selector to keep the location tuple coherent." in field_card
assert "Read-only — this field cannot be configured." in field_card
assert "FIELD_CARDS_PER_BATCH = 4" in editor
assert "FIELD_RENDER_FRAME_DELAY_MS = 16L" in editor


# Profile input controls retain semantic styling, field-specific accessibility and inline validation.
input_style = editor.split("private void styleProfileInput(EditText input)", 1)[1].split(
    "private void styleProfileCheckBox", 1
)[0]
assert "UiPalette.textPrimary(this)" in input_style
assert "UiPalette.muted(this)" in input_style
assert "input.setMinHeight(dp(48));" in input_style
assert "editorSurface(UiPalette.surfaceSecondary(this))" in input_style
checkbox_style = editor.split("private void styleProfileCheckBox(CheckBox check)", 1)[1].split(
    "private void styleProfileAction", 1
)[0]
assert "check.setMinHeight(dp(48));" in checkbox_style
assert "veyraSelectionTint()" in checkbox_style

field_input_block = editor.split("if (field.type == ProfileFieldRegistry.ValueType.BOOLEAN)", 1)[1].split(
    "LinearLayout.LayoutParams inputParams", 1
)[0]
assert "وضعیت روشن یا خاموش فیلد " in field_input_block
assert "Enable or disable the " in field_input_block
assert "ورودی فیلد " in field_input_block
assert "Input for " in field_input_block
assert "edit.addTextChangedListener(new android.text.TextWatcher()" in field_input_block
assert "if (edit.getError() != null) edit.setError(null);" in field_input_block
assert "TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_SIGNED" in field_input_block
assert "TYPE_NUMBER_FLAG_DECIMAL" in field_input_block

save_validation = editor.split("private void saveField(ProfileFieldRegistry.Field field, View input, View card)", 1)[1].split(
    "private void resetField(", 1
)[0]
assert 'if (input instanceof EditText) ((EditText) input).setError(message);' in save_validation
assert "The entered value is invalid." in save_validation
assert "Validation failed: " in save_validation
assert "toast(message);" in save_validation
assert "ProfileFieldRegistry.isValidValue(field, value)" in save_validation
assert "Both effective coordinates are required before editing either coordinate." in save_validation
assert "FIELD_CARDS_PER_BATCH = 4" in editor
assert "FIELD_RENDER_FRAME_DELAY_MS = 16L" in editor


# Profile mutation failure feedback is inline, localized, semantic and behavior-preserving.
mutation_feedback = editor.split("private void showMutationFailureFeedback(", 1)[1].split(
    "private void performMutation(View card, Mutation mutation)", 1
)[0]
assert "veyra_profile_mutation_feedback" in mutation_feedback
assert "UiPalette.textPrimary(this)" in mutation_feedback
assert "editorSurface(UiPalette.accentSurface(this))" in mutation_feedback
assert "جزئیات خطای ذخیره تنظیمات: " in mutation_feedback
assert "Profile save error details: " in mutation_feedback
assert "ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in mutation_feedback
assert "if (!(card instanceof LinearLayout)) return;" in mutation_feedback

mutation_flow = editor.split("private void performMutation(View card, Mutation mutation, boolean", 1)[1].split(
    "private void showGlobalLocationHookSyncResult(", 1
)[0]
assert "setCardEnabled(card, false);" in mutation_flow
assert "setCardEnabled(card, true);" in mutation_flow
assert "showMutationFailureFeedback(card, failureMessage);" in mutation_flow
assert "toast(failureMessage);" in mutation_flow
assert "typedCommitSucceeded" in mutation_flow
assert "Typed profile was saved, but legacy Runtime synchronization failed: " in mutation_flow
assert "showLoading();" in mutation_flow
assert "loadDocuments();" in mutation_flow

hook_feedback = editor.split("private void showGlobalLocationHookSyncResult(", 1)[1].split(
    "private void setCardEnabled(", 1
)[0]
assert "summary.applied" in hook_feedback
assert "summary.disabled" in hook_feedback
assert "summary.unsupported" in hook_feedback
assert "summary.failed" in hook_feedback
assert "registry was unreadable" in hook_feedback
assert "Clone Hook synchronization is partial" in hook_feedback
assert "Global location profile saved; Clone Hook results:" in hook_feedback


# Location profile selector polish preserves the complete curated tuple and reset behavior.
location_intro = editor.split("private View buildLocationProfileSectionIntro()", 1)[1].split(
    "private Button locationPresetButton()", 1
)[0]
assert "Location Profile" in location_intro
assert "پروفایل موقعیت مکانی" in location_intro
assert "UiPalette.surfaceSecondary(this)" in location_intro
assert "UiPalette.textPrimary(this)" in location_intro
assert "UiPalette.textSecondary(this)" in location_intro
assert "MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in location_intro

location_selector = editor.split("private Button locationPresetButton()", 1)[1].split(
    "private Button locationResetButton()", 1
)[0]
assert "LocationProfileCatalog.all()" in location_selector
assert "labels[i] = cities.get(i).displayName;" in location_selector
assert "new android.widget.ArrayAdapter<String>" in location_selector
assert "Choose a Curated City" in location_selector
assert "Choose a city. Country, region and coordinates are saved together." in location_selector
assert "row.setMinHeight(dp(48));" in location_selector
assert "UiPalette.textPrimary(ProfileDocumentEditorActivity.this)" in location_selector
assert "UiPalette.surfaceSecondary(ProfileDocumentEditorActivity.this)" in location_selector
assert "cityList.setDividerHeight(dp(1));" in location_selector
assert "cities.get(which).fields()" in location_selector
assert "saveLocationFields(cities.get(which).fields(), button);" in location_selector
assert "انتخاب شهر از فهرست معتبر و ذخیره مجموعه کامل موقعیت" in location_selector

location_reset = editor.split("private Button locationResetButton()", 1)[1].split(
    "private void saveLocationFields(", 1
)[0]
assert "Clear all Clone location overrides and inherit the Global profile" in location_reset
assert "Reset the complete Global location profile to safe defaults" in location_reset
assert "button.setMinHeight(dp(48));" in location_reset
assert "repository.clearCloneLocationOverrides(packageName, userId, callback)" in location_reset
assert "repository.resetGlobalLocationProfileToSafeDefaults(callback)" in location_reset
assert "}, true));" in location_reset

location_identity = editor.split("private boolean isLocationIdentityField(", 1)[1].split(
    "private void saveField(", 1
)[0]
assert '"countryCode".equals(key)' in location_identity
assert '"regionCode".equals(key)' in location_identity
assert '"cityName".equals(key)' in location_identity
assert '"locationResolution".equals(key)' in location_identity


# Effective location summary is a profile preview, source-aware and distinct from Runtime evidence.
location_summary = editor.split("private View buildLocationEffectiveSummary(", 1)[1].split(
    "private void addLocationSummaryRow(", 1
)[0]
assert "Effective Location Summary" in location_summary
assert "خلاصه موقعیت مؤثر" in location_summary
assert "do not prove Runtime application or verification" in location_summary
assert "اعمال‌شدن یا تأیید Runtime را ثابت نمی‌کنند" in location_summary
assert "locationEnabled" in location_summary
assert "countryCode" in location_summary
assert "regionCode" in location_summary
assert "cityName" in location_summary
assert "locationResolution" in location_summary
assert '"latitude"' in location_summary
assert '"longitude"' in location_summary
assert "GPS, IP, SIM or account geolocation" in location_summary
assert "فرادادهٔ پروفایل هستند" in location_summary
assert "UiPalette.surfaceSecondary(this)" in location_summary
assert "UiPalette.textPrimary(this)" in location_summary
assert "UiPalette.textSecondary(this)" in location_summary
assert "MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT" in location_summary

location_summary_rows = editor.split("private void addLocationSummaryRow(", 1)[1].split(
    "private Button locationPresetButton()", 1
)[0]
assert "result.source.name()" in location_summary_rows
assert '"CLONE".equals(source)' in location_summary_rows
assert '"GLOBAL".equals(source)' in location_summary_rows
assert '"SAFE_DEFAULT".equals(source)' in location_summary_rows
assert "NumberFormat.getNumberInstance(locale)" in location_summary_rows
assert "new Locale(\"fa\", \"IR\")" in location_summary_rows
assert "format.setGroupingUsed(false);" in location_summary_rows
assert "format.setMaximumFractionDigits(6);" in location_summary_rows
assert "result.value == null" in location_summary_rows
assert "Boolean.TRUE.equals(result.value)" in location_summary_rows
assert "row.setContentDescription(" in location_summary_rows

resolved_location_insertion = editor.split(
    "ProfileDocumentResolver.resolveAll(cloneDocument, globalDocument);", 1
)[1][:240]
assert "root.addView(buildLocationEffectiveSummary(resolved));" in resolved_location_insertion
assert "FIELD_CARDS_PER_BATCH = 4" in editor
assert "FIELD_RENDER_FRAME_DELAY_MS = 16L" in editor


# Profile search and category filters remain metadata-indexed and renderer-bounded.
search_controls = editor.split("private void addSearchControls(", 1)[1].split(
    "private void filterFields(", 1
)[0]
assert "HorizontalScrollView chipScroll" in search_controls
assert "buildCategoryFilterChips();" in search_controls
assert "clearSearchButton" in search_controls
assert "setMinHeight(dp(48))" in search_controls
assert "Clear search text without changing the category filter" in search_controls
assert "فیلترهای دسته‌بندی" in search_controls
assert "fieldsByCategory.keySet()" in search_controls
assert "displayCategory(category)" in search_controls
assert "activeCategoryFilter = category;" in search_controls
assert "updateCategoryFilterChipStyles();" in search_controls
assert "searchInput.setText(\"\")" in search_controls

category_filter_logic = editor.split("private void filterFields(", 1)[1].split(
    "private void updateSearchCount(", 1
)[0]
assert "activeCategoryFilter.equals(presentation.field.category)" in category_filter_logic
assert "boolean matches = categoryMatches\\n                    &&" in category_filter_logic
assert "presentation.searchableText.contains(normalized)" in category_filter_logic
assert "materializeCategory(categoryKey)" in category_filter_logic
assert "cancelCategoryMaterialization(categoryKey)" in category_filter_logic
assert "matchingFieldKeys.size()" in category_filter_logic

category_chip_styles = editor.split("private void updateCategoryFilterChipStyles(", 1)[1].split(
    "private void filterFields(", 1
)[0]
assert "UiPalette.accentSurface(this)" in category_chip_styles
assert "UiPalette.surfaceSecondary(this)" in category_chip_styles
assert "chip.setSelected(selected)" in category_chip_styles
assert "displayCategory(entry.getKey())" in category_chip_styles

search_count_logic = editor.split("private void updateSearchCount(", 1)[1].split(
    "private Map<String, ProfileFieldRegistry.ApplyStatus> displayStatuses(", 1
)[0]
assert "Category: " in search_count_logic
assert "دسته: " in search_count_logic
assert "Showing " in search_count_logic
assert "نمایش " in search_count_logic
assert "Clear the query or select All" in editor
assert "عبارت را پاک کنید یا «همه» را انتخاب کنید" in editor
assert "FIELD_CARDS_PER_BATCH = 4" in editor
assert "FIELD_RENDER_FRAME_DELAY_MS = 16L" in editor

assert "clearSearchButton.setTextColor(UiPalette.textPrimary(this));" in search_controls
assert "clearSearchButton.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));" in search_controls
