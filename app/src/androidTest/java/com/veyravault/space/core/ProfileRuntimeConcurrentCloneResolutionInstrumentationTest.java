package com.veyravault.space.core;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

@RunWith(AndroidJUnit4.class)
public class ProfileRuntimeConcurrentCloneResolutionInstrumentationTest {
    private static final String PACKAGE_ALPHA = "com.example.stage900.alpha";
    private static final String PACKAGE_BETA = "com.example.stage900.beta";
    private static final int USER_ALPHA_ONE = 22101;
    private static final int USER_ALPHA_TWO = 22102;
    private static final int USER_BETA_ONE = 22101;

    @Test
    public void concurrentProviderRequestsKeepCompositeCloneProfilesSeparated() throws Exception {
        Context context = ApplicationProvider.getApplicationContext();
        SharedPreferences cloneStore = context.getSharedPreferences(
                "veyravault_clones_v2", Context.MODE_PRIVATE);
        SharedPreferences documents = context.getSharedPreferences(
                "veyravault_profile_documents_v1", Context.MODE_PRIVATE);
        SharedPreferences legacyProfiles = context.getSharedPreferences(
                "veyravault_profiles_v1", Context.MODE_PRIVATE);
        Map<String, ?> cloneStoreBefore = cloneStore.getAll();
        Map<String, ?> documentsBefore = documents.getAll();
        Map<String, ?> legacyBefore = legacyProfiles.getAll();

        CloneStore.CloneEntry alphaOne = entry(PACKAGE_ALPHA, USER_ALPHA_ONE);
        CloneStore.CloneEntry alphaTwo = entry(PACKAGE_ALPHA, USER_ALPHA_TWO);
        CloneStore.CloneEntry betaOne = entry(PACKAGE_BETA, USER_BETA_ONE);

        ExecutorService executor = Executors.newFixedThreadPool(3);
        CountDownLatch ready = new CountDownLatch(3);
        CountDownLatch start = new CountDownLatch(1);
        try {
            // Isolate this instrumentation fixture, then restore every touched key in finally.
            assertTrue(cloneStore.edit().clear().commit());
            assertTrue(documents.edit().clear().commit());
            assertTrue(legacyProfiles.edit().clear().commit());
            TestCloneStoreFixtures.seedClones(context, alphaOne, alphaTwo, betaOne);

            assertTrue(ProfileDocumentStore.saveCloneFields(context, PACKAGE_ALPHA, USER_ALPHA_ONE,
                    fields("fr-FR", "Europe/Paris")));
            assertTrue(ProfileDocumentStore.saveCloneFields(context, PACKAGE_ALPHA, USER_ALPHA_TWO,
                    fields("ja-JP", "Asia/Tokyo")));
            assertTrue(ProfileDocumentStore.saveCloneFields(context, PACKAGE_BETA, USER_BETA_ONE,
                    fields("de-DE", "Europe/Berlin")));

            List<Future<ProfileRuntimeClient.ResolvedDocument>> requests =
                    new ArrayList<Future<ProfileRuntimeClient.ResolvedDocument>>();
            requests.add(executor.submit(() -> resolveAfterGate(
                    context, alphaOne, ready, start)));
            requests.add(executor.submit(() -> resolveAfterGate(
                    context, alphaTwo, ready, start)));
            requests.add(executor.submit(() -> resolveAfterGate(
                    context, betaOne, ready, start)));

            assertTrue("All synthetic workers must reach the shared start gate",
                    ready.await(10, TimeUnit.SECONDS));
            start.countDown();

            assertResolved(requests.get(0).get(20, TimeUnit.SECONDS),
                    PACKAGE_ALPHA, USER_ALPHA_ONE, "fr-FR", "Europe/Paris");
            assertResolved(requests.get(1).get(20, TimeUnit.SECONDS),
                    PACKAGE_ALPHA, USER_ALPHA_TWO, "ja-JP", "Asia/Tokyo");
            assertResolved(requests.get(2).get(20, TimeUnit.SECONDS),
                    PACKAGE_BETA, USER_BETA_ONE, "de-DE", "Europe/Berlin");
        } finally {
            // Release any waiting task before interrupting/shutting down the test executor.
            start.countDown();
            executor.shutdownNow();
            executor.awaitTermination(5, TimeUnit.SECONDS);
            restorePreferences(cloneStore, cloneStoreBefore);
            restorePreferences(documents, documentsBefore);
            restorePreferences(legacyProfiles, legacyBefore);
        }
    }

    private static ProfileRuntimeClient.ResolvedDocument resolveAfterGate(
            Context context, CloneStore.CloneEntry entry,
            CountDownLatch ready, CountDownLatch start) throws Exception {
        ready.countDown();
        if (!start.await(10, TimeUnit.SECONDS)) {
            throw new IllegalStateException("Concurrent Clone resolution start gate timed out");
        }
        return ProfileRuntimeClient.resolveDocument(
                context, entry.packageName, entry.userId);
    }

    private static Map<String, Object> fields(String locale, String timeZone) {
        Map<String, Object> values = new HashMap<String, Object>();
        values.put("localeTag", locale);
        values.put("timeZoneId", timeZone);
        return values;
    }

    private static CloneStore.CloneEntry entry(String packageName, int userId) {
        CloneStore.CloneEntry value = new CloneStore.CloneEntry();
        value.packageName = packageName;
        value.userId = userId;
        value.displayName = packageName + "#" + userId;
        return value;
    }

    private static void assertResolved(ProfileRuntimeClient.ResolvedDocument actual,
                                       String packageName, int userId,
                                       String locale, String timeZone) {
        assertNotNull(actual);
        assertEquals(packageName, actual.packageName);
        assertEquals(userId, actual.userId);

        ProfileRuntimeClient.ResolvedField localeField = actual.field("localeTag");
        ProfileRuntimeClient.ResolvedField zoneField = actual.field("timeZoneId");
        assertNotNull(localeField);
        assertNotNull(zoneField);
        assertEquals(locale, localeField.value);
        assertEquals(timeZone, zoneField.value);
        assertEquals(ProfileDocumentResolver.Source.CLONE, localeField.source);
        assertEquals(ProfileDocumentResolver.Source.CLONE, zoneField.source);
    }

    private static void restorePreferences(
            SharedPreferences preferences, Map<String, ?> snapshot) {
        SharedPreferences.Editor editor = preferences.edit().clear();
        for (Map.Entry<String, ?> entry : snapshot.entrySet()) {
            String key = entry.getKey();
            Object value = entry.getValue();
            if (value instanceof String) editor.putString(key, (String) value);
            else if (value instanceof Boolean) editor.putBoolean(key, (Boolean) value);
            else if (value instanceof Integer) editor.putInt(key, (Integer) value);
            else if (value instanceof Long) editor.putLong(key, (Long) value);
            else if (value instanceof Float) editor.putFloat(key, (Float) value);
            else if (value instanceof Set) {
                @SuppressWarnings("unchecked")
                Set<String> copy = new HashSet<String>((Set<String>) value);
                editor.putStringSet(key, copy);
            }
        }
        if (!editor.commit()) {
            throw new AssertionError("Instrumentation preferences must be restored");
        }
    }
}
