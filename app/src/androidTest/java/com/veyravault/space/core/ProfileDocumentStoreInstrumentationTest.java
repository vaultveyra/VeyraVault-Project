package com.veyravault.space.core;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.SharedPreferences;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;

import java.util.ArrayList;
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
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

/**
 * Tests the additive profile-document store through real Android SharedPreferences.
 * The production preference name is redirected to a dedicated test-only file;
 * ProfileStore, CloneStore, accounts, sessions and production profile data stay untouched.
 */
@RunWith(AndroidJUnit4.class)
public class ProfileDocumentStoreInstrumentationTest {
    private static final String STORE_PREFS_NAME = "veyravault_profile_documents_v1";
    private static final String TEST_PREFS_NAME = STORE_PREFS_NAME + "_instrumentation";
    private static final String DATA_KEY = "documents_json";

    private Context testContext;
    private SharedPreferences testPrefs;
    private Map<String, ?> originalPreferences;

    @Before
    public void setUp() {
        Context targetContext =
                InstrumentationRegistry.getInstrumentation().getTargetContext();
        assertNotNull("Target application Context must be available", targetContext);

        // Android's instrumentation-package data directory is not writable in the
        // current emulator harness. Keep the real Android SharedPreferences backend,
        // but redirect the store's fixed production filename to a dedicated test file.
        // Returning this wrapper from getApplicationContext() retains the redirect when
        // ProfileDocumentStore resolves its storage Context.
        testContext = new ContextWrapper(targetContext) {
            @Override
            public Context getApplicationContext() {
                return this;
            }

            @Override
            public SharedPreferences getSharedPreferences(String name, int mode) {
                String isolatedName = STORE_PREFS_NAME.equals(name) ? TEST_PREFS_NAME : name;
                return super.getSharedPreferences(isolatedName, mode);
            }
        };

        testPrefs = targetContext.getSharedPreferences(TEST_PREFS_NAME, Context.MODE_PRIVATE);
        originalPreferences = testPrefs.getAll();
        assertTrue("Test-only preferences must be cleared successfully",
                testPrefs.edit().clear().commit());
        assertTrue("Test-only preferences must be empty before each test",
                testPrefs.getAll().isEmpty());
    }

    @After
    public void tearDown() {
        if (testPrefs != null && originalPreferences != null) {
            SharedPreferences.Editor editor = testPrefs.edit().clear();
            for (Map.Entry<String, ?> entry : originalPreferences.entrySet()) {
                Object value = entry.getValue();
                String key = entry.getKey();
                if (value instanceof String) editor.putString(key, (String) value);
                else if (value instanceof Boolean) editor.putBoolean(key, (Boolean) value);
                else if (value instanceof Integer) editor.putInt(key, (Integer) value);
                else if (value instanceof Long) editor.putLong(key, (Long) value);
                else if (value instanceof Float) editor.putFloat(key, (Float) value);
                else if (value instanceof Set) {
                    @SuppressWarnings("unchecked")
                    Set<String> strings = new HashSet<>((Set<String>) value);
                    editor.putStringSet(key, strings);
                }
            }
            assertTrue("Test-only preferences must be restored successfully", editor.commit());
            assertEquals("Test-only preferences must be restored",
                    originalPreferences, testPrefs.getAll());
        }
    }

