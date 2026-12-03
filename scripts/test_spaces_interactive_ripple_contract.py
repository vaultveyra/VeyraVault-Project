from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = (root / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")


def method_body(text: str, signature: str) -> str:
    start = text.index(signature)
    brace = text.index("{", start)
    depth = 0
    for index in range(brace, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[brace + 1:index]
    raise AssertionError(f"Unclosed method: {signature}")


helper = method_body(source, "private android.graphics.drawable.Drawable createSpacesInteractionRipple(")
for marker in (
    "new android.graphics.drawable.GradientDrawable()",
    "mask.setColor(android.graphics.Color.WHITE)",
    "mask.setCornerRadius(dp(cornerRadiusDp))",
    "new android.graphics.drawable.RippleDrawable(",
    "ColorStateList.valueOf(UiPalette.accentSurface(this))",
    "new android.graphics.drawable.ColorDrawable(android.graphics.Color.TRANSPARENT)",
    "mask",
):
    assert marker in helper, f"Shared Spaces ripple helper missing: {marker}"

space_card = method_body(source, "private SpaceCardRender buildSpaceCard(")
clone_cell = method_body(source, "private View buildCloneCell(")
assert "card.setBackground(spaceCardBackground())" in space_card, "Outer Space card surface must remain unchanged"
assert "header.setBackground(createSpacesInteractionRipple(12))" in space_card
assert "header.setMinimumHeight(dp(48))" in space_card
assert "header.setFocusable(true)" in space_card
assert "header.setContentDescription(fa" in space_card
assert "header.setOnClickListener(v ->" in space_card
assert "repository.setSpaceCollapsed(spaceNum, !collapsed" in space_card

assert "iconFrame.setBackground(createSpacesInteractionRipple(16))" in clone_cell
assert "iconFrame.setOnClickListener(" in clone_cell
assert "launchRepository.launchClone(item.packageName, item.userId" in clone_cell
assert "iconFrame.setEnabled(false)" in clone_cell
assert "iconFrame.setEnabled(true)" in clone_cell

assert "overflowTarget.setBackground(createSpacesInteractionRipple(14))" in clone_cell
assert "overflowTarget.setMinimumWidth(dp(48))" in clone_cell
assert "overflowTarget.setMinimumHeight(dp(48))" in clone_cell
assert "overflowTarget.setFocusable(true)" in clone_cell
assert "overflowTarget.setContentDescription(fa" in clone_cell
overflow_handler = method_body(clone_cell, "overflowTarget.setOnClickListener(v ->")
cleanup_unavailable = overflow_handler.index(
    "if (cleanupJournalUnavailable) showCleanupJournalUnavailable(item);"
)
cleanup_lookup = overflow_handler.index(
    "CloneStore.CleanupStage currentCleanupStage = getCloneCleanupStage(item);"
)
pending_cleanup = overflow_handler.index(
    "if (currentCleanupStage != null) showPendingCleanupDialog(item, currentCleanupStage);"
)
open_options = overflow_handler.index("else showCloneConfigBottomSheet(item);")
assert cleanup_unavailable < cleanup_lookup < pending_cleanup < open_options

# Existing data, Engine queue, staged rendering and action sheet routing remain present.
for marker in (
    "EngineOperationQueue.submit(() -> Engine.isGmsInstalled(uid)",
    "Engine.setGmsEnabled(uid, next)",
    "spacesRenderHandler.postDelayed(",
    "renderCloneTilesBatch(",
    "repository.loadClones(cloneResult ->",
    "repository.loadCollapsedSpaces(collapsedResult ->",
    "showCloneConfigBottomSheet(item)",
    "confirmUninstallClone(item)",
    "confirmClearCloneData(item)",
):
    assert marker in source, f"Existing Spaces behavior marker missing: {marker}"

print("PASS: Space header, Clone launch and Clone options use semantic rounded RippleDrawable feedback.")
print("PASS: Existing 48dp touch targets, accessibility, callbacks, persistence and Engine/repository flows remain present.")
