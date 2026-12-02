package com.veyravault.space.core;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;

import java.util.Arrays;
import java.util.Collections;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class CloneStoreSafetyInstrumentationTest {
    private static final String PREFS = "veyravault_clones_v2";
    private static final String KEY_CLONES = "clones_json";
    private Context context;
    private SharedPreferences prefs;

    @Before public void setUp() {
        context = ApplicationProvider.getApplicationContext();
        prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        assertTrue(prefs.edit().clear().commit());
    }

    @After public void tearDown() {
        assertTrue(prefs.edit().clear().commit());
    }

    @Test public void malformedRegistryBlocksMutationAndUserIdAllocationWithoutChangingBytes() {
        String malformed = "{not-json";
        assertTrue(prefs.edit().putString(KEY_CLONES, malformed).commit());

        CloneStore.CloneEntry entry = new CloneStore.CloneEntry();
        entry.packageName = "com.example.safe";
        entry.userId = 0;
        entry.displayName = "Safe";

        assertFalse(CloneStore.upsertClone(context, entry));
        assertFalse(CloneStore.removeClone(context, "com.example.safe", 0));
        assertEquals(-1, CloneStore.nextFreeUserIdForPackage(context, "com.example.safe"));
        assertEquals(malformed, prefs.getString(KEY_CLONES, null));
    }

    @Test public void duplicateCompositeIdentityBlocksMutationAndAllocation() {
        String duplicate = "["
                + "{\"pkg\":\"com.example.duplicate\",\"uid\":4},"
                + "{\"pkg\":\"com.example.duplicate\",\"uid\":4}"
                + "]";
        assertTrue(prefs.edit().putString(KEY_CLONES, duplicate).commit());

        CloneStore.CloneEntry entry = new CloneStore.CloneEntry();
        entry.packageName = "com.example.other";
        entry.userId = 0;
        entry.displayName = "Other";

        assertFalse(CloneStore.upsertClone(context, entry));
        assertEquals(-1, CloneStore.nextFreeUserIdForPackage(context, "com.example.other"));
        assertEquals(duplicate, prefs.getString(KEY_CLONES, null));
    }

    @Test public void invalidEnabledCoordinatesCannotOverwriteAnExistingClone() throws Exception {
        CloneStore.CloneEntry existing = new CloneStore.CloneEntry();
        existing.packageName = "com.example.invalidgps";
        existing.userId = 0;
        existing.displayName = "Valid Existing Clone";
        TestCloneStoreFixtures.seedClone(context, existing);
        String before = prefs.getString(KEY_CLONES, null);

        CloneStore.CloneEntry invalidUpdate = new CloneStore.CloneEntry();
        invalidUpdate.packageName = existing.packageName;
        invalidUpdate.userId = existing.userId;
        invalidUpdate.displayName = "Invalid GPS";
        invalidUpdate.mockGpsEnabled = true;
        invalidUpdate.latitude = 91.0d;
        invalidUpdate.longitude = 0.0d;

        assertFalse(CloneStore.upsertClone(context, invalidUpdate));
        assertEquals("Invalid coordinates must not overwrite an existing registry row",
                before, prefs.getString(KEY_CLONES, null));
    }

    @Test public void genericMutationApisUpdateExistingRowsButCannotInsertOrDelete() throws Exception {
        CloneStore.CloneEntry first = new CloneStore.CloneEntry();
        first.packageName = "com.example.shared";
        first.userId = 0;
        first.displayName = "Space One";
        CloneStore.CloneEntry second = new CloneStore.CloneEntry();
        second.packageName = "com.example.shared";
        second.userId = 1;
        second.displayName = "Space Two";
        TestCloneStoreFixtures.seedClones(context, first, second);

        CloneStore.CloneEntry updatedFirst = new CloneStore.CloneEntry();
        updatedFirst.packageName = first.packageName;
        updatedFirst.userId = first.userId;
        updatedFirst.displayName = "Renamed Space One";
        assertTrue("Existing-row metadata updates must remain supported",
                CloneStore.upsertClone(context, updatedFirst));
        assertEquals("Renamed Space One",
                CloneStore.getClone(context, first.packageName, first.userId).displayName);

        CloneStore.CloneEntry updatedSecond = new CloneStore.CloneEntry();
        updatedSecond.packageName = second.packageName;
        updatedSecond.userId = second.userId;
        updatedSecond.displayName = "Renamed Space Two";
        assertTrue("saveAll may update metadata when the complete identity set is unchanged",
                CloneStore.saveAll(context, Arrays.asList(updatedFirst, updatedSecond)));

        CloneStore.CloneEntry absent = new CloneStore.CloneEntry();
        absent.packageName = "com.example.unreserved";
        absent.userId = 9;
        absent.displayName = "Must Not Insert";
        String before = prefs.getString(KEY_CLONES, null);
        assertFalse("Generic upsert must not create a new identity",
                CloneStore.upsertClone(context, absent));
        assertFalse("Generic saveAll must not delete existing identities",
                CloneStore.saveAll(context, Collections.singletonList(updatedFirst)));
        assertFalse("Generic saveAll must not insert a new identity",
                CloneStore.saveAll(context, Arrays.asList(updatedFirst, updatedSecond, absent)));
        assertEquals("Rejected generic mutations must preserve registry bytes",
                before, prefs.getString(KEY_CLONES, null));
        assertEquals(2, CloneStore.getAll(context).size());

        assertTrue("The internal removal primitive must still support the guarded repository path",
                CloneStore.removeClone(context, "com.example.shared", 0));
        assertEquals(1, CloneStore.getAll(context).size());
        assertEquals(1, CloneStore.getAll(context).get(0).userId);
    }
}
