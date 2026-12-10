from pathlib import Path

root = Path(__file__).resolve().parents[1]
ui = root / "app/src/main/java/com/veyravault/space/ui"
source = (ui / "AddAppActivity.java").read_text(encoding="utf-8")
base = (ui / "BaseActivity.java").read_text(encoding="utf-8")
provision = (root / "app/src/main/java/com/veyravault/space/core/AsyncCloneProvisionRepository.java").read_text(encoding="utf-8")

start = source.index("    @Override\n    protected void onCreate(Bundle savedInstanceState)")
end = source.index("    @Override\n    protected void onDestroy()", start)
on_create = source[start:end]

# New Add page shell: brand, real language/lock actions, title/back, real batch selection and search.
for marker in (
    "R.drawable.ic_veyra_shield_mark",
    "VeyraVault",
    "getString(R.string.my_apps)",
    "Launchable apps available on this device",
    "Select multiple",
    "انتخاب چندگانه",
    "searchEt.setSingleLine(true)",
    'createVeyraBottomNavigation(fa, "add")',
):
    assert marker in on_create, f"Add Apps redesign missing: {marker}"

# The Activity reuses BaseActivity's shared responsive language/quick-lock row.
assert "populateResponsiveHeaderActions(utilityRow, fa);" in on_create
assert "final View language = createLanguageAction(fa);" in base
assert "final LinearLayout quickLock = (LinearLayout) createQuickLockControl(fa);" in base
assert "createImmediateLockSwitch(fa)" in base

assert 'fa ? "لغو انتخاب" : "Cancel selection"' in on_create
assert "searchFieldBackground()" in on_create
assert "loadStateBackground()" in on_create

# Loading UI must be attached before enumeration starts.
assert "loadingStatus = new TextView(this)" in on_create
assert "Preparing your app list…" in on_create
assert on_create.index("setContentView(root)") < on_create.index("loadInstalledApps()")

# PackageManager discovery remains in the worker, never in the main Activity creation path.
for forbidden in (
    "queryIntentActivities(",
    "resolveInfo.loadLabel(",
    "resolveInfo.loadIcon(",
    "Collections.sort(",
    "HttpURLConnection",
    "URL.openConnection(",
    "BitmapFactory.decode",
    "Thread.sleep(",
):
    assert forbidden not in on_create, f"Main-thread or remote work added to AddAppActivity.onCreate(): {forbidden}"

for marker in (
    "appEnumerationExecutor.execute(() ->",
    "getApplicationContext().getPackageManager()",
    "queryIntentActivities(mainIntent, 0)",
    "resolveInfo.loadLabel(pm)",
    "resolveInfo.loadIcon(pm)",
    "Collections.sort(discovered",
    "mainHandler.post(() ->",
    "generation != appEnumerationGeneration",
    "isFinishing() || isDestroyed()",
    "Could not load apps. Tap to retry.",
    "No launchable apps were found.",
    "appEnumerationExecutor.shutdownNow()",
    "private void renderGridBatch(",
    "Math.min(startIndex + 18, visibleApps.size())",
    "generation != gridRenderGeneration",
):
    assert marker in source, f"Existing responsive picker contract missing: {marker}"

# Single and batch provisioning still use the app-scoped coordinator.
for marker in (
    "provisionRepository.createClone(app.pkg, app.label, fa",
    "cloneBatchAt(selected, 0, 0, 0)",
    "cloneSingleApp(selected.get(index)",
):
    assert marker in source, f"Add Apps provisioning path missing: {marker}"
assert "persistence.reserveNextUserId(packageName" in provision
assert "persistence.commitReservedClone(entry, reservation" in provision
assert provision.index("persistence.reserveNextUserId(packageName") < provision.index("Engine.installPackageAsUser(")
assert provision.index("Engine.installPackageAsUser(") < provision.index("persistence.commitReservedClone(entry, reservation")

# The shared quick-lock still uses the existing authenticated security authority.
assert "createQuickLockControl(boolean fa)" in base
assert "SecurityManager.lockSession()" in base
assert "SecurityLockActivity.class" in base
assert "never authenticates" in base

print("PASS: Add Apps uses the new brand header, language/lock controls, real search and batch selection.")
print("PASS: first useful Loading frame precedes worker-only PackageManager discovery.")
print("PASS: error/retry/empty states, query cancellation and incremental rendering remain active.")
print("PASS: single/batch Clone provisioning retains reservation -> Engine install -> commit order.")


# Add page brand and back affordance align with the shared VeyraVault visual family.
assert "brandHeader.addView(shield, new LinearLayout.LayoutParams(dp(42), dp(46)));" in on_create
assert "backIcon.setImageResource(R.drawable.ic_vv_nav_chevron_right)" in on_create
assert "backIcon.setRotation(fa ? 0f : 180f)" in on_create
assert "backTarget.setMinimumWidth(dp(48))" in on_create
assert "backTarget.setMinimumHeight(dp(48))" in on_create
assert "backTarget.setFocusable(true)" in on_create
assert 'backTarget.setContentDescription(fa ? "بازگشت" : "Back")' in on_create
assert "backTarget.setOnClickListener(v -> finish())" in on_create
assert 'backBtn.setText(fa ? "→" : "←")' not in on_create
print("PASS: Add page uses the canonical shield scale and an accessible RTL/LTR-aware vector back control.")


# Search affordance uses a bundled vector in the semantic search shell, not a font glyph.
assert 'searchIcon.setImageResource(R.drawable.ic_vv_action_search)' in on_create
assert 'searchIcon.setColorFilter(UiPalette.muted(this))' in on_create
assert 'searchIcon.setContentDescription(null)' in on_create
assert 'searchContainer.setBackground(searchFieldBackground())' in on_create
assert 'searchContainer.setMinimumHeight(dp(48))' in on_create
assert 'searchContainer.addView(searchEt,' in on_create
assert 'root.addView(searchContainer, searchParams)' in on_create
assert 'searchEt.setHint(getString(R.string.search_apps))' in on_create
assert 'searchEt.setSingleLine(true)' in on_create
assert 'searchEt.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH)' in on_create
assert 'searchEt.setHint("⌕  " + getString(R.string.search_apps))' not in on_create
assert 'searchEt.addTextChangedListener(new TextWatcher()' in on_create
assert 'currentQuery = s.toString();' in on_create
print("PASS: Add search field uses the local semantic vector while retaining the existing accessible EditText and query behavior.")


# Add app-grid selected state, card accessibility and two-line labels.
for marker in (
    "private android.graphics.drawable.GradientDrawable appCardBackground(boolean selected)",
    "surface.setColor(selected ? UiPalette.accentSurface(this) : UiPalette.surface(this));",
    "surface.setStroke(dp(selected ? 2 : 1)",
    "card.setBackground(appCardBackground(selected));",
    "card.setFocusable(true);",
    "card.setSelected(selected);",
    "selected ? \", selected\" : \", not selected\"",
    "selected ? \"، انتخاب شده\" : \"، انتخاب نشده\"",
    "R.drawable.ic_vv_state_selected",
    "selectedMark.setContentDescription(null);",
    "tv.setMaxLines(2);",
    "tv.setMinHeight(dp(30));",
    "tv.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);",
):
    assert marker in source, f"Add app-grid polish missing: {marker}"
assert "card.getBackground().setTint(UiPalette.accentSurface" not in source
assert "tv.setSingleLine(true);" not in source[source.index("private void renderGridBatch("):source.index("private interface CloneCallback")]
print("PASS: Add app cards expose a semantic selected border/check marker, localized accessibility state and readable two-line labels.")
