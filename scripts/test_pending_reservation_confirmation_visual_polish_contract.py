#!/usr/bin/env python3
"""Guard the safety-critical pending reservation confirmation dialog's visual polish."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTIVITY = (ROOT / "app/src/main/java/com/veyravault/space/ui/PendingReservationsActivity.java").read_text(encoding="utf-8")


def method_body(source: str, signature: str) -> str:
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[brace + 1:index]
    raise AssertionError("Unclosed method: " + signature)


release = method_body(
    ACTIVITY,
    "private void confirmAndRelease(CloneStore.CloneReservation reservation)",
)

# Verify the actual Window background expression while ignoring Java line wrapping.
assert "dialog.getWindow().setBackgroundDrawable(" in release
background_start = release.index("dialog.getWindow().setBackgroundDrawable(")
background_end = release.index(";", background_start)
background_expression = release[background_start:background_end]
assert "new android.graphics.drawable.ColorDrawable(" in background_expression
assert "UiPalette.surface(this)" in background_expression

# The user-facing safety explanation and action labels remain exact and bilingual.
for copy in (
    "آزادسازی رزرو شناسه؟",
    "Release this ID reservation?",
    "وضعیت موتور دوباره بررسی می‌شود. فقط اگر نبودن بسته تأیید شود، رزرو آزاد خواهد شد. این کار هیچ برنامه‌ای را حذف نمی‌کند و به داده‌های کلون یا نشست‌ها دست نمی‌زند.",
    "Engine status will be checked again. The reservation is released only if the package is still confirmed absent. This does not uninstall an app or alter clone/session data.",
    "تأیید و بررسی",
    "Confirm and recheck",
    "انصراف",
    "Cancel",
):
    assert copy in release, f"Missing or changed safety copy: {copy}"

# Dialog is created, shown so framework widgets exist, then styled.
assert ".create();" in release
assert release.index(".create();") < release.index("dialog.show();")
assert release.index("dialog.show();") < release.index("dialog.getWindow()")
for marker in (
        "UiPalette.textPrimary(this)",
    "UiPalette.textSecondary(this)",
    "fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR",
    "positive.setMinHeight(dp(48))",
    "negative.setMinHeight(dp(48))",
    "positive.setTextColor(UiPalette.accent(this))",
    "negative.setTextColor(UiPalette.muted(this))",
):
    assert marker in release, f"Dialog styling missing: {marker}"

# Consent, queue, fresh Engine check, fail-closed gate and explicit repository consent remain.
assert "setPositiveButton" in release
assert "EngineOperationQueue.execute(() ->" in release
assert "Engine.getCloneInstallState(" in release
assert "latest != Engine.CloneInstallState.ABSENT" in release
queue_task = release.index("EngineOperationQueue.execute(() ->")
latest_query = release.index("Engine.getCloneInstallState(")
latest_guard = release.index("latest != Engine.CloneInstallState.ABSENT")
release_call = release.index("repository.releaseReservationAfterEngineAbsenceOnEngineQueue(")
assert queue_task < latest_query < latest_guard < release_call
assert "Engine.CloneInstallState.UNKNOWN" in release
assert "refreshReservations();" in release
assert "isFinishing() || isDestroyed()" in release

print("PASS: Pending reservation confirmation retains exact bilingual safety copy.")
print("PASS: Day/Night semantic dialog styling, RTL/LTR direction and 48dp actions are present.")
print("PASS: Explicit consent, fresh Engine ABSENT gate and token-bound repository release remain guarded.")
