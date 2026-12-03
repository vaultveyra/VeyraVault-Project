from pathlib import Path

root = Path(__file__).resolve().parents[1]
ui = root / "app/src/main/java/com/veyravault/space/ui"
main = (ui / "MainActivity.java").read_text(encoding="utf-8")
base = (ui / "BaseActivity.java").read_text(encoding="utf-8")

# The destination uses the shared VeyraVault shell and authenticated shared controls.
start = main.index("    private void buildDashboardUi() {")
end = main.index("    private void loadGlobalProfileSummary()", start)
screen = main[start:end]
for marker in (
    "R.drawable.ic_veyra_shield_mark",
    "VeyraVault",
    "populateResponsiveHeaderActions(actions, fa);",
    'fa ? "فضاهای من" : "My Spaces"',
    "createVeyraBottomNavigation(fa, \"spaces\")",
    "globalProfileCardBackground()",
):
    assert marker in screen, f"Spaces redesign missing required element: {marker}"

# The shared BaseActivity helper owns the bilingual language and authenticated quick-lock controls.
responsive_start = base.index("protected void populateResponsiveHeaderActions(")
responsive_end = base.index("protected View createVeyraDetailHeader(", responsive_start)
responsive_header = base[responsive_start:responsive_end]
assert "createLanguageAction(fa)" in responsive_header
assert "createQuickLockControl(fa)" in responsive_header
assert "useCompactLayout.run()" in responsive_header
assert "fontScale >= 1.25f" in responsive_header

quick_lock_start = base.index("protected View createQuickLockControl(")
quick_lock_end = base.index("protected View createVeyraBottomNavigation(", quick_lock_start)
quick_lock_control = base[quick_lock_start:quick_lock_end]
assert "createImmediateLockSwitch(fa)" in quick_lock_control

# The Global App Settings card remains the sole shortcut to the canonical Global editor.
assert 'fa ? "تنظیمات اصلی VeyraVault" : "Global App Settings"' in screen
assert "Global App Settings; open the canonical Global profile" in screen
assert "new Intent(MainActivity.this, ProfileDocumentEditorActivity.class)" in screen
assert "globalProfileSummary = bSub" in screen
assert "private void loadGlobalProfileSummary()" in main
assert "repository.loadGlobalProfileDocument(result ->" in main
assert "ProfileDocumentResolver.resolveAll(new ProfileDocument(), global)" in main

# Saved per-Clone device profile metadata is readable on the configuration sheet.
device_meta_start = main.index(
    "if (item.customDeviceEnabled && item.deviceModel != null && !item.deviceModel.isEmpty())"
)
device_meta_end = main.index("            infoCol.addView(devSub);", device_meta_start) + len(
    "            infoCol.addView(devSub);"
)
device_meta = main[device_meta_start:device_meta_end]
for marker in (
    "if (item.customDeviceEnabled && item.deviceModel != null && !item.deviceModel.isEmpty())",
    "TextView devSub = new TextView(this);",
    "devSub.setTextSize(12f);",
    "devSub.setTextColor(UiPalette.success(this));",
    "devSub.setLineSpacing(dp(2), 1f);",
    "devSub.setText(getString(R.string.clone_saved_device_identity,",
    'item.deviceBrand + " " + item.deviceModel',
    "infoCol.addView(devSub);",
):
    assert marker in device_meta, f"Saved Clone device metadata contract missing: {marker}"

# Collapse/expand remains a real persisted action with the existing all-Spaces sequence.
assert "toggleAllButton = btnToggleAll" in screen
assert "btnToggleAll.setOnClickListener(v -> toggleAllSpaces())" in screen
assert "btnToggleAll.setMinHeight(dp(48))" in screen
assert "repository.loadCollapsedSpaces(collapsedResult ->" in main
assert "repository.setSpaceCollapsed(spaceNumbers.get(index), collapsed" in main
assert "repository.setSpaceCollapsed(spaceNum, !collapsed" in main
assert "content.setVisibility" not in screen  # This is persisted Space collapse, not Settings disclosure.

