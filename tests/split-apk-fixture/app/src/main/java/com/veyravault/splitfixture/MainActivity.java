package com.veyravault.splitfixture;

import android.app.Activity;
import android.content.Context;
import android.os.Bundle;
import android.widget.TextView;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;

public final class MainActivity extends Activity {
    public static final String RESULT_FILE = "split-e2e-result.txt";
    public static final String EXPECTED = "FEATURE_SPLIT_E2E_PASS";
    public static final String LAUNCH_COUNT_FILE = "split-e2e-launch-count.txt";

    private void recordLaunchCount() {
        int previous = 0;
        File counter = new File(getFilesDir(), LAUNCH_COUNT_FILE);
        if (counter.isFile()) {
            try (FileInputStream input = openFileInput(LAUNCH_COUNT_FILE)) {
                byte[] data = new byte[32];
                int count = input.read(data);
                if (count <= 0) throw new IllegalStateException("EMPTY_LAUNCH_COUNTER");
                previous = Integer.parseInt(new String(data, 0, count, StandardCharsets.UTF_8).trim());
            } catch (Exception malformedCounter) {
                previous = -1000;
            }
        }
        try (FileOutputStream output = openFileOutput(LAUNCH_COUNT_FILE, MODE_PRIVATE)) {
            output.write(Integer.toString(previous + 1).getBytes(StandardCharsets.UTF_8));
            output.flush();
            output.getFD().sync();
        } catch (Exception ignored) {
            // The E2E test requires the durable count to advance across process restarts.
        }
    }

    private static native int baseNativeProbe();

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        recordLaunchCount();
        String result;
        try {
            // The base JNI library is packaged in an ABI configuration split and must be
            // extracted from the complete APK set into the Clone's native library directory.
            System.loadLibrary("splitfixture");
            if (baseNativeProbe() != 1107) {
                throw new IllegalStateException("BASE_NATIVE_LIBRARY_UNAVAILABLE");
            }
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
