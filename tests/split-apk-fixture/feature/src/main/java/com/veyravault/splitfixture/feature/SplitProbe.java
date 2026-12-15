package com.veyravault.splitfixture.feature;

import android.content.Context;

public final class SplitProbe {
    private SplitProbe() { }

    private static native int featureNativeProbe();

    public static String readFeatureResource(Context context) {
        try {
            // This feature-module library is delivered in its ABI configuration split.
            System.loadLibrary("featureprobe");
            if (featureNativeProbe() != 2209) return "FEATURE_NATIVE_PROBE_FAILED";
            return context.getString(R.string.feature_probe);
        } catch (Throwable failure) {
            return "FEATURE_NATIVE_LOAD_FAILED_" + failure.getClass().getSimpleName();
        }
    }
}
