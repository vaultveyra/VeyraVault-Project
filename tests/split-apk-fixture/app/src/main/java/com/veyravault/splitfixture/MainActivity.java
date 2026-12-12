package com.veyravault.splitfixture;

import android.app.Activity;
import android.content.Context;
import android.os.Bundle;
import android.widget.TextView;

import java.io.FileOutputStream;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;

public final class MainActivity extends Activity {
    public static final String RESULT_FILE = "split-e2e-result.txt";
    public static final String EXPECTED = "FEATURE_SPLIT_E2E_PASS";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        String result;
        try {
            // Keep the feature class out of the base module's compile-time dependency graph.
            // The Engine must expose every installed split DEX path to this process.
            Class<?> probe = Class.forName(
                    "com.veyravault.splitfixture.feature.SplitProbe");
            Method read = probe.getMethod("readFeatureResource", Context.class);
            Object value = read.invoke(null, this);
            result = value instanceof String ? (String) value : "FAIL:FEATURE_RESULT_TYPE_INVALID";
            if (!EXPECTED.equals(result)) result = "FAIL:" + result;
        } catch (Throwable failure) {
            Throwable cause = failure.getCause();
            String type = failure.getClass().getSimpleName();
            if (cause != null) type += "_CAUSE_" + cause.getClass().getSimpleName();
            result = "FAIL:" + type;
        }

        try (FileOutputStream output = openFileOutput(RESULT_FILE, MODE_PRIVATE)) {
            output.write(result.getBytes(StandardCharsets.UTF_8));
            output.flush();
            output.getFD().sync();
        } catch (Exception ignored) {
            // The test will fail because the expected completion marker is absent.
        }

        TextView view = new TextView(this);
        view.setText(result);
        setContentView(view);
    }
}
