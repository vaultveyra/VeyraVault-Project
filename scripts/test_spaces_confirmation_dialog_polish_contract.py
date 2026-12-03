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
assert "formatCloneTargetIdentity(item)" in single
assert ".setNegativeButton(" in single and ".setPositiveButton(" in single
assert "executeCloneUninstall(item)" in single
assert "Engine.isCloneConfirmedAbsent(" not in single
assert "Engine.uninstallClone(" not in single
assert "repository.removeClone(" not in single
assert "showConfirmationDialog(dialog, true)" in single

# The dialog delegates into the durable, serialized exact-identity cleanup transaction.
execute_single = method("executeCloneUninstall", "confirmBatchUninstall")
assert "EngineOperationQueue.submit(" in execute_single
assert "requestExactCloneUninstall(item)" in execute_single
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in execute_single
assert "CloneUninstallDispatch.ENGINE_FAILED" in execute_single
assert "engineFailure != null || dispatch == null" in execute_single
assert "repository.resumeCloneCleanup(item.packageName, item.userId" in execute_single
assert execute_single.index("EngineOperationQueue.submit(") < execute_single.index(
    "requestExactCloneUninstall(item)"
) < execute_single.index("repository.resumeCloneCleanup(item.packageName, item.userId")
assert "the Clone record was preserved." in execute_single
assert "the Clone record and ID were preserved." in execute_single
assert "the Clone record remains reserved to prevent ID reuse." in execute_single

# Intent, state check, UNKNOWN/ABSENT gates and exact Engine dispatch live in one helper.
request_start = source.index("private CloneUninstallDispatch requestExactCloneUninstall(")
request_end = source.index("private String formatCloneTargetIdentity(", request_start)
request_uninstall = source[request_start:request_end]
assert "CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)" in request_uninstall
assert "Engine.getCloneInstallState(item.packageName, item.userId)" in request_uninstall
assert "if (state == Engine.CloneInstallState.UNKNOWN) return CloneUninstallDispatch.ENGINE_UNKNOWN;" in request_uninstall
assert "if (state == Engine.CloneInstallState.ABSENT) return CloneUninstallDispatch.ALREADY_ABSENT;" in request_uninstall
assert "Engine.uninstallClone(item.packageName, item.userId)" in request_uninstall
assert request_uninstall.index("CloneStore.requestCloneCleanup(") < request_uninstall.index(
    "Engine.getCloneInstallState("
) < request_uninstall.index("Engine.uninstallClone(")
assert "Engine.isCloneConfirmedAbsent(" not in source

batch_final = method("confirmBatchUninstall", None)
assert "Final confirmation for batch uninstall" in batch_final
assert "Confirm uninstall" in batch_final
assert "runBatchUninstall(all, checked, 0, new int[]{0, 0, 0, 0, 0})" in batch_final
assert "showConfirmationDialog(dialog, true)" in batch_final

# The safety-critical reservation release dialog remains separate and unchanged by this item.
reservations = (root / "app/src/main/java/com/veyravault/space/ui/PendingReservationsActivity.java").read_text(encoding="utf-8")
release_start = reservations.index("private void confirmAndRelease(")
release_end = reservations.index("private android.graphics.drawable.GradientDrawable statusSurface(", release_start)
release_dialog = reservations[release_start:release_end]
assert "EngineOperationQueue.execute(() -> {" in release_dialog
assert "Engine.getCloneInstallState(" in release_dialog
assert "reservation.getPackageName(), reservation.getUserId()" in release_dialog
assert "if (latest != Engine.CloneInstallState.ABSENT)" in release_dialog
assert "repository.releaseReservationAfterEngineAbsenceOnEngineQueue(" in release_dialog
assert "reservation, true" in release_dialog
assert release_dialog.index("EngineOperationQueue.execute(") < release_dialog.index(
    "Engine.getCloneInstallState("
) < release_dialog.index("if (latest != Engine.CloneInstallState.ABSENT)") < release_dialog.index(
    "repository.releaseReservationAfterEngineAbsenceOnEngineQueue("
)

print("PASS: Spaces selection and destructive confirmation dialogs use semantic, bilingual-aware styling.")
print("PASS: Clone data-loss warnings, Engine queueing, absence checks and registry retention remain guarded.")
