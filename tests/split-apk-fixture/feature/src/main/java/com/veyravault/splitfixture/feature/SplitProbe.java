package com.veyravault.splitfixture.feature;

import android.content.Context;

public final class SplitProbe {
    private SplitProbe() { }

    public static String readFeatureResource(Context context) {
        return context.getString(R.string.feature_probe);
    }
}
