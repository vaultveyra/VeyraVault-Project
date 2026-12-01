from pathlib import Path
import re


UI = Path("app/src/main/java/com/veyravault/space/ui/UiPalette.java").read_text(encoding="utf-8")
DAY = Path("app/src/main/res/values/colors.xml").read_text(encoding="utf-8")
NIGHT = Path("app/src/main/res/values-night/colors.xml").read_text(encoding="utf-8")


def java_pair(method):
    match = re.search(
        rf"public static int {re.escape(method)}\(Context context\)\s*\{{\s*"
        r"return color\(context,\s*(0x[0-9A-Fa-f]{8}),\s*(0x[0-9A-Fa-f]{8})\);",
        UI,
    )
    assert match, f"Could not read semantic UiPalette.{method} light/dark values"
    return tuple("#" + value[-6:] for value in match.groups())


def resource_color(xml, name):
    match = re.search(
        rf'<color name="{re.escape(name)}">#([0-9A-Fa-f]{{6}})</color>',
        xml,
    )
    assert match, f"Missing Android color resource: {name}"
    return "#" + match.group(1)


def luminance(value):
    channels = [int(value[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(foreground, background):
    first, second = luminance(foreground), luminance(background)
    return (max(first, second) + 0.05) / (min(first, second) + 0.05)


def require_aa(label, foreground, backgrounds):
    for background in backgrounds:
        ratio = contrast(foreground, background)
        assert ratio >= 4.5, (
            f"{label} contrast regression: {foreground} on {background} = {ratio:.2f}:1"
        )


page = java_pair("page")
surface = java_pair("surface")
secondary_surface = java_pair("surfaceSecondary")
muted = java_pair("muted")
success = java_pair("success")
success_surface = java_pair("successSurface")
accent = java_pair("accent")
accent_surface = java_pair("accentSurface")

# Java palette and Android resource values must remain synchronized in both themes.
assert resource_color(DAY, "text_muted") == muted[0]
assert resource_color(NIGHT, "text_muted") == muted[1]
assert resource_color(DAY, "status_success") == success[0]
assert resource_color(NIGHT, "status_success") == success[1]
assert resource_color(DAY, "primary_blue") == accent[0]
assert resource_color(NIGHT, "primary_blue") == accent[1]

# WCAG AA normal-text contrast for the shared muted and success semantic roles.
require_aa("Light muted", muted[0], (page[0], secondary_surface[0], surface[0]))
require_aa("Dark muted", muted[1], (page[1], secondary_surface[1], surface[1]))
require_aa("Light accent", accent[0], (accent_surface[0],))
require_aa("Dark accent", accent[1], (accent_surface[1],))
require_aa(
    "Light success",
    success[0],
    (success_surface[0], page[0], secondary_surface[0], surface[0]),
)
require_aa(
    "Dark success",
    success[1],
    (success_surface[1], page[1], secondary_surface[1], surface[1]),
)

print("PASS: Java semantic muted/success values match Android day/night resources.")
print("PASS: Light and dark muted/success/accent text pairs meet WCAG AA 4.5:1 on reviewed semantic surfaces.")
