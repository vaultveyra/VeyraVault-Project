package com.veyravault.space.ui;

import android.app.Activity;
import android.app.Application;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;
import android.view.FrameMetrics;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.TextView;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import com.veyravault.space.core.LocaleHelper;
import com.veyravault.space.core.ProfileFieldRegistry;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

/**
 * Read-only observational baseline for Global profile-editor startup and rendering.
 *
 * This test records launch-to-panel readiness, View-tree size and API-24+ Window
 * FrameMetrics. It does not modify locale/profile preferences or any Clone/Engine data.
 * Frame samples are observational only and deliberately have no brittle timing threshold.
 */
@RunWith(AndroidJUnit4.class)
public final class ProfileDocumentEditorPerformanceBaselineInstrumentationTest {
    private static final String TAG = "VeyraPerfBaseline";
    private static final long ACTIVITY_TIMEOUT_MS = 15000L;
    private static final long PANEL_TIMEOUT_MS = 30000L;
    private static final long MAIN_READ_TIMEOUT_MS = 8000L;

    @Test(timeout = 90000L)
    public void globalEditorStartupRecordsReadOnlyViewAndFrameMetrics() throws Exception {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.N) {
            // FrameMetrics was introduced in API 24; the API-21 job only runs its
            // dedicated legacy smoke class and does not execute this full suite.
            return;
        }

        Instrumentation instrumentation = InstrumentationRegistry.getInstrumentation();
        Context targetContext = instrumentation.getTargetContext();
        Application application = (Application) targetContext.getApplicationContext();

        HandlerThread metricsThread = new HandlerThread("Veyra-FrameMetrics");
        metricsThread.start();
        Handler metricsHandler = new Handler(metricsThread.getLooper());

        ConcurrentLinkedQueue<FrameSample> samples = new ConcurrentLinkedQueue<>();
        AtomicInteger droppedReports = new AtomicInteger();
        AtomicLong activityCreatedNanos = new AtomicLong(-1L);
        AtomicLong activityResumedNanos = new AtomicLong(-1L);
        AtomicReference<Activity> activityReference = new AtomicReference<>();
        AtomicReference<Window> windowReference = new AtomicReference<>();
        AtomicReference<Window.OnFrameMetricsAvailableListener> listenerReference =
                new AtomicReference<>();

        Application.ActivityLifecycleCallbacks lifecycleCallbacks =
                new Application.ActivityLifecycleCallbacks() {
                    @Override
                    public void onActivityCreated(Activity activity,
                                                  android.os.Bundle state) {
                        if (!(activity instanceof ProfileDocumentEditorActivity)) return;
                        activityReference.set(activity);
                        activityCreatedNanos.compareAndSet(-1L,
                                SystemClock.elapsedRealtimeNanos());

                        Window window = activity.getWindow();
                        if (window == null) return;
                        Window.OnFrameMetricsAvailableListener listener =
                                (sourceWindow, frameMetrics, droppedSinceLast) -> {
                                    // Android reuses the callback FrameMetrics instance.
                                    // Copy immediately, then keep callback work minimal.
                                    FrameMetrics copy = new FrameMetrics(frameMetrics);
                                    long now = SystemClock.elapsedRealtimeNanos();
                                    samples.add(new FrameSample(
                                            now,
                                            copy.getMetric(FrameMetrics.TOTAL_DURATION),
                                            copy.getMetric(FrameMetrics.LAYOUT_MEASURE_DURATION),
                                            copy.getMetric(FrameMetrics.DRAW_DURATION),
                                            copy.getMetric(FrameMetrics.UNKNOWN_DELAY_DURATION),
                                            copy.getMetric(FrameMetrics.FIRST_DRAW_FRAME) == 1L));
                                    if (droppedSinceLast > 0) {
                                        droppedReports.addAndGet(droppedSinceLast);
                                    }
                                };
                        windowReference.set(window);
                        listenerReference.set(listener);
                        window.addOnFrameMetricsAvailableListener(listener, metricsHandler);
                    }

                    @Override
                    public void onActivityStarted(Activity activity) { }

                    @Override
                    public void onActivityResumed(Activity activity) {
                        if (activity instanceof ProfileDocumentEditorActivity) {
                            activityResumedNanos.compareAndSet(-1L,
                                    SystemClock.elapsedRealtimeNanos());
                        }
                    }

                    @Override
                    public void onActivityPaused(Activity activity) { }

                    @Override
                    public void onActivityStopped(Activity activity) { }

                    @Override
                    public void onActivitySaveInstanceState(Activity activity,
                                                            android.os.Bundle state) { }

                    @Override
                    public void onActivityDestroyed(Activity activity) { }
                };

