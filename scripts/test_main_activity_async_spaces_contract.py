import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = (root / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
icon_loader = (root / "app/src/main/java/com/veyravault/space/ui/AppIconLoader.java").read_text(encoding="utf-8")

assert "AsyncCloneRepository.getInstance(getApplicationContext())" in source
assert "repository.loadClones" in source
assert "repository.loadCollapsedSpaces" in source
assert "repository.setSpaceCollapsed" in source
assert "repository.loadGlobalProfileDocument" in source
assert "ProfileDocumentResolver.resolveAll" in source
assert "ProfileDocumentEditorActivity.class" in source
on_resume = source[source.index("protected void onResume()"):source.index("private void buildDashboardUi()")]
assert "loadGlobalProfileSummary()" in on_resume
assert "CloneStore.getGroupedBySpace" not in source
assert "CloneStore.isSpaceCollapsed" not in source
assert "CloneStore.setSpaceCollapsed" not in source
assert "CloneStore.getGlobalEnv" not in source
assert "buildSpaceCard(entry.getKey(), entry.getValue()," in source
assert "collapsedSpaces.contains(entry.getKey())" in source

# Responsive visual layout must use density-independent, content-aware sizing.
assert "int availableWidth = Math.max(dp(1)," in source
assert "int minimumTileWidth = dp(112);" in source
assert "Math.max(1, Math.min(5, availableWidth / minimumTileWidth))" in source
assert "int cellWidth = Math.max(dp(1), availableWidth / columnCount);" in source
assert "grid.setColumnCount(3)" not in source
assert "emptyTv.setPadding(dp(16), dp(32), dp(16), dp(16));" in source
assert "tv.setPadding(dp(12), dp(7), dp(12), dp(7));" in source
assert '"Launch " + item.displayName + " in Space " + item.getSpaceNumber()' in source
assert 'item.displayName + "; Space " + item.getSpaceNumber()' in source

refresh = source[source.index("private void refreshSpaces()"):source.index("private boolean isCurrentRefresh")]
assert refresh.index("repository.loadClones") < refresh.index("repository.loadCollapsedSpaces")
assert refresh.index("if (!cloneResult.isSuccess())") < refresh.index("spacesContainer.removeAllViews()")
assert "Preserve the last known UI" in refresh
assert "Do not silently expand every Space" in refresh

header_start = source.index("header.setOnClickListener(v -> {")
header_end = source.index("card.addView(header);", header_start)
header = source[header_start:header_end]
assert "repository.setSpaceCollapsed" in header
assert header.index("if (result.isSuccess())") < header.index("refreshSpaces()")
assert "Space collapse state was not saved" in header

toggle_start = source.index("private void toggleAllSpaces()")
toggle_end = source.index("private void finishToggleAllWithFailure", toggle_start)
toggle = source[toggle_start:toggle_end]
assert "repository.loadClones" in toggle
assert "repository.loadCollapsedSpaces" in toggle
assert "setAllSpacesCollapsed(spaceNumbers, !allCollapsed, 0)" in toggle
assert "repository.setSpaceCollapsed" in toggle
assert "some earlier changes may already be saved" in source

# Clone creation is delegated to the shared transaction coordinator, not run in UI callbacks.
assert "duplicateCloneWithPreflight(item);" in source
assert "private void duplicateCloneWithPreflight(final CloneStore.CloneEntry item)" in source
assert "provisionRepository.createClone(item.packageName, item.displayName, fa" in source
assert "Engine.installPackageAsUser(" not in source
# MainActivity uninstall/absence checks are valid only inside the shared Engine queue.
for call in ("Engine.isCloneConfirmedAbsent(", "Engine.uninstallClone(", "Engine.stopClone(",
             "Engine.clearCloneData(", "Engine.isGmsInstalled(", "Engine.setGmsEnabled("):
    positions = [m.start() for m in re.finditer(re.escape(call), source)]
    assert positions, f"Expected queued Engine operation missing: {call}"
    for pos in positions:
        start = source.rfind("EngineOperationQueue.submit(", 0, pos)
        close = source.find("});", start)
        assert start >= 0 and close > pos, f"Engine call is not queued: {call}"
assert "EngineOperationQueue.submit(" in source
assert "Engine.uninstallClone(item.packageName, item.userId)" in source
assert "Engine.uninstallClone(entry.packageName, entry.userId)" in source

print("PASS: MainActivity uses strict asynchronous repository reads for Spaces and the complete Global profile status summary.")
print("PASS: The Spaces Global profile banner opens the registry-driven all-fields editor.")
print("PASS: Collapse/expand actions are commit-aware and preserve the last rendered UI on read failure.")
print("PASS: Clone provisioning and uninstall work are delegated to the shared Engine operation queue.")

# Clone icons must never block Spaces rendering: exact package lookups are bounded,
# coalesced, cached and delivered only to still-matching weakly referenced targets.
assert source.count("AppIconLoader.load(") == 3
assert "loadAppIcon(" not in source
assert "getApplicationIcon(" not in source
assert "PackageManager" not in source
for token in (
    "private static final int CACHE_CAPACITY = 96",
    "new LruCache<String, Drawable.ConstantState>(CACHE_CAPACITY)",
    "Executors.newFixedThreadPool(2",
    "WeakReference<ImageView>",
    "IN_FLIGHT",
    "target.setTag(packageName)",
    "target.setImageResource(fallbackDrawableResource)",
    "PackageManager manager = workerContext.getPackageManager()",
    "manager.getApplicationIcon(requestedPackage)",
    "requestedPackage.equals(tag)",
    "newDrawable(result, image)",
    "WORKERS.execute(() ->",
    "MAIN.post(() ->",
    "PackageManager.NameNotFoundException | RuntimeException",
):
    assert token in icon_loader, f"Async icon loader contract missing: {token}"
