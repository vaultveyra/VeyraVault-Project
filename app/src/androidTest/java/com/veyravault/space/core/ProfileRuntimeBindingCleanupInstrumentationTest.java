package com.veyravault.space.core;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

@RunWith(AndroidJUnit4.class)
public class ProfileRuntimeBindingCleanupInstrumentationTest {
    private static final String TARGET_PACKAGE = "com.example.runtime.cleanup";
    private static final String SAME_PACKAGE_SIBLING = TARGET_PACKAGE;
    private static final String OTHER_PACKAGE_SIBLING = "com.example.runtime.neighbor";
    private static final int TARGET_USER = 12;
    private static final int SAME_PACKAGE_SIBLING_USER = 13;
    private static final int OTHER_PACKAGE_SIBLING_USER = 12;
    private static final String TARGET_PROCESS = TARGET_PACKAGE;
    private static final String OTHER_PROCESS = OTHER_PACKAGE_SIBLING;
    private static final String TOKEN_ONE = "00000000-0000-0000-0000-000000000101";
    private static final String TOKEN_TWO = "00000000-0000-0000-0000-000000000102";
    private static final String TOKEN_THREE = "00000000-0000-0000-0000-000000000103";
    private static final String TOKEN_FOUR = "00000000-0000-0000-0000-000000000104";
    private static final String TOKEN_FIVE = "00000000-0000-0000-0000-000000000105";

    private Context context;
    private SharedPreferences clonePreferences;
    private Map<String, ?> clonePreferencesBefore;

    @Before
    public void setUp() {
        context = ApplicationProvider.getApplicationContext();
        clonePreferences = context.getSharedPreferences(
                "veyravault_clones_v2", Context.MODE_PRIVATE);
        clonePreferencesBefore = new HashMap<>(clonePreferences.getAll());
        assertTrue("Synthetic Clone test store must start clean",
                clonePreferences.edit().clear().commit());
        ProfileRuntimeBindingRegistry.clearForTest();
    }

    @After
    public void tearDown() {
        restorePreferences(clonePreferences, clonePreferencesBefore);
        ProfileRuntimeBindingRegistry.clearForTest();
    }

