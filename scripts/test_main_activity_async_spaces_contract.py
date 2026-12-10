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
assert "buildSpaceCard(" in source
assert "entry.getKey(), entry.getValue(), collapsed" in source
assert "collapsedSpaces.contains(entry.getKey())" in source

# Responsive visual layout must use density-independent, content-aware sizing.
assert "int availableWidth = getAvailableSpacesContentWidth(68);" in source
assert "int minimumTileWidth = dp(60);" in source
assert "int columnCount = Math.max(1, Math.min(4, availableWidth / minimumTileWidth));" in source
assert "int cellWidth = Math.max(dp(1), availableWidth / columnCount);" in source
assert "grid.setColumnCount(3)" not in source
assert "emptyTv.setPadding(dp(16), dp(32), dp(16), dp(16));" in source
assert "tv.setPadding(dp(12), dp(7), dp(12), dp(7));" in source
assert '"Launch " + item.displayName + " in Space " + item.getSpaceNumber()' in source
assert 'item.displayName + "; Space " + item.getSpaceNumber()' in source

refresh = source[source.index("private void refreshSpaces()"):source.index("private boolean isCurrentRefresh")]
assert refresh.index("repository.loadClones") < refresh.index("repository.loadCollapsedSpaces")
assert refresh.index("if (!cloneResult.isSuccess())") < refresh.index("stageSpacesSnapshot(")
assert "spacesContainer.removeAllViews()" not in refresh
assert "Preserve the last known UI" in refresh
assert "Do not silently expand every Space" in refresh

# A validated next Space tree is staged off-screen and swapped only after every
# bounded card/tile batch completes. Each batch checks the current refresh generation.
assert "private static final int SPACE_CARDS_PER_BATCH = 1;" in source
assert "private static final int CLONE_TILES_PER_BATCH = 8;" in source
batch_match = re.search(r"CLONE_TILES_PER_BATCH = (\d+)", source)
assert batch_match is not None
clone_tiles_per_batch = int(batch_match.group(1))
assert clone_tiles_per_batch == 8
assert 1 <= clone_tiles_per_batch <= 18
assert "private static final long SPACES_RENDER_FRAME_DELAY_MS = 16L;" in source
assert "private void stageSpacesSnapshot(" in source
assert "private void renderSpaceCardsBatch(" in source
assert "private void renderCloneTilesBatch(" in source
assert "private void commitStagedSpaces(" in source
assert "renderSpaceCardsBatch(entries, collapsedSpaces, staged, 0, request)" in source
assert "startIndex + SPACE_CARDS_PER_BATCH" in source
assert "startIndex + CLONE_TILES_PER_BATCH" in source
assert "spacesRenderHandler.postDelayed(" in source
assert "spacesRenderHandler.removeCallbacksAndMessages(null)" in source
assert "spacesScrollView.removeView(spacesContainer)" in source
assert "spacesScrollView.addView(staged)" in source
assert "spacesContainer = staged" in source
# First entry renders a real loading surface; only read failure on that placeholder
# exposes Retry. Once a real tree exists, read failure never replaces it.
assert "private View createInitialSpacesPlaceholder()" in source
assert "spacesInitialPlaceholder = createInitialSpacesPlaceholder()" in source
assert "spacesInitialProgress.setIndeterminate(true)" in source
assert "Loading your Spaces…" in source
assert "spacesInitialRetry.setOnClickListener(v ->" in source
assert "spacesInitialRetry.setVisibility(View.VISIBLE)" in source
retry_block = source[source.index("spacesInitialRetry.setOnClickListener"):
                     source.index("private boolean isInitialSpacesPlaceholderVisible()")]
assert "refreshSpaces();" in retry_block
assert "private boolean isInitialSpacesPlaceholderVisible()" in source
failure = source[source.index("private void showSpaceLoadFailure("):
                  source.index("private Map<Integer, List<CloneStore.CloneEntry>> groupClonesBySpace")]
assert "if (isInitialSpacesPlaceholderVisible())" in failure
assert "else {\n            Toast.makeText(this, message, Toast.LENGTH_LONG).show();" in failure
assert "spacesInitialPlaceholder = null" in source
render_cards = source[source.index("private void renderSpaceCardsBatch("):
                       source.index("private void renderCloneTilesBatch(")]
assert "if (!isCurrentRefresh(request)) return;" in render_cards
render_tiles = source[source.index("private void renderCloneTilesBatch("):
                       source.index("private void commitStagedSpaces(")]