# Initial loading/error retry stays localized, accessible and meets the shared 48dp target.
retry_start = main.index("        spacesInitialRetry = new TextView(this);")
retry_end = main.index("        LinearLayout.LayoutParams retryParams", retry_start)
retry_control = main[retry_start:retry_end]
for marker in (
    "spacesInitialRetry.setText(fa ? \"تلاش مجدد\" : \"Try again\");",
    "spacesInitialRetry.setMinHeight(dp(48));",
    "spacesInitialRetry.setContentDescription(fa ? \"تلاش مجدد برای بارگذاری فضاها\"",
    "spacesInitialRetry.setOnClickListener(v -> {",
    "spacesInitialRetry.setEnabled(false);",
    "refreshSpaces();",
):
    assert marker in retry_control, f"Spaces retry control contract missing: {marker}"

# Registry reads remain strict and asynchronous; a failure preserves prior rendered Spaces.
refresh_start = main.index("    private void refreshSpaces()")
refresh_end = main.index("    private boolean isCurrentRefresh(", refresh_start)
refresh = main[refresh_start:refresh_end]
for marker in (
    "repository.loadClones(cloneResult ->",
    "repository.loadCollapsedSpaces(collapsedResult ->",
    "if (!cloneResult.isSuccess())",
    "if (!collapsedResult.isSuccess() || collapsedResult.getValue() == null)",
    "showSpaceLoadFailure(",
    "stageSpacesSnapshot(grouped, collapsedSpaces, request)",
):
    assert marker in refresh, f"Spaces strict async refresh contract missing: {marker}"
assert "spacesContainer.removeAllViews()" not in refresh
assert "private boolean isCurrentRefresh(long request)" in main
assert "request == refreshGeneration" in main

# Build the replacement tree off-screen in bounded batches; keep the last-known tree intact.
stage_start = main.index("private void stageSpacesSnapshot(")
render_start = main.index("private void renderSpaceCardsBatch(", stage_start)
stage_method = main[stage_start:render_start]
assert "LinearLayout staged = new LinearLayout(this);" in stage_method
assert "renderSpaceCardsBatch(entries, collapsedSpaces, staged, 0, request)" in stage_method
assert "isCurrentRefresh(request)" in stage_method

clone_render_start = main.index("private void renderCloneTilesBatch(", render_start)
cards_render = main[render_start:clone_render_start]
assert "SPACE_CARDS_PER_BATCH" in cards_render
assert "isCurrentRefresh(request)" in cards_render
assert "commitStagedSpaces(staged, request)" in cards_render
assert "renderCloneTilesBatch(rendered, 0, request" in cards_render

commit_start = main.index("private void commitStagedSpaces(", clone_render_start)
failure_start = main.index("private void showSpaceLoadFailure(", commit_start)
clone_render = main[clone_render_start:commit_start]
commit = main[commit_start:failure_start]
assert "CLONE_TILES_PER_BATCH" in clone_render
assert "isCurrentRefresh(request)" in clone_render
assert "spacesRenderHandler.postDelayed(" in clone_render
assert "int previousScrollY = spacesScrollView.getScrollY();" in commit
assert "spacesScrollView.removeView(spacesContainer);" in commit
assert "spacesScrollView.addView(staged);" in commit
assert "spacesContainer = staged;" in commit
assert "spacesScrollView.scrollTo(0, Math.max(0, previousScrollY));" in commit
assert "isCurrentRefresh(request)" in commit

# Canonical Space number and Clone package/user identity remain unchanged.
assert "clone.getSpaceNumber()" in main
assert "String.valueOf(spaceNum)" in main
assert 'TextView badge = makePillChip(String.valueOf(spaceNum), "#2563EB", "#FFFFFF");' in main
assert "badge.setTextColor(UiPalette.onAccent(this));" in main
assert "launchRepository.launchClone(item.packageName, item.userId" in main
assert "Intent intent = new Intent(MainActivity.this, CloneEnvironmentProfileActivity.class)" in main

