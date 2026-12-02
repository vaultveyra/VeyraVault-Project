from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = (root / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")

def method(name, next_name):
    start = source.index("private void " + name + "(")
    end = source.index("private ", start + 20) if next_name is None else source.index("private void " + next_name + "(", start)
    return source[start:end]

# Shared styling is applied only after the dialog is shown, so framework buttons exist.
style = method("showConfirmationDialog", "showBatchUninstallDialog")
for marker in (
    "dialog.show()",
    "UiPalette.surface(this)",
    "UiPalette.textPrimary(this)",
    "UiPalette.textSecondary(this)",
    "fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR",
    "positive.setMinHeight(dp(48))",
    "negative.setMinHeight(dp(48))",
    "neutral.setMinHeight(dp(48))",
    "destructive ? UiPalette.error(this) : UiPalette.accent(this)",
):
    assert marker in style, f"Shared confirmation dialog style missing: {marker}"

batch = method("showBatchUninstallDialog", None)
assert "setMultiChoiceItems(labels, checked" in batch
assert "checked[which] = isChecked" in batch
assert "confirmBatchUninstall(all, checked, selected)" in batch
assert "showConfirmationDialog(dialog, false)" in batch

clear = method("confirmClearCloneData", "confirmUninstallClone")
assert "Permanently clear Clone data?" in clear
assert "این عملیات قابل بازگشت نیست." in clear
assert "This action cannot be undone." in clear
assert "Android/data and potential Android/obb" in clear
assert "Engine.clearCloneData(item.packageName, item.userId)" in clear
assert "EngineOperationQueue.submit(" in clear
assert "showConfirmationDialog(dialog, true)" in clear

single = method("confirmUninstallClone", "confirmBatchUninstall")
assert "Permanently uninstall this Clone?" in single
assert "Engine.isCloneConfirmedAbsent(item.packageName, item.userId)" in single
assert "Engine.uninstallClone(item.packageName, item.userId)" in single
assert "EngineOperationQueue.submit(" in single
assert "repository.removeClone(item.packageName, item.userId" in single
assert single.index("EngineOperationQueue.submit(") < single.index("Engine.uninstallClone(") < single.index("repository.removeClone(")
assert "The Space record was preserved" in single
assert "showConfirmationDialog(dialog, true)" in single

batch_final = method("confirmBatchUninstall", None)
assert "Final confirmation for batch uninstall" in batch_final
assert "Confirm uninstall" in batch_final
assert "runBatchUninstall(all, checked, 0, new int[]{0, 0, 0})" in batch_final
assert "showConfirmationDialog(dialog, true)" in batch_final

# The safety-critical reservation release dialog remains separate and unchanged by this item.
reservations = (root / "app/src/main/java/com/veyravault/space/ui/PendingReservationsActivity.java").read_text(encoding="utf-8")
assert "releaseReservationAfterEngineAbsence(reservation, true" in reservations
assert "latest != Engine.CloneInstallState.ABSENT" in reservations

print("PASS: Spaces selection and destructive confirmation dialogs use semantic, bilingual-aware styling.")
print("PASS: Clone data-loss warnings, Engine queueing, absence checks and registry retention remain guarded.")
