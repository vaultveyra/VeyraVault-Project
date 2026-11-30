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
    "createLanguageAction(fa)",
    "createQuickLockControl(fa)",
    "getString(R.string.my_apps)",
    "Launchable apps available on this device",
    'fa ? "Select multiple" : "Select multiple"',
    "searchEt.setSingleLine(true)",
    'createVeyraBottomNavigation(fa, "add")',
    "new Intent",  # No navigation destination was replaced by the page restyle.
):
    if marker == 'fa ? "Select multiple" : "Select multiple"':
        assert "Select multiple" in on_create and "انتخاب چندگانه" in on_create
    else:
        assert marker in on_create, f"Add Apps redesign missing: {marker}"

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
print("PASS: single/batch Clone provisioning retains reservation → Engine install → commit order.")
