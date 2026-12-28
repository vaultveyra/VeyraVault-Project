from pathlib import Path
source=Path("app/src/main/java/com/veyravault/space/ui/AddAppActivity.java").read_text(encoding="utf-8")
provision=Path("app/src/main/java/com/veyravault/space/core/AsyncCloneProvisionRepository.java").read_text(encoding="utf-8")
for marker in ("loadInstalledApps();","renderGrid(currentQuery);","queryIntentActivities(mainIntent, 0)","cloneSingleApp(app,",
               "cloneBatchAt(selected, 0, 0, 0)","provisionRepository.createClone(app.pkg, app.label, fa"):
    assert marker in source, f"Missing Add App behavior: {marker}"
assert "appEnumerationExecutor.execute(() ->" in source
assert "getApplicationContext().getPackageManager()" in source
assert "resolveInfo.loadLabel(pm)" in source and "resolveInfo.loadIcon(pm)" in source
assert "mainHandler.post(() ->" in source and "generation != appEnumerationGeneration" in source
assert "isFinishing() || isDestroyed()" in source
assert "loadingStatus.setVisibility(View.VISIBLE)" in source
assert "Could not load apps. Tap to retry." in source
assert "Preparing your app list…" in source
assert "shutdownNow()" in source and 'createVeyraBottomNavigation(fa, "add")' in source
assert "persistence.reserveNextUserId(packageName" in provision
assert "persistence.commitReservedClone(entry, reservation" in provision
assert provision.index("persistence.reserveNextUserId(packageName") < provision.index("Engine.installPackageAsUser(")
assert provision.index("Engine.installPackageAsUser(") < provision.index("persistence.commitReservedClone(entry, reservation")
assert "grid.setColumnCount(calculateAppGridColumnCount());" in source
assert "private int calculateAppGridAvailableWidth()" in source
assert "getResources().getDisplayMetrics().widthPixels" in source
assert "Math.max(dp(112), viewportWidth - dp(28))" in source
assert "int minimumTileWidth = dp(72);" in source
assert "Math.max(1, Math.min(4, columns))" in source
assert "final int cellW = Math.max(dp(1), calculateAppGridAvailableWidth() / columns);" in source
assert "grid.setColumnCount(3)" not in source
assert "private void renderGridBatch(" in source
assert "Math.min(startIndex + 18, visibleApps.size())" in source
assert "grid.post(() -> renderGridBatch(visibleApps, endIndex, generation, query))" in source
assert "gridRenderGeneration" in source
assert "batchBtn.setBackground(batchSelectionSurface(false));" in source
assert "batchBtn.setBackground(batchSelectionSurface(batchMode));" in source
assert "batchBtn.setMinHeight(dp(48));" in source
assert "private android.graphics.drawable.GradientDrawable batchSelectionSurface(boolean active)" in source
assert "active ? UiPalette.accentSurface(this) : UiPalette.surfaceSecondary(this)" in source
assert "active ? UiPalette.accent(this) : UiPalette.border(this)" in source
assert "batchBtn.setBackgroundResource(R.drawable.bg_pill_lightblue)" not in source
assert "new LinearLayout.LayoutParams(dp(48), dp(48))" in source
assert "glp.setMargins(dp(6), dp(6), dp(6), dp(6))" in source
assert "private int dp(int value)" in source and "searchEt.setSingleLine(true)" in source
assert "searchEt.setTextSize(14f)" in source
print("PASS: Add App shows immediate loading, scans launcher packages off the UI thread, and preserves single/batch Clone flows.")


# Add app cards communicate selection beyond a subtle fill tint.
for marker in (
    "final boolean selected = batchMode && batchSelected.contains(app.pkg);",
    "card.setBackground(appCardBackground(selected));",
    "card.setFocusable(true);",
    "card.setSelected(selected);",
    "R.drawable.ic_vv_state_selected",
    "Gravity.TOP | Gravity.END",
    "tv.setMaxLines(2);",
    "tv.setMinHeight(dp(30));",
    "private android.graphics.drawable.GradientDrawable appCardBackground(boolean selected)",
):
    assert marker in source, f"Missing app-card selection affordance: {marker}"
assert "card.getBackground().setTint(UiPalette.accentSurface" not in source
assert "batchSelected.contains(app.pkg)" in source
assert "batchSelected.remove(app.pkg)" in source and "batchSelected.add(app.pkg)" in source
assert "provisionRepository.createClone(app.pkg, app.label, fa" in source
print("PASS: selected-card feedback is presentation-only; batch selection and Clone provisioning remain intact.")


# The approved reference requires four app cards per row on normal phone widths.
def expected_columns(viewport_dp):
    available_dp = max(112, viewport_dp - 28)
    return max(1, min(4, available_dp // 72))

for viewport_dp in (320, 360, 393):
    assert expected_columns(viewport_dp) == 4, (
        f"Expected four app columns at {viewport_dp}dp, got {expected_columns(viewport_dp)}"
    )
assert expected_columns(280) == 3, "Narrow windows must retain a usable three-column fallback"
assert "int minimumTileWidth = dp(72);" in source
assert "card.setPadding(dp(4), dp(12), dp(4), dp(12));" in source
assert "new FrameLayout.LayoutParams(dp(48), dp(48), Gravity.CENTER)" in source
assert "new LinearLayout.LayoutParams(dp(48), dp(48))" in source
assert "tv.setTextSize(10.5f);" in source
assert "tv.setMaxLines(2);" in source and "tv.setEllipsize(TextUtils.TruncateAt.END);" in source
print("PASS: four-column Add grid at 320dp/360dp/393dp; narrow-width fallback and compact centered cards are preserved.")


# P0-01: Add App uses typed outcomes, explicit Android installer result and one-shot handoff.
assert "outcome.failureReason" in source
assert "AsyncCloneProvisionRepository.FailureReason.NEEDS_RUNTIME32" in source
assert "isRuntime32CompanionMissing" not in source
assert 'message.contains("RUNTIME32_COMPANION_NOT_READY_OR_NOT_INSTALLED")' not in source
result_start = source.index("protected void onActivityResult(")
result_end = source.index("protected void onResume()", result_start)
result_handler = source[result_start:result_end]
assert "if (resultCode == RESULT_OK)" in result_handler
assert "retryPendingRuntime32CloneAfterInstall();" in result_handler
assert "completePendingRuntime32Install(fa" in result_handler
retry_start = source.index("private void retryPendingRuntime32CloneAfterInstall()")
retry_end = source.index("private void completePendingRuntime32Install(", retry_start)
retry_handler = source[retry_start:retry_end]
assert "Runtime32EngineClient" not in retry_handler
assert "isReady(" not in retry_handler
assert "Runtime32EngineClient" not in source
assert retry_handler.index("pendingRuntime32App = null;") < retry_handler.index("cloneSingleApp(app, callback, true);")
assert retry_handler.index("pendingRuntime32Callback = null;") < retry_handler.index("cloneSingleApp(app, callback, true);")
assert "private void completePendingRuntime32Install(String failureMessage)" in source
assert "completePendingRuntime32Install(boolean retry" not in source
assert "if (pendingRuntime32Callback != null)" in source
assert "pendingRuntime32Callback = null;" in source
assert "awaitingRuntime32SourcePermission" in result_handler
assert "awaitingRuntime32SourcePermission" in source[source.index("protected void onResume()"):source.index("private android.graphics.drawable.GradientDrawable batchSelectionSurface")]
print("PASS: P0-01 Add App uses typed handoff, relies on the repository's serialized asynchronous readiness gate, and clears pending state before its single retry.")
