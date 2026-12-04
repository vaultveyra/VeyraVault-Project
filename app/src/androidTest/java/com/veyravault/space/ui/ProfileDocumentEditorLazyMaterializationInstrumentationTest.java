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
import android.widget.EditText;
import android.widget.ScrollView;
import android.widget.TextView;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import com.veyravault.space.core.ProfileFieldRegistry;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

/**
 * Read-only end-to-end UI test for viewport-driven field-card materialization.
 *
 * It only launches the Global editor, inspects tagged Views, edits transient search text,
 * expands/collapses category headers and scrolls. It never invokes Save, Reset, Safe Default,
 * the location selector, Clone/Engine hooks, or any persistent profile/account/session data.
 */
@RunWith(AndroidJUnit4.class)
public final class ProfileDocumentEditorLazyMaterializationInstrumentationTest {
    private static final String FIELD_PREFIX = "veyra.profile.field:";
    private static final String HEADER_PREFIX = "veyra.profile.category:";
    private static final String SEARCH_TAG = "veyra.profile.search";
    private static final String COUNT_TAG = "veyra.profile.search-count";
    private static final String EMPTY_TAG = "veyra.profile.search-empty";
    private static final String SCROLL_TAG = "veyra.profile.scroll";
    private static final long UI_READ_TIMEOUT_MS = 8000L;

    private static final class Snapshot {
        final List<String> fieldKeys = new ArrayList<>();
        final List<String> categoryKeys = new ArrayList<>();
        final Set<String> duplicateFieldKeys = new LinkedHashSet<>();
        EditText searchInput;
        TextView searchCount;
        View emptyState;
        ScrollView scrollView;
        String searchCountText = "";
        int emptyStateVisibility = View.GONE;
        int scrollY;
        int viewportHeight;
        int scrollRange;

        void addFieldKey(String key) {
            if (fieldKeys.contains(key)) duplicateFieldKeys.add(key);
            fieldKeys.add(key);
        }
    }