# Engine-backed GMS and all mutation/launch flows remain queued and repository-owned.
space_card_start = main.index("    private SpaceCardRender buildSpaceCard(")
space_card_end = main.index("    private View buildCloneCell(", space_card_start)
space_card = main[space_card_start:space_card_end]
assert "spaceCardBackground()" in space_card
assert "EngineOperationQueue.submit(() -> Engine.isGmsInstalled(uid)" in space_card
assert "Engine.setGmsEnabled(uid, next)" in space_card
for marker in (
    "launchRepository.launchClone(item.packageName, item.userId",
    "provisionRepository",
    "private CloneUninstallDispatch requestExactCloneUninstall(",
    "repository.setSpaceCollapsed(",
    "confirmUninstallClone(",
    "confirmBatchUninstall(",
):
    assert marker in main, f"Existing Clone/Space behavior missing: {marker}"
assert "repository.resumeCloneCleanup(item.packageName, item.userId" in main
assert "repository.resumeCloneCleanup(entry.packageName, entry.userId" in main
assert "repository.removeClone(" not in main

# Visual work may not add heavier first-frame work or remote assets.
for forbidden in (
    "queryIntentActivities(",
    "HttpURLConnection",
    "URL.openConnection(",
    "BitmapFactory.decode",
    "Thread.sleep(",
    "BlurMaskFilter(",
):
    assert forbidden not in screen, f"Expensive or remote work added to Spaces page creation: {forbidden}"
assert "new Intent(MainActivity.this, ProfileDocumentEditorActivity.class)" in screen
assert "createVeyraBottomNavigation(boolean fa, String selectedTab)" in base
assert "SecurityManager.lockSession()" in base
assert "SecurityLockActivity.class" in base

print("PASS: Spaces has the new brand header, Global Profile shortcut and shared authenticated controls.")
print("PASS: real Space cards, canonical IDs, collapse persistence and strict async refresh are preserved.")
print("PASS: GMS, launch, Clone settings, provisioning and uninstall flows remain routed through existing queues/repositories.")
print("PASS: no package enumeration, network fetch, bitmap decode or blocking work was added to screen creation.")


# Space disclosure and Clone overflow controls use the shared bundled vector icon language.
assert 'chevron.setImageResource(R.drawable.ic_vv_nav_chevron_down)' in main
assert 'chevron.setRotation(collapsed ? 0f : 180f)' in main
assert 'header.setMinimumHeight(dp(48))' in main
assert 'header.setContentDescription(fa' in main
assert 'overflowIcon.setImageResource(R.drawable.ic_vv_nav_more_vertical)' in main
assert 'new LinearLayout.LayoutParams(dp(48), dp(48))' in main
assert 'showCloneConfigBottomSheet(item)' in main
assert 'Options for ' in main and 'item.getSpaceNumber()' in main
assert 'chevron.setText(collapsed ? "⌄" : "⌃")' not in main
assert 'dots.setText("⋮")' not in main
more_icon = (root / "app/src/main/res/drawable/ic_vv_nav_more_vertical.xml").read_text(encoding="utf-8")
assert 'android:width="24dp"' in more_icon and 'android:height="24dp"' in more_icon
assert 'android:pathData=' in more_icon
print("PASS: Spaces disclosure and Clone overflow use accessible, theme-aware bundled vector controls.")

assert 'header.setFocusable(true)' in main
assert 'overflowTarget.setFocusable(true)' in main


# The Global App Settings banner uses the bundled directional vector, not text glyphs.
assert 'globalArrow.setImageResource(R.drawable.ic_vv_nav_chevron_right)' in main
assert 'globalArrow.setColorFilter(UiPalette.accentSecondary(this))' in main
assert 'globalArrow.setRotation(fa ? 180f : 0f)' in main
assert 'globalArrow.setText(fa ? "‹" : "›");' not in main
assert 'banner.setOnClickListener(v ->' in screen
assert 'new Intent(MainActivity.this, ProfileDocumentEditorActivity.class)' in screen
print("PASS: Global profile banner uses the bundled semantic-tinted chevron with RTL-aware direction and preserves its canonical route.")
