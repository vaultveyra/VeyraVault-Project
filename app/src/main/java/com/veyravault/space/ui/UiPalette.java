package com.veyravault.space.ui;

import android.content.Context;
import android.content.res.Configuration;
import android.graphics.Color;

/**
 * Semantic colors for the VeyraVault dual-theme design system.
 * Light uses lavender/royal-blue/navy; dark uses midnight-indigo/electric-blue/violet.
 * Keep visual roles semantic so the same screen remains consistent in both themes.
 */
public final class UiPalette {
    private UiPalette() { }

    public static boolean isDark(Context context) {
        int night = context.getResources().getConfiguration().uiMode
                & Configuration.UI_MODE_NIGHT_MASK;
        return night == Configuration.UI_MODE_NIGHT_YES;
    }

    public static int page(Context context) {
        return color(context, 0xFFF4F2FF, 0xFF080D2B);
    }

    public static int surface(Context context) {
        return color(context, 0xFFFFFFFF, 0xFF151D49);
    }

    public static int surfaceSecondary(Context context) {
        return color(context, 0xFFEDEBFF, 0xFF202957);
    }

    /** Slightly elevated card surface; deliberately avoids blur/large bitmap effects. */
    public static int surfaceElevated(Context context) {
        return color(context, 0xFFFFFFFF, 0xFF1B2455);
    }

    public static int textPrimary(Context context) {
        return color(context, 0xFF111B5E, 0xFFF4F6FF);
    }

    public static int textSecondary(Context context) {
        return color(context, 0xFF35447C, 0xFFD4DBFA);
    }

    public static int muted(Context context) {
        return color(context, 0xFF5D699D, 0xFFA3AEDB);
    }

    /** Primary electric/royal blue action and active state. */
    public static int accent(Context context) {
        return color(context, 0xFF1D4ED8, 0xFF9CB2FF);
    }

    /** Secondary violet used sparingly for profile identity and secondary emphasis. */
    public static int accentSecondary(Context context) {
        return color(context, 0xFF7048D8, 0xFFAD8BFF);
    }

    /** Restrained cyan highlight for informational accents, never for success states. */
    public static int accentTertiary(Context context) {
        return color(context, 0xFF168DBA, 0xFF65D4ED);
    }

    public static int accentSurface(Context context) {
        return color(context, 0xFFE4E9FF, 0xFF25336E);
    }

    public static int accentSecondarySurface(Context context) {
        return color(context, 0xFFF0E8FF, 0xFF352A68);
    }

    public static int onAccent(Context context) {
        return isDark(context) ? 0xFF080D2B : Color.WHITE;
    }

    public static int success(Context context) {
        return color(context, 0xFF147A47, 0xFF62D69A);
    }

    public static int successSurface(Context context) {
        return color(context, 0xFFDDF7E8, 0xFF173F37);
    }

    public static int warning(Context context) {
        return color(context, 0xFF9A5A08, 0xFFFFCF70);
    }

    public static int warningSurface(Context context) {
        return color(context, 0xFFFFF1D5, 0xFF4A351D);
    }

    public static int error(Context context) {
        return color(context, 0xFFB42335, 0xFFFF9DA8);
    }

    public static int errorSurface(Context context) {
        return color(context, 0xFFFFE4E7, 0xFF4B2430);
    }

    public static int border(Context context) {
        return color(context, 0xFFD9DDF7, 0xFF354071);
    }

    public static int divider(Context context) {
        return color(context, 0xFFD5D9F3, 0xFF303A69);
    }

    /** Maps legacy UI hex values onto semantic colors while retaining unknown status colors. */
    public static int fromLegacyHex(Context context, String value) {
        if (value == null) return textPrimary(context);
        switch (value.toUpperCase(java.util.Locale.ROOT)) {
            case "#FFFFFF": return surface(context);
            case "#F3F5F9":
            case "#F4F6FB":
            case "#F4F2FF": return page(context);
            case "#F3F4F6":
            case "#E5E7EB":
            case "#EDEBFF": return surfaceSecondary(context);
            case "#DBEAFE":
            case "#E8EEFF":
            case "#E4E9FF": return accentSurface(context);
            case "#111827":
            case "#1F2937":
            case "#111B5E": return textPrimary(context);
            case "#374151":
            case "#4B5563":
            case "#35447C": return textSecondary(context);
            case "#6B7280":
            case "#9CA3AF":
            case "#6571A6": return muted(context);
            case "#2563EB":
            case "#245CF7":
            case "#1D4ED8": return accent(context);
            case "#7C3AED":
            case "#7048D8": return accentSecondary(context);
            case "#065F46":
            case "#15803D":
            case "#16834D": return success(context);
            case "#D1FAE5":
            case "#DDF7E8": return successSurface(context);
            case "#92400E":
            case "#B45309":
            case "#9A5A08": return warning(context);
            case "#B91C1C":
            case "#B42335": return error(context);
            default:
                try {
                    return Color.parseColor(value);
                } catch (IllegalArgumentException invalid) {
                    return textPrimary(context);
                }
        }
    }

    private static int color(Context context, int light, int dark) {
        return isDark(context) ? dark : light;
    }
}
