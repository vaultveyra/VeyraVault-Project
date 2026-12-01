from pathlib import Path
import xml.etree.ElementTree as ET


ROOT = Path("app/src/main/res")
RESOURCE_FILES = {
    "default": ROOT / "values" / "strings.xml",
    "fa": ROOT / "values-fa" / "strings.xml",
    "en": ROOT / "values-en" / "strings.xml",
}


def read_string_names(locale, path):
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as error:
        raise AssertionError(f"{locale}: invalid or unreadable XML at {path}: {error}") from error

    assert root.tag == "resources", f"{locale}: expected <resources> root in {path}"
    names = []
    for element in root.findall("string"):
        name = element.get("name")
        assert name, f"{locale}: <string> without a name in {path}"
        names.append(name)

    duplicates = sorted({name for name in names if names.count(name) > 1})
    assert not duplicates, f"{locale}: duplicate string resource names: {duplicates}"
    return set(names)


resource_names = {
    locale: read_string_names(locale, path)
    for locale, path in RESOURCE_FILES.items()
}

baseline = resource_names["default"]
for locale in ("fa", "en"):
    missing = sorted(baseline - resource_names[locale])
    extra = sorted(resource_names[locale] - baseline)
    assert not missing and not extra, (
        f"{locale}: string resource key mismatch; "
        f"missing={missing}, extra={extra}"
    )

print(
    "PASS: default, Persian and English string resources are valid XML "
    "with unique, identical key sets."
)
print(f"PASS: {len(baseline)} localized string keys are present in all three files.")