assert "if (!isCurrentRefresh(request)) return;" in render_tiles
assert "buildCloneCell(clone, rendered.cellWidth)" in render_tiles
assert "new ArrayList<CloneStore.CloneEntry>(clones)" in source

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
# Uninstall flows use one exact helper whose only callers are queue workers.
# This is a transitive call graph, not a lexical nested-call relationship.
request_start = source.index("private CloneUninstallDispatch requestExactCloneUninstall(")
request_end = source.index("private String formatCloneTargetIdentity(", request_start)
request_uninstall = source[request_start:request_end]
assert source.count("Engine.uninstallClone(") == 1
assert "Engine.isCloneConfirmedAbsent(" not in source
assert "CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)" in request_uninstall
assert "Engine.getCloneInstallState(item.packageName, item.userId)" in request_uninstall
assert "if (state == Engine.CloneInstallState.UNKNOWN) return CloneUninstallDispatch.ENGINE_UNKNOWN;" in request_uninstall
assert "if (state == Engine.CloneInstallState.ABSENT) return CloneUninstallDispatch.ALREADY_ABSENT;" in request_uninstall
assert "Engine.uninstallClone(item.packageName, item.userId)" in request_uninstall
assert request_uninstall.index("CloneStore.requestCloneCleanup(") < request_uninstall.index(
    "Engine.getCloneInstallState("
) < request_uninstall.index("Engine.uninstallClone(")

execute_start = source.index("private void executeCloneUninstall(")
execute_end = source.index("private void confirmBatchUninstall(", execute_start)
execute_single = source[execute_start:execute_end]
assert "EngineOperationQueue.submit(" in execute_single
assert "requestExactCloneUninstall(item)" in execute_single
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in execute_single
assert "CloneUninstallDispatch.ENGINE_FAILED" in execute_single
assert "repository.resumeCloneCleanup(item.packageName, item.userId" in execute_single
assert execute_single.index("EngineOperationQueue.submit(") < execute_single.index(
    "requestExactCloneUninstall(item)"
) < execute_single.index("repository.resumeCloneCleanup(item.packageName, item.userId")

batch_start = source.index("private void runBatchUninstall(")
batch_end = source.index("private CloneUninstallDispatch requestExactCloneUninstall(", batch_start)
batch = source[batch_start:batch_end]
assert "EngineOperationQueue.submit(" in batch
assert "requestExactCloneUninstall(entry)" in batch
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in batch
assert "CloneUninstallDispatch.ENGINE_FAILED" in batch
assert "repository.resumeCloneCleanup(entry.packageName, entry.userId" in batch
assert batch.index("EngineOperationQueue.submit(") < batch.index(
    "requestExactCloneUninstall(entry)"
) < batch.index("repository.resumeCloneCleanup(entry.packageName, entry.userId")
assert source.count("requestExactCloneUninstall(") == 3  # declaration + two queue callers

# Direct Activity Engine calls that remain lexically in queue lambdas are still checked.
for call in ("Engine.stopClone(", "Engine.clearCloneData(",
             "Engine.isGmsInstalled(", "Engine.setGmsEnabled("):
    positions = [m.start() for m in re.finditer(re.escape(call), source)]
    assert positions, f"Expected queued Engine operation missing: {call}"
    for pos in positions:
        start = source.rfind("EngineOperationQueue.submit(", 0, pos)
        close = source.find("});", start)
        assert start >= 0 and close > pos, f"Engine call is not queued: {call}"
assert "EngineOperationQueue.submit(" in source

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
    "private static final int WORKER_COUNT = 2",
    "private static final int QUEUE_CAPACITY = 96",
    "new ThreadPoolExecutor(",
    "new ArrayBlockingQueue<Runnable>(QUEUE_CAPACITY)",
    "new ThreadPoolExecutor.AbortPolicy()",
    "RejectedExecutionException queueFull",
    "IN_FLIGHT.remove(requestedPackage)",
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
    "WORKERS.execute(() -> {",
):
    assert token in icon_loader, f"Async icon loader contract missing: {token}"
assert "LinkedBlockingQueue" not in icon_loader
assert "Executors.newCachedThreadPool" not in icon_loader
assert "CACHE_CAPACITY = 96" in icon_loader
assert "QUEUE_CAPACITY = 96" in icon_loader
assert "IN_FLIGHT.remove(requestedPackage)" in icon_loader
