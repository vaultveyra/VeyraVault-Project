package com.veyravault.space.ui;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import com.veyravault.space.core.LocaleHelper;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

/**
 * Verifies both localized variants of the real Global profile editor.
 *
 * The test temporarily changes only the app-language preference and restores the exact
 * original preference plus process Locale/resources in finally. No profile, Clone, Engine,
 * account, session, token, cookie or app-data record is changed.
 */
@RunWith(AndroidJUnit4.class)
public final class ProfileDocumentEditorBilingualRenderingInstrumentationTest {
    private static final String LOCALE_PREFS = "veyra_locale_pref";
    private static final String LOCALE_KEY = "app_lang";

    @Test(timeout = 90000L)
    public void globalIsolationPanelRendersPersianAndEnglishAndRestoresSavedLanguage()
            throws Exception {
        Instrumentation instrumentation = InstrumentationRegistry.getInstrumentation();
        Context targetContext = instrumentation.getTargetContext();
        SharedPreferences preferences = targetContext.getSharedPreferences(
                LOCALE_PREFS, Context.MODE_PRIVATE);
        boolean hadOriginalValue = preferences.contains(LOCALE_KEY);
        Object originalValue = preferences.getAll().get(LOCALE_KEY);
        if (hadOriginalValue && !(originalValue instanceof String)) {
            throw new AssertionError("Existing app language preference is not a String; refusing to overwrite it.");
        }

        try {
            setLanguageAndApply(preferences, targetContext, "fa");
            String persianText = launchGlobalEditorAndReadPanel(instrumentation, targetContext);
            assertTrue("Persian panel heading must be rendered",
                    persianText.contains("مرز ایزوله‌سازی / وضعیت واقعی قابلیت‌ها"));
            assertTrue("Persian overall status must be rendered",
                    persianText.contains("وضعیت کلی: جزئی"));
            assertTrue("Persian network limitation must be rendered",
                    persianText.contains("محدودیت شبکه:"));
            assertTrue("Persian panel must disclose the AccountManager limitation",
                    persianText.contains("AccountManager"));
            assertTrue("Persian panel must show the live registry total",
                    persianText.contains("105"));
            assertFalse("Persian panel must not substitute the English heading",
                    persianText.contains("Isolation Boundary / Runtime Capability Status"));
            assertFalse("Persian panel must not substitute the English overall-status label",
                    persianText.contains("Overall status:"));

            setLanguageAndApply(preferences, targetContext, "en");
            String englishText = launchGlobalEditorAndReadPanel(instrumentation, targetContext);
            assertTrue("English panel heading must be rendered",
                    englishText.contains("Isolation Boundary / Runtime Capability Status"));
            assertTrue("English overall status must be rendered",
                    englishText.contains("Overall status: PARTIAL / NOT FULLY VERIFIED"));
            assertTrue("English network limitation must be rendered",
                    englishText.contains("Network boundary:"));
            assertTrue("English panel must disclose the AccountManager limitation",
                    englishText.contains("AccountManager"));
            assertTrue("English panel must show the live registry total",
                    englishText.contains("105"));
            assertFalse("English panel must not substitute the Persian heading",
                    englishText.contains("مرز ایزوله‌سازی / وضعیت واقعی قابلیت‌ها"));
            assertFalse("English panel must not substitute the Persian overall-status label",
                    englishText.contains("وضعیت کلی:"));
            assertFalse("English panel must not claim complete protection",
                    englishText.toLowerCase(Locale.ROOT).contains("fully protected")
                            || englishText.toLowerCase(Locale.ROOT).contains("all data is protected"));
        } finally {
            SharedPreferences.Editor restore = preferences.edit();
            if (hadOriginalValue) {
                restore.putString(LOCALE_KEY, (String) originalValue);
            } else {
                restore.remove(LOCALE_KEY);
            }
            boolean restored = restore.commit();
            try {
                assertTrue("Original app-language preference must be restored", restored);
                if (hadOriginalValue) {
                    assertTrue("Original app-language key must remain present",
                            preferences.contains(LOCALE_KEY));
                    assertTrue("Original app-language value must be restored exactly",
                            ((String) originalValue).equals(preferences.getString(LOCALE_KEY, null)));
                } else {
                    assertFalse("Test must remove the temporary app-language key",
                            preferences.contains(LOCALE_KEY));
                }
            } finally {
                LocaleHelper.applyLocale(targetContext);
            }
        }
    }

    private static void setLanguageAndApply(SharedPreferences preferences, Context context,
                                            String language) {
        assertTrue("Temporary language preference must commit: " + language,
                preferences.edit().putString(LOCALE_KEY, language).commit());
        LocaleHelper.applyLocale(context);
        assertTrue("LocaleHelper must observe the requested language",
                language.equals(LocaleHelper.getLang(context)));
    }

    private static String launchGlobalEditorAndReadPanel(Instrumentation instrumentation,
                                                          Context targetContext)
            throws Exception {
        Instrumentation.ActivityMonitor monitor = instrumentation.addMonitor(
                ProfileDocumentEditorActivity.class.getName(), null, false);
        Activity activity = null;
        try {
            Intent intent = new Intent(targetContext, ProfileDocumentEditorActivity.class);
            intent.putExtra("mode_global", true);
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            targetContext.startActivity(intent);

            activity = instrumentation.waitForMonitorWithTimeout(monitor, 15000L);
            assertNotNull("Global ProfileDocumentEditorActivity did not launch", activity);

            long deadline = SystemClock.elapsedRealtime() + 15000L;
            String panelText = "";
            while (SystemClock.elapsedRealtime() < deadline) {
                panelText = readPanelTextWithTimeout(activity, 8000L);
                if (panelText.contains("مرز ایزوله‌سازی / وضعیت واقعی قابلیت‌ها")
                        || panelText.contains("Isolation Boundary / Runtime Capability Status")) {
                    return panelText;
                }
                if (activity.isFinishing() || activity.isDestroyed()) break;
                SystemClock.sleep(50L);
            }
            throw new AssertionError("Isolation Boundary panel did not render before the bounded deadline. Text: "
                    + panelText);
        } finally {
            if (activity != null) {
                finishActivityWithTimeout(activity, 8000L);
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

    private static void finishActivityWithTimeout(Activity activity, long timeoutMillis)
            throws InterruptedException {
        final CountDownLatch completed = new CountDownLatch(1);
        Handler main = new Handler(activity.getMainLooper());
        boolean posted = main.post(new Runnable() {
            @Override public void run() {
                try {
                    if (!activity.isFinishing()) activity.finish();
                } finally {
                    completed.countDown();
                }
            }
        });
        if (!posted || !completed.await(timeoutMillis, TimeUnit.MILLISECONDS)) {
            throw new AssertionError("Timed out while finishing the Global editor Activity.");
        }
    }

    private static View findIsolationPanel(View view) {
        if (view == null) return null;
        if (view instanceof TextView) {
            CharSequence text = ((TextView) view).getText();
            if (text != null && (text.toString().contains("Isolation Boundary / Runtime Capability Status")
                    || text.toString().contains("مرز ایزوله‌سازی / وضعیت واقعی قابلیت‌ها"))) {
                return view.getParent() instanceof View ? (View) view.getParent() : view;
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