    @Test(timeout = 150000L)
    public void globalEditorBuildsCategoriesOnDemandAndEventuallyRendersAll105Fields()
            throws Exception {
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
            assertNotNull("Global ProfileDocumentEditorActivity did not launch", activity);

            List<ProfileFieldRegistry.Field> registryFields = ProfileFieldRegistry.all();
            assertEquals("Canonical registry count must remain 105", 105, registryFields.size());
            LinkedHashMap<String, List<ProfileFieldRegistry.Field>> fieldsByCategory =
                    groupFieldsByCategory(registryFields);
            assertTrue("The canonical profile must have multiple categories",
                    fieldsByCategory.size() > 1);

            Snapshot initial = awaitSnapshot(activity, snapshot ->
                    snapshot.searchInput != null && snapshot.searchCount != null
                            && snapshot.categoryKeys.size() == fieldsByCategory.size());
            assertEquals("Every registry category header must exist immediately",
                    fieldsByCategory.size(), initial.categoryKeys.size());
            assertEquals("Every registry category header must be unique",
                    fieldsByCategory.size(), new LinkedHashSet<>(initial.categoryKeys).size());
            assertTrue("Initial screen must not eagerly build all 105 field cards",
                    initial.fieldKeys.size() < registryFields.size());
            assertTrue("Initial search denominator must represent the full registry",
                    initial.searchCountText.contains("105"));
            assertTrue("Initial field-card tags must not contain duplicates",
                    initial.duplicateFieldKeys.isEmpty());

            // The top-of-page isolation summary can be taller than one viewport. Zero
            // cards is valid until a category header actually enters the prefetch window.
            Snapshot firstVisibleCategory = scrollUntilFirstCategoryMaterialized(activity);
            assertTrue("Incremental scrolling must materialize a category when its header enters the viewport",
                    !firstVisibleCategory.fieldKeys.isEmpty());
            assertTrue("The first visible category must not expand the whole 105-field registry",
                    firstVisibleCategory.fieldKeys.size() < registryFields.size());
            assertTrue("First viewport materialization must not duplicate cards",
                    firstVisibleCategory.duplicateFieldKeys.isEmpty());

            // Select a field from another category that is still unmaterialized.
            Map.Entry<String, List<ProfileFieldRegistry.Field>> lazyTarget =
                    firstUnmaterializedCategory(firstVisibleCategory, fieldsByCategory);
            assertNotNull("At least one additional category must remain unmaterialized", lazyTarget);
            String targetFieldKey = lazyTarget.getValue().get(0).key;

            setSearchText(activity, targetFieldKey);
            Snapshot searched = awaitSnapshot(activity, snapshot ->
                    snapshot.fieldKeys.contains(targetFieldKey)
                            && countCardsForCategory(snapshot.fieldKeys, lazyTarget.getValue())
                                    == lazyTarget.getValue().size()
                            && snapshot.searchCountText.contains("105"));
            assertTrue("Searching an unbuilt field must materialize its canonical card",
                    searched.fieldKeys.contains(targetFieldKey));
            assertEquals("The search hit's category must be materialized as a whole",
                    lazyTarget.getValue().size(),
                    countCardsForCategory(searched.fieldKeys, lazyTarget.getValue()));
            assertTrue("A canonical-key search must report at least one result",
                    !searched.searchCountText.startsWith("0")
                            && !searched.searchCountText.startsWith("۰"));
            assertTrue("Search result materialization must not duplicate cards",
                    searched.duplicateFieldKeys.isEmpty());

            // No-match search must consult the complete metadata index and show its empty state.
            setSearchText(activity, "__veyra_lazy_search_no_match_7f3a9c__");
            Snapshot noMatch = awaitSnapshot(activity, snapshot ->
                    snapshot.emptyState != null
                            && snapshot.emptyStateVisibility == View.VISIBLE
                            && snapshot.searchCountText.contains("105"));
            assertTrue("No-match query must report zero results",
                    noMatch.searchCountText.contains("0") || noMatch.searchCountText.contains("۰"));
            assertTrue("No-match query must keep all registry categories searchable",
                    noMatch.categoryKeys.size() == fieldsByCategory.size());

            // Clearing search restores 105/105, all headers and hides the empty state.
            setSearchText(activity, "");
            Snapshot cleared = awaitSnapshot(activity, snapshot ->
                    snapshot.searchCountText.contains("105")
                            && snapshot.emptyState != null
                            && snapshot.emptyStateVisibility != View.VISIBLE);
            assertEquals("Clearing search must restore all category headers",
                    fieldsByCategory.size(), cleared.categoryKeys.size());
            assertTrue("Clearing search must retain the original registry total",
                    cleared.searchCountText.contains("105"));

            // Verify explicit expansion of a still-unbuilt category materializes it once.
            Map.Entry<String, List<ProfileFieldRegistry.Field>> expandTarget =
                    firstUnmaterializedCategory(cleared, fieldsByCategory);
            assertNotNull("A separate category must remain available for explicit expansion",
                    expandTarget);
            clickCategoryHeader(activity, expandTarget.getKey());
            clickCategoryHeader(activity, expandTarget.getKey());
            Snapshot expanded = awaitSnapshot(activity, snapshot ->
                    snapshot.fieldKeys.contains(expandTarget.getValue().get(0).key)
                            && countCardsForCategory(snapshot.fieldKeys, expandTarget.getValue())
                                    == expandTarget.getValue().size());
            assertEquals("Expansion must build every field in that category",
                    expandTarget.getValue().size(),
                    countCardsForCategory(expanded.fieldKeys, expandTarget.getValue()));
            assertTrue("First category expansion must not duplicate field cards",
                    expanded.duplicateFieldKeys.isEmpty());

            // Repeated collapse/expand must preserve existing card instances.
            int cardsAfterFirstExpansion = expanded.fieldKeys.size();
            clickCategoryHeader(activity, expandTarget.getKey());
            clickCategoryHeader(activity, expandTarget.getKey());
            Snapshot repeated = readSnapshot(activity);
            assertEquals("Collapse/re-expand must not add duplicate field cards",
                    cardsAfterFirstExpansion, repeated.fieldKeys.size());
            assertTrue("No canonical key may be duplicated after repeated expansion",
                    repeated.duplicateFieldKeys.isEmpty());

            // Scroll to the bottom repeatedly; each completed category can extend the
            // ScrollView and schedule the next viewport check. Continue until all 105 keys exist.
            long deadline = SystemClock.elapsedRealtime() + 45000L;
            Snapshot bottom = repeated;
            int stagnantAtBottom = 0;
            while (SystemClock.elapsedRealtime() < deadline
                    && bottom.fieldKeys.size() < registryFields.size()) {
                int previousCount = bottom.fieldKeys.size();
                scrollForwardByViewport(activity);
                SystemClock.sleep(80L);
                bottom = readSnapshot(activity);
                assertTrue("Lazy materialization must never create duplicate canonical keys",
                        bottom.duplicateFieldKeys.isEmpty());
                if (bottom.fieldKeys.size() > previousCount) {
                    stagnantAtBottom = 0;
                } else if (bottom.scrollRange > 0
                        && bottom.scrollY >= bottom.scrollRange - 2) {
                    stagnantAtBottom++;
                    if (stagnantAtBottom >= 12) break;
                } else {
                    stagnantAtBottom = 0;
                }
            }

            assertEquals("Scrolling through the complete editor must materialize all 105 fields",
                    registryFields.size(), bottom.fieldKeys.size());
            List<String> expectedCategoryOrder = new ArrayList<>(fieldsByCategory.keySet());
            assertEquals("Category headers must remain in first-appearance registry order",
                    expectedCategoryOrder, bottom.categoryKeys);

            List<String> expectedOrder = new ArrayList<>();
            for (Map.Entry<String, List<ProfileFieldRegistry.Field>> entry
                    : fieldsByCategory.entrySet()) {
                for (ProfileFieldRegistry.Field field : entry.getValue()) {
                    expectedOrder.add(field.key);
                }
            }
            assertEquals("All field cards must preserve canonical registry order within each category, "
                            + "with categories in first-appearance order",
                    expectedOrder, bottom.fieldKeys);
            assertEquals("Exactly 105 unique canonical field keys must be present",
                    105, new LinkedHashSet<>(bottom.fieldKeys).size());
            assertTrue("Search denominator remains the full 105-field registry",
                    bottom.searchCountText.contains("105"));
        } finally {
            if (activity != null) {
                finishActivityWithTimeout(activity, 5000L);
            }
            instrumentation.removeMonitor(monitor);
        }
    }


    @Test(timeout = 60000L)
    public void everyCanonicalFieldNoteHasPersianHelpAndEnglishRemainsExact()
            throws Exception {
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
            assertNotNull("Global profile editor must launch for help-localization verification", activity);

            Field languageFlag = ProfileDocumentEditorActivity.class.getDeclaredField("fa");
            languageFlag.setAccessible(true);
            Method displayNote = ProfileDocumentEditorActivity.class.getDeclaredMethod(
                    "displayFieldNote", ProfileFieldRegistry.Field.class);
            displayNote.setAccessible(true);

            List<ProfileFieldRegistry.Field> fields = ProfileFieldRegistry.all();
            assertEquals("The test must cover the complete canonical profile registry", 105, fields.size());
            languageFlag.setBoolean(activity, true);
            for (ProfileFieldRegistry.Field field : fields) {
                String persian = (String) displayNote.invoke(activity, field);
                assertNotNull("Persian note must exist for " + field.key, persian);
                assertFalse("Persian note must not fall back to the raw English note for " + field.key,
                        field.note.equals(persian));
                assertTrue("Persian note must contain Persian/Arabic-script text for " + field.key,
                        containsPersianScript(persian));
            }

            languageFlag.setBoolean(activity, false);
            for (ProfileFieldRegistry.Field field : fields) {
                String english = (String) displayNote.invoke(activity, field);
                assertEquals("English note must remain byte-for-byte equivalent to the registry for "
                        + field.key, field.note, english);
            }
        } finally {
            if (activity != null) finishActivityWithTimeout(activity, 5000L);
            instrumentation.removeMonitor(monitor);
        }
    }

    private static boolean containsPersianScript(String value) {
        if (value == null) return false;
        for (int i = 0; i < value.length(); i++) {
            char ch = value.charAt(i);
            if ((ch >= 0x0600 && ch <= 0x06FF)
                    || (ch >= 0x0750 && ch <= 0x077F)
                    || (ch >= 0x08A0 && ch <= 0x08FF)) return true;
        }
        return false;
    }

    private static LinkedHashMap<String, List<ProfileFieldRegistry.Field>> groupFieldsByCategory(
            List<ProfileFieldRegistry.Field> fields) {
        LinkedHashMap<String, List<ProfileFieldRegistry.Field>> grouped = new LinkedHashMap<>();
        for (ProfileFieldRegistry.Field field : fields) {
            List<ProfileFieldRegistry.Field> category = grouped.get(field.category);
            if (category == null) {
                category = new ArrayList<>();
                grouped.put(field.category, category);
            }
            category.add(field);
        }
        return grouped;
    }

    private static Map.Entry<String, List<ProfileFieldRegistry.Field>> firstUnmaterializedCategory(
            Snapshot snapshot,
            LinkedHashMap<String, List<ProfileFieldRegistry.Field>> fieldsByCategory) {
        Set<String> builtCategories = new LinkedHashSet<>();
        for (String key : snapshot.fieldKeys) {
            for (Map.Entry<String, List<ProfileFieldRegistry.Field>> entry : fieldsByCategory.entrySet()) {
                for (ProfileFieldRegistry.Field field : entry.getValue()) {
                    if (field.key.equals(key)) builtCategories.add(entry.getKey());
                }
            }
        }
        for (Map.Entry<String, List<ProfileFieldRegistry.Field>> entry : fieldsByCategory.entrySet()) {
            if (!builtCategories.contains(entry.getKey())) return entry;
        }
        return null;
    }

    private static int countCardsForCategory(List<String> visibleKeys,
                                             List<ProfileFieldRegistry.Field> categoryFields) {
        int count = 0;
        for (ProfileFieldRegistry.Field field : categoryFields) {
            for (String key : visibleKeys) if (field.key.equals(key)) count++;
        }
        return count;
    }

    private static void setSearchText(Activity activity, String query) throws Exception {
        runOnMainWithTimeout(activity, () -> {
            View view = activity.getWindow().getDecorView().findViewWithTag(SEARCH_TAG);
            assertNotNull("Stable tagged search input must exist", view);
            assertTrue("Search tag must resolve to EditText", view instanceof EditText);
            ((EditText) view).setText(query);
        }, UI_READ_TIMEOUT_MS);
    }

    private static void clickCategoryHeader(Activity activity, String categoryKey)
            throws Exception {
        runOnMainWithTimeout(activity, () -> {
            View header = activity.getWindow().getDecorView().findViewWithTag(
                    HEADER_PREFIX + categoryKey);
            assertNotNull("Stable category header must exist: " + categoryKey, header);
            assertTrue("Category header must accept click: " + categoryKey, header.performClick());
        }, UI_READ_TIMEOUT_MS);
    }

    private static void scrollForwardByViewport(Activity activity) throws Exception {
        runOnMainWithTimeout(activity, () -> {
            View view = activity.getWindow().getDecorView().findViewWithTag(SCROLL_TAG);
            assertNotNull("Stable tagged ScrollView must exist", view);
            assertTrue("Scroll tag must resolve to ScrollView", view instanceof ScrollView);
            ScrollView scroll = (ScrollView) view;
            int step = Math.max(1, scroll.getHeight() / 2);
            scroll.scrollBy(0, step);
        }, UI_READ_TIMEOUT_MS);
    }

    private static Snapshot scrollUntilFirstCategoryMaterialized(Activity activity)
            throws Exception {
        long deadline = SystemClock.elapsedRealtime() + 20000L;
        Snapshot latest = readSnapshot(activity);
        while (SystemClock.elapsedRealtime() < deadline && latest.fieldKeys.isEmpty()) {
            scrollForwardByViewport(activity);
            SystemClock.sleep(100L);
            latest = readSnapshot(activity);
        }
        if (latest.fieldKeys.isEmpty()) {
            throw new AssertionError("No field cards materialized after incrementally scrolling category headers into the viewport. "
                    + "scrollY=" + latest.scrollY + ", viewport=" + latest.viewportHeight
                    + ", range=" + latest.scrollRange + ", categories=" + latest.categoryKeys.size());
        }
        return latest;
    }

    private interface SnapshotCondition {
        boolean matches(Snapshot snapshot);
    }

    private static Snapshot awaitSnapshot(Activity activity, SnapshotCondition condition)
            throws Exception {
        long deadline = SystemClock.elapsedRealtime() + 20000L;
        Snapshot latest = readSnapshot(activity);
        while (SystemClock.elapsedRealtime() < deadline) {
            if (condition.matches(latest)) return latest;
            SystemClock.sleep(75L);
            latest = readSnapshot(activity);
        }
        throw new AssertionError("Timed out waiting for the expected lazy editor state. "
                + "cards=" + latest.fieldKeys.size()
                + ", categories=" + latest.categoryKeys.size()
                + ", searchCount=" + latest.searchCountText);
    }

    private static Snapshot readSnapshot(Activity activity) throws Exception {
        AtomicReference<Snapshot> result = new AtomicReference<>(new Snapshot());
        CountDownLatch completed = new CountDownLatch(1);
        Handler main = new Handler(Looper.getMainLooper());
        boolean posted = main.post(() -> {
            try {
                View decor = activity.getWindow() == null
                        ? null : activity.getWindow().getDecorView();
                Snapshot snapshot = new Snapshot();
                collectSnapshot(decor, snapshot);
                result.set(snapshot);
            } finally {
                completed.countDown();
            }
        });
        if (!posted) throw new AssertionError("Could not post lazy View-tree inspection.");
        if (!completed.await(UI_READ_TIMEOUT_MS, TimeUnit.MILLISECONDS)) {
            throw new AssertionError("Timed out waiting for the Activity main thread during lazy View-tree inspection.");
        }
        return result.get();
    }

    private static void collectSnapshot(View view, Snapshot snapshot) {
        if (view == null) return;
        Object tag = view.getTag();
        if (tag instanceof String) {
            String value = (String) tag;
            if (value.startsWith(FIELD_PREFIX)) {
                snapshot.addFieldKey(value.substring(FIELD_PREFIX.length()));
            } else if (value.startsWith(HEADER_PREFIX)) {
                snapshot.categoryKeys.add(value.substring(HEADER_PREFIX.length()));
            } else if (SEARCH_TAG.equals(value) && view instanceof EditText) {
                snapshot.searchInput = (EditText) view;
            } else if (COUNT_TAG.equals(value) && view instanceof TextView) {
                snapshot.searchCount = (TextView) view;
                CharSequence text = ((TextView) view).getText();
                snapshot.searchCountText = text == null ? "" : text.toString();
            } else if (EMPTY_TAG.equals(value)) {
                snapshot.emptyState = view;
                snapshot.emptyStateVisibility = view.getVisibility();
            } else if (SCROLL_TAG.equals(value) && view instanceof ScrollView) {
                snapshot.scrollView = (ScrollView) view;
                ScrollView scroll = (ScrollView) view;
                snapshot.scrollY = scroll.getScrollY();
                snapshot.viewportHeight = scroll.getHeight();
                if (scroll.getChildCount() > 0) {
                    snapshot.scrollRange = Math.max(0,
                            scroll.getChildAt(0).getHeight() - scroll.getHeight());
                }
            }
        }
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                collectSnapshot(group.getChildAt(i), snapshot);
            }
        }
    }

    private static void runOnMainWithTimeout(Activity activity, Runnable action,
                                             long timeoutMillis) throws Exception {
        AtomicReference<Throwable> failure = new AtomicReference<>();
        CountDownLatch completed = new CountDownLatch(1);
        Handler main = new Handler(activity.getMainLooper());
        boolean posted = main.post(() -> {
            try {
                action.run();
            } catch (Throwable error) {
                failure.set(error);
            } finally {
                completed.countDown();
            }
        });
        if (!posted) throw new AssertionError("Could not post action to the Activity main thread.");
        if (!completed.await(timeoutMillis, TimeUnit.MILLISECONDS)) {
            throw new AssertionError("Timed out waiting for an Activity main-thread action.");
        }
        Throwable error = failure.get();
        if (error != null) {
            if (error instanceof AssertionError) throw (AssertionError) error;
            if (error instanceof Exception) throw (Exception) error;
            throw new AssertionError("Activity main-thread action failed.", error);
        }
    }

    private static void finishActivityWithTimeout(Activity activity, long timeoutMillis)
            throws Exception {
        runOnMainWithTimeout(activity, () -> {
            if (!activity.isFinishing()) activity.finish();
        }, timeoutMillis);
    }
}
