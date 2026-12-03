from pathlib import Path

root = Path(__file__).resolve().parents[1]
main = (root / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
location = (root / "app/src/main/java/com/veyravault/space/ui/SetLocationActivity.java").read_text(encoding="utf-8")

# Clone rename: semantic Day/Night surface, bilingual controls and preserved commit-aware mutation.
rename = main.split("private void showRenameDialog(", 1)[1].split(
    "private void showPerCloneDeviceIdentityDialog(", 1
)[0]
for marker in (
    "UiPalette.surface(this)",
    "UiPalette.textPrimary(this)",
    "UiPalette.muted(this)",
    "UiPalette.accent(this)",
    "fa ? \"نام جدید Clone\" : \"New Clone name\"",
    "fa ? \"ذخیره نام\" : \"Save name\"",
    "fa ? \"انصراف\" : \"Cancel\"",
    "setMinHeight(dp(48))",
    "setSingleLine(true)",
    "setText(item.displayName)",
    "String n = et.getText().toString().trim();",
    "if (n.isEmpty()) return;",
    "repository.upsertClone(item, result ->",
    "item.displayName = previousName;",
    "refreshSpaces();",
):
    assert marker in rename, f"Clone rename dialog contract missing: {marker}"
assert "setView(inputSurface)" in rename
assert "dialog.getButton(AlertDialog.BUTTON_POSITIVE)" in rename
assert "dialog.getButton(AlertDialog.BUTTON_NEGATIVE)" in rename

# City selection keeps the catalog order and the manual-input row at index zero.
cities = location.split("private void showCitiesDialog()", 1)[1].split("\n    }\n}", 1)[0]
for marker in (
    "LocationProfileCatalog.all()",
    "names[0] = fa ? \"ورود دستی مختصات (Lat, Lng)\" : \"Manual Coordinates Input\";",
    "names[i + 1] = cities.get(i).displayName;",
    "new android.widget.ArrayAdapter<String>",
    "row.setMinHeight(dp(48))",
    "UiPalette.textPrimary(SetLocationActivity.this)",
    "UiPalette.surfaceSecondary(SetLocationActivity.this)",
    "setAdapter(adapter,",
    "if (which == 0)",
    "selectCity(cities.get(which - 1));",
    "cityList.setDividerHeight(dp(1))",
):
    assert marker in cities, f"City picker contract missing: {marker}"
assert ".setItems(names" not in cities, "Default platform city rows must not return."

# Manual coordinates are bilingual while retaining the original comma-split and Double parsing path.
for marker in (
    "coordinateExample.setText(fa",
    '? "نمونه: 1.3588, 103.8742"',
    ': "Example: 1.3588, 103.8742");',
    "fa ? \"عرض جغرافیایی، طول جغرافیایی\" : \"Latitude, Longitude\"",
    "fa ? \"تأیید\" : \"OK\"",
    "fa ? \"انصراف\" : \"Cancel\"",
    'String[] p = et.getText().toString().split(",");',
    "Double.parseDouble(p[0].trim())",
    "Double.parseDouble(p[1].trim())",
    "updateSelectedPoint(",
    'fa ? \"فرمت مختصات معتبر نیست.\" : \"Invalid coordinate format.\"',
    "UiPalette.surface(SetLocationActivity.this)",
    "UiPalette.accent(SetLocationActivity.this)",
):
    assert marker in cities, f"Manual coordinate dialog contract missing: {marker}"

print("PASS: Rename, city selection and manual-coordinate dialogs use semantic bilingual surfaces.")
print("PASS: Clone persistence rollback, city ordering/index mapping and coordinate parsing remain guarded.")