    @Test
    public void everyEditableRegistryFieldRoundTripsAndCloneDocumentsRemainIndependent()
            throws Exception {
        ProfileDocument global = new ProfileDocument();
        Map<String, Object> expectedGlobal = new java.util.LinkedHashMap<>();
        for (ProfileFieldRegistry.Field field : ProfileFieldRegistry.all()) {
            if (!field.editable) continue;
            Object value = sampleValue(field);
            assertTrue("Registry field must accept its typed sample: " + field.key,
                    global.put(field.key, value));
            expectedGlobal.put(field.key, value);
        }
        assertTrue("All editable Global fields must persist",
                ProfileDocumentStore.saveGlobalDocument(testContext, global));
        ProfileDocument loadedGlobal = ProfileDocumentStore.readGlobalStrict(testContext);
        assertEquals(expectedGlobal.size(), loadedGlobal.values().size());
        for (Map.Entry<String, Object> entry : expectedGlobal.entrySet()) {
            assertEquals("Global field round-trip failed: " + entry.getKey(),
                    entry.getValue(), loadedGlobal.get(entry.getKey()));
        }

        String cloneA = "com.veyravault.fixture.registry-a";
        String cloneB = "com.veyravault.fixture.registry-b";
        ProfileDocument a = new ProfileDocument();
        ProfileDocument b = new ProfileDocument();
        assertTrue(a.put("deviceLabel", "Clone-A-Display"));
        assertTrue(a.put("timeZoneId", "America/New_York"));
        assertTrue(b.put("deviceLabel", "Clone-B-Display"));
        assertTrue(b.put("timeZoneId", "Asia/Tokyo"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(testContext, cloneA, 101, a));
        assertTrue(ProfileDocumentStore.saveCloneDocument(testContext, cloneB, 102, b));

        ProfileDocument loadedA = ProfileDocumentStore.readCloneStrict(testContext, cloneA, 101);
        ProfileDocument loadedB = ProfileDocumentStore.readCloneStrict(testContext, cloneB, 102);
        assertEquals("Clone-A-Display", loadedA.get("deviceLabel"));
        assertEquals("America/New_York", loadedA.get("timeZoneId"));
        assertEquals("Clone-B-Display", loadedB.get("deviceLabel"));
        assertEquals("Asia/Tokyo", loadedB.get("timeZoneId"));
        assertEquals("Global data must remain independent",
                "UTC", loadedGlobal.get("timeZoneId"));
        assertEquals(ProfileFieldRegistry.all().size(),
                ProfileDocumentResolver.resolveAll(loadedA, loadedGlobal).size());
    }

    @Test
    public void curatedCityProfilesCommitAtomicallyAndIncrementOneRevisionEach() throws Exception {
        long revision = ProfileDocumentStore.readRevisionStrict(testContext);
        for (LocationProfileCatalog.CityProfile city : LocationProfileCatalog.all()) {
            assertTrue("Curated profile must be persisted atomically: " + city.id,
                    ProfileDocumentStore.saveGlobalFields(testContext, city.fields()));
            revision++;
            assertEquals("One atomic profile must produce exactly one revision",
                    revision, ProfileDocumentStore.readRevisionStrict(testContext));
            ProfileDocument loaded = ProfileDocumentStore.readGlobalStrict(testContext);
            assertEquals(city.displayName.contains(",") ? city.displayName.substring(0, city.displayName.indexOf(',')) : city.displayName,
                    loaded.get("cityName"));
            assertEquals("CURATED_CITY", loaded.get("locationResolution"));
            assertEquals(Double.valueOf(city.latitude), loaded.get("latitude"));
            assertEquals(Double.valueOf(city.longitude), loaded.get("longitude"));
        }
    }

    @Test
    public void customCoordinatesAreExplicitlyUnresolvedAndDoNotRetainStaleCityMetadata()
            throws Exception {
        LocationProfileCatalog.CityProfile newYork = LocationProfileCatalog.findById("new-york");
        assertNotNull(newYork);
        assertTrue(ProfileDocumentStore.saveGlobalFields(testContext, newYork.fields()));

        Map<String, Object> custom = LocationProfileCatalog.resolveCoordinates(48.8566d, 2.3522d);
        assertEquals("CUSTOM_UNRESOLVED", custom.get("locationResolution"));
        assertEquals("Custom location", custom.get("cityName"));
        assertEquals("ZZ", custom.get("countryCode"));
        assertEquals("CUSTOM", custom.get("regionCode"));
        assertTrue(ProfileDocumentStore.saveGlobalFields(testContext, custom));

        ProfileDocument loaded = ProfileDocumentStore.readGlobalStrict(testContext);
        assertEquals("Custom location", loaded.get("cityName"));
        assertEquals("ZZ", loaded.get("countryCode"));
        assertEquals("CUSTOM", loaded.get("regionCode"));
        assertEquals("CUSTOM_UNRESOLVED", loaded.get("locationResolution"));
        // Time zone remains an explicit independent preference; it is not claimed as
        // a reverse-geocoded result for unknown coordinates.
        assertEquals("America/New_York", loaded.get("timeZoneId"));
    }

    @Test
    public void atomicLocationWritesRemainIsolatedAcrossGlobalAndCompositeCloneScopes()
            throws Exception {
        LocationProfileCatalog.CityProfile newYork = LocationProfileCatalog.findById("new-york");
        LocationProfileCatalog.CityProfile london = LocationProfileCatalog.findById("london");
        assertTrue(ProfileDocumentStore.saveGlobalFields(testContext, newYork.fields()));
        assertTrue(ProfileDocumentStore.saveCloneFields(
                testContext, "com.veyravault.fixture.location-a", 9, london.fields()));

        ProfileDocument global = ProfileDocumentStore.readGlobalStrict(testContext);
        ProfileDocument cloneA = ProfileDocumentStore.readCloneStrict(
                testContext, "com.veyravault.fixture.location-a", 9);
        ProfileDocument cloneB = ProfileDocumentStore.readCloneStrict(
                testContext, "com.veyravault.fixture.location-b", 9);

        assertEquals("New York", global.get("cityName"));
        assertEquals("London", cloneA.get("cityName"));
        assertEquals("America/New_York", global.get("timeZoneId"));
        assertEquals("Europe/London", cloneA.get("timeZoneId"));
        assertTrue("Same numeric user id under another package must remain empty", cloneB.isEmpty());
    }

    @Test
    public void incompleteCoordinatePairIsRejectedWithoutPartialWriteOrRevisionChange()
            throws Exception {
        Map<String, Object> invalid = new java.util.LinkedHashMap<String, Object>();
        invalid.put("latitude", Double.valueOf(40.7128d));
        invalid.put("cityName", "New York");
        long before = ProfileDocumentStore.readRevisionStrict(testContext);
        assertFalse(ProfileDocumentStore.saveGlobalFields(testContext, invalid));
        assertEquals(before, ProfileDocumentStore.readRevisionStrict(testContext));
        assertTrue(ProfileDocumentStore.readGlobalStrict(testContext).isEmpty());
    }

    @Test
    public void completeCloneLocationTupleCanInheritGlobalInOneRevision() throws Exception {
        LocationProfileCatalog.CityProfile globalCity = LocationProfileCatalog.findById("new-york");
        LocationProfileCatalog.CityProfile cloneCity = LocationProfileCatalog.findById("london");
        assertTrue(ProfileDocumentStore.saveGlobalFields(testContext, globalCity.fields()));
        assertTrue(ProfileDocumentStore.saveCloneFields(
                testContext, "com.veyravault.fixture.location-reset", 22, cloneCity.fields()));
        long beforeReset = ProfileDocumentStore.readRevisionStrict(testContext);

        ProfileDocument clone = ProfileDocumentStore.readCloneStrict(
                testContext, "com.veyravault.fixture.location-reset", 22);
        for (String field : new String[]{"locationEnabled", "latitude", "longitude", "countryCode",
                "regionCode", "cityName", "locationResolution", "timeZoneId", "localeTag",
                "currencyCode", "dateFormat", "timeFormat", "measurementSystem", "distanceUnit",
                "temperatureUnit", "weightUnit", "lengthUnit", "weekStart"}) {
            clone.markInheritGlobal(field);
        }
        assertTrue(ProfileDocumentStore.saveCloneDocument(
                testContext, "com.veyravault.fixture.location-reset", 22, clone));
        assertEquals(beforeReset + 1L, ProfileDocumentStore.readRevisionStrict(testContext));

        Map<String, ProfileDocumentResolver.FieldResult> resolved =
                ProfileDocumentResolver.resolveAll(clone,
                        ProfileDocumentStore.readGlobalStrict(testContext));
        for (String field : new String[]{"locationEnabled", "latitude", "longitude", "countryCode",
                "regionCode", "cityName", "locationResolution", "timeZoneId", "localeTag",
                "currencyCode", "dateFormat", "timeFormat", "measurementSystem", "distanceUnit",
                "temperatureUnit", "weightUnit", "lengthUnit", "weekStart"}) {
            assertEquals("Every reset location field must inherit Global: " + field,
                    ProfileDocumentResolver.Source.GLOBAL, resolved.get(field).source);
        }
        assertEquals("New York", resolved.get("cityName").value);
        assertEquals("America/New_York", resolved.get("timeZoneId").value);
    }

    @Test
    public void completeGlobalLocationTupleCanSelectSafeDefaultsInOneRevision() throws Exception {
        LocationProfileCatalog.CityProfile london = LocationProfileCatalog.findById("london");
        assertTrue(ProfileDocumentStore.saveGlobalFields(testContext, london.fields()));
        long beforeReset = ProfileDocumentStore.readRevisionStrict(testContext);

        ProfileDocument global = ProfileDocumentStore.readGlobalStrict(testContext);
        for (String field : new String[]{"locationEnabled", "latitude", "longitude", "countryCode",
                "regionCode", "cityName", "locationResolution", "timeZoneId", "localeTag",
                "currencyCode", "dateFormat", "timeFormat", "measurementSystem", "distanceUnit",
                "temperatureUnit", "weightUnit", "lengthUnit", "weekStart"}) {
            global.markSafeDefault(field);
        }
        assertTrue(ProfileDocumentStore.saveGlobalDocument(testContext, global));
        assertEquals(beforeReset + 1L, ProfileDocumentStore.readRevisionStrict(testContext));

        ProfileDocumentResolver.FieldResult city = ProfileDocumentResolver.resolve(
                "cityName", new ProfileDocument(), global, ProfileFieldRegistry.createSafeDefaults());
        ProfileDocumentResolver.FieldResult zone = ProfileDocumentResolver.resolve(
                "timeZoneId", new ProfileDocument(), global, ProfileFieldRegistry.createSafeDefaults());
        assertEquals("New York", city.value);
        assertEquals(ProfileDocumentResolver.Source.SAFE_DEFAULT, city.source);
        assertEquals("America/New_York", zone.value);
        assertEquals(ProfileDocumentResolver.Source.SAFE_DEFAULT, zone.source);
    }

    @Test
    public void reverseGeocoderUsesOnlyConservativeCuratedRadius() {
        LocationProfileCatalog.CityProfile exact = LocationProfileCatalog.findNearest(40.7128d, -74.0060d);
        assertNotNull(exact);
        assertEquals("new-york", exact.id);
        LocationProfileCatalog.CityProfile nearby = LocationProfileCatalog.findNearest(40.75d, -74.00d);
        assertNotNull("Point within the conservative 25 km radius may match", nearby);
        assertEquals("new-york", nearby.id);
        Map<String, Object> nearbyFields = LocationProfileCatalog.resolveCoordinates(40.75d, -74.00d);
        assertEquals(Double.valueOf(40.75d), nearbyFields.get("latitude"));
        assertEquals(Double.valueOf(-74.00d), nearbyFields.get("longitude"));
        assertTrue("A distant city must remain unresolved",
                LocationProfileCatalog.findNearest(48.8566d, 2.3522d) == null);
    }

    @Test
    public void locationResolutionAcceptsOnlyCanonicalValuesAndRejectsUnknownWithoutMutation()
            throws Exception {
        ProfileFieldRegistry.Field field = ProfileFieldRegistry.get("locationResolution");
        assertNotNull("locationResolution must remain in the canonical registry", field);
        assertTrue("CURATED_CITY is a valid canonical state",
                ProfileFieldRegistry.isValidValue(field, "CURATED_CITY"));
        assertTrue("CUSTOM_UNRESOLVED is a valid canonical state",
                ProfileFieldRegistry.isValidValue(field, "CUSTOM_UNRESOLVED"));
        assertFalse("Unknown states must be rejected",
                ProfileFieldRegistry.isValidValue(field, "HOST_LOCATION"));
        assertFalse("Blank states must be rejected",
                ProfileFieldRegistry.isValidValue(field, " "));

        long initialRevision = ProfileDocumentStore.readRevisionStrict(testContext);
        assertFalse("Invalid Global state must not be persisted",
                ProfileDocumentStore.saveGlobalField(
                        testContext, "locationResolution", "HOST_LOCATION"));
        assertEquals("Rejected Global write must not increment revision",
                initialRevision, ProfileDocumentStore.readRevisionStrict(testContext));

        assertTrue("Global accepts the curated state",
                ProfileDocumentStore.saveGlobalField(
                        testContext, "locationResolution", "CURATED_CITY"));
        assertEquals("CURATED_CITY",
                ProfileDocumentStore.readGlobalStrict(testContext).get("locationResolution"));

        String clonePackage = "com.veyravault.fixture.location-resolution";
        int cloneUserId = 73;
        assertTrue("Exact Clone accepts the unresolved custom state",
                ProfileDocumentStore.saveCloneField(
                        testContext, clonePackage, cloneUserId,
                        "locationResolution", "CUSTOM_UNRESOLVED"));
        assertEquals("Global state must remain unchanged by a Clone override",
                "CURATED_CITY",
                ProfileDocumentStore.readGlobalStrict(testContext).get("locationResolution"));
        assertEquals("Clone state must round-trip independently",
                "CUSTOM_UNRESOLVED",
                ProfileDocumentStore.readCloneStrict(
                        testContext, clonePackage, cloneUserId).get("locationResolution"));

        long beforeRejectedCloneWrite = ProfileDocumentStore.readRevisionStrict(testContext);
        assertFalse("Invalid Clone state must be rejected",
                ProfileDocumentStore.saveCloneField(
                        testContext, clonePackage, cloneUserId,
                        "locationResolution", "UNRECOGNIZED"));
        assertEquals("Rejected Clone write must not increment revision",
                beforeRejectedCloneWrite,
                ProfileDocumentStore.readRevisionStrict(testContext));
        assertEquals("Rejected Clone write must preserve its previous valid value",
                "CUSTOM_UNRESOLVED",
                ProfileDocumentStore.readCloneStrict(
                        testContext, clonePackage, cloneUserId).get("locationResolution"));
    }

    private static Object sampleValue(ProfileFieldRegistry.Field field) {
        if ("locationResolution".equals(field.key)) return "CUSTOM_UNRESOLVED";
        if ("localeTag".equals(field.key)) return "en-US";
        if ("timeZoneId".equals(field.key)) return "UTC";
        if ("countryCode".equals(field.key)) return "US";
        if ("currencyCode".equals(field.key)) return "USD";
        if ("latitude".equals(field.key) || "longitude".equals(field.key)) return Double.valueOf(0.0d);
        switch (field.type) {
            case BOOLEAN: return Boolean.FALSE;
            case INTEGER: return Long.valueOf(123L);
            case DECIMAL: return Double.valueOf(1.25d);
            case STRING: return "fixture-" + field.key;
            default: throw new AssertionError("Unknown field type: " + field.key);
        }
    }

    @Test
    public void globalAndCloneDocumentsRoundTripIndependentlyWithPerFieldResolution()
            throws Exception {
        String cloneA = "com.veyravault.fixture.clonea";
        String cloneB = "com.veyravault.fixture.cloneb";

        assertTrue(ProfileDocumentStore.saveGlobalField(testContext, "localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveGlobalField(
                testContext, "timeZoneId", "Europe/Berlin"));
        assertTrue(ProfileDocumentStore.saveCloneField(
                testContext, cloneA, 41, "timeZoneId", "Asia/Tokyo"));

        ProfileDocument global = ProfileDocumentStore.readGlobalStrict(testContext);
        ProfileDocument a = ProfileDocumentStore.readCloneStrict(testContext, cloneA, 41);
        ProfileDocument b = ProfileDocumentStore.readCloneStrict(testContext, cloneB, 42);

        assertEquals("fr-FR", global.get("localeTag"));
        assertEquals("Europe/Berlin", global.get("timeZoneId"));
        assertEquals("Asia/Tokyo", a.get("timeZoneId"));
        assertFalse("Clone A must not contain Global-only locale as an override",
                a.contains("localeTag"));
        assertTrue("Clone B must not inherit Clone A's private document",
                b.isEmpty());

        Map<String, ProfileDocumentResolver.FieldResult> resolvedA =
                ProfileDocumentResolver.resolveAll(a, global);
        Map<String, ProfileDocumentResolver.FieldResult> resolvedB =
                ProfileDocumentResolver.resolveAll(b, global);

        assertEquals("Asia/Tokyo", resolvedA.get("timeZoneId").value);
        assertEquals(ProfileDocumentResolver.Source.CLONE,
                resolvedA.get("timeZoneId").source);
        assertEquals("fr-FR", resolvedA.get("localeTag").value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL,
                resolvedA.get("localeTag").source);
        assertEquals("Europe/Berlin", resolvedB.get("timeZoneId").value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL,
                resolvedB.get("timeZoneId").source);
        assertTrue("Revision must advance for each committed write",
                ProfileDocumentStore.readRevisionStrict(testContext) >= 3L);
    }

    @Test
    public void clearingCloneFieldInheritsGlobalAndClearingGlobalFieldSelectsSafeDefault()
            throws Exception {
        String clone = "com.veyravault.fixture.reset";
        assertTrue(ProfileDocumentStore.saveGlobalField(
                testContext, "timeZoneId", "Europe/Paris"));
        assertTrue(ProfileDocumentStore.saveCloneField(
                testContext, clone, 7, "timeZoneId", "Asia/Tokyo"));

        assertTrue(ProfileDocumentStore.clearCloneField(
                testContext, clone, 7, "timeZoneId"));
        ProfileDocument cloneAfterReset =
                ProfileDocumentStore.readCloneStrict(testContext, clone, 7);
        assertEquals(ProfileDocument.FieldState.INHERIT_GLOBAL,
                cloneAfterReset.state("timeZoneId"));
        ProfileDocumentResolver.FieldResult inherited =
                ProfileDocumentResolver.resolve("timeZoneId", cloneAfterReset,
                        ProfileDocumentStore.readGlobalStrict(testContext),
                        ProfileFieldRegistry.createSafeDefaults());
        assertEquals("Europe/Paris", inherited.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, inherited.source);

        assertTrue(ProfileDocumentStore.clearGlobalField(testContext, "timeZoneId"));
        ProfileDocument globalAfterClear =
                ProfileDocumentStore.readGlobalStrict(testContext);
        assertEquals(ProfileDocument.FieldState.SAFE_DEFAULT,
                globalAfterClear.state("timeZoneId"));
        ProfileDocumentResolver.FieldResult safe =
                ProfileDocumentResolver.resolve("timeZoneId", cloneAfterReset,
                        globalAfterClear, ProfileFieldRegistry.createSafeDefaults());
        assertEquals("America/New_York", safe.value);
        assertEquals(ProfileDocumentResolver.Source.SAFE_DEFAULT, safe.source);
    }

    @Test
    public void cloneSafeDefaultStatePersistsAndOverridesGlobal() throws Exception {
        String clone = "com.veyravault.fixture.clone-safe-default";
        assertTrue(ProfileDocumentStore.saveGlobalField(
                testContext, "timeZoneId", "America/New_York"));

        ProfileDocument safeOverride = new ProfileDocument();
        safeOverride.markSafeDefault("timeZoneId");
        assertTrue("Clone Safe Default state must persist",
                ProfileDocumentStore.saveCloneDocument(testContext, clone, 12, safeOverride));

        ProfileDocument loadedSafe = ProfileDocumentStore.readCloneStrict(testContext, clone, 12);
        assertEquals(ProfileDocument.FieldState.SAFE_DEFAULT,
                loadedSafe.state("timeZoneId"));
        ProfileDocumentResolver.FieldResult safe = ProfileDocumentResolver.resolve(
                "timeZoneId", loadedSafe, ProfileDocumentStore.readGlobalStrict(testContext),
                ProfileFieldRegistry.createSafeDefaults());
        assertEquals("America/New_York", safe.value);
        assertEquals(ProfileDocumentResolver.Source.SAFE_DEFAULT, safe.source);

        ProfileDocument inheritGlobal = new ProfileDocument();
        inheritGlobal.markInheritGlobal("timeZoneId");
        assertTrue("Clone Inherit Global state must remain persistable",
                ProfileDocumentStore.saveCloneDocument(testContext, clone, 12, inheritGlobal));
        ProfileDocument loadedInherited = ProfileDocumentStore.readCloneStrict(testContext, clone, 12);
        assertEquals(ProfileDocument.FieldState.INHERIT_GLOBAL,
                loadedInherited.state("timeZoneId"));
        ProfileDocumentResolver.FieldResult inherited = ProfileDocumentResolver.resolve(
                "timeZoneId", loadedInherited, ProfileDocumentStore.readGlobalStrict(testContext),
                ProfileFieldRegistry.createSafeDefaults());
        assertEquals("America/New_York", inherited.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, inherited.source);
    }

    @Test
    public void semanticInvalidityFallsBackForOnlyThatField() throws Exception {
        String clone = "com.veyravault.fixture.invalid";
        JSONObject global = new JSONObject();
        global.put("localeTag", "de-DE");
        JSONObject cloneDocument = new JSONObject();
        cloneDocument.put("localeTag", "not a valid locale tag");
        cloneDocument.put("timeZoneId", "Asia/Tokyo");
        JSONObject clones = new JSONObject();
        clones.put(clone + "#9", cloneDocument);
        JSONObject root = new JSONObject();
        root.put("schemaVersion", 1);
        root.put("revision", 12L);
        root.put("updatedAt", 100L);
        root.put("global", global);
        root.put("clones", clones);
        assertTrue(testPrefs.edit().putString(DATA_KEY, root.toString()).commit());

        ProfileDocument loadedClone =
                ProfileDocumentStore.readCloneStrict(testContext, clone, 9);
        ProfileDocument loadedGlobal =
                ProfileDocumentStore.readGlobalStrict(testContext);
        assertTrue("Invalid stored field presence must be retained as an invalid marker",
                loadedClone.isInvalid("localeTag"));

        ProfileDocumentResolver.FieldResult locale =
                ProfileDocumentResolver.resolve("localeTag", loadedClone, loadedGlobal,
                        ProfileFieldRegistry.createSafeDefaults());
        ProfileDocumentResolver.FieldResult zone =
                ProfileDocumentResolver.resolve("timeZoneId", loadedClone, loadedGlobal,
                        ProfileFieldRegistry.createSafeDefaults());
        assertEquals("de-DE", locale.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, locale.source);
        assertEquals("Asia/Tokyo", zone.value);
        assertEquals(ProfileDocumentResolver.Source.CLONE, zone.source);
    }

    @Test
    public void malformedRootAndStructurallyInvalidCloneAreRejectedWithoutOverwrite()
            throws Exception {
        String malformed = "{not-json";
        assertTrue(testPrefs.edit().putString(DATA_KEY, malformed).commit());
        assertFalse(ProfileDocumentStore.saveGlobalField(
                testContext, "localeTag", "en-US"));
        assertEquals("Malformed root must remain untouched", malformed,
                testPrefs.getString(DATA_KEY, null));

        String clone = "com.veyravault.fixture.corrupt";
        JSONObject clones = new JSONObject();
        clones.put(clone + "#3", "not-an-object");
        JSONObject root = new JSONObject();
        root.put("schemaVersion", 1);
        root.put("revision", 4L);
        root.put("updatedAt", 2L);
        root.put("clones", clones);
        String corruptClonePayload = root.toString();
        assertTrue(testPrefs.edit().putString(DATA_KEY, corruptClonePayload).commit());

        assertFalse(ProfileDocumentStore.saveCloneField(
                testContext, clone, 3, "timeZoneId", "UTC"));
        assertEquals("Structurally invalid Clone document must not be overwritten",
                corruptClonePayload, testPrefs.getString(DATA_KEY, null));
    }

    @Test
    public void legacyInternalInstanceIdIsPreservedButNeverResolvedAsAnOverride() throws Exception {
        JSONObject global = new JSONObject();
        global.put("appInstallInstanceId", "legacy-user-entered-value");
        JSONObject root = new JSONObject();
        root.put("schemaVersion", 1);
        root.put("revision", 4L);
        root.put("updatedAt", 100L);
        root.put("global", global);
        assertTrue(testPrefs.edit().putString(DATA_KEY, root.toString()).commit());

        ProfileDocument loaded = ProfileDocumentStore.readGlobalStrict(testContext);
        assertTrue("Legacy internal ID must be treated as invalid, not trusted",
                loaded.isInvalid("appInstallInstanceId"));
        assertFalse(loaded.contains("appInstallInstanceId"));

        assertTrue("Unrelated valid profile update must still commit",
                ProfileDocumentStore.saveGlobalField(testContext, "timeZoneId", "UTC"));
        JSONObject persisted = new JSONObject(testPrefs.getString(DATA_KEY, ""));
        assertEquals("Legacy internal ID bytes must be preserved",
                "legacy-user-entered-value",
                persisted.getJSONObject("global").getString("appInstallInstanceId"));
        ProfileDocumentResolver.FieldResult id = ProfileDocumentResolver.resolve(
                "appInstallInstanceId", new ProfileDocument(), loaded,
                ProfileFieldRegistry.createSafeDefaults());
        assertEquals(ProfileDocumentResolver.Source.UNSET, id.source);
        assertEquals(ProfileFieldRegistry.ApplyStatus.NOT_TESTED, id.status);
    }

    @Test
    public void invalidLocationTelemetryIsRejectedBeforePersistence() throws Exception {
        long before = ProfileDocumentStore.readRevisionStrict(testContext);
        assertFalse(ProfileDocumentStore.saveGlobalField(testContext, "locationAccuracy", -1.0d));
        assertFalse(ProfileDocumentStore.saveGlobalField(testContext, "locationSpeed", -1.0d));
        assertFalse(ProfileDocumentStore.saveGlobalField(testContext, "locationBearing", 361.0d));
        assertFalse(ProfileDocumentStore.saveGlobalField(testContext, "locationTimestamp", -1L));
        assertEquals("Rejected telemetry values must not advance the document revision",
                before, ProfileDocumentStore.readRevisionStrict(testContext));
        assertTrue(ProfileDocumentStore.saveGlobalField(testContext, "locationBearing", 360.0d));
        assertEquals(Double.valueOf(360.0d),
                ProfileDocumentStore.readGlobalStrict(testContext).get("locationBearing"));
    }

    @Test
    public void restrictedServiceOwnedAndObservedOnlyValuesAreRejectedWithoutRevisionChange()
            throws Exception {
        assertFalse(ProfileDocumentStore.saveGlobalField(
                testContext, "imei", "not-a-real-id"));
        assertFalse(ProfileDocumentStore.saveGlobalField(
                testContext, "accountId", "fixture-account"));
        assertFalse(ProfileDocumentStore.saveGlobalField(
                testContext, "publicIpAddress", "203.0.113.7"));
        assertEquals(0L, ProfileDocumentStore.readRevisionStrict(testContext));
        assertTrue("No rejected profile input may be persisted",
                ProfileDocumentStore.readGlobalStrict(testContext).isEmpty());
    }

    @Test
    public void unknownFutureKeysSurviveRegisteredFieldUpdates() throws Exception {
        String clone = "com.veyravault.fixture.forwardcompat";
        JSONObject cloneDocument = new JSONObject();
        cloneDocument.put("futureFieldFromNewerSchema", "preserve-me");
        JSONObject clones = new JSONObject();
        clones.put(clone + "#5", cloneDocument);
        JSONObject root = new JSONObject();
        root.put("schemaVersion", 1);
        root.put("revision", 1L);
        root.put("updatedAt", 1L);
        root.put("clones", clones);
        assertTrue(testPrefs.edit().putString(DATA_KEY, root.toString()).commit());

        assertTrue(ProfileDocumentStore.saveCloneField(
                testContext, clone, 5, "localeTag", "it-IT"));

        JSONObject persisted = new JSONObject(testPrefs.getString(DATA_KEY, ""));
        JSONObject savedClone = persisted.getJSONObject("clones")
                .getJSONObject(clone + "#5");
        assertEquals("preserve-me", savedClone.getString("futureFieldFromNewerSchema"));
        assertEquals("it-IT", savedClone.getString("localeTag"));
    }

    @Test
    public void concurrentCloneFieldWritesDoNotLoseCommittedFields() throws Exception {
        final String clone = "com.veyravault.fixture.concurrent";
        final String[][] fields = new String[][] {
                {"countryCode", "US"},
                {"regionCode", "CA"},
                {"cityName", "Boston"},
                {"currencyCode", "USD"},
                {"dateFormat", "MM/dd/yyyy"},
                {"timeFormat", "12-hour"},
                {"measurementSystem", "US"},
                {"distanceUnit", "mi"},
                {"temperatureUnit", "F"},
                {"weightUnit", "lb"},
                {"lengthUnit", "in"},
                {"weekStart", "Sunday"}
        };
        ExecutorService executor = Executors.newFixedThreadPool(fields.length);
        final CountDownLatch ready = new CountDownLatch(fields.length);
        final CountDownLatch start = new CountDownLatch(1);
        List<Future<Boolean>> writes = new ArrayList<>();

        try {
            for (final String[] field : fields) {
                writes.add(executor.submit(() -> {
                    ready.countDown();
                    if (!start.await(10, TimeUnit.SECONDS)) return false;
                    return ProfileDocumentStore.saveCloneField(
                            testContext, clone, 11, field[0], field[1]);
                }));
            }

            assertTrue("Concurrent writers must reach the start gate",
                    ready.await(10, TimeUnit.SECONDS));
            start.countDown();
            for (Future<Boolean> write : writes) {
                assertTrue("Every serialized field update must commit",
                        write.get(15, TimeUnit.SECONDS));
            }
        } finally {
            start.countDown();
            executor.shutdownNow();
            assertTrue("Writer pool must terminate",
                    executor.awaitTermination(10, TimeUnit.SECONDS));
        }

        ProfileDocument stored =
                ProfileDocumentStore.readCloneStrict(testContext, clone, 11);
        for (String[] field : fields) {
            assertEquals("Concurrent update lost field " + field[0],
                    field[1], stored.get(field[0]));
        }
        assertNotNull("Committed revision must be readable",
                ProfileDocumentStore.readRevisionStrict(testContext));
        assertEquals((long) fields.length,
                ProfileDocumentStore.readRevisionStrict(testContext));
    }

    @Test
    public void differentPackagesWithSameNumericUserIdRemainStrictlyIsolated() throws Exception {
        // Package name is part of the canonical Clone identity. Two different
        // packages may legitimately have the same numeric virtual user ID.
        final int sharedUserId = 55;
        final String packageA = "com.veyravault.fixture.same-user-a";
        final String packageB = "com.veyravault.fixture.same-user-b";

        assertTrue("Global baseline must be stored",
                ProfileDocumentStore.saveGlobalField(testContext, "timeZoneId", "UTC"));
        assertTrue("Clone A override must be stored",
                ProfileDocumentStore.saveCloneField(
                        testContext, packageA, sharedUserId, "timeZoneId", "Asia/Tokyo"));
        assertTrue("Clone B override must be stored",
                ProfileDocumentStore.saveCloneField(
                        testContext, packageB, sharedUserId, "timeZoneId", "Europe/Paris"));

        ProfileDocument cloneA = ProfileDocumentStore.readCloneStrict(
                testContext, packageA, sharedUserId);
        ProfileDocument cloneB = ProfileDocumentStore.readCloneStrict(
                testContext, packageB, sharedUserId);
        ProfileDocument global = ProfileDocumentStore.readGlobalStrict(testContext);

        assertEquals("Asia/Tokyo", cloneA.get("timeZoneId"));
        assertEquals("Europe/Paris", cloneB.get("timeZoneId"));
        assertEquals("UTC", global.get("timeZoneId"));

        ProfileDocumentResolver.FieldResult resolvedA = ProfileDocumentResolver.resolve(
                "timeZoneId", cloneA, global, ProfileFieldRegistry.createSafeDefaults());
        ProfileDocumentResolver.FieldResult resolvedB = ProfileDocumentResolver.resolve(
                "timeZoneId", cloneB, global, ProfileFieldRegistry.createSafeDefaults());
        assertEquals("Asia/Tokyo", resolvedA.value);
        assertEquals(ProfileDocumentResolver.Source.CLONE, resolvedA.source);
        assertEquals("Europe/Paris", resolvedB.value);
        assertEquals(ProfileDocumentResolver.Source.CLONE, resolvedB.source);

        // Clearing only A must make A inherit Global while B remains unchanged.
        assertTrue("Resetting Clone A must succeed",
                ProfileDocumentStore.clearCloneField(
                        testContext, packageA, sharedUserId, "timeZoneId"));

        ProfileDocument cloneAAfterReset = ProfileDocumentStore.readCloneStrict(
                testContext, packageA, sharedUserId);
        ProfileDocument cloneBAfterReset = ProfileDocumentStore.readCloneStrict(
                testContext, packageB, sharedUserId);
        ProfileDocument globalAfterReset = ProfileDocumentStore.readGlobalStrict(testContext);

        assertEquals(ProfileDocument.FieldState.INHERIT_GLOBAL,
                cloneAAfterReset.state("timeZoneId"));
        assertEquals("Europe/Paris", cloneBAfterReset.get("timeZoneId"));
        assertEquals("UTC", globalAfterReset.get("timeZoneId"));

        ProfileDocumentResolver.FieldResult inheritedA = ProfileDocumentResolver.resolve(
                "timeZoneId", cloneAAfterReset, globalAfterReset,
                ProfileFieldRegistry.createSafeDefaults());
        ProfileDocumentResolver.FieldResult stillCloneB = ProfileDocumentResolver.resolve(
                "timeZoneId", cloneBAfterReset, globalAfterReset,
                ProfileFieldRegistry.createSafeDefaults());
        assertEquals("UTC", inheritedA.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, inheritedA.source);
        assertEquals("Europe/Paris", stillCloneB.value);
        assertEquals(ProfileDocumentResolver.Source.CLONE, stillCloneB.source);
    }


    @Test
    public void removingCloneDocumentDeletesOnlyExactCompositeIdentityAndPreservesGlobalAndNeighbors()
            throws Exception {
        ProfileDocument global = new ProfileDocument();
        assertTrue(global.put("localeTag", "en-US"));
        assertTrue(ProfileDocumentStore.saveGlobalDocument(testContext, global));

        ProfileDocument target = new ProfileDocument();
        assertTrue(target.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(testContext, "com.example.cleanup", 7, target));

        ProfileDocument samePackageOtherUser = new ProfileDocument();
        assertTrue(samePackageOtherUser.put("localeTag", "de-DE"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(testContext, "com.example.cleanup", 8, samePackageOtherUser));

        ProfileDocument otherPackageSameUser = new ProfileDocument();
        assertTrue(otherPackageSameUser.put("localeTag", "ja-JP"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(testContext, "com.example.neighbor", 7, otherPackageSameUser));

        long before = ProfileDocumentStore.readRevisionStrict(testContext);
        assertTrue(ProfileDocumentStore.removeCloneDocument(testContext, "com.example.cleanup", 7));
        assertEquals("Removing one existing Clone document increments one revision",
                before + 1L, ProfileDocumentStore.readRevisionStrict(testContext));

        assertNull(ProfileDocumentStore.readCloneStrict(testContext, "com.example.cleanup", 7).get("localeTag"));
        assertEquals("en-US", ProfileDocumentStore.readGlobalStrict(testContext).get("localeTag"));
        assertEquals("de-DE", ProfileDocumentStore.readCloneStrict(testContext, "com.example.cleanup", 8).get("localeTag"));
        assertEquals("ja-JP", ProfileDocumentStore.readCloneStrict(testContext, "com.example.neighbor", 7).get("localeTag"));

        long after = ProfileDocumentStore.readRevisionStrict(testContext);
        assertTrue("Removing an already absent Clone document is idempotent",
                ProfileDocumentStore.removeCloneDocument(testContext, "com.example.cleanup", 7));
        assertEquals(after, ProfileDocumentStore.readRevisionStrict(testContext));
    }


}