        Instrumentation.ActivityMonitor monitor = instrumentation.addMonitor(
                ProfileDocumentEditorActivity.class.getName(), null, false);
        long launchStartNanos = SystemClock.elapsedRealtimeNanos();
        Activity launchedActivity = null;
        boolean callbacksRegistered = false;
        try {
            application.registerActivityLifecycleCallbacks(lifecycleCallbacks);
            callbacksRegistered = true;

            Intent intent = new Intent(targetContext, ProfileDocumentEditorActivity.class);
            intent.putExtra("mode_global", true);
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            targetContext.startActivity(intent);

            launchedActivity = instrumentation.waitForMonitorWithTimeout(
                    monitor, ACTIVITY_TIMEOUT_MS);
            assertNotNull("Global profile editor Activity did not launch", launchedActivity);

            long activityObservedNanos = SystemClock.elapsedRealtimeNanos();
            ViewSnapshot panelSnapshot = awaitPanelSnapshot(
                    launchedActivity, PANEL_TIMEOUT_MS);
            long panelReadyNanos = SystemClock.elapsedRealtimeNanos();

            assertTrue("Isolation Boundary panel must be present in the actual Activity View tree",
                    panelSnapshot.panelFound);
            assertTrue("Profile editor View tree must contain real Android Views",
                    panelSnapshot.viewCount > 0);
            assertTrue("Profile editor must contain readable TextViews",
                    panelSnapshot.textViewCount > 0);
            assertTrue("Registry total must remain sourced from the live field registry",
                    ProfileFieldRegistry.all().size() == 105);

            // Allow the dedicated metrics callback thread to drain already-rendered frames.
            SystemClock.sleep(250L);

            List<FrameSample> frameSnapshot = new ArrayList<>(samples);
            logBaseline(targetContext, launchStartNanos, activityObservedNanos,
                    activityCreatedNanos.get(), activityResumedNanos.get(), panelReadyNanos,
                    panelSnapshot, frameSnapshot, droppedReports.get());
        } finally {
            try {
                if (callbacksRegistered) {
                    application.unregisterActivityLifecycleCallbacks(lifecycleCallbacks);
                }
                Activity activity = launchedActivity != null
                        ? launchedActivity : activityReference.get();
                if (activity != null) {
                    finishAndDetachMetrics(activity, windowReference.get(),
                            listenerReference.get(), 8000L);
                }
            } finally {
                instrumentation.removeMonitor(monitor);
                metricsThread.quitSafely();
                metricsThread.join(3000L);
            }
        }
    }

    private static ViewSnapshot awaitPanelSnapshot(Activity activity, long timeoutMillis)
            throws Exception {
        long deadline = SystemClock.elapsedRealtime() + timeoutMillis;
        ViewSnapshot latest = new ViewSnapshot();
        while (SystemClock.elapsedRealtime() < deadline) {
            latest = readViewTreeWithTimeout(activity, MAIN_READ_TIMEOUT_MS);
            if (latest.panelFound) return latest;
            if (activity.isFinishing() || activity.isDestroyed()) break;
            SystemClock.sleep(75L);
        }
        throw new AssertionError(
                "Global editor panel did not become visible before the bounded deadline. "
                        + "Views=" + latest.viewCount
                        + ", TextViews=" + latest.textViewCount);
    }

    private static ViewSnapshot readViewTreeWithTimeout(Activity activity,
                                                         long timeoutMillis)
            throws InterruptedException {
        AtomicReference<ViewSnapshot> result = new AtomicReference<>(new ViewSnapshot());
        CountDownLatch completed = new CountDownLatch(1);
        Handler main = new Handler(Looper.getMainLooper());
        boolean posted = main.post(() -> {
            try {
                View decor = activity.getWindow() == null
                        ? null : activity.getWindow().getDecorView();
                ViewSnapshot snapshot = new ViewSnapshot();
                inspectTree(decor, snapshot);
                result.set(snapshot);
            } finally {
                completed.countDown();
            }
        });
        if (!posted) {
            throw new AssertionError("Could not post View-tree measurement to the Main Looper.");
        }
        if (!completed.await(timeoutMillis, TimeUnit.MILLISECONDS)) {
            throw new AssertionError("Timed out waiting for the Main Looper during View-tree measurement.");
        }
        return result.get();
    }

    private static void inspectTree(View view, ViewSnapshot snapshot) {
        if (view == null) return;
        snapshot.viewCount++;
        if (view instanceof TextView) {
            snapshot.textViewCount++;
            CharSequence text = ((TextView) view).getText();
            if (text != null) {
                String value = text.toString();
                if (value.contains("Isolation Boundary / Runtime Capability Status")
                        || value.contains("مرز ایزوله‌سازی / وضعیت واقعی قابلیت‌ها")) {
                    snapshot.panelFound = true;
                }
            }
            CharSequence description = view.getContentDescription();
            if (description != null) {
                String label = description.toString();
                if (label.contains("Expand or collapse")
                        || label.contains("باز و بسته کردن دسته")) {
                    snapshot.categoryCount++;
                }
            }
        }
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                inspectTree(group.getChildAt(i), snapshot);
            }
        }
    }

    private static void finishAndDetachMetrics(
            Activity activity,
            Window window,
            Window.OnFrameMetricsAvailableListener listener,
            long timeoutMillis) throws InterruptedException {
        CountDownLatch completed = new CountDownLatch(1);
        Handler main = new Handler(Looper.getMainLooper());
        boolean posted = main.post(() -> {
            try {
                if (window != null && listener != null) {
                    window.removeOnFrameMetricsAvailableListener(listener);
                }
                if (!activity.isFinishing()) activity.finish();
            } finally {
                completed.countDown();
            }
        });
        if (!posted || !completed.await(timeoutMillis, TimeUnit.MILLISECONDS)) {
            throw new AssertionError("Timed out while detaching FrameMetrics and finishing Global editor.");
        }
    }

    private static void logBaseline(
            Context context,
            long launchStartNanos,
            long activityObservedNanos,
            long createdNanos,
            long resumedNanos,
            long panelReadyNanos,
            ViewSnapshot viewSnapshot,
            List<FrameSample> samples,
            int droppedReports) {
        List<Long> total = new ArrayList<>();
        List<Long> layout = new ArrayList<>();
        List<Long> draw = new ArrayList<>();
        List<Long> unknown = new ArrayList<>();
        int firstDrawCount = 0;
        int framesBeforePanel = 0;
        for (FrameSample sample : samples) {
            if (sample.totalNanos >= 0L) total.add(sample.totalNanos);
            if (sample.layoutNanos >= 0L) layout.add(sample.layoutNanos);
            if (sample.drawNanos >= 0L) draw.add(sample.drawNanos);
            if (sample.unknownDelayNanos >= 0L) unknown.add(sample.unknownDelayNanos);
            if (sample.firstDraw) firstDrawCount++;
            if (sample.timestampNanos <= panelReadyNanos) framesBeforePanel++;
        }

        String language = LocaleHelper.getLang(context);
        String density = String.format(Locale.ROOT, "%.2f",
                context.getResources().getDisplayMetrics().density);
        String line = "api=" + Build.VERSION.SDK_INT
                + " language=" + language
                + " density=" + density
                + " registryFields=" + ProfileFieldRegistry.all().size()
                + " launchToActivityMs=" + elapsedMillis(launchStartNanos, activityObservedNanos)
                + " launchToCreatedMs=" + elapsedMillisOrUnavailable(launchStartNanos, createdNanos)
                + " launchToResumedMs=" + elapsedMillisOrUnavailable(launchStartNanos, resumedNanos)
                + " launchToPanelMs=" + elapsedMillis(launchStartNanos, panelReadyNanos)
                + " viewCount=" + viewSnapshot.viewCount
                + " textViewCount=" + viewSnapshot.textViewCount
                + " categoryCount=" + viewSnapshot.categoryCount
                + " frameSamples=" + samples.size()
                + " frameSamplesBeforePanel=" + framesBeforePanel
                + " droppedFrameReports=" + droppedReports
                + " firstDrawFrames=" + firstDrawCount
                + " totalMs{" + summarize(total) + "}"
                + " layoutMs{" + summarize(layout) + "}"
                + " drawMs{" + summarize(draw) + "}"
                + " unknownDelayMs{" + summarize(unknown) + "}";
        Log.i(TAG, line);
    }

    private static String summarize(List<Long> valuesNanos) {
        if (valuesNanos.isEmpty()) return "samples=0";
        List<Long> sorted = new ArrayList<>(valuesNanos);
        Collections.sort(sorted);
        return "samples=" + sorted.size()
                + ",p50=" + nanosToMillis(percentile(sorted, 0.50d))
                + ",p95=" + nanosToMillis(percentile(sorted, 0.95d))
                + ",max=" + nanosToMillis(sorted.get(sorted.size() - 1));
    }

    private static long percentile(List<Long> sorted, double quantile) {
        int index = (int) Math.ceil(quantile * sorted.size()) - 1;
        index = Math.max(0, Math.min(index, sorted.size() - 1));
        return sorted.get(index);
    }

    private static String nanosToMillis(long nanos) {
        return String.format(Locale.ROOT, "%.3f", nanos / 1000000.0d);
    }

    private static long elapsedMillis(long start, long end) {
        return Math.max(0L, (end - start) / 1000000L);
    }

    private static String elapsedMillisOrUnavailable(long start, long end) {
        return end < 0L ? "unavailable" : String.valueOf(elapsedMillis(start, end));
    }

    private static final class ViewSnapshot {
        boolean panelFound;
        int viewCount;
        int textViewCount;
        int categoryCount;
    }

    private static final class FrameSample {
        final long timestampNanos;
        final long totalNanos;
        final long layoutNanos;
        final long drawNanos;
        final long unknownDelayNanos;
        final boolean firstDraw;

        FrameSample(long timestampNanos, long totalNanos, long layoutNanos,
                    long drawNanos, long unknownDelayNanos, boolean firstDraw) {
            this.timestampNanos = timestampNanos;
            this.totalNanos = totalNanos;
            this.layoutNanos = layoutNanos;
            this.drawNanos = drawNanos;
            this.unknownDelayNanos = unknownDelayNanos;
            this.firstDraw = firstDraw;
        }
    }
}
