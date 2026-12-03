package com.veyravault.space.core;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.util.HashSet;
import java.util.Map;
import java.util.Set;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

@RunWith(AndroidJUnit4.class)
public class ProfileRuntimeProviderCleanupInstrumentationTest {
    @Test
    public void providerRejectsOnlyExactCleanupIdentityAndKeepsBothSiblingFormsReadable()
            throws Exception {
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

        CloneStore.CloneEntry target = entry("com.example.provider.target", 41);
        CloneStore.CloneEntry samePackageOtherUser = entry("com.example.provider.target", 42);
        CloneStore.CloneEntry otherPackageSameUser = entry("com.example.provider.neighbor", 41);
        try {
            TestCloneStoreFixtures.seedClones(
                    context, target, samePackageOtherUser, otherPackageSameUser);

            assertResolved(target);
            assertResolved(samePackageOtherUser);
            assertResolved(otherPackageSameUser);

            // A durable REQUESTED journal blocks only the exact packageName + userId pair.
            CloneStore.requestCloneCleanup(context, target.packageName, target.userId);

            boolean rejected = false;
            try {
                ProfileRuntimeClient.resolveDocument(context, target.packageName, target.userId);
            } catch (IllegalStateException expected) {
                rejected = expected.getMessage().contains(
                        "PROFILE_PROVIDER_FAILURE:CLONE_CLEANUP_IN_PROGRESS");
            }
            assertTrue("The exact journaled Clone must be rejected by the Provider", rejected);

            // Same package with a different virtual user remains independently readable.
            assertResolved(samePackageOtherUser);
            // Same numeric user under another package remains independently readable.
            assertResolved(otherPackageSameUser);

            assertNotNull(CloneStore.getClone(context, target.packageName, target.userId));
            assertNotNull(CloneStore.getClone(
                    context, samePackageOtherUser.packageName, samePackageOtherUser.userId));
            assertNotNull(CloneStore.getClone(
                    context, otherPackageSameUser.packageName, otherPackageSameUser.userId));
        } finally {
            restorePreferences(cloneStore, cloneStoreBefore);
            restorePreferences(documents, documentsBefore);
            restorePreferences(legacyProfiles, legacyBefore);
        }
    }

    private static CloneStore.CloneEntry entry(String packageName, int userId) {
        CloneStore.CloneEntry entry = new CloneStore.CloneEntry();
        entry.packageName = packageName;
        entry.userId = userId;
        entry.displayName = packageName + "#" + userId;
        return entry;
    }

    private static void assertResolved(CloneStore.CloneEntry entry) throws Exception {
        ProfileRuntimeClient.ResolvedDocument snapshot =
                ProfileRuntimeClient.resolveDocument(
                        ApplicationProvider.getApplicationContext(),
                        entry.packageName, entry.userId);
        assertNotNull(snapshot);
        assertEquals(entry.packageName, snapshot.packageName);
        assertEquals(entry.userId, snapshot.userId);
        assertEquals(ProfileFieldRegistry.all().size(), snapshot.fields().size());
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
                Set<String> copy = new HashSet<>((Set<String>) value);
                editor.putStringSet(key, copy);
            }
        }
        if (!editor.commit()) {
            throw new AssertionError("Instrumentation preferences must be restored");
        }
    }
}
