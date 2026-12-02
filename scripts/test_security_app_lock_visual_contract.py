#!/usr/bin/env python3
"""Protect semantic styling and accessibility of security/settings and lock-entry screens."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = (ROOT / "app/src/main/java/com/veyravault/space/ui/SecuritySettingsActivity.java").read_text(encoding="utf-8")
LOCK = (ROOT / "app/src/main/java/com/veyravault/space/ui/SecurityLockActivity.java").read_text(encoding="utf-8")
BASE = (ROOT / "app/src/main/java/com/veyravault/space/ui/BaseActivity.java").read_text(encoding="utf-8")


# Shared base applies locale direction before child screens construct their UI.
assert "LocaleHelper.isPersian(this) ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR" in BASE
assert "getWindow().getDecorView().setLayoutDirection(" in BASE

# Security settings: semantic page/cards, accessible anti-uninstall control and lock-timeout choices.
for marker in (
    "UiPalette.page(this)",
    "createVeyraDetailHeader(fa,",
    "UiPalette.surfaceElevated(this)",
    "UiPalette.border(this)",
    "UiPalette.textPrimary(this)",
    "UiPalette.textSecondary(this)",
    "antiUninstallSwitch.setButtonTintList(veyraSelectionTint())",
    "antiUninstallSwitch.setMinHeight(dp(48))",
    "styleVeyraPrimaryAction(btnPattern)",
    "styleVeyraSecondaryAction(btnPin)",
    "styleVeyraWarningAction(btnDisableLock)",
    "backgroundTimeoutChoices.setOrientation(RadioGroup.VERTICAL)",
    "option.setMinHeight(dp(52))",
    "option.setButtonTintList(veyraSelectionTint())",
    "UiPalette.accentSurface(this)",
    "UiPalette.surfaceSecondary(this)",
    "new RippleDrawable(",
):
    assert marker in SETTINGS, f"Security settings visual contract missing: {marker}"

# Security lock: semantic surfaces, readable content descriptions and bounded touch targets.
for marker in (
    "scroll.setFillViewport(true)",
    "root.setBackgroundColor(UiPalette.page(this))",
    "cardSurface.setColor(UiPalette.surfaceElevated(this))",
    "cardSurface.setStroke(dp(1), UiPalette.border(this))",
    "shield.setColorFilter(UiPalette.accent(this))",
    "shield.setContentDescription(",
    "patternView.setContentDescription(",
    "pinInput.setInputType(InputType.TYPE_CLASS_NUMBER",
    "InputType.TYPE_NUMBER_VARIATION_PASSWORD",
    "pinInput.setMinHeight(dp(60))",
    "btn.setMinHeight(dp(50))",
    "operationStatus.setAccessibilityLiveRegion(TextView.ACCESSIBILITY_LIVE_REGION_POLITE)",
):
    assert marker in LOCK, f"Security lock visual/accessibility contract missing: {marker}"

# Protect core credential constraints and asynchronous handling from cosmetic regressions.
for marker in (
    "patternString.length() < 4",
    "pin.length() < 4",
    "credentialExecutor.execute(",
    "++credentialGeneration",
    "SecurityManager.setLockCredential(appContext, mode, rawSecret)",
    "SecurityManager.verifyLockCredential(appContext, mode, rawSecret)",
    "credentialExecutor.shutdownNow()",
):
    assert marker in LOCK, f"Security behavior guard missing: {marker}"

# The settings screen's policy controls remain wired to the existing policy API.
for marker in (
    "VaultDeviceAdminReceiver.setAntiUninstallEnabled",
    "AppLockPolicy.setBackgroundTimeoutSeconds(",
    "SecurityManager.setLockCredential(SecuritySettingsActivity.this, SecurityManager.MODE_NONE",
):
    assert marker in SETTINGS, f"Security policy wiring missing: {marker}"

print("PASS: Security settings use semantic cards, actions and timeout option surfaces.")
print("PASS: Lock-entry screen retains semantic styling, accessibility and responsive scroll container.")
print("PASS: Credential validation, async verification and security policy wiring remain guarded.")
