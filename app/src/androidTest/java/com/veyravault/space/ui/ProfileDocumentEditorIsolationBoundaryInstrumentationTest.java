package com.veyravault.space.ui;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.junit.Test;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.assertFalse;

/**
 * Read-only rendering test for the Global profile editor's Isolation Boundary panel.
 *
 * The editor loads Global profile data but this test never presses a write/reset control.
 * Clone mode uses the same buildEditor() method and is guarded by the source contract;
 * opening Clone mode would also reconcile its Engine location hook, so this test does not
 * create a synthetic Clone or mutate Engine state.
 */
@RunWith(AndroidJUnit4.class)
public final class ProfileDocumentEditorIsolationBoundaryInstrumentationTest {

    @Test(timeout = 45000L)
    public void globalEditorRendersTruthfulIsolationBoundaryFromLiveRegistry() throws Exception {
        Instrumentation instrumentation = InstrumentationRegistry.getInstrumentation();
        Context targetContext = instrumentation.getTargetContext();
        Instrumentation.ActivityMonitor monitor = instrumentation.addMonitor(
                ProfileDocumentEditorActivity.class.getName(), null, false);
        Activity activity = null;
        try {
            Intent intent = new Intent(targetContext, ProfileDocumentEditorActivity.class);
            intent.putExtra("mode_global", true);
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            targetContext.startActivity(intent);

            activity = instrumentation.waitForMonitorWithTimeout(monitor, 15000L);
            assertNotNull("Global profile editor Activity did not launch", activity);

            long deadline = SystemClock.elapsedRealtime() + 15000L;
            String panelText = "";
            boolean persian = false;
            while (SystemClock.elapsedRealtime() < deadline) {
                panelText = readPanelTextWithTimeout(activity, 2000L);
                persian = panelText.contains("مرز ایزوله‌سازی");
                if (panelText.contains("PARTIAL / NOT FULLY VERIFIED")
                        && (persian || panelText.contains("Isolation Boundary"))) {
                    break;
                }
                if (activity.isFinishing() || activity.isDestroyed()) break;
                SystemClock.sleep(50L);
            }

            assertTrue("Isolation Boundary panel heading must render in the selected language",
                    panelText.contains("مرز ایزوله‌سازی") || panelText.contains("Isolation Boundary"));
            assertTrue("The overall status must remain explicitly partial",
                    panelText.contains("PARTIAL / NOT FULLY VERIFIED"));
            assertTrue("The rendered panel must use the live 105-field registry total",
                    panelText.contains("105"));
            assertTrue("The adapter-backed process and Engine counts must be displayed",
                    panelText.contains("(2") && panelText.contains("(3"));
            assertTrue("The persistent AccountManager scope blocker must be disclosed",
                    panelText.contains("AccountManager"));
            assertTrue("The real network egress boundary must be disclosed",
                    panelText.contains("public IP") || panelText.contains("IP عمومی"));
            assertTrue("Host-derived or fixed system-hook limitations must be disclosed",
                    panelText.contains("host-derived or fixed values")
                            || panelText.contains("مقدار میزبان یا مقدار ثابت"));
            assertTrue("Safe Defaults must not be described as a universal API firewall",
                    panelText.contains("does not block every Android API")
                            || panelText.contains("مانع دسترسی همه APIهای اندروید"));
            assertFalse("The panel must not claim complete protection",
                    panelText.toLowerCase(java.util.Locale.ROOT).contains("fully protected")
                            || panelText.toLowerCase(java.util.Locale.ROOT)
                                    .contains("all data is protected"));
        } finally {
            if (activity != null) {
                final Activity active = activity;
                new Handler(active.getMainLooper()).post(new Runnable() {
                    @Override public void run() {
                        if (!active.isFinishing()) active.finish();
                    }
                });
            }
            instrumentation.removeMonitor(monitor);
        }
    }

    private static String readPanelTextWithTimeout(Activity activity, long timeoutMillis)
            throws InterruptedException {
        final AtomicReference<String> result = new AtomicReference<>("");
        final CountDownLatch completed = new CountDownLatch(1);
        Handler main = new Handler(Looper.getMainLooper());
        boolean posted = main.post(new Runnable() {
            @Override public void run() {
                try {
                    View decor = activity.getWindow() == null
                            ? null : activity.getWindow().getDecorView();
                    View panel = findIsolationPanel(decor);
                    result.set(collectText(panel));
                } finally {
                    completed.countDown();
                }
            }
        });
        if (!posted) {
            throw new AssertionError("Could not post the bounded View-tree read to the UI thread.");
        }
        if (!completed.await(timeoutMillis, TimeUnit.MILLISECONDS)) {
            throw new AssertionError("Timed out waiting for the Activity main thread to expose the panel.");
        }
        return result.get();
    }

    private static View findIsolationPanel(View view) {
        if (view == null) return null;
        if (view instanceof TextView) {
            CharSequence text = ((TextView) view).getText();
            if (text != null && (text.toString().contains("Isolation Boundary")
                    || text.toString().contains("مرز ایزوله‌سازی"))) {
                return view.getParent() instanceof View
                        ? (View) view.getParent() : view;
            }
        }
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                View found = findIsolationPanel(group.getChildAt(i));
                if (found != null) return found;
            }
        }
        return null;
    }

    private static String collectText(View view) {
        if (view == null) return "";
        StringBuilder out = new StringBuilder();
        if (view instanceof TextView) {
            CharSequence text = ((TextView) view).getText();
            if (text != null) out.append(text).append('\n');
        }
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                out.append(collectText(group.getChildAt(i))).append('\n');
            }
        }
        return out.toString();
    }
}