    @Test
    public void durableExactCloneRetirementPrunesBindingsAndRetryIsIdempotent() throws Exception {
        try {
        CloneStore.CloneEntry target = entry(TARGET_PACKAGE, TARGET_USER);
        CloneStore.CloneEntry samePackageSibling = entry(
                SAME_PACKAGE_SIBLING, SAME_PACKAGE_SIBLING_USER);
        CloneStore.CloneEntry otherPackageSibling = entry(
                OTHER_PACKAGE_SIBLING, OTHER_PACKAGE_SIBLING_USER);
        TestCloneStoreFixtures.seedClones(
                context, target, samePackageSibling, otherPackageSibling);

        int targetPidOne = 41101;
        int targetPidTwo = 41102;
        int samePackageSiblingPid = 41103;
        int otherPackageSiblingPid = 41104;
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                targetPidOne, TARGET_PACKAGE, TARGET_USER, TARGET_PROCESS, TOKEN_ONE));
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                targetPidTwo, TARGET_PACKAGE, TARGET_USER, TARGET_PROCESS + ":remote", TOKEN_TWO));
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                samePackageSiblingPid, SAME_PACKAGE_SIBLING, SAME_PACKAGE_SIBLING_USER,
                SAME_PACKAGE_SIBLING, TOKEN_THREE));
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                otherPackageSiblingPid, OTHER_PACKAGE_SIBLING, OTHER_PACKAGE_SIBLING_USER,
                OTHER_PROCESS, TOKEN_FOUR));

        CloneStore.beginCloneCleanup(context, TARGET_PACKAGE, TARGET_USER);
        assertTrue(CloneStore.advanceCloneCleanup(context, TARGET_PACKAGE, TARGET_USER,
                CloneStore.CleanupStage.REQUESTED, CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED));
        assertTrue(CloneStore.advanceCloneCleanup(context, TARGET_PACKAGE, TARGET_USER,
                CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED, CloneStore.CleanupStage.TYPED_PROFILE_REMOVED));
        assertTrue(CloneStore.advanceCloneCleanup(context, TARGET_PACKAGE, TARGET_USER,
                CloneStore.CleanupStage.TYPED_PROFILE_REMOVED, CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED));
        assertTrue(CloneStore.advanceCloneCleanup(context, TARGET_PACKAGE, TARGET_USER,
                CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED, CloneStore.CleanupStage.RUNTIME_STATUS_REMOVED));

        // A corrupt tombstone prevents the durable retirement commit; memory must not be pruned.
        assertTrue(clonePreferences.edit()
                .putString("retired_clone_identities_json", "{not-json").commit());
        try {
            CloneStore.finalizeCloneCleanup(context, TARGET_PACKAGE, TARGET_USER);
            fail("Corrupt tombstone data must prevent finalization");
        } catch (Exception expected) {
            assertNotNull(expected);
        }
        assertNotNull("Target registry row remains before durable retirement",
                CloneStore.getClone(context, TARGET_PACKAGE, TARGET_USER));
        assertTrue("Failed durable finalization must preserve the target binding",
                ProfileRuntimeBindingRegistry.matches(
                        targetPidOne, TARGET_PACKAGE, TARGET_USER, TARGET_PROCESS, TOKEN_ONE));
        assertTrue("Sibling binding must remain active after failed finalization",
                ProfileRuntimeBindingRegistry.matchesLatestForClone(
                        samePackageSiblingPid, SAME_PACKAGE_SIBLING,
                        SAME_PACKAGE_SIBLING_USER, SAME_PACKAGE_SIBLING, TOKEN_THREE));

        assertTrue(clonePreferences.edit().remove("retired_clone_identities_json").commit());
        assertTrue("Exact registry row/tombstone/journal retirement must commit",
                CloneStore.finalizeCloneCleanup(context, TARGET_PACKAGE, TARGET_USER));
        assertNull("Only the exact target Clone row is removed",
                CloneStore.getClone(context, TARGET_PACKAGE, TARGET_USER));
        assertNotNull("Same-package/different-user sibling remains registered",
                CloneStore.getClone(context, SAME_PACKAGE_SIBLING, SAME_PACKAGE_SIBLING_USER));
        assertNotNull("Different-package/same-user sibling remains registered",
                CloneStore.getClone(context, OTHER_PACKAGE_SIBLING, OTHER_PACKAGE_SIBLING_USER));
        assertEquals(CloneStore.CleanupStage.REGISTRY_RETIRED,
                CloneStore.getCloneCleanup(context, TARGET_PACKAGE, TARGET_USER).getStage());

        assertFalse("First target Worker PID is evicted after durable retirement",
                ProfileRuntimeBindingRegistry.matches(
                        targetPidOne, TARGET_PACKAGE, TARGET_USER, TARGET_PROCESS, TOKEN_ONE));
        assertFalse("Second target Worker PID is evicted after durable retirement",
                ProfileRuntimeBindingRegistry.matches(
                        targetPidTwo, TARGET_PACKAGE, TARGET_USER, TARGET_PROCESS + ":remote", TOKEN_TWO));
        assertTrue("Same-package sibling's authority remains unchanged",
                ProfileRuntimeBindingRegistry.matchesLatestForClone(
                        samePackageSiblingPid, SAME_PACKAGE_SIBLING,
                        SAME_PACKAGE_SIBLING_USER, SAME_PACKAGE_SIBLING, TOKEN_THREE));
        assertTrue("Different-package sibling's authority remains unchanged",
                ProfileRuntimeBindingRegistry.matchesLatestForClone(
                        otherPackageSiblingPid, OTHER_PACKAGE_SIBLING,
                        OTHER_PACKAGE_SIBLING_USER, OTHER_PROCESS, TOKEN_FOUR));

        // Simulate leftover in-memory residue at REGISTRY_RETIRED; the retry boundary must clear it.
        assertTrue(ProfileRuntimeBindingRegistry.begin(
                targetPidOne, TARGET_PACKAGE, TARGET_USER, TARGET_PROCESS, TOKEN_FIVE));
        assertTrue(ProfileRuntimeBindingRegistry.matches(
                targetPidOne, TARGET_PACKAGE, TARGET_USER, TARGET_PROCESS, TOKEN_FIVE));
        assertTrue("REGISTRY_RETIRED retry must retire exact stale bindings before COMPLETE",
                CloneStore.completeCloneCleanup(context, TARGET_PACKAGE, TARGET_USER));
        assertFalse(ProfileRuntimeBindingRegistry.matches(
                targetPidOne, TARGET_PACKAGE, TARGET_USER, TARGET_PROCESS, TOKEN_FIVE));
        assertEquals(CloneStore.CleanupStage.COMPLETE,
                CloneStore.getCloneCleanup(context, TARGET_PACKAGE, TARGET_USER).getStage());

        assertTrue("Repeated completion remains idempotent",
                CloneStore.completeCloneCleanup(context, TARGET_PACKAGE, TARGET_USER));
        assertTrue(ProfileRuntimeBindingRegistry.matchesLatestForClone(
                samePackageSiblingPid, SAME_PACKAGE_SIBLING,
                SAME_PACKAGE_SIBLING_USER, SAME_PACKAGE_SIBLING, TOKEN_THREE));
        assertTrue(ProfileRuntimeBindingRegistry.matchesLatestForClone(
                otherPackageSiblingPid, OTHER_PACKAGE_SIBLING,
                OTHER_PACKAGE_SIBLING_USER, OTHER_PROCESS, TOKEN_FOUR));
        } finally {
            restorePreferences(clonePreferences, clonePreferencesBefore);
            ProfileRuntimeBindingRegistry.clearForTest();
        }
    }

    private static CloneStore.CloneEntry entry(String packageName, int userId) {
        CloneStore.CloneEntry entry = new CloneStore.CloneEntry();
        entry.packageName = packageName;
        entry.userId = userId;
        entry.displayName = packageName + "#" + userId;
        return entry;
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
            throw new AssertionError("Synthetic Clone preferences must be restored");
        }
    }
}
