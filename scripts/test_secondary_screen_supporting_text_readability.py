from pathlib import Path


ROOT = Path("app/src/main/java/com/veyravault/space/ui")
IDENTITY = (ROOT / "CloneIdentityDiagnosticsActivity.java").read_text(encoding="utf-8")
ICON = (ROOT / "AppIconNameActivity.java").read_text(encoding="utf-8")
RESERVATIONS = (ROOT / "PendingReservationsActivity.java").read_text(encoding="utf-8")
ABOUT = (ROOT / "AboutActivity.java").read_text(encoding="utf-8")


# About page: multi-line build, feature and permission copy keeps semantic 12sp text.
assert "body.setText(detail);" in ABOUT
assert "body.setTextSize(12f);" in ABOUT
assert "body.setTextColor(UiPalette.textSecondary(this));" in ABOUT
assert "body.setLineSpacing(dp(2), 1f);" in ABOUT
assert "body.setPadding(0, dp(8), 0, 0);" in ABOUT
assert "CompatibilityReportActivity.class" in ABOUT
assert "https://t.me/VaultVeyra" in ABOUT
assert "mailto:Vaultveyra@gmail.com" in ABOUT

# Clone identity diagnostics: all four supporting-text roles are now 12sp.
assert IDENTITY.count("setTextSize(12f);") >= 7
assert "reason.setText((fa ? \"علت: \" : \"Reason: ")" in IDENTITY
assert "scopeNote.setTextSize(12f);" in IDENTITY
assert "detail.setText(detailText);" in IDENTITY
assert "detail.setTextSize(12f);" in IDENTITY
assert "detail.setText(fa" in IDENTITY
assert "CloneIdentityAudit.findCrossPackageCollisions(snapshot)" in IDENTITY
assert "Engine.getKnownVirtualUserIds()" in IDENTITY

# Launcher option metadata: readable supporting label; selection behavior unchanged.
assert "note.setTextSize(12f);" in ICON
assert "note.setTextColor(i == activeIndex" in ICON
assert "AppDisguiseManager.applyDisguise(AppIconNameActivity.this, index)" in ICON
assert "card.setOnClickListener(choose);" in ICON

# Reservation state chip: 12sp while semantic states and safe release guard remain.
assert "chip.setTextSize(12f);" in RESERVATIONS
assert "CONFIRMED ABSENT" in RESERVATIONS
assert "INSTALLED — RESERVED" in RESERVATIONS
assert "UNKNOWN — BLOCKED" in RESERVATIONS
assert "if (item.engineState == Engine.CloneInstallState.ABSENT)" in RESERVATIONS
assert "confirmAndRelease(item.reservation)" in RESERVATIONS

print("PASS: About cards retain semantic 12sp copy with 2dp added line spacing.")
print("PASS: Targeted secondary and status text uses 12sp.")
print("PASS: Clone identity audit, launcher selection and reservation state semantics remain present.")
