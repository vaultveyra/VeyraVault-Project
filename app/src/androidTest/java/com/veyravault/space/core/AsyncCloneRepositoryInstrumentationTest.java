package com.veyravault.space.core;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.SharedPreferences;
import android.os.Looper;

import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.json.JSONObject;

import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class AsyncCloneRepositoryInstrumentationTest {
    private static final AtomicInteger NEXT_SYNTHETIC_WORKER_PID = new AtomicInteger(1_000_000);

    private Context context;
    private Context rawContext;
    private SharedPreferences preferences;
    private SharedPreferences profilePreferences;
    private SharedPreferences profileDocumentPreferences;
    private SharedPreferences profileRuntimeStatusPreferences;

    private AsyncCloneRepository newRepositoryWithEngineAbsent() {
        return new AsyncCloneRepository(context, (packageName, userId) -> true);
    }

    @Before public void setUp() {
        ProfileRuntimeBindingRegistry.clearForTest();
        rawContext = ApplicationProvider.getApplicationContext();
        // All repository/store preferences are redirected into test-only namespaces.
        // Instrumentation must never clear or overwrite a user's real Clone/session data.
        context = new IsolatedPreferencesContext(rawContext);
        preferences = context.getSharedPreferences("veyravault_clones_v2", Context.MODE_PRIVATE);
        profilePreferences = context.getSharedPreferences("veyravault_profiles_v1", Context.MODE_PRIVATE);
        profileDocumentPreferences = context.getSharedPreferences("veyravault_profile_documents_v1", Context.MODE_PRIVATE);
        profileRuntimeStatusPreferences = context.getSharedPreferences(
                "veyra_profile_runtime_status_v1", Context.MODE_PRIVATE);
        preferences.edit().clear().commit();
        profilePreferences.edit().clear().commit();
        profileDocumentPreferences.edit().clear().commit();
        profileRuntimeStatusPreferences.edit().clear().commit();
    }

    @After public void tearDown() {
        preferences.edit().clear().commit();
        profilePreferences.edit().clear().commit();
        profileDocumentPreferences.edit().clear().commit();
        profileRuntimeStatusPreferences.edit().clear().commit();
        ProfileRuntimeBindingRegistry.clearForTest();
    }

    @Test public void queuedUpsertThenReadPreservesSubmissionOrder() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch done = new CountDownLatch(2);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> write = new AtomicReference<>();
        AtomicReference<AsyncCloneRepository.Result<List<CloneStore.CloneEntry>>> read = new AtomicReference<>();

        CloneStore.CloneEntry entry = cloneEntry("com.example.order", 0);
        TestCloneStoreFixtures.seedClone(context, entry);
        entry.displayName = "Updated order";
        repository.upsertClone(entry, result -> { write.set(result); done.countDown(); });
        repository.loadClones(result -> { read.set(result); done.countDown(); });

        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertTrue(write.get().isSuccess());
        assertTrue(read.get().isSuccess());
        assertEquals(1, read.get().getValue().size());
        assertEquals("com.example.order", read.get().getValue().get(0).packageName);
        repository.close();
    }

    @Test public void singleCloneFixtureSeedPreservesNeighborsAndRejectsDuplicateRegistryRows()
            throws Exception {
        CloneStore.CloneEntry first = cloneEntry("com.example.fixture.first", 2);
        CloneStore.CloneEntry second = cloneEntry("com.example.fixture.second", 5);
        assertTrue(TestCloneStoreFixtures.seedClone(context, first));
        assertTrue(TestCloneStoreFixtures.seedClone(context, second));
        assertEquals(2, CloneStore.readAllStrict(context).size());

        CloneStore.CloneEntry replacement = cloneEntry("com.example.fixture.first", 2);
        replacement.displayName = "Updated synthetic fixture";
        assertTrue(TestCloneStoreFixtures.seedClone(context, replacement));
        List<CloneStore.CloneEntry> rows = CloneStore.readAllStrict(context);
        assertEquals(2, rows.size());
        assertEquals("Updated synthetic fixture", rows.get(0).displayName);
        assertEquals("com.example.fixture.second", rows.get(1).packageName);

        String duplicateRows = "[{\"pkg\":\"com.example.duplicate\",\"uid\":1},"
                + "{\"pkg\":\"com.example.duplicate\",\"uid\":1}]";
        assertTrue(preferences.edit().putString("clones_json", duplicateRows).commit());
        try {
            TestCloneStoreFixtures.seedClone(context, cloneEntry("com.example.new", 8));
            fail("Duplicate fixture identities must fail closed");
        } catch (IllegalStateException expected) {
            assertNotNull(expected);
        }
        assertEquals(duplicateRows, preferences.getString("clones_json", null));

        String malformedRows = "{not-json";
        assertTrue(preferences.edit().putString("clones_json", malformedRows).commit());
        try {
            TestCloneStoreFixtures.seedClone(context, cloneEntry("com.example.new", 8));
            fail("Malformed fixture JSON must fail closed");
        } catch (org.json.JSONException expected) {
            assertNotNull(expected);
        }
        assertEquals(malformedRows, preferences.getString("clones_json", null));
    }

    @Test public void callbacksAreDispatchedOnMainLooper() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<Boolean> mainThread = new AtomicReference<>(false);
        repository.loadClones(result -> {
            mainThread.set(Looper.myLooper() == Looper.getMainLooper());
            done.countDown();
        });
        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertTrue(mainThread.get());
        repository.close();
    }

    @Test public void returnedMutableRecordsDoNotMutatePersistedState() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch first = new CountDownLatch(1);
        CloneStore.CloneEntry copyEntry = cloneEntry("com.example.copy", 1);
        TestCloneStoreFixtures.seedClone(context, copyEntry);
        copyEntry.displayName = "Updated copy";
        repository.upsertClone(copyEntry, result -> {
            assertTrue(result.isSuccess());
            first.countDown();
        });
        assertTrue(first.await(10, TimeUnit.SECONDS));

        CountDownLatch second = new CountDownLatch(1);
        repository.loadClones(result -> {
            assertTrue(result.isSuccess());
            result.getValue().get(0).displayName = "tampered";
            result.getValue().get(0).deniedPermissions.add("tampered.permission");
            second.countDown();
        });
        assertTrue(second.await(10, TimeUnit.SECONDS));

        CountDownLatch third = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<List<CloneStore.CloneEntry>>> persisted = new AtomicReference<>();
        repository.loadClones(result -> { persisted.set(result); third.countDown(); });
        assertTrue(third.await(10, TimeUnit.SECONDS));
        assertEquals("Updated copy", persisted.get().getValue().get(0).displayName);
        assertFalse(persisted.get().getValue().get(0).deniedPermissions.contains("tampered.permission"));
        repository.close();
    }

    @Test public void corruptRegistryIsReturnedAsTypedFailure() throws Exception {
        preferences.edit().putString("clones_json", "{not-json").commit();
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<List<CloneStore.CloneEntry>>> resultRef = new AtomicReference<>();
        repository.loadClones(result -> { resultRef.set(result); done.countDown(); });
        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertFalse(resultRef.get().isSuccess());
        assertEquals(AsyncCloneRepository.Failure.CORRUPT_DATA, resultRef.get().getFailure());
        assertEquals("{not-json", preferences.getString("clones_json", null));
        repository.close();
    }

    @Test public void closedRepositoryRejectsNewWorkExplicitly() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        repository.close();
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<List<CloneStore.CloneEntry>>> resultRef = new AtomicReference<>();
        repository.loadClones(result -> { resultRef.set(result); done.countDown(); });
        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertEquals(AsyncCloneRepository.Failure.EXECUTOR_CLOSED, resultRef.get().getFailure());
    }


    @Test public void profileMigrationDoesNotMarkCorruptRegistryAsImported() {
        preferences.edit().putString("clones_json",
                "[{\"pkg\":\"com.example.bad\",\"uid\":0,\"gpsOn\":\"true\"}]").commit();
        assertFalse(ProfileStore.migrateLegacyLocationSettings(context));
        assertFalse(profilePreferences.getBoolean("legacy_location_import_v1", false));
        assertTrue(preferences.getString("clones_json", "").contains("\"gpsOn\":\"true\""));
    }


    @Test public void collapsedSpacesAndMasterGpsRoundTripThroughRepository() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch writes = new CountDownLatch(2);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> collapsedWrite = new AtomicReference<>();
        AtomicReference<AsyncCloneRepository.Result<Boolean>> masterWrite = new AtomicReference<>();
        repository.setSpaceCollapsed(3, true, result -> { collapsedWrite.set(result); writes.countDown(); });
        repository.setMasterMockGpsEnabled(false, result -> { masterWrite.set(result); writes.countDown(); });
        assertTrue(writes.await(10, TimeUnit.SECONDS));
        assertTrue(collapsedWrite.get().isSuccess());
        assertTrue(masterWrite.get().isSuccess());

        CountDownLatch reads = new CountDownLatch(2);
        AtomicReference<AsyncCloneRepository.Result<java.util.Set<Integer>>> collapsedRead = new AtomicReference<>();
        AtomicReference<AsyncCloneRepository.Result<Boolean>> masterRead = new AtomicReference<>();
        repository.loadCollapsedSpaces(result -> { collapsedRead.set(result); reads.countDown(); });
        repository.loadMasterMockGpsEnabled(result -> { masterRead.set(result); reads.countDown(); });
        assertTrue(reads.await(10, TimeUnit.SECONDS));
        assertTrue(collapsedRead.get().isSuccess());
        assertTrue(collapsedRead.get().getValue().contains(3));
        assertTrue(masterRead.get().isSuccess());
        assertFalse(masterRead.get().getValue());
        repository.close();
    }

    @Test public void globalEnvironmentAndProfilesRoundTrip() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CloneStore.GlobalEnvConfig config = new CloneStore.GlobalEnvConfig();
        config.brand = "google";
        config.manufacturer = "Google";
        config.model = "Pixel 9";
        config.device = "tokay";
        config.countryIso = "gb";
        config.simOperator = "23415";
        config.simOperatorName = "Vodafone";
        CountDownLatch envSaved = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> envSaveResult = new AtomicReference<>();
        repository.saveGlobalEnvironment(config, result -> { envSaveResult.set(result); envSaved.countDown(); });
        assertTrue(envSaved.await(10, TimeUnit.SECONDS));
        assertTrue(envSaveResult.get().isSuccess());

        CountDownLatch envLoaded = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<CloneStore.GlobalEnvConfig>> envLoadResult = new AtomicReference<>();
        repository.loadGlobalEnvironment(result -> { envLoadResult.set(result); envLoaded.countDown(); });
        assertTrue(envLoaded.await(10, TimeUnit.SECONDS));
        assertEquals("Pixel 9", envLoadResult.get().getValue().model);
        assertEquals("gb", envLoadResult.get().getValue().countryIso);

        ProfileSettings profile = new ProfileSettings();
        profile.localeTag = "en-GB";
        profile.timeZoneId = "Europe/London";
        profile.locationEnabled = Boolean.FALSE;
        CountDownLatch profileSaved = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> profileSaveResult = new AtomicReference<>();
        repository.saveGlobalProfile(profile, result -> { profileSaveResult.set(result); profileSaved.countDown(); });
        assertTrue(profileSaved.await(10, TimeUnit.SECONDS));
        assertTrue(profileSaveResult.get().isSuccess());

        CountDownLatch profileLoaded = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<ProfileSettings>> profileLoadResult = new AtomicReference<>();
        repository.loadGlobalProfile(result -> { profileLoadResult.set(result); profileLoaded.countDown(); });
        assertTrue(profileLoaded.await(10, TimeUnit.SECONDS));
        assertEquals("en-GB", profileLoadResult.get().getValue().localeTag);
        assertEquals(Boolean.FALSE, profileLoadResult.get().getValue().locationEnabled);
        repository.close();
    }


    @Test public void globalLocaleAndTimeZoneDefaultsAreFieldScopedAndPreserveCloneOverrides() throws Exception {
        assertTrue(TestCloneStoreFixtures.seedClone(context, cloneEntry("com.example.globaldefaults", 7)));
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        try {
            ProfileSettings cloneOverride = new ProfileSettings();
            cloneOverride.localeTag = "de-DE";
            cloneOverride.timeZoneId = "Europe/Berlin";
            AsyncCloneRepository.Result<Boolean> cloneSaved = awaitResult(
                    callback -> repository.saveCloneProfile("com.example.globaldefaults", 7,
                            cloneOverride, callback));
            assertTrue(cloneSaved.isSuccess());

            ProfileSettings globalLocale = new ProfileSettings();
            globalLocale.localeTag = "fr-FR";
            AsyncCloneRepository.Result<Boolean> localeSaved = awaitResult(
                    callback -> repository.saveGlobalProfile(globalLocale, callback));
            assertTrue(localeSaved.isSuccess());

            ProfileSettings globalTimeZone = new ProfileSettings();
            globalTimeZone.timeZoneId = "Europe/Paris";
            AsyncCloneRepository.Result<Boolean> timeZoneSaved = awaitResult(
                    callback -> repository.saveGlobalProfile(globalTimeZone, callback));
            assertTrue(timeZoneSaved.isSuccess());

            AsyncCloneRepository.Result<ProfileSettings> globalRead = awaitResult(
                    repository::loadGlobalProfile);
            AsyncCloneRepository.Result<ProfileSettings> cloneRead = awaitResult(
                    callback -> repository.loadCloneProfile("com.example.globaldefaults", 7, callback));
            assertTrue(globalRead.isSuccess());
            assertTrue(cloneRead.isSuccess());
            assertEquals("fr-FR", globalRead.getValue().localeTag);
            assertEquals("Europe/Paris", globalRead.getValue().timeZoneId);
            assertEquals("de-DE", cloneRead.getValue().localeTag);
            assertEquals("Europe/Berlin", cloneRead.getValue().timeZoneId);

            ProfileSettings system = new ProfileSettings();
            system.localeTag = "en-US";
            system.timeZoneId = "UTC";
            ProfileResolver.ResolvedProfile cloneEffective =
                    ProfileResolver.resolve(cloneRead.getValue(), globalRead.getValue(), system);
            assertEquals("de-DE", cloneEffective.localeTag);
            assertEquals(ProfileResolver.Source.CLONE, cloneEffective.localeSource);
            assertEquals("Europe/Berlin", cloneEffective.timeZoneId);
            assertEquals(ProfileResolver.Source.CLONE, cloneEffective.timeZoneSource);

            AsyncCloneRepository.Result<Boolean> localeCleared = awaitResult(
                    callback -> repository.clearGlobalProfileField("localeTag", callback));
            assertTrue(localeCleared.isSuccess());

            AsyncCloneRepository.Result<ProfileSettings> globalAfterReset = awaitResult(
                    repository::loadGlobalProfile);
            AsyncCloneRepository.Result<ProfileSettings> cloneAfterReset = awaitResult(
                    callback -> repository.loadCloneProfile("com.example.globaldefaults", 7, callback));
            assertTrue(globalAfterReset.isSuccess());
            assertTrue(cloneAfterReset.isSuccess());
            assertNull(globalAfterReset.getValue().localeTag);
            assertEquals("Europe/Paris", globalAfterReset.getValue().timeZoneId);
            assertEquals("de-DE", cloneAfterReset.getValue().localeTag);
            assertEquals("Europe/Berlin", cloneAfterReset.getValue().timeZoneId);

            ProfileResolver.ResolvedProfile globalFallback =
                    ProfileResolver.resolve(new ProfileSettings(), globalAfterReset.getValue(), system);
            assertEquals("en-US", globalFallback.localeTag);
            assertEquals(ProfileResolver.Source.SAFE_DEFAULT, globalFallback.localeSource);
            assertEquals("Europe/Paris", globalFallback.timeZoneId);
            assertEquals(ProfileResolver.Source.GLOBAL, globalFallback.timeZoneSource);
        } finally {
            repository.close();
        }
    }

    @Test public void completeCloneLocationResetToGlobalPersistsAllFieldStatesAndClearsOnlyTargetLegacyMirror() throws Exception {
        String targetPackage = "com.example.locationreset.target";
        int targetUser = 2;
        String neighborPackage = "com.example.locationreset.neighbor";
        int neighborUser = 4;
        LocationProfileCatalog.CityProfile globalCity = LocationProfileCatalog.findById("new-york");
        LocationProfileCatalog.CityProfile targetCity = LocationProfileCatalog.findById("london");
        LocationProfileCatalog.CityProfile neighborCity = LocationProfileCatalog.findById("tokyo");
        assertNotNull(globalCity);
        assertNotNull(targetCity);
        assertNotNull(neighborCity);

        TestCloneStoreFixtures.seedClones(context,
                cloneEntry(targetPackage, targetUser), cloneEntry(neighborPackage, neighborUser));
        assertTrue(ProfileDocumentStore.saveGlobalFields(context, globalCity.fields()));
        assertTrue(ProfileDocumentStore.saveCloneFields(
                context, targetPackage, targetUser, targetCity.fields()));
        assertTrue(ProfileDocumentStore.saveCloneFields(
                context, neighborPackage, neighborUser, neighborCity.fields()));

        ProfileSettings globalLegacy = new ProfileSettings();
        globalLegacy.localeTag = "en-US";
        globalLegacy.timeZoneId = "America/New_York";
        globalLegacy.locationEnabled = Boolean.TRUE;
        globalLegacy.latitude = Double.valueOf(globalCity.latitude);
        globalLegacy.longitude = Double.valueOf(globalCity.longitude);
        assertTrue(ProfileStore.saveGlobal(context, globalLegacy));

        ProfileSettings targetLegacy = new ProfileSettings();
        targetLegacy.localeTag = "en-GB";
        targetLegacy.timeZoneId = "Europe/London";
        targetLegacy.locationEnabled = Boolean.TRUE;
        targetLegacy.latitude = Double.valueOf(targetCity.latitude);
        targetLegacy.longitude = Double.valueOf(targetCity.longitude);
        assertTrue(ProfileStore.saveCloneOverride(context, targetPackage, targetUser, targetLegacy));

        ProfileSettings neighborLegacy = new ProfileSettings();
        neighborLegacy.localeTag = "ja-JP";
        neighborLegacy.timeZoneId = "Asia/Tokyo";
        neighborLegacy.locationEnabled = Boolean.TRUE;
        neighborLegacy.latitude = Double.valueOf(neighborCity.latitude);
        neighborLegacy.longitude = Double.valueOf(neighborCity.longitude);
        assertTrue(ProfileStore.saveCloneOverride(context, neighborPackage, neighborUser, neighborLegacy));

        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        try {
            AsyncCloneRepository.Result<Boolean> reset = awaitResult(
                    callback -> repository.clearCloneLocationOverrides(targetPackage, targetUser, callback));
            assertTrue("Clone reset-to-Global should commit", reset.isSuccess());
            assertEquals(Boolean.TRUE, reset.getValue());

            ProfileDocument targetDocument =
                    ProfileDocumentStore.readCloneStrict(context, targetPackage, targetUser);
            ProfileDocument globalDocument = ProfileDocumentStore.readGlobalStrict(context);
            String[] fields = completeLocationProfileFields();
            assertEquals("The full location/environment tuple must contain 18 fields", 18, fields.length);
            Map<String, ProfileDocumentResolver.FieldResult> effective =
                    ProfileDocumentResolver.resolveAll(targetDocument, globalDocument);
            for (String field : fields) {
                assertEquals("Clone field must explicitly inherit Global: " + field,
                        ProfileDocument.FieldState.INHERIT_GLOBAL, targetDocument.state(field));
                assertFalse("Inherited field must not retain a stale Clone value: " + field,
                        targetDocument.contains(field));
                assertEquals("Reset field must resolve from Global: " + field,
                        ProfileDocumentResolver.Source.GLOBAL, effective.get(field).source);
                assertEquals("Reset field must resolve to the Global value: " + field,
                        globalCity.fields().get(field), effective.get(field).value);
            }

            ProfileSettings clearedTargetLegacy =
                    ProfileStore.readCloneOverrideStrict(context, targetPackage, targetUser);
            assertNull(clearedTargetLegacy.locationEnabled);
            assertNull(clearedTargetLegacy.latitude);
            assertNull(clearedTargetLegacy.longitude);
            assertNull(clearedTargetLegacy.localeTag);
            assertNull(clearedTargetLegacy.timeZoneId);

            JSONObject legacyRoot = new JSONObject(profilePreferences.getString("profiles_json", "{}"));
            JSONObject legacyClones = legacyRoot.getJSONObject("clones");
            JSONObject targetLegacyRecord = legacyClones.getJSONObject(targetPackage + "#" + targetUser);
            assertTrue("Legacy import tombstone must prevent old GPS values from being re-imported",
                    targetLegacyRecord.getBoolean("legacyLocationCleared"));

            CloneStore.CloneEntry staleLegacyEntry = cloneEntry(targetPackage, targetUser);
            staleLegacyEntry.mockGpsEnabled = true;
            staleLegacyEntry.latitude = targetCity.latitude;
            staleLegacyEntry.longitude = targetCity.longitude;
            assertTrue("A legacy import scan should remain safe after explicit inheritance",
                    ProfileStore.importLegacyLocationSettings(
                            context, Collections.singletonList(staleLegacyEntry)));
            ProfileSettings afterLegacyImport =
                    ProfileStore.readCloneOverrideStrict(context, targetPackage, targetUser);
            assertNull("The tombstone must block resurrection of the old GPS-enabled flag",
                    afterLegacyImport.locationEnabled);
            assertNull("The tombstone must block resurrection of the old latitude",
                    afterLegacyImport.latitude);
            assertNull("The tombstone must block resurrection of the old longitude",
                    afterLegacyImport.longitude);

            ProfileDocument neighborDocument =
                    ProfileDocumentStore.readCloneStrict(context, neighborPackage, neighborUser);
            assertEquals("Tokyo", neighborDocument.get("cityName"));
            assertEquals("Asia/Tokyo", neighborDocument.get("timeZoneId"));
            ProfileSettings retainedNeighborLegacy =
                    ProfileStore.readCloneOverrideStrict(context, neighborPackage, neighborUser);
            assertEquals(Boolean.TRUE, retainedNeighborLegacy.locationEnabled);
            assertEquals("ja-JP", retainedNeighborLegacy.localeTag);
            assertEquals("Asia/Tokyo", retainedNeighborLegacy.timeZoneId);

            assertEquals("Global profile must not be changed by a Clone reset",
                    "New York", ProfileDocumentStore.readGlobalStrict(context).get("cityName"));
            ProfileSettings retainedGlobalLegacy = ProfileStore.readGlobalStrict(context);
            assertEquals(Boolean.TRUE, retainedGlobalLegacy.locationEnabled);
            assertEquals("en-US", retainedGlobalLegacy.localeTag);
            assertEquals("America/New_York", retainedGlobalLegacy.timeZoneId);
        } finally {
            repository.close();
        }
    }

    @Test public void completeGlobalLocationResetToSafeDefaultsPreservesCloneOverrides() throws Exception {
        String clonePackage = "com.example.locationreset.global.clone";
        int cloneUser = 6;
        LocationProfileCatalog.CityProfile globalCity = LocationProfileCatalog.findById("london");
        LocationProfileCatalog.CityProfile cloneCity = LocationProfileCatalog.findById("tokyo");
        assertNotNull(globalCity);
        assertNotNull(cloneCity);

        TestCloneStoreFixtures.seedClone(context, cloneEntry(clonePackage, cloneUser));
        assertTrue(ProfileDocumentStore.saveGlobalFields(context, globalCity.fields()));
        assertTrue(ProfileDocumentStore.saveCloneFields(
                context, clonePackage, cloneUser, cloneCity.fields()));

        ProfileSettings globalLegacy = new ProfileSettings();
        globalLegacy.localeTag = "en-GB";
        globalLegacy.timeZoneId = "Europe/London";
        globalLegacy.locationEnabled = Boolean.TRUE;
        globalLegacy.latitude = Double.valueOf(globalCity.latitude);
        globalLegacy.longitude = Double.valueOf(globalCity.longitude);
        assertTrue(ProfileStore.saveGlobal(context, globalLegacy));

        ProfileSettings cloneLegacy = new ProfileSettings();
        cloneLegacy.localeTag = "ja-JP";
        cloneLegacy.timeZoneId = "Asia/Tokyo";
        cloneLegacy.locationEnabled = Boolean.TRUE;
        cloneLegacy.latitude = Double.valueOf(cloneCity.latitude);
        cloneLegacy.longitude = Double.valueOf(cloneCity.longitude);
        assertTrue(ProfileStore.saveCloneOverride(context, clonePackage, cloneUser, cloneLegacy));

        long revisionBeforeReset = ProfileDocumentStore.readRevisionStrict(context);
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        try {
            AsyncCloneRepository.Result<Boolean> reset =
                    awaitResult(repository::resetGlobalLocationProfileToSafeDefaults);
            assertTrue("Global reset-to-Safe-Defaults should commit", reset.isSuccess());
            assertEquals(Boolean.TRUE, reset.getValue());
            assertEquals("All 18 Global states must be persisted in one document revision",
                    revisionBeforeReset + 1L, ProfileDocumentStore.readRevisionStrict(context));

            ProfileDocument globalDocument = ProfileDocumentStore.readGlobalStrict(context);
            ProfileDocument cloneDocument =
                    ProfileDocumentStore.readCloneStrict(context, clonePackage, cloneUser);
            ProfileDocument safeDefaults = ProfileFieldRegistry.createSafeDefaults();
            String[] fields = completeLocationProfileFields();
            assertEquals("The full location/environment tuple must contain 18 fields", 18, fields.length);

            Map<String, ProfileDocumentResolver.FieldResult> globalEffective =
                    ProfileDocumentResolver.resolveAll(new ProfileDocument(), globalDocument);
            for (String field : fields) {
                assertEquals("Global field must explicitly use Safe Default: " + field,
                        ProfileDocument.FieldState.SAFE_DEFAULT, globalDocument.state(field));
                assertFalse("Safe Default field must not retain an old Global value: " + field,
                        globalDocument.contains(field));
                assertEquals("Global field must resolve from Safe Default: " + field,
                        ProfileDocumentResolver.Source.SAFE_DEFAULT, globalEffective.get(field).source);
                assertEquals("Global Safe Default value mismatch: " + field,
                        safeDefaults.get(field), globalEffective.get(field).value);
            }

            ProfileSettings clearedGlobalLegacy = ProfileStore.readGlobalStrict(context);
            assertNull(clearedGlobalLegacy.locationEnabled);
            assertNull(clearedGlobalLegacy.latitude);
            assertNull(clearedGlobalLegacy.longitude);
            assertNull(clearedGlobalLegacy.localeTag);
            assertNull(clearedGlobalLegacy.timeZoneId);

            Map<String, ProfileDocumentResolver.FieldResult> cloneEffective =
                    ProfileDocumentResolver.resolveAll(cloneDocument, globalDocument);
            for (String field : fields) {
                assertEquals("Clone override must survive Global reset: " + field,
                        ProfileDocumentResolver.Source.CLONE, cloneEffective.get(field).source);
                assertEquals("Clone value must remain unchanged after Global reset: " + field,
                        cloneCity.fields().get(field), cloneEffective.get(field).value);
            }
            ProfileSettings retainedCloneLegacy =
                    ProfileStore.readCloneOverrideStrict(context, clonePackage, cloneUser);
            assertEquals(Boolean.TRUE, retainedCloneLegacy.locationEnabled);
            assertEquals("ja-JP", retainedCloneLegacy.localeTag);
            assertEquals("Asia/Tokyo", retainedCloneLegacy.timeZoneId);
        } finally {
            repository.close();
        }
    }

    @Test public void invalidPersistedProfileValuesFallBackIndependently() throws Exception {
        assertTrue(TestCloneStoreFixtures.seedClone(context, cloneEntry("com.example.profile", 7)));
        profilePreferences.edit().putString("profiles_json",
                "{\"schemaVersion\":1,"
                + "\"global\":{\"localeTag\":\"fr-FR\",\"timeZoneId\":\"Europe/Paris\",\"latitude\":48.0,\"longitude\":2.0},"
                + "\"clones\":{\"com.example.profile#7\":{"
                + "\"localeTag\":\"invalid locale\",\"timeZoneId\":\"Mars/Olympus\","
                + "\"latitude\":999.0,\"longitude\":45.0,\"locationEnabled\":false}}}")
                .commit();

        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch loaded = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<ProfileSettings>> cloneResult = new AtomicReference<>();
        repository.loadCloneProfile("com.example.profile", 7,
                result -> { cloneResult.set(result); loaded.countDown(); });
        assertTrue(loaded.await(10, TimeUnit.SECONDS));
        assertTrue("Invalid semantic values must not fail the whole profile read",
                cloneResult.get().isSuccess());
        ProfileSettings parsed = cloneResult.get().getValue();
        assertNull(parsed.localeTag);
        assertNull(parsed.timeZoneId);
        assertNull(parsed.latitude);
        assertEquals(Double.valueOf(45.0), parsed.longitude);
        assertEquals(Boolean.FALSE, parsed.locationEnabled);

        ProfileResolver.ResolvedProfile effective = ProfileStore.resolve(
                context, "com.example.profile", 7, new ProfileSettings());
        assertEquals("fr-FR", effective.localeTag);
        assertEquals(ProfileResolver.Source.GLOBAL, effective.localeSource);
        assertEquals("Europe/Paris", effective.timeZoneId);
        assertEquals(ProfileResolver.Source.GLOBAL, effective.timeZoneSource);
        assertEquals(Double.valueOf(48.0), effective.latitude);
        assertEquals(ProfileResolver.Source.GLOBAL, effective.latitudeSource);
        assertEquals(Double.valueOf(45.0), effective.longitude);
        assertEquals(ProfileResolver.Source.CLONE, effective.longitudeSource);
        assertEquals(Boolean.FALSE, effective.locationEnabled);
        assertEquals(ProfileResolver.Source.CLONE, effective.locationEnabledSource);

        // Reading/resolving must not rewrite or erase the original persisted payload.
        assertTrue(profilePreferences.getString("profiles_json", "").contains("\"invalid locale\""));
        repository.close();
    }

    @Test public void activeLaunchMarkerRequiresAndReturnsExistingClone() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CloneStore.CloneEntry entry = cloneEntry("com.example.active", 2);
        TestCloneStoreFixtures.seedClone(context, entry);
        entry.displayName = "Updated active";
        CountDownLatch saved = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> saveResult = new AtomicReference<>();
        repository.upsertClone(entry, result -> { saveResult.set(result); saved.countDown(); });
        assertTrue(saved.await(10, TimeUnit.SECONDS));
        assertTrue(saveResult.get().isSuccess());

        CountDownLatch recorded = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> recordResult = new AtomicReference<>();
        repository.recordActiveLaunch(entry, result -> { recordResult.set(result); recorded.countDown(); });
        assertTrue(recorded.await(10, TimeUnit.SECONDS));
        assertTrue(recordResult.get().isSuccess());

        CountDownLatch loaded = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<CloneStore.CloneEntry>> loadResult = new AtomicReference<>();
        repository.loadLastActiveLaunch(result -> { loadResult.set(result); loaded.countDown(); });
        assertTrue(loaded.await(10, TimeUnit.SECONDS));
        assertTrue(loadResult.get().isSuccess());
        assertEquals("com.example.active", loadResult.get().getValue().packageName);
        assertEquals(2, loadResult.get().getValue().userId);
        repository.close();
    }

    @Test public void malformedSettingsAreReportedAsCorruptData() throws Exception {
        preferences.edit().putString("collapsed_spaces", "not-a-set")
                .putString("global_device_json", "{broken")
                .putString("master_mock_gps", "not-a-boolean").commit();
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch done = new CountDownLatch(3);
        AtomicReference<AsyncCloneRepository.Result<java.util.Set<Integer>>> collapsed = new AtomicReference<>();
        AtomicReference<AsyncCloneRepository.Result<CloneStore.GlobalEnvConfig>> global = new AtomicReference<>();
        AtomicReference<AsyncCloneRepository.Result<Boolean>> master = new AtomicReference<>();
        repository.loadCollapsedSpaces(result -> { collapsed.set(result); done.countDown(); });
        repository.loadGlobalEnvironment(result -> { global.set(result); done.countDown(); });
        repository.loadMasterMockGpsEnabled(result -> { master.set(result); done.countDown(); });
        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertEquals(AsyncCloneRepository.Failure.CORRUPT_DATA, collapsed.get().getFailure());
        assertEquals(AsyncCloneRepository.Failure.CORRUPT_DATA, global.get().getFailure());
        assertEquals(AsyncCloneRepository.Failure.CORRUPT_DATA, master.get().getFailure());
        assertEquals("not-a-set", preferences.getString("collapsed_spaces", null));
        assertEquals("{broken", preferences.getString("global_device_json", null));
        assertEquals("not-a-boolean", preferences.getString("master_mock_gps", null));
        repository.close();
    }

    @Test public void unsupportedProfileSchemaIsNotReportedAsEmptySuccess() throws Exception {
        profilePreferences.edit().putString("profiles_json", "{\"schemaVersion\":999}").commit();
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<ProfileSettings>> resultRef = new AtomicReference<>();
        repository.loadGlobalProfile(result -> { resultRef.set(result); done.countDown(); });
        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertEquals(AsyncCloneRepository.Failure.CORRUPT_DATA, resultRef.get().getFailure());
        assertEquals("{\"schemaVersion\":999}", profilePreferences.getString("profiles_json", null));
        repository.close();
    }

    @Test public void unsupportedProfileFieldClearIsRejectedAsInvalidInput() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch done = new CountDownLatch(2);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> global = new AtomicReference<>();
        AtomicReference<AsyncCloneRepository.Result<Boolean>> clone = new AtomicReference<>();
        repository.clearGlobalProfileField("unknownField", result -> { global.set(result); done.countDown(); });
        repository.clearCloneProfileField("com.example.invalid", 0, "unknownField",
                result -> { clone.set(result); done.countDown(); });
        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertEquals(AsyncCloneRepository.Failure.INVALID_INPUT, global.get().getFailure());
        assertEquals(AsyncCloneRepository.Failure.INVALID_INPUT, clone.get().getFailure());
        repository.close();
    }

    @Test public void closedSingletonIsRecreatedOnNextAccess() throws Exception {
        AsyncCloneRepository first = AsyncCloneRepository.getInstance(context);
        first.close();
        AsyncCloneRepository second = AsyncCloneRepository.getInstance(context);
        assertNotSame(first, second);
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<List<CloneStore.CloneEntry>>> resultRef = new AtomicReference<>();
        second.loadClones(result -> { resultRef.set(result); done.countDown(); });
        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertTrue(resultRef.get().isSuccess());
        second.close();
    }


    @Test public void independentRepositoriesCannotReserveSamePackageUserId() throws Exception {
        AsyncCloneRepository first = newRepositoryWithEngineAbsent();
        AsyncCloneRepository second = newRepositoryWithEngineAbsent();
        CountDownLatch done = new CountDownLatch(2);
        AtomicReference<AsyncCloneRepository.Result<CloneStore.CloneReservation>> a = new AtomicReference<>();
        AtomicReference<AsyncCloneRepository.Result<CloneStore.CloneReservation>> b = new AtomicReference<>();

        first.reserveNextUserId("com.example.concurrent", result -> { a.set(result); done.countDown(); });
        second.reserveNextUserId("com.example.concurrent", result -> { b.set(result); done.countDown(); });

        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertTrue(a.get().isSuccess());
        assertTrue(b.get().isSuccess());
        assertNotEquals(a.get().getValue().getUserId(), b.get().getValue().getUserId());
        assertNotEquals(a.get().getValue().getToken(), b.get().getValue().getToken());
        assertEquals(2, CloneStore.readPendingReservationsStrict(context).size());
        first.close();
        second.close();
    }

    @Test public void reservationSurvivesRepositoryRecreationAndCommitConsumesOnlyItsToken() throws Exception {
        AsyncCloneRepository first = newRepositoryWithEngineAbsent();
        CountDownLatch reserved = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<CloneStore.CloneReservation>> reservationRef = new AtomicReference<>();
        first.reserveNextUserId("com.example.durable", result -> {
            reservationRef.set(result);
            reserved.countDown();
        });
        assertTrue(reserved.await(10, TimeUnit.SECONDS));
        assertTrue(reservationRef.get().isSuccess());
        CloneStore.CloneReservation reservation = reservationRef.get().getValue();
        first.close();

        AsyncCloneRepository restarted = newRepositoryWithEngineAbsent();
        CountDownLatch nextReserved = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<CloneStore.CloneReservation>> nextRef = new AtomicReference<>();
        restarted.reserveNextUserId("com.example.durable", result -> {
            nextRef.set(result);
            nextReserved.countDown();
        });
        assertTrue(nextReserved.await(10, TimeUnit.SECONDS));
        assertTrue(nextRef.get().isSuccess());
        assertEquals(reservation.getUserId() + 1, nextRef.get().getValue().getUserId());

        CloneStore.CloneEntry wrong = cloneEntry("com.example.other", reservation.getUserId());
        CountDownLatch mismatchDone = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> mismatch = new AtomicReference<>();
        restarted.commitReservedClone(wrong, reservation, result -> {
            mismatch.set(result);
            mismatchDone.countDown();
        });
        assertTrue(mismatchDone.await(10, TimeUnit.SECONDS));
        assertFalse(mismatch.get().isSuccess());
        assertEquals(2, CloneStore.readPendingReservationsStrict(context).size());

        CloneStore.CloneEntry correct = cloneEntry(reservation.getPackageName(), reservation.getUserId());
        CountDownLatch committed = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> commitResult = new AtomicReference<>();
        restarted.commitReservedClone(correct, reservation, result -> {
            commitResult.set(result);
            committed.countDown();
        });
        assertTrue(committed.await(10, TimeUnit.SECONDS));
        assertTrue(commitResult.get().isSuccess());
        assertEquals(1, CloneStore.readAllStrict(context).size());
        List<CloneStore.CloneReservation> remaining = CloneStore.readPendingReservationsStrict(context);
        assertEquals(1, remaining.size());
        assertEquals(nextRef.get().getValue().getToken(), remaining.get(0).getToken());
        restarted.close();
    }

    @Test public void reservationReleaseRequiresExplicitEngineAbsenceAndAllowsSafeReuse() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch reserved = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<CloneStore.CloneReservation>> reservationRef = new AtomicReference<>();
        repository.reserveNextUserId("com.example.release", result -> {
            reservationRef.set(result);
            reserved.countDown();
        });
        assertTrue(reserved.await(10, TimeUnit.SECONDS));
        assertTrue(reservationRef.get().isSuccess());
        CloneStore.CloneReservation reservation = reservationRef.get().getValue();

        CountDownLatch refused = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> refusedRef = new AtomicReference<>();
        repository.releaseReservationAfterEngineAbsence(reservation, false, result -> {
            refusedRef.set(result);
            refused.countDown();
        });
        assertTrue(refused.await(10, TimeUnit.SECONDS));
        assertEquals(AsyncCloneRepository.Failure.ENGINE_STATE_UNCONFIRMED, refusedRef.get().getFailure());
        assertEquals(1, CloneStore.readPendingReservationsStrict(context).size());

        CountDownLatch released = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> releaseRef = new AtomicReference<>();
        repository.releaseReservationAfterEngineAbsence(reservation, true, result -> {
            releaseRef.set(result);
            released.countDown();
        });
        assertTrue(released.await(10, TimeUnit.SECONDS));
        assertTrue(releaseRef.get().isSuccess());
        assertTrue(CloneStore.readPendingReservationsStrict(context).isEmpty());

        CountDownLatch reused = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<CloneStore.CloneReservation>> reusedRef = new AtomicReference<>();
        repository.reserveNextUserId("com.example.release", result -> {
            reusedRef.set(result);
            reused.countDown();
        });
        assertTrue(reused.await(10, TimeUnit.SECONDS));
        assertTrue(reusedRef.get().isSuccess());
        assertEquals(reservation.getUserId(), reusedRef.get().getValue().getUserId());
        repository.close();
    }

    @Test public void reservationReleaseRefusesRegistryConflictAndPreservesJournal() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch reserved = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<CloneStore.CloneReservation>> reservationRef = new AtomicReference<>();
        repository.reserveNextUserId("com.example.releaseconflict", result -> {
            reservationRef.set(result);
            reserved.countDown();
        });
        assertTrue(reserved.await(10, TimeUnit.SECONDS));
        assertTrue(reservationRef.get().isSuccess());
        CloneStore.CloneReservation reservation = reservationRef.get().getValue();
        String journalBefore = preferences.getString("pending_clone_reservations_json", null);
        assertNotNull(journalBefore);

        // Simulate an inconsistent persisted registry that collides with the pending identity.
        String conflictingClones = "[{\"pkg\":\"com.example.releaseconflict\",\"uid\":"
                + reservation.getUserId() + "}]";
        assertTrue(preferences.edit().putString("clones_json", conflictingClones).commit());

        CountDownLatch released = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> releaseResult = new AtomicReference<>();
        repository.releaseReservationAfterEngineAbsence(reservation, true, result -> {
            releaseResult.set(result);
            released.countDown();
        });
        assertTrue(released.await(10, TimeUnit.SECONDS));
        assertFalse(releaseResult.get().isSuccess());
        assertEquals(AsyncCloneRepository.Failure.CORRUPT_DATA, releaseResult.get().getFailure());
        assertEquals(conflictingClones, preferences.getString("clones_json", null));
        assertEquals(journalBefore, preferences.getString("pending_clone_reservations_json", null));
        repository.close();
    }

    @Test public void pendingReservationCannotBeStolenByOrdinaryCloneUpsert() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch reserved = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<CloneStore.CloneReservation>> reservationRef = new AtomicReference<>();
        repository.reserveNextUserId("com.example.steal", result -> {
            reservationRef.set(result);
            reserved.countDown();
        });
        assertTrue(reserved.await(10, TimeUnit.SECONDS));
        CloneStore.CloneReservation reservation = reservationRef.get().getValue();

        CloneStore.CloneEntry competing = cloneEntry("com.example.steal", reservation.getUserId());
        CountDownLatch upserted = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> upsertRef = new AtomicReference<>();
        repository.upsertClone(competing, result -> {
            upsertRef.set(result);
            upserted.countDown();
        });
        assertTrue(upserted.await(10, TimeUnit.SECONDS));
        assertFalse(upsertRef.get().isSuccess());
        assertTrue(CloneStore.readAllStrict(context).isEmpty());
        assertEquals(1, CloneStore.readPendingReservationsStrict(context).size());
        repository.close();
    }


    @Test public void engineInstallStateMappingPreservesInstalledAbsentAndUnknown() {
        assertEquals(Engine.CloneInstallState.INSTALLED,
                Engine.classifyInstalledQueryResult(Boolean.TRUE));
        assertEquals(Engine.CloneInstallState.ABSENT,
                Engine.classifyInstalledQueryResult(Boolean.FALSE));
        assertEquals(Engine.CloneInstallState.UNKNOWN,
                Engine.classifyInstalledQueryResult(null));
    }

    @Test public void engineAbsenceRequiresPackageUserDataDirectoriesToBeAbsent() {
        assertEquals(Engine.CloneInstallState.UNKNOWN,
                Engine.classifyInstallStateWithDataCheck(
                        Engine.CloneInstallState.ABSENT, false));
        assertEquals(Engine.CloneInstallState.ABSENT,
                Engine.classifyInstallStateWithDataCheck(
                        Engine.CloneInstallState.ABSENT, true));
        assertEquals(Engine.CloneInstallState.INSTALLED,
                Engine.classifyInstallStateWithDataCheck(
                        Engine.CloneInstallState.INSTALLED, false));
        assertEquals(Engine.CloneInstallState.UNKNOWN,
                Engine.classifyInstallStateWithDataCheck(
                        Engine.CloneInstallState.UNKNOWN, true));
    }

    @Test public void provisioningEngineMutationRequiresExactUnconsumedReservation() throws Exception {
        CloneStore.CloneReservation target =
                CloneStore.reserveNextUserId(context, "com.example.rollbackguard");
        CloneStore.CloneReservation samePackageSibling =
                CloneStore.reserveNextUserId(context, "com.example.rollbackguard");
        CloneStore.CloneReservation sameUserOtherPackage =
                CloneStore.reserveNextUserId(context, "com.example.rollbackguard.other");

        CloneStore.requirePendingReservationForEngineOperation(context, target);
        CloneStore.requirePendingReservationForEngineOperation(context, samePackageSibling);
        CloneStore.requirePendingReservationForEngineOperation(context, sameUserOtherPackage);

        assertTrue(CloneStore.releaseReservationAfterEngineAbsence(context, target, true));
        try {
            CloneStore.requirePendingReservationForEngineOperation(context, target);
            fail("A released reservation must not authorize Engine uninstall");
        } catch (IllegalStateException expected) {
            assertNotNull(expected);
        }

        // Releasing one exact token must not consume sibling package/user reservations.
        CloneStore.requirePendingReservationForEngineOperation(context, samePackageSibling);
        CloneStore.requirePendingReservationForEngineOperation(context, sameUserOtherPackage);

        CloneStore.CloneReservation replacement =
                CloneStore.reserveNextUserId(context, "com.example.rollbackguard");
        assertEquals(target.getUserId(), replacement.getUserId());
        CloneStore.CloneEntry committed = cloneEntry(
                replacement.getPackageName(), replacement.getUserId());
        assertTrue(CloneStore.commitReservedClone(context, committed, replacement));
        try {
            CloneStore.requirePendingReservationForEngineOperation(context, replacement);
            fail("A committed Clone row must not be uninstalled by stale provisioning rollback");
        } catch (IllegalStateException expected) {
            assertNotNull(expected);
        }

        CloneStore.requirePendingReservationForEngineOperation(context, samePackageSibling);
        CloneStore.requirePendingReservationForEngineOperation(context, sameUserOtherPackage);
    }

    @Test public void pendingReservationDiagnosticsAreStrictAndReadOnly() throws Exception {
        String clones = "[{\"pkg\":\"com.example.existing\",\"uid\":0}]";
        String journal = "{\"schemaVersion\":1,\"reservations\":[{\"token\":\"read-only-token\",\"pkg\":\"com.example.pending\",\"uid\":1}]}";
        assertTrue(preferences.edit().putString("clones_json", clones)
                .putString("pending_clone_reservations_json", journal).commit());

        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<List<CloneStore.CloneReservation>>> loaded =
                new AtomicReference<>();
        repository.loadPendingReservations(result -> {
            loaded.set(result);
            done.countDown();
        });

        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertTrue(loaded.get().isSuccess());
        assertEquals(1, loaded.get().getValue().size());
        CloneStore.CloneReservation reservation = loaded.get().getValue().get(0);
        assertEquals("com.example.pending", reservation.getPackageName());
        assertEquals(1, reservation.getUserId());
        assertEquals("read-only-token", reservation.getToken());
        assertEquals(clones, preferences.getString("clones_json", null));
        assertEquals(journal, preferences.getString("pending_clone_reservations_json", null));
        repository.close();
    }

    @Test public void reservationJournalCommitFailureIsClassifiedAsPersistenceFailure() {
        assertEquals(AsyncCloneRepository.Failure.PERSISTENCE_FAILURE,
                AsyncCloneRepository.classify(
                        new CloneStore.PersistenceException("Reservation journal commit failed")));
    }

    @Test public void malformedReservationJournalBlocksAllocationWithoutOverwritingIt() throws Exception {
        String malformed = "{\"schemaVersion\":999,\"reservations\":[]}";
        assertTrue(preferences.edit().putString("pending_clone_reservations_json", malformed).commit());
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<CloneStore.CloneReservation>> result = new AtomicReference<>();
        repository.reserveNextUserId("com.example.badjournal", value -> {
            result.set(value);
            done.countDown();
        });
        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertEquals(AsyncCloneRepository.Failure.CORRUPT_DATA, result.get().getFailure());
        assertEquals(malformed, preferences.getString("pending_clone_reservations_json", null));
        repository.close();
    }

    @Test public void reservationJournalConflictWithExistingCloneBlocksAllocation() throws Exception {
        String clones = "[{\"pkg\":\"com.example.conflict\",\"uid\":0}]";
        String journal = "{\"schemaVersion\":1,\"reservations\":[{\"token\":\"fixture-token\",\"pkg\":\"com.example.conflict\",\"uid\":0}]}";
        assertTrue(preferences.edit().putString("clones_json", clones)
                .putString("pending_clone_reservations_json", journal).commit());
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<CloneStore.CloneReservation>> result = new AtomicReference<>();
        repository.reserveNextUserId("com.example.conflict", value -> {
            result.set(value);
            done.countDown();
        });
        assertTrue(done.await(10, TimeUnit.SECONDS));
        assertEquals(AsyncCloneRepository.Failure.CORRUPT_DATA, result.get().getFailure());
        assertEquals(clones, preferences.getString("clones_json", null));
        assertEquals(journal, preferences.getString("pending_clone_reservations_json", null));
        repository.close();
    }


    @Test public void typedProfileDocumentsPersistIndependentlyAndResolvePerField() throws Exception {
        ProfileDocument global = new ProfileDocument();
        assertTrue(global.put("localeTag", "fr-FR"));
        assertTrue(global.put("timeZoneId", "America/New_York"));
        assertTrue(ProfileDocumentStore.saveGlobalDocument(context, global));

        ProfileDocument cloneA = new ProfileDocument();
        assertTrue(cloneA.put("timeZoneId", "Europe/Paris"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, "com.example.documenta", 3, cloneA));

        ProfileDocument cloneB = new ProfileDocument();
        assertTrue(cloneB.put("localeTag", "de-DE"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, "com.example.documentb", 8, cloneB));

        ProfileDocument globalRead = ProfileDocumentStore.readGlobalStrict(context);
        ProfileDocument cloneARead = ProfileDocumentStore.readCloneStrict(context, "com.example.documenta", 3);
        ProfileDocument cloneBRead = ProfileDocumentStore.readCloneStrict(context, "com.example.documentb", 8);
        ProfileDocumentResolver.FieldResult aLocale = ProfileDocumentResolver.resolve(
                "localeTag", cloneARead, globalRead, ProfileFieldRegistry.createSafeDefaults());
        ProfileDocumentResolver.FieldResult aZone = ProfileDocumentResolver.resolve(
                "timeZoneId", cloneARead, globalRead, ProfileFieldRegistry.createSafeDefaults());
        ProfileDocumentResolver.FieldResult bLocale = ProfileDocumentResolver.resolve(
                "localeTag", cloneBRead, globalRead, ProfileFieldRegistry.createSafeDefaults());
        ProfileDocumentResolver.FieldResult bZone = ProfileDocumentResolver.resolve(
                "timeZoneId", cloneBRead, globalRead, ProfileFieldRegistry.createSafeDefaults());

        assertEquals("fr-FR", aLocale.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, aLocale.source);
        assertEquals("Europe/Paris", aZone.value);
        assertEquals(ProfileDocumentResolver.Source.CLONE, aZone.source);
        assertEquals("de-DE", bLocale.value);
        assertEquals(ProfileDocumentResolver.Source.CLONE, bLocale.source);
        assertEquals("America/New_York", bZone.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, bZone.source);

        ProfileDocument updatedGlobal = new ProfileDocument();
        assertTrue(updatedGlobal.put("localeTag", "es-ES"));
        assertTrue(updatedGlobal.put("timeZoneId", "America/Chicago"));
        assertTrue(ProfileDocumentStore.saveGlobalDocument(context, updatedGlobal));
        ProfileDocument afterGlobalEditA = ProfileDocumentStore.readCloneStrict(
                context, "com.example.documenta", 3);
        assertEquals("Europe/Paris", afterGlobalEditA.get("timeZoneId"));
        assertFalse(afterGlobalEditA.contains("localeTag"));

        assertTrue(ProfileDocumentStore.clearCloneField(
                context, "com.example.documenta", 3, "timeZoneId"));
        ProfileDocument afterResetA = ProfileDocumentStore.readCloneStrict(
                context, "com.example.documenta", 3);
        ProfileDocument latestGlobal = ProfileDocumentStore.readGlobalStrict(context);
        ProfileDocumentResolver.FieldResult resetZone = ProfileDocumentResolver.resolve(
                "timeZoneId", afterResetA, latestGlobal, ProfileFieldRegistry.createSafeDefaults());
        assertEquals("America/Chicago", resetZone.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, resetZone.source);
        assertEquals("de-DE", ProfileDocumentStore.readCloneStrict(
                context, "com.example.documentb", 8).get("localeTag"));
        assertTrue(ProfileDocumentStore.readRevisionStrict(context) >= 5L);
    }

    @Test public void typedProfileDocumentSemanticInvalidityFallsBackPerFieldButStructuralCorruptionFailsClosed()
            throws Exception {
        String semantic = "{\"schemaVersion\":1,\"revision\":1,\"updatedAt\":1,"
                + "\"global\":{\"localeTag\":\"en-US\",\"timeZoneId\":\"Europe/Paris\"},"
                + "\"clones\":{\"com.example.semantic#2\":{\"timeZoneId\":\"Mars/Olympus\"}}}";
        assertTrue(profileDocumentPreferences.edit().putString("documents_json", semantic).commit());
        ProfileDocument clone = ProfileDocumentStore.readCloneStrict(context, "com.example.semantic", 2);
        ProfileDocument global = ProfileDocumentStore.readGlobalStrict(context);
        assertFalse(clone.contains("timeZoneId"));
        ProfileDocumentResolver.FieldResult zone = ProfileDocumentResolver.resolve(
                "timeZoneId", clone, global, ProfileFieldRegistry.createSafeDefaults());
        assertEquals("Europe/Paris", zone.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, zone.source);

        String structural = "{\"schemaVersion\":1,\"revision\":2,\"updatedAt\":2,"
                + "\"global\":{\"localeTag\":123},\"clones\":{}}";
        assertTrue(profileDocumentPreferences.edit().putString("documents_json", structural).commit());
        boolean rejected = false;
        try {
            ProfileDocumentStore.readGlobalStrict(context);
        } catch (Exception expected) {
            rejected = true;
        }
        assertTrue("Wrong stored field type must fail closed", rejected);
        assertFalse(ProfileDocumentStore.saveGlobalField(context, "localeTag", "it-IT"));
        assertEquals(structural, profileDocumentPreferences.getString("documents_json", null));
    }

    @Test public void invalidTypedFieldsSuppressSameLevelLegacyFallback() throws Exception {
        String cloneInvalid = "{\"schemaVersion\":1,\"revision\":1,\"updatedAt\":1,"
                + "\"global\":{\"timeZoneId\":\"Europe/Paris\"},"
                + "\"clones\":{\"com.example.invalidclone#6\":{\"timeZoneId\":\"Mars/Olympus\"}}}";
        assertTrue(profileDocumentPreferences.edit().putString("documents_json", cloneInvalid).commit());

        ProfileSettings legacyClone = new ProfileSettings();
        legacyClone.timeZoneId = "America/Chicago";
        ProfileSettings legacyGlobal = new ProfileSettings();
        legacyGlobal.timeZoneId = "Asia/Tokyo";
        ProfileDocument typedClone = ProfileDocumentStore.readCloneStrict(
                context, "com.example.invalidclone", 6);
        ProfileDocument typedGlobal = ProfileDocumentStore.readGlobalStrict(context);
        assertTrue(typedClone.isInvalid("timeZoneId"));
        ProfileDocument mergedClone = ProfileRuntimeProvider.mergeLegacyFields(typedClone, legacyClone);
        ProfileDocument mergedGlobal = ProfileRuntimeProvider.mergeLegacyFields(typedGlobal, legacyGlobal);
        assertFalse("Invalid typed Clone value must suppress same-level Legacy", mergedClone.contains("timeZoneId"));
        assertEquals("Europe/Paris", ProfileDocumentResolver.resolve(
                "timeZoneId", mergedClone, mergedGlobal, ProfileFieldRegistry.createSafeDefaults()).value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, ProfileDocumentResolver.resolve(
                "timeZoneId", mergedClone, mergedGlobal, ProfileFieldRegistry.createSafeDefaults()).source);

        String globalInvalid = "{\"schemaVersion\":1,\"revision\":2,\"updatedAt\":2,"
                + "\"global\":{\"timeZoneId\":\"Mars/Olympus\"},\"clones\":{}}";
        assertTrue(profileDocumentPreferences.edit().putString("documents_json", globalInvalid).commit());
        ProfileDocument invalidGlobal = ProfileDocumentStore.readGlobalStrict(context);
        assertTrue(invalidGlobal.isInvalid("timeZoneId"));
        ProfileDocument mergedInvalidGlobal = ProfileRuntimeProvider.mergeLegacyFields(
                invalidGlobal, legacyGlobal);
        assertFalse("Invalid typed Global value must suppress same-level Legacy",
                mergedInvalidGlobal.contains("timeZoneId"));
        ProfileDocumentResolver.FieldResult safe = ProfileDocumentResolver.resolve(
                "timeZoneId", new ProfileDocument(), mergedInvalidGlobal,
                ProfileFieldRegistry.createSafeDefaults());
        assertEquals("America/New_York", safe.value);
        assertEquals(ProfileDocumentResolver.Source.SAFE_DEFAULT, safe.source);

        // A truly absent typed field retains the backwards-compatible Legacy fallback.
        ProfileDocument absent = ProfileRuntimeProvider.mergeLegacyFields(
                new ProfileDocument(), legacyClone);
        assertEquals("America/Chicago", absent.get("timeZoneId"));
    }

    @Test public void profileDocumentRejectsStringSchemaVersionWithoutCoercion() throws Exception {
        String malformed = "{\"schemaVersion\":\"1\",\"revision\":1,\"updatedAt\":1,"
                + "\"global\":{},\"clones\":{}}";
        assertTrue(profileDocumentPreferences.edit().putString("documents_json", malformed).commit());
        try {
            ProfileDocumentStore.readGlobalStrict(context);
            fail("String schemaVersion must not be coerced into a numeric schema");
        } catch (IllegalStateException expected) {
            assertEquals(malformed, profileDocumentPreferences.getString("documents_json", null));
        }
    }

    @Test public void typedProfileDocumentRejectsRestrictedAndObservedOnlyFields() {
        assertFalse(ProfileDocumentStore.saveGlobalField(context, "imei", "000000000000000"));
        assertFalse(ProfileDocumentStore.saveGlobalField(context, "publicIpAddress", "203.0.113.4"));
        assertFalse(ProfileDocumentStore.saveCloneField(
                context, "com.example.restricted", 1, "phoneNumber", "+15550000000"));
        assertEquals("", profileDocumentPreferences.getString("documents_json", ""));
    }

    @Test public void repositoryPersistsAndResolvesTypedCloneAndGlobalDocumentsAsynchronously()
            throws Exception {
        assertTrue(TestCloneStoreFixtures.seedClone(context, cloneEntry("com.example.repoa", 4)));
        assertTrue(TestCloneStoreFixtures.seedClone(context, cloneEntry("com.example.repob", 9)));
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        ProfileDocument global = new ProfileDocument();
        assertTrue(global.put("localeTag", "en-US"));
        assertTrue(global.put("timeZoneId", "America/New_York"));
        assertTrue(awaitResult((AsyncCloneRepository.Callback<Boolean> cb) -> repository.saveGlobalProfileDocument(global, cb)).isSuccess());

        ProfileDocument cloneA = new ProfileDocument();
        assertTrue(cloneA.put("timeZoneId", "Europe/Paris"));
        ProfileDocument cloneB = new ProfileDocument();
        assertTrue(cloneB.put("localeTag", "de-DE"));
        assertTrue(awaitResult((AsyncCloneRepository.Callback<Boolean> cb) -> repository.saveCloneProfileDocument(
                "com.example.repoa", 4, cloneA, cb)).isSuccess());
        assertTrue(awaitResult((AsyncCloneRepository.Callback<Boolean> cb) -> repository.saveCloneProfileDocument(
                "com.example.repob", 9, cloneB, cb)).isSuccess());

        ProfileDocument loadedA = awaitResult((AsyncCloneRepository.Callback<ProfileDocument> cb) ->
                repository.loadCloneProfileDocument("com.example.repoa", 4, cb)).getValue();
        ProfileDocument loadedB = awaitResult((AsyncCloneRepository.Callback<ProfileDocument> cb) ->
                repository.loadCloneProfileDocument("com.example.repob", 9, cb)).getValue();
        ProfileDocument loadedGlobal = awaitResult(repository::loadGlobalProfileDocument).getValue();

        ProfileDocumentResolver.FieldResult aLocale = ProfileDocumentResolver.resolve(
                "localeTag", loadedA, loadedGlobal, ProfileFieldRegistry.createSafeDefaults());
        ProfileDocumentResolver.FieldResult aZone = ProfileDocumentResolver.resolve(
                "timeZoneId", loadedA, loadedGlobal, ProfileFieldRegistry.createSafeDefaults());
        assertEquals("en-US", aLocale.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, aLocale.source);
        assertEquals("Europe/Paris", aZone.value);
        assertEquals(ProfileDocumentResolver.Source.CLONE, aZone.source);
        assertEquals("de-DE", loadedB.get("localeTag"));
        assertFalse(loadedB.contains("timeZoneId"));

        assertTrue(awaitResult((AsyncCloneRepository.Callback<Boolean> cb) -> repository.clearCloneProfileDocumentField(
                "com.example.repoa", 4, "timeZoneId", cb)).isSuccess());
        ProfileDocument afterReset = awaitResult((AsyncCloneRepository.Callback<ProfileDocument> cb) ->
                repository.loadCloneProfileDocument("com.example.repoa", 4, cb)).getValue();
        ProfileDocumentResolver.FieldResult resetZone = ProfileDocumentResolver.resolve(
                "timeZoneId", afterReset, loadedGlobal, ProfileFieldRegistry.createSafeDefaults());
        assertEquals("America/New_York", resetZone.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, resetZone.source);
        assertEquals("de-DE", awaitResult((AsyncCloneRepository.Callback<ProfileDocument> cb) ->
                repository.loadCloneProfileDocument("com.example.repob", 9, cb)).getValue().get("localeTag"));
        repository.close();
    }

    @Test public void typedResetMarkersPersistAndSuppressLegacyValues() throws Exception {
        ProfileDocument global = new ProfileDocument();
        assertTrue(global.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveGlobalDocument(context, global));
        ProfileDocument clone = new ProfileDocument();
        assertTrue(clone.put("localeTag", "de-DE"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, "com.example.tombstone", 12, clone));
        assertTrue(ProfileDocumentStore.clearCloneField(context, "com.example.tombstone", 12, "localeTag"));
        ProfileDocument cloneReset = ProfileDocumentStore.readCloneStrict(context, "com.example.tombstone", 12);
        assertEquals(ProfileDocument.FieldState.INHERIT_GLOBAL, cloneReset.state("localeTag"));
        ProfileDocumentResolver.FieldResult inherited = ProfileDocumentResolver.resolve(
                "localeTag", cloneReset, ProfileDocumentStore.readGlobalStrict(context), ProfileFieldRegistry.createSafeDefaults());
        assertEquals("fr-FR", inherited.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, inherited.source);
        ProfileSettings staleClone = new ProfileSettings();
        staleClone.localeTag = "it-IT";
        ProfileDocument mergedClone = ProfileRuntimeProvider.mergeLegacyFields(cloneReset, staleClone);
        assertFalse(mergedClone.contains("localeTag"));
        assertTrue(mergedClone.hasState("localeTag"));
        assertTrue(ProfileDocumentStore.clearGlobalField(context, "localeTag"));
        ProfileDocument globalReset = ProfileDocumentStore.readGlobalStrict(context);
        assertEquals(ProfileDocument.FieldState.SAFE_DEFAULT, globalReset.state("localeTag"));
        ProfileDocumentResolver.FieldResult safe = ProfileDocumentResolver.resolve(
                "localeTag", new ProfileDocument(), globalReset, ProfileFieldRegistry.createSafeDefaults());
        assertEquals("en-US", safe.value);
        assertEquals(ProfileDocumentResolver.Source.SAFE_DEFAULT, safe.source);
        ProfileSettings staleGlobal = new ProfileSettings();
        staleGlobal.localeTag = "es-ES";
        ProfileDocument mergedGlobal = ProfileRuntimeProvider.mergeLegacyFields(globalReset, staleGlobal);
        assertFalse(mergedGlobal.contains("localeTag"));
        assertTrue(mergedGlobal.hasState("localeTag"));
    }

    @Test public void legacyUiRepositoryMethodsPersistTypedValuesAndResetMarkers() throws Exception {
        assertTrue(TestCloneStoreFixtures.seedClone(context, cloneEntry("com.example.ui-bridge", 14)));
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        ProfileSettings global = new ProfileSettings();
        global.localeTag = "en-GB";
        assertTrue(awaitResult((AsyncRepositoryOperation<Boolean>) cb -> repository.saveGlobalProfile(global, cb)).isSuccess());
        ProfileSettings clone = new ProfileSettings();
        clone.localeTag = "ja-JP";
        assertTrue(awaitResult((AsyncRepositoryOperation<Boolean>) cb -> repository.saveCloneProfile("com.example.ui-bridge", 14, clone, cb)).isSuccess());
        assertEquals("ja-JP", ProfileDocumentStore.readCloneStrict(context, "com.example.ui-bridge", 14).get("localeTag"));
        assertEquals("en-GB", ProfileDocumentStore.readGlobalStrict(context).get("localeTag"));
        assertTrue(awaitResult((AsyncRepositoryOperation<Boolean>) cb -> repository.clearCloneProfileField("com.example.ui-bridge", 14, "localeTag", cb)).isSuccess());
        assertEquals(ProfileDocument.FieldState.INHERIT_GLOBAL, ProfileDocumentStore.readCloneStrict(context, "com.example.ui-bridge", 14).state("localeTag"));
        assertNull(awaitResult((AsyncRepositoryOperation<ProfileSettings>) cb -> repository.loadCloneProfile("com.example.ui-bridge", 14, cb)).getValue().localeTag);
        assertTrue(awaitResult((AsyncRepositoryOperation<Boolean>) cb -> repository.clearGlobalProfileField("localeTag", cb)).isSuccess());
        assertEquals(ProfileDocument.FieldState.SAFE_DEFAULT, ProfileDocumentStore.readGlobalStrict(context).state("localeTag"));
        repository.close();
    }

    @Test public void repositoryRejectsInvalidTypedProfileFieldWithoutWriting() throws Exception {
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        AsyncCloneRepository.Result<Boolean> result = awaitResult((AsyncCloneRepository.Callback<Boolean> cb) ->
                repository.saveCloneProfileField("com.example.invaliddoc", 1, "imei",
                        "000000000000000", cb));
        assertEquals(AsyncCloneRepository.Failure.INVALID_INPUT, result.getFailure());
        assertEquals("", profileDocumentPreferences.getString("documents_json", ""));
        repository.close();
    }

    @Test public void typedRuntimeProfileMergesLegacyValuesPerFieldWithoutMutatingEitherStore() {
        ProfileSettings legacyClone = new ProfileSettings();
        legacyClone.localeTag = "de-DE";
        legacyClone.timeZoneId = "Europe/Berlin";
        legacyClone.locationEnabled = Boolean.FALSE;

        ProfileDocument typedClone = new ProfileDocument();
        assertTrue(typedClone.put("timeZoneId", "Europe/Paris"));

        ProfileSettings legacyGlobal = new ProfileSettings();
        legacyGlobal.localeTag = "fr-FR";
        legacyGlobal.timeZoneId = "America/Chicago";

        ProfileDocument typedGlobal = new ProfileDocument();
        assertTrue(typedGlobal.put("timeZoneId", "America/New_York"));

        ProfileDocument mergedClone = ProfileRuntimeProvider.mergeLegacyFields(
                typedClone, legacyClone);
        ProfileDocument mergedGlobal = ProfileRuntimeProvider.mergeLegacyFields(
                typedGlobal, legacyGlobal);

        assertEquals("de-DE", mergedClone.get("localeTag"));
        assertEquals("Europe/Paris", mergedClone.get("timeZoneId"));
        assertEquals(Boolean.FALSE, mergedClone.get("locationEnabled"));
        assertEquals("fr-FR", mergedGlobal.get("localeTag"));
        assertEquals("America/New_York", mergedGlobal.get("timeZoneId"));

        ProfileDocumentResolver.FieldResult cloneLocale = ProfileDocumentResolver.resolve(
                "localeTag", mergedClone, mergedGlobal, ProfileFieldRegistry.createSafeDefaults());
        ProfileDocumentResolver.FieldResult cloneZone = ProfileDocumentResolver.resolve(
                "timeZoneId", mergedClone, mergedGlobal, ProfileFieldRegistry.createSafeDefaults());
        ProfileDocumentResolver.FieldResult inheritedZone = ProfileDocumentResolver.resolve(
                "timeZoneId", new ProfileDocument(), mergedGlobal, ProfileFieldRegistry.createSafeDefaults());

        assertEquals("de-DE", cloneLocale.value);
        assertEquals(ProfileDocumentResolver.Source.CLONE, cloneLocale.source);
        assertEquals("Europe/Paris", cloneZone.value);
        assertEquals(ProfileDocumentResolver.Source.CLONE, cloneZone.source);
        assertEquals("America/New_York", inheritedZone.value);
        assertEquals(ProfileDocumentResolver.Source.GLOBAL, inheritedZone.source);

        ProfileSettings runtimeClone = ProfileRuntimeProvider.mergeDocumentFields(
                legacyClone, typedClone);
        assertEquals("de-DE", runtimeClone.localeTag);
        assertEquals("Europe/Paris", runtimeClone.timeZoneId);
        assertEquals(Boolean.FALSE, runtimeClone.locationEnabled);

        // These are in-memory compatibility merges only: persisted legacy and typed inputs stay intact.
        assertEquals("Europe/Berlin", legacyClone.timeZoneId);
        assertEquals("Europe/Paris", typedClone.get("timeZoneId"));
        assertEquals("America/Chicago", legacyGlobal.timeZoneId);
        assertEquals("America/New_York", typedGlobal.get("timeZoneId"));
    }

    @Test public void locationRuntimeResolverUsesTypedCloneAndGlobalValuesPerField() throws Exception {
        String packageName = "com.example.typedlocation";
        int userId = 7;
        assertTrue(TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId)));

        ProfileSettings legacyClone = new ProfileSettings();
        legacyClone.locationEnabled = Boolean.FALSE;
        legacyClone.latitude = 12.5d;
        assertTrue(ProfileStore.saveCloneOverride(context, packageName, userId, legacyClone));

        ProfileSettings legacyGlobal = new ProfileSettings();
        legacyGlobal.longitude = 44.5d;
        assertTrue(ProfileStore.saveGlobal(context, legacyGlobal));

        assertTrue(ProfileDocumentStore.saveCloneField(
                context, packageName, userId, "locationEnabled", Boolean.TRUE));
        assertTrue(ProfileDocumentStore.saveCloneField(
                context, packageName, userId, "latitude", 31.25d));
        assertTrue(ProfileDocumentStore.saveGlobalField(context, "longitude", 48.75d));

        ProfileResolver.ResolvedProfile resolved = ProfileRuntimeProvider.resolveMergedProfile(
                context, packageName, userId, ProfileRuntimeApplier.systemFallback());

        assertEquals(Boolean.TRUE, resolved.locationEnabled);
        assertEquals(ProfileResolver.Source.CLONE, resolved.locationEnabledSource);
        assertEquals(Double.valueOf(31.25d), resolved.latitude);
        assertEquals(ProfileResolver.Source.CLONE, resolved.latitudeSource);
        assertEquals(Double.valueOf(48.75d), resolved.longitude);
        assertEquals(ProfileResolver.Source.GLOBAL, resolved.longitudeSource);

        // Resolution is read-only: neither legacy nor typed persisted values are rewritten.
        assertEquals(Boolean.FALSE,
                ProfileStore.readCloneOverrideStrict(context, packageName, userId).locationEnabled);
        assertEquals(Double.valueOf(12.5d),
                ProfileStore.readCloneOverrideStrict(context, packageName, userId).latitude);
        assertEquals(Boolean.TRUE, ProfileDocumentStore.readCloneStrict(
                context, packageName, userId).get("locationEnabled"));
        assertEquals(Double.valueOf(31.25d), ProfileDocumentStore.readCloneStrict(
                context, packageName, userId).get("latitude"));
        assertEquals(Double.valueOf(44.5d), ProfileStore.readGlobalStrict(context).longitude);
        assertEquals(Double.valueOf(48.75d), ProfileDocumentStore.readGlobalStrict(context).get("longitude"));
    }

    @Test public void invalidTypedFieldsFallThroughAtActualLocationRuntimeResolver() throws Exception {
        String packageName = "com.example.invalidtypedlocation";
        int userId = 11;
        assertTrue(TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId)));

        ProfileSettings legacyClone = new ProfileSettings();
        legacyClone.timeZoneId = "America/Chicago";
        assertTrue(ProfileStore.saveCloneOverride(context, packageName, userId, legacyClone));

        ProfileSettings legacyGlobal = new ProfileSettings();
        legacyGlobal.timeZoneId = "Asia/Tokyo";
        assertTrue(ProfileStore.saveGlobal(context, legacyGlobal));

        String typedCloneInvalidGlobalValid = "{\"schemaVersion\":1,\"revision\":1,\"updatedAt\":1,"
                + "\"global\":{\"timeZoneId\":\"Europe/Paris\"},"
                + "\"clones\":{\"" + packageName + "#" + userId
                + "\":{\"timeZoneId\":\"Mars/Olympus\"}}}";
        assertTrue(profileDocumentPreferences.edit()
                .putString("documents_json", typedCloneInvalidGlobalValid).commit());

        ProfileResolver.ResolvedProfile inherited = ProfileRuntimeProvider.resolveMergedProfile(
                context, packageName, userId, ProfileRuntimeApplier.systemFallback());
        assertEquals("Europe/Paris", inherited.timeZoneId);
        assertEquals(ProfileResolver.Source.GLOBAL, inherited.timeZoneSource);

        String typedCloneAndGlobalInvalid = "{\"schemaVersion\":1,\"revision\":2,\"updatedAt\":2,"
                + "\"global\":{\"timeZoneId\":\"Mars/Olympus\"},"
                + "\"clones\":{\"" + packageName + "#" + userId
                + "\":{\"timeZoneId\":\"Mars/Olympus\"}}}";
        assertTrue(profileDocumentPreferences.edit()
                .putString("documents_json", typedCloneAndGlobalInvalid).commit());

        ProfileResolver.ResolvedProfile safe = ProfileRuntimeProvider.resolveMergedProfile(
                context, packageName, userId, ProfileRuntimeApplier.systemFallback());
        assertEquals("America/New_York", safe.timeZoneId);
        assertEquals(ProfileResolver.Source.SAFE_DEFAULT, safe.timeZoneSource);

        // Runtime resolution is read-only; neither legacy nor typed storage is rewritten.
        assertEquals("America/Chicago",
                ProfileStore.readCloneOverrideStrict(context, packageName, userId).timeZoneId);
        assertEquals("Asia/Tokyo", ProfileStore.readGlobalStrict(context).timeZoneId);
        assertEquals(typedCloneAndGlobalInvalid,
                profileDocumentPreferences.getString("documents_json", null));
    }

    @Test public void instrumentationPreferencesAreIsolatedFromProductionNamespaces() {
        String probe = "veyra_test_isolation_probe_20261127";
        assertTrue(preferences.edit().putString(probe, "isolated").commit());
        assertEquals("isolated", preferences.getString(probe, null));
        assertNull(rawContext.getSharedPreferences(
                "veyravault_clones_v2", Context.MODE_PRIVATE).getString(probe, null));
        preferences.edit().remove(probe).commit();
    }


    @Test public void profileWritesAreRejectedOnceExactCloneCleanupJournalBegins()
            throws Exception {
        String packageName = "com.example.profilewriteblocked";
        int userId = 12;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId));

        ProfileDocument global = new ProfileDocument();
        assertTrue(global.put("localeTag", "en-US"));
        assertTrue(ProfileDocumentStore.saveGlobalDocument(context, global));
        ProfileDocument original = new ProfileDocument();
        assertTrue(original.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, packageName, userId, original));

        CloneStore.beginCloneCleanup(context, packageName, userId);

        ProfileSettings attempted = new ProfileSettings();
        attempted.localeTag = "de-DE";
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        try {
            AsyncCloneRepository.Result<Boolean> save = awaitResult(
                    callback -> repository.saveCloneProfile(packageName, userId, attempted, callback));
            assertFalse("Profile writes must be rejected after cleanup journal creation", save.isSuccess());

            ProfileDocument replacementDocument = new ProfileDocument();
            assertTrue(replacementDocument.put("localeTag", "it-IT"));
            AsyncCloneRepository.Result<Boolean> documentSave = awaitResult(
                    callback -> repository.saveCloneProfileDocument(
                            packageName, userId, replacementDocument, callback));
            assertFalse("Whole-document replacement must be rejected", documentSave.isSuccess());

            AsyncCloneRepository.Result<Boolean> fieldSave = awaitResult(
                    callback -> repository.saveCloneProfileField(
                            packageName, userId, "localeTag", "it-IT", callback));
            assertFalse("Single-field write must be rejected", fieldSave.isSuccess());

            java.util.Map<String, Object> fieldSet = new java.util.LinkedHashMap<>();
            fieldSet.put("localeTag", "it-IT");
            AsyncCloneRepository.Result<Boolean> fieldsSave = awaitResult(
                    callback -> repository.saveCloneProfileFields(packageName, userId, fieldSet, callback));
            assertFalse("Multi-field write must be rejected", fieldsSave.isSuccess());

            AsyncCloneRepository.Result<Boolean> clearField = awaitResult(
                    callback -> repository.clearCloneProfileDocumentField(
                            packageName, userId, "localeTag", callback));
            assertFalse("Field clear must be rejected", clearField.isSuccess());

            AsyncCloneRepository.Result<Boolean> safeDefault = awaitResult(
                    callback -> repository.setCloneProfileFieldSafeDefault(
                            packageName, userId, "localeTag", callback));
            assertFalse("Safe-default mutation must be rejected", safeDefault.isSuccess());

            CloneStore.CloneEntry metadata = CloneStore.getClone(context, packageName, userId);
            metadata.displayName = "Should Not Be Written";
            AsyncCloneRepository.Result<Boolean> metadataWrite = awaitResult(
                    callback -> repository.upsertClone(metadata, callback));
            assertFalse("Clone metadata mutation must be rejected", metadataWrite.isSuccess());

            assertEquals("The target profile must not be rewritten during cleanup",
                    "fr-FR", ProfileDocumentStore.readCloneStrict(context, packageName, userId).get("localeTag"));
            assertEquals("Global profile remains independent",
                    "en-US", ProfileDocumentStore.readGlobalStrict(context).get("localeTag"));
            assertNotNull("Clone identity remains reserved until cleanup finishes",
                    CloneStore.getClone(context, packageName, userId));
            assertEquals(CloneStore.CleanupStage.REQUESTED,
                    CloneStore.getCloneCleanup(context, packageName, userId).getStage());
        } finally {
            repository.close();
        }
    }


    @Test public void concurrentDuplicateCleanupRequestsAreSerializedAndRemainCloneScoped()
            throws Exception {
        String targetPackage = "com.example.concurrentcleanup";
        int targetUser = 7;
        String siblingPackage = targetPackage;
        int siblingUser = 8;
        String neighborPackage = "com.example.concurrentneighbor";

        TestCloneStoreFixtures.seedClones(context,
                cloneEntry(targetPackage, targetUser),
                cloneEntry(siblingPackage, siblingUser),
                cloneEntry(neighborPackage, targetUser));

        ProfileDocument global = new ProfileDocument();
        assertTrue(global.put("localeTag", "en-US"));
        assertTrue(ProfileDocumentStore.saveGlobalDocument(context, global));
        ProfileDocument target = new ProfileDocument();
        assertTrue(target.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, targetPackage, targetUser, target));
        ProfileDocument sibling = new ProfileDocument();
        assertTrue(sibling.put("localeTag", "de-DE"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, siblingPackage, siblingUser, sibling));
        ProfileDocument neighbor = new ProfileDocument();
        assertTrue(neighbor.put("localeTag", "ja-JP"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, neighborPackage, targetUser, neighbor));

        AsyncCloneRepository firstRepository = newRepositoryWithEngineAbsent();
        AsyncCloneRepository secondRepository = newRepositoryWithEngineAbsent();
        CountDownLatch ready = new CountDownLatch(2);
        CountDownLatch start = new CountDownLatch(1);
        CountDownLatch completed = new CountDownLatch(2);
        AtomicReference<AsyncCloneRepository.Result<Boolean>> firstResult = new AtomicReference<>();
        AtomicReference<AsyncCloneRepository.Result<Boolean>> secondResult = new AtomicReference<>();
        AtomicReference<Throwable> launchFailure = new AtomicReference<>();

        Thread firstRequest = new Thread(() -> {
            ready.countDown();
            try {
                start.await();
                firstRepository.resumeCloneCleanup(targetPackage, targetUser, result -> {
                    firstResult.set(result);
                    completed.countDown();
                });
            } catch (Throwable failure) {
                launchFailure.compareAndSet(null, failure);
                completed.countDown();
            }
        }, "cleanup-request-one");
        Thread secondRequest = new Thread(() -> {
            ready.countDown();
            try {
                start.await();
                secondRepository.resumeCloneCleanup(targetPackage, targetUser, result -> {
                    secondResult.set(result);
                    completed.countDown();
                });
            } catch (Throwable failure) {
                launchFailure.compareAndSet(null, failure);
                completed.countDown();
            }
        }, "cleanup-request-two");

        try {
            firstRequest.start();
            secondRequest.start();
            assertTrue("Both duplicate requests must reach the start gate",
                    ready.await(10, TimeUnit.SECONDS));
            start.countDown();
            assertTrue("Both duplicate cleanup callbacks must finish",
                    completed.await(20, TimeUnit.SECONDS));
            assertNull("Request submission must not throw", launchFailure.get());
            assertNotNull(firstResult.get());
            assertNotNull(secondResult.get());
            assertTrue("First duplicate request must complete successfully", firstResult.get().isSuccess());
            assertTrue("Second duplicate request must observe the same completed cleanup",
                    secondResult.get().isSuccess());
            assertEquals(Boolean.TRUE, firstResult.get().getValue());
            assertEquals(Boolean.TRUE, secondResult.get().getValue());

            assertNull(CloneStore.getClone(context, targetPackage, targetUser));
            assertNull("Only the target Clone typed profile is removed",
                    ProfileDocumentStore.readCloneStrict(context, targetPackage, targetUser).get("localeTag"));
            assertNotNull(CloneStore.getClone(context, siblingPackage, siblingUser));
            assertNotNull(CloneStore.getClone(context, neighborPackage, targetUser));
            assertEquals(CloneStore.CleanupStage.COMPLETE,
                    CloneStore.getCloneCleanup(context, targetPackage, targetUser).getStage());
            assertEquals("en-US", ProfileDocumentStore.readGlobalStrict(context).get("localeTag"));
            assertEquals("de-DE", ProfileDocumentStore.readCloneStrict(
                    context, siblingPackage, siblingUser).get("localeTag"));
            assertEquals("ja-JP", ProfileDocumentStore.readCloneStrict(
                    context, neighborPackage, targetUser).get("localeTag"));
        } finally {
            start.countDown();
            firstRepository.close();
            secondRepository.close();
        }
    }


    @Test public void runtimeProfileResolutionRejectsOnlyExactCloneAfterCleanupIntent()
            throws Exception {
        String targetPackage = "com.example.runtimecleanup";
        int targetUser = 61;
        String samePackageSibling = targetPackage;
        int siblingUser = targetUser + 1;
        String sameUserNeighbor = "com.example.runtimecleanup.neighbor";
        TestCloneStoreFixtures.seedClone(context, cloneEntry(targetPackage, targetUser));
        TestCloneStoreFixtures.seedClone(context, cloneEntry(samePackageSibling, siblingUser));
        TestCloneStoreFixtures.seedClone(context, cloneEntry(sameUserNeighbor, targetUser));

        ProfileDocument targetProfile = new ProfileDocument();
        assertTrue(targetProfile.put("timeZoneId", "Europe/Paris"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, targetPackage, targetUser, targetProfile));
        ProfileDocument siblingProfile = new ProfileDocument();
        assertTrue(siblingProfile.put("timeZoneId", "Europe/Berlin"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, samePackageSibling, siblingUser, siblingProfile));
        ProfileDocument neighborProfile = new ProfileDocument();
        assertTrue(neighborProfile.put("timeZoneId", "Asia/Tokyo"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, sameUserNeighbor, targetUser, neighborProfile));

        CloneStore.requestCloneCleanup(context, targetPackage, targetUser);
        try {
            ProfileRuntimeProvider.resolveMergedProfile(context, targetPackage, targetUser, ProfileRuntimeApplier.systemFallback());
            fail("Runtime profile resolution must reject the exact Clone after REQUESTED");
        } catch (IllegalStateException expected) {
            assertNotNull(expected);
        }

        assertEquals("Europe/Berlin", ProfileRuntimeProvider.resolveMergedProfile(
                context, samePackageSibling, siblingUser, ProfileRuntimeApplier.systemFallback()).timeZoneId);
        assertEquals("Asia/Tokyo", ProfileRuntimeProvider.resolveMergedProfile(
                context, sameUserNeighbor, targetUser, ProfileRuntimeApplier.systemFallback()).timeZoneId);
        assertEquals("Europe/Paris", ProfileDocumentStore.readCloneStrict(
                context, targetPackage, targetUser).get("timeZoneId"));
    }

    @Test public void operationalGuardRejectsOnlyExactCloneAfterCleanupIntent() throws Exception {
        String targetPackage = "com.example.stopguard";
        int targetUser = 51;
        String samePackageSibling = targetPackage;
        int siblingUser = targetUser + 1;
        String sameUserNeighbor = "com.example.stopguard.neighbor";
        TestCloneStoreFixtures.seedClone(context, cloneEntry(targetPackage, targetUser));
        TestCloneStoreFixtures.seedClone(context, cloneEntry(samePackageSibling, siblingUser));
        TestCloneStoreFixtures.seedClone(context, cloneEntry(sameUserNeighbor, targetUser));

        CloneStore.requestCloneCleanup(context, targetPackage, targetUser);

        try {
            CloneStore.requireCloneOperational(context, targetPackage, targetUser);
            fail("The exact Clone must be blocked as soon as cleanup is journaled");
        } catch (IllegalStateException expected) {
            assertNotNull(expected);
        }

        // Exact identity isolation: neither same-package/different-user nor
        // different-package/same-user siblings are implicitly retired.
        CloneStore.requireCloneOperational(context, samePackageSibling, siblingUser);
        CloneStore.requireCloneOperational(context, sameUserNeighbor, targetUser);
        assertEquals(CloneStore.CleanupStage.REQUESTED,
                CloneStore.getCloneCleanup(context, targetPackage, targetUser).getStage());
        assertNotNull(CloneStore.getClone(context, samePackageSibling, siblingUser));
        assertNotNull(CloneStore.getClone(context, sameUserNeighbor, targetUser));
    }

    @Test public void cleanupResumeRequiresIndependentEngineAbsenceProofOutsideCloneStoreLock()
            throws Exception {
        String packageName = "com.example.engineproof";
        int userId = 21;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId));
        ProfileDocument typed = new ProfileDocument();
        assertTrue(typed.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, packageName, userId, typed));

        CloneStore.requestCloneCleanup(context, packageName, userId);
        AtomicReference<Boolean> verifierCalled = new AtomicReference<>(false);
        AsyncCloneRepository repository = new AsyncCloneRepository(context, (pkg, uid) -> {
            assertEquals(packageName, pkg);
            assertEquals(userId, uid);
            assertFalse("Engine verification must not run while holding CloneStore.class",
                    Thread.holdsLock(CloneStore.class));
            verifierCalled.set(true);
            return false;
        });
        try {
            AsyncCloneRepository.Result<Boolean> result = awaitResult(
                    callback -> repository.resumeCloneCleanup(packageName, userId, callback));
            assertFalse("Caller acknowledgement must not substitute for Engine proof", result.isSuccess());
            assertEquals(AsyncCloneRepository.Failure.ENGINE_STATE_UNCONFIRMED, result.getFailure());
            assertTrue(verifierCalled.get());
            assertEquals(CloneStore.CleanupStage.REQUESTED,
                    CloneStore.getCloneCleanup(context, packageName, userId).getStage());
            assertNotNull(CloneStore.getClone(context, packageName, userId));
            assertEquals("fr-FR", ProfileDocumentStore.readCloneStrict(
                    context, packageName, userId).get("localeTag"));
        } finally {
            repository.close();
        }
    }

    @Test public void cleanupResumeUsesExactEngineIdentityAndThenResumesFromPersistedStage()
            throws Exception {
        String packageName = "com.example.engineproof.success";
        int userId = 22;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId));
        ProfileDocument typed = new ProfileDocument();
        assertTrue(typed.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, packageName, userId, typed));
        CloneStore.requestCloneCleanup(context, packageName, userId);

        AtomicReference<String> verifiedIdentity = new AtomicReference<>();
        AsyncCloneRepository repository = new AsyncCloneRepository(context, (pkg, uid) -> {
            verifiedIdentity.set(pkg + "#" + uid);
            assertFalse(Thread.holdsLock(CloneStore.class));
            return true;
        });
        try {
            AsyncCloneRepository.Result<Boolean> result = awaitResult(
                    callback -> repository.resumeCloneCleanup(packageName, userId, callback));
            assertTrue(result.isSuccess());
            assertEquals(packageName + "#" + userId, verifiedIdentity.get());
            assertNull(CloneStore.getClone(context, packageName, userId));
            assertEquals(CloneStore.CleanupStage.COMPLETE,
                    CloneStore.getCloneCleanup(context, packageName, userId).getStage());
        } finally {
            repository.close();
        }
    }

    @Test public void alreadyRetiredCleanupCompletesWithoutEngineRecheck() throws Exception {
        String packageName = "com.example.retiredresume";
        int userId = 23;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId));
        CloneStore.beginCloneCleanup(context, packageName, userId);
        assertTrue(CloneStore.advanceCloneCleanup(context, packageName, userId,
                CloneStore.CleanupStage.REQUESTED, CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED));
        assertTrue(CloneStore.advanceCloneCleanup(context, packageName, userId,
                CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED, CloneStore.CleanupStage.TYPED_PROFILE_REMOVED));
        assertTrue(CloneStore.advanceCloneCleanup(context, packageName, userId,
                CloneStore.CleanupStage.TYPED_PROFILE_REMOVED, CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED));
        assertTrue(CloneStore.advanceCloneCleanup(context, packageName, userId,
                CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED, CloneStore.CleanupStage.RUNTIME_STATUS_REMOVED));
        assertTrue(CloneStore.finalizeCloneCleanup(context, packageName, userId));

        AtomicReference<Boolean> verifierCalled = new AtomicReference<>(false);
        AsyncCloneRepository repository = new AsyncCloneRepository(context, (pkg, uid) -> {
            verifierCalled.set(true);
            return false;
        });
        try {
            AsyncCloneRepository.Result<Boolean> result = awaitResult(
                    callback -> repository.resumeCloneCleanup(packageName, userId, callback));
            assertTrue(result.isSuccess());
            assertFalse("REGISTRY_RETIRED only needs final journal completion", verifierCalled.get());
            assertEquals(CloneStore.CleanupStage.COMPLETE,
                    CloneStore.getCloneCleanup(context, packageName, userId).getStage());
        } finally {
            repository.close();
        }
    }

    @Test public void removeCloneCleansExactTypedLegacyAndReadbackDataBeforeRegistryRelease()
            throws Exception {
        String targetPackage = "com.example.cleanup";
        int targetUser = 7;
        String samePackageNeighbor = targetPackage;
        int neighborUser = 8;
        String otherPackageNeighbor = "com.example.neighbor";
        int otherPackageUser = targetUser;

        TestCloneStoreFixtures.seedClones(context,
                cloneEntry(targetPackage, targetUser),
                cloneEntry(samePackageNeighbor, neighborUser),
                cloneEntry(otherPackageNeighbor, otherPackageUser));

        ProfileDocument globalDocument = new ProfileDocument();
        assertTrue(globalDocument.put("localeTag", "en-US"));
        assertTrue(ProfileDocumentStore.saveGlobalDocument(context, globalDocument));

        ProfileDocument targetDocument = new ProfileDocument();
        assertTrue(targetDocument.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, targetPackage, targetUser, targetDocument));
        ProfileDocument samePackageDocument = new ProfileDocument();
        assertTrue(samePackageDocument.put("localeTag", "de-DE"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, samePackageNeighbor, neighborUser, samePackageDocument));
        ProfileDocument otherPackageDocument = new ProfileDocument();
        assertTrue(otherPackageDocument.put("localeTag", "ja-JP"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, otherPackageNeighbor, otherPackageUser, otherPackageDocument));

        ProfileSettings globalLegacy = new ProfileSettings();
        globalLegacy.localeTag = "en-US";
        assertTrue(ProfileStore.saveGlobal(context, globalLegacy));
        ProfileSettings targetLegacy = new ProfileSettings();
        targetLegacy.localeTag = "fr-FR";
        assertTrue(ProfileStore.saveCloneOverride(context, targetPackage, targetUser, targetLegacy));
        ProfileSettings samePackageLegacy = new ProfileSettings();
        samePackageLegacy.localeTag = "de-DE";
        assertTrue(ProfileStore.saveCloneOverride(context, samePackageNeighbor, neighborUser, samePackageLegacy));
        ProfileSettings otherPackageLegacy = new ProfileSettings();
        otherPackageLegacy.localeTag = "ja-JP";
        assertTrue(ProfileStore.saveCloneOverride(context, otherPackageNeighbor, otherPackageUser, otherPackageLegacy));

        recordReadbackStatus(targetPackage, targetUser);
        recordReadbackStatus(samePackageNeighbor, neighborUser);
        recordReadbackStatus(otherPackageNeighbor, otherPackageUser);

        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        AsyncCloneRepository.Result<Boolean> removed = awaitResult(
                callback -> repository.resumeCloneCleanup(targetPackage, targetUser, callback));
        assertTrue("Exact Clone profile cleanup should succeed", removed.isSuccess());
        assertEquals(Boolean.TRUE, removed.getValue());

        assertNull(CloneStore.getClone(context, targetPackage, targetUser));
        assertNotNull(CloneStore.getClone(context, samePackageNeighbor, neighborUser));
        assertNotNull(CloneStore.getClone(context, otherPackageNeighbor, otherPackageUser));

        assertNull(ProfileDocumentStore.readCloneStrict(context, targetPackage, targetUser).get("localeTag"));
        assertEquals("en-US", ProfileDocumentStore.readGlobalStrict(context).get("localeTag"));
        assertEquals("de-DE", ProfileDocumentStore.readCloneStrict(context, samePackageNeighbor, neighborUser).get("localeTag"));
        assertEquals("ja-JP", ProfileDocumentStore.readCloneStrict(context, otherPackageNeighbor, otherPackageUser).get("localeTag"));

        assertNull(ProfileStore.readCloneOverrideStrict(context, targetPackage, targetUser).localeTag);
        assertEquals("en-US", ProfileStore.readGlobalStrict(context).localeTag);
        assertEquals("de-DE", ProfileStore.readCloneOverrideStrict(context, samePackageNeighbor, neighborUser).localeTag);
        assertEquals("ja-JP", ProfileStore.readCloneOverrideStrict(context, otherPackageNeighbor, otherPackageUser).localeTag);

        assertFalse("Target readback record must be deleted",
                ProfileRuntimeStatusStore.read(context, targetPackage, targetUser).exists);
        ProfileRuntimeStatusStore.Snapshot samePackageReadback =
                ProfileRuntimeStatusStore.read(context, samePackageNeighbor, neighborUser);
        assertTrue("Same-package different-user readback record must survive",
                samePackageReadback.exists);
        assertTrue("Unrelated Clone deletion leaves the effective runtime fingerprint unchanged",
                samePackageReadback.current);
        ProfileRuntimeStatusStore.Snapshot otherPackageReadback =
                ProfileRuntimeStatusStore.read(context, otherPackageNeighbor, otherPackageUser);
        assertTrue("Different-package same-user readback record must survive",
                otherPackageReadback.exists);
        assertTrue("Other package's effective runtime fingerprint remains unchanged",
                otherPackageReadback.current);
        repository.close();
    }

    @Test public void unconfirmedEngineAbsenceRejectsCleanupWithoutTouchingCloneOrProfile()
            throws Exception {
        String packageName = "com.example.notconfirmed";
        int userId = 3;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId));
        ProfileDocument document = new ProfileDocument();
        assertTrue(document.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, packageName, userId, document));

        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        AsyncCloneRepository.Result<Boolean> result = awaitResult(
                callback -> repository.removeClone(packageName, userId, false, callback));
        assertFalse("Cleanup must be rejected without confirmed Engine absence", result.isSuccess());
        assertNotNull(CloneStore.getClone(context, packageName, userId));
        assertEquals("fr-FR", ProfileDocumentStore.readCloneStrict(
                context, packageName, userId).get("localeTag"));
        repository.close();
    }

    @Test public void failedLegacyCleanupRetainsIdentityAndRetryCompletesAfterStoreRepair()
            throws Exception {
        String packageName = "com.example.cleanupfailure";
        int userId = 0;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId));

        ProfileDocument globalDocument = new ProfileDocument();
        assertTrue(globalDocument.put("localeTag", "en-US"));
        assertTrue(ProfileDocumentStore.saveGlobalDocument(context, globalDocument));
        ProfileDocument typed = new ProfileDocument();
        assertTrue(typed.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, packageName, userId, typed));

        ProfileSettings globalLegacy = new ProfileSettings();
        globalLegacy.localeTag = "en-US";
        assertTrue(ProfileStore.saveGlobal(context, globalLegacy));
        ProfileSettings targetLegacy = new ProfileSettings();
        targetLegacy.localeTag = "fr-FR";
        assertTrue(ProfileStore.saveCloneOverride(context, packageName, userId, targetLegacy));
        recordReadbackStatus(packageName, userId);

        // Corrupt only the legacy root after all exact-identity stores have been seeded.
        assertTrue(profilePreferences.edit().putString("profiles_json",
                "{\"schemaVersion\":1,\"global\":{},\"clones\":\"not-an-object\"}")
                .commit());

        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        AsyncCloneRepository.Result<Boolean> firstAttempt = awaitResult(
                callback -> repository.resumeCloneCleanup(packageName, userId, callback));
        assertFalse("Corrupt legacy profile data must stop cleanup", firstAttempt.isSuccess());
        assertEquals("Typed profile commit is recorded before legacy cleanup is attempted",
                CloneStore.CleanupStage.TYPED_PROFILE_REMOVED,
                CloneStore.getCloneCleanup(context, packageName, userId).getStage());
        assertNotNull("CloneStore row remains as an identity reservation",
                CloneStore.getClone(context, packageName, userId));
        assertEquals("The allocator must not reuse the still-registered user ID",
                1, CloneStore.nextFreeUserIdForPackage(context, packageName));
        assertNull("Typed removal already committed and must be idempotent on retry",
                ProfileDocumentStore.readCloneStrict(context, packageName, userId).get("localeTag"));
        assertEquals("Global typed profile is preserved",
                "en-US", ProfileDocumentStore.readGlobalStrict(context).get("localeTag"));
        assertTrue("Readback cleanup is not reached until the legacy store succeeds; raw record must remain",
                hasRawRuntimeStatusRecord(packageName, userId));

        // Repair the isolated legacy payload, preserving a Global value and the target override.
        String repairedLegacyRoot =
                "{\"schemaVersion\":1,\"global\":{\"localeTag\":\"en-US\"},"
                + "\"clones\":{\"com.example.cleanupfailure#0\":{\"localeTag\":\"fr-FR\"}}}";
        assertTrue(profilePreferences.edit().putString("profiles_json", repairedLegacyRoot).commit());

        ProfileRuntimeStatusStore.Snapshot retainedReadback =
                ProfileRuntimeStatusStore.read(context, packageName, userId);
        assertTrue("Retained readback remains persisted after Legacy repair", retainedReadback.exists);
        assertFalse("Active cleanup blocks fresh profile verification without deleting the retained row",
                retainedReadback.current);

        AsyncCloneRepository.Result<Boolean> retry = awaitResult(
                callback -> repository.resumeCloneCleanup(packageName, userId, callback));
        assertTrue("Retry should finish the earlier partial cleanup", retry.isSuccess());
        assertEquals(Boolean.TRUE, retry.getValue());

        assertNull("Registry identity is released only after all profile stores succeed",
                CloneStore.getClone(context, packageName, userId));
        assertNull(ProfileDocumentStore.readCloneStrict(context, packageName, userId).get("localeTag"));
        assertEquals("Global typed profile remains unchanged",
                "en-US", ProfileDocumentStore.readGlobalStrict(context).get("localeTag"));
        assertNull(ProfileStore.readCloneOverrideStrict(context, packageName, userId).localeTag);
        assertEquals("Global legacy profile remains unchanged",
                "en-US", ProfileStore.readGlobalStrict(context).localeTag);
        assertFalse("Target readback is removed only after successful store cleanup",
                ProfileRuntimeStatusStore.read(context, packageName, userId).exists);
        assertFalse("Target raw readback entry is removed after successful cleanup",
                hasRawRuntimeStatusRecord(packageName, userId));
        assertEquals("The retired package/user identity remains unavailable after cleanup to prevent stale identity reuse",
                1, CloneStore.nextFreeUserIdForPackage(context, packageName));
        repository.close();
    }

    @Test public void typedStoreFailureRetainsAllLaterStoresAndResumesAfterRepair() throws Exception {
        String packageName = "com.example.typedfailure";
        int userId = 10;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId));
        ProfileDocument typed = new ProfileDocument();
        assertTrue(typed.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, packageName, userId, typed));
        String validTypedRoot = profileDocumentPreferences.getString("documents_json", null);
        assertNotNull(validTypedRoot);
        ProfileSettings legacy = new ProfileSettings();
        legacy.localeTag = "fr-FR";
        assertTrue(ProfileStore.saveCloneOverride(context, packageName, userId, legacy));
        recordReadbackStatus(packageName, userId);

        assertTrue(profileDocumentPreferences.edit().putString("documents_json", "{not-json").commit());
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        try {
            AsyncCloneRepository.Result<Boolean> failed = awaitResult(
                    callback -> repository.resumeCloneCleanup(packageName, userId, callback));
            assertFalse("Corrupt typed profile root must stop cleanup before any profile mutation", failed.isSuccess());
            assertEquals(CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED,
                    CloneStore.getCloneCleanup(context, packageName, userId).getStage());
            assertNotNull(CloneStore.getClone(context, packageName, userId));
            assertEquals("{not-json", profileDocumentPreferences.getString("documents_json", null));
            assertEquals("fr-FR", ProfileStore.readCloneOverrideStrict(context, packageName, userId).localeTag);
            ProfileRuntimeStatusStore.Snapshot retained =
                    ProfileRuntimeStatusStore.read(context, packageName, userId);
            assertTrue("Corrupt typed profile must not hide an existing readback row", retained.exists);
            assertFalse("An unavailable profile cannot certify current runtime state", retained.current);

            assertTrue(profileDocumentPreferences.edit().putString("documents_json", validTypedRoot).commit());
            AsyncCloneRepository.Result<Boolean> retry = awaitResult(
                    callback -> repository.resumeCloneCleanup(packageName, userId, callback));
            assertTrue("Retry should resume from typed profile removal", retry.isSuccess());
            assertNull(CloneStore.getClone(context, packageName, userId));
            assertNull(ProfileStore.readCloneOverrideStrict(context, packageName, userId).localeTag);
            assertFalse(ProfileRuntimeStatusStore.read(context, packageName, userId).exists);
        } finally {
            repository.close();
        }
    }

    @Test public void retryAfterTypedStoreCommitBeforeJournalAdvanceIsIdempotent() throws Exception {
        String packageName = "com.example.typedcrash";
        int userId = 11;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId));
        ProfileDocument typed = new ProfileDocument();
        assertTrue(typed.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, packageName, userId, typed));

        CloneStore.CleanupJournalEntry operation =
                CloneStore.beginCloneCleanup(context, packageName, userId);
        assertEquals(CloneStore.CleanupStage.REQUESTED, operation.getStage());
        assertTrue(CloneStore.advanceCloneCleanup(context, packageName, userId,
                CloneStore.CleanupStage.REQUESTED, CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED));

        // Simulate process death after the profile store commit but before the journal commit.
        assertTrue(ProfileDocumentStore.removeCloneDocument(context, packageName, userId));
        assertEquals(CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED,
                CloneStore.getCloneCleanup(context, packageName, userId).getStage());
        assertNull(ProfileDocumentStore.readCloneStrict(context, packageName, userId).get("localeTag"));

        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        try {
            AsyncCloneRepository.Result<Boolean> retry = awaitResult(
                    callback -> repository.resumeCloneCleanup(packageName, userId, callback));
            assertTrue("Retry must safely repeat the exact typed-key removal", retry.isSuccess());
            assertEquals(Boolean.TRUE, retry.getValue());
            assertNull(CloneStore.getClone(context, packageName, userId));
            assertEquals(CloneStore.CleanupStage.COMPLETE,
                    CloneStore.getCloneCleanup(context, packageName, userId).getStage());
        } finally {
            repository.close();
        }
    }

    @Test public void runtimeStoreFailureRetainsIdentityAndRetryResumesAtRuntimeStage() throws Exception {
        String packageName = "com.example.runtimecrash";
        int userId = 12;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId));
        ProfileDocument typed = new ProfileDocument();
        assertTrue(typed.put("localeTag", "fr-FR"));
        assertTrue(ProfileDocumentStore.saveCloneDocument(context, packageName, userId, typed));
        ProfileSettings legacy = new ProfileSettings();
        legacy.localeTag = "fr-FR";
        assertTrue(ProfileStore.saveCloneOverride(context, packageName, userId, legacy));
        recordReadbackStatus(packageName, userId);
        String validRuntimeRoot = profileRuntimeStatusPreferences.getString("runtime_status_json", null);
        assertNotNull(validRuntimeRoot);

        // A corrupt readback root must stop cleanup after typed and legacy stages only.
        assertTrue(profileRuntimeStatusPreferences.edit()
                .putString("runtime_status_json", "{not-json").commit());
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        try {
            AsyncCloneRepository.Result<Boolean> failed = awaitResult(
                    callback -> repository.resumeCloneCleanup(packageName, userId, callback));
            assertFalse("Corrupt runtime store must stop final registry retirement", failed.isSuccess());
            assertEquals(CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED,
                    CloneStore.getCloneCleanup(context, packageName, userId).getStage());
            assertNotNull("Clone registry identity remains reserved",
                    CloneStore.getClone(context, packageName, userId));
            assertNull(ProfileDocumentStore.readCloneStrict(context, packageName, userId).get("localeTag"));
            assertNull(ProfileStore.readCloneOverrideStrict(context, packageName, userId).localeTag);

            // Recreate the repository worker to exercise persisted-state recovery across instances.
            repository.close();
            assertTrue(profileRuntimeStatusPreferences.edit()
                    .putString("runtime_status_json", validRuntimeRoot).commit());
            AsyncCloneRepository retryRepository = newRepositoryWithEngineAbsent();
            try {
                AsyncCloneRepository.Result<Boolean> retry = awaitResult(
                        callback -> retryRepository.resumeCloneCleanup(packageName, userId, callback));
                assertTrue("Retry should resume at runtime readback removal", retry.isSuccess());
                assertNull(CloneStore.getClone(context, packageName, userId));
                assertFalse(ProfileRuntimeStatusStore.read(context, packageName, userId).exists);
            } finally {
                retryRepository.close();
            }
        } finally {
            repository.close();
        }
    }

    @Test public void failedAtomicRetirementCommitKeepsRegistryAndJournalAtRuntimeStage() throws Exception {
        String packageName = "com.example.finalizecrash";
        int userId = 13;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(packageName, userId));
        CloneStore.beginCloneCleanup(context, packageName, userId);
        assertTrue(CloneStore.advanceCloneCleanup(context, packageName, userId,
                CloneStore.CleanupStage.REQUESTED, CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED));
        assertTrue(ProfileDocumentStore.removeCloneDocument(context, packageName, userId));
        assertTrue(CloneStore.advanceCloneCleanup(context, packageName, userId,
                CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED, CloneStore.CleanupStage.TYPED_PROFILE_REMOVED));
        assertTrue(ProfileStore.removeCloneOverride(context, packageName, userId));
        assertTrue(CloneStore.advanceCloneCleanup(context, packageName, userId,
                CloneStore.CleanupStage.TYPED_PROFILE_REMOVED, CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED));
        assertTrue(ProfileRuntimeStatusStore.remove(context, packageName, userId));
        assertTrue(CloneStore.advanceCloneCleanup(context, packageName, userId,
                CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED, CloneStore.CleanupStage.RUNTIME_STATUS_REMOVED));

        String malformedTombstone = "{not-json";
        assertTrue(preferences.edit().putString("retired_clone_identities_json", malformedTombstone).commit());
        try {
            CloneStore.finalizeCloneCleanup(context, packageName, userId);
            fail("Malformed tombstone journal must prevent final retirement");
        } catch (org.json.JSONException expected) {
            assertNotNull(expected);
        }
        assertEquals(malformedTombstone, preferences.getString("retired_clone_identities_json", null));
        assertNotNull("Registry row must survive a failed atomic finalization",
                CloneStore.getClone(context, packageName, userId));
        assertEquals(CloneStore.CleanupStage.RUNTIME_STATUS_REMOVED,
                CloneStore.getCloneCleanup(context, packageName, userId).getStage());

        assertTrue("Repair only the malformed tombstone root",
                preferences.edit().remove("retired_clone_identities_json").commit());
        assertTrue(CloneStore.finalizeCloneCleanup(context, packageName, userId));
        assertEquals(CloneStore.CleanupStage.REGISTRY_RETIRED,
                CloneStore.getCloneCleanup(context, packageName, userId).getStage());
        assertNull(CloneStore.getClone(context, packageName, userId));
        assertTrue(CloneStore.completeCloneCleanup(context, packageName, userId));
        assertEquals(CloneStore.CleanupStage.COMPLETE,
                CloneStore.getCloneCleanup(context, packageName, userId).getStage());
    }

    @Test public void cleanupStageSnapshotIsExactPerPackageAndUserIdentity() throws Exception {
        String targetPackage = "com.example.pending";
        int targetUser = 31;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(targetPackage, targetUser));
        TestCloneStoreFixtures.seedClone(context, cloneEntry(targetPackage, targetUser + 1));
        TestCloneStoreFixtures.seedClone(context, cloneEntry("com.example.neighbor", targetUser));
        CloneStore.requestCloneCleanup(context, targetPackage, targetUser);

        int completedUser = targetUser + 2;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(targetPackage, completedUser));
        CloneStore.requestCloneCleanup(context, targetPackage, completedUser);
        assertTrue(CloneStore.advanceCloneCleanup(context, targetPackage, completedUser,
                CloneStore.CleanupStage.REQUESTED, CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED));
        assertTrue(CloneStore.advanceCloneCleanup(context, targetPackage, completedUser,
                CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED, CloneStore.CleanupStage.TYPED_PROFILE_REMOVED));
        assertTrue(CloneStore.advanceCloneCleanup(context, targetPackage, completedUser,
                CloneStore.CleanupStage.TYPED_PROFILE_REMOVED, CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED));
        assertTrue(CloneStore.advanceCloneCleanup(context, targetPackage, completedUser,
                CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED, CloneStore.CleanupStage.RUNTIME_STATUS_REMOVED));
        assertTrue(CloneStore.finalizeCloneCleanup(context, targetPackage, completedUser));
        assertTrue(CloneStore.completeCloneCleanup(context, targetPackage, completedUser));

        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        try {
            AsyncCloneRepository.Result<Map<String, CloneStore.CleanupStage>> result =
                    awaitResult(repository::loadCloneCleanupStages);
            assertTrue(result.getMessage(), result.isSuccess());
            assertEquals(1, result.getValue().size());
            assertEquals(CloneStore.CleanupStage.REQUESTED,
                    result.getValue().get(targetPackage + "#" + targetUser));
            assertFalse(result.getValue().containsKey(targetPackage + "#" + (targetUser + 1)));
            assertFalse(result.getValue().containsKey("com.example.neighbor#" + targetUser));
            assertFalse("Completed journal entries are not pending UI state",
                    result.getValue().containsKey(targetPackage + "#" + completedUser));
        } finally {
            repository.close();
        }
    }

    @Test public void cleanupSnapshotRejectsRegistryTombstoneContradictions() throws Exception {
        String targetPackage = "com.example.journalconflict";
        int targetUser = 41;
        String siblingPackage = targetPackage;
        int siblingUser = targetUser + 1;
        TestCloneStoreFixtures.seedClone(context, cloneEntry(targetPackage, targetUser));
        TestCloneStoreFixtures.seedClone(context, cloneEntry(siblingPackage, siblingUser));
        CloneStore.requestCloneCleanup(context, targetPackage, targetUser);
        assertTrue("Simulate an inconsistent legacy registry retirement",
                CloneStore.removeClone(context, targetPackage, targetUser));

        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        try {
            AsyncCloneRepository.Result<Map<String, CloneStore.CleanupStage>> result =
                    awaitResult(repository::loadCloneCleanupStages);
            assertFalse("Journal/registry/tombstone contradiction must fail closed", result.isSuccess());
            assertEquals(AsyncCloneRepository.Failure.CORRUPT_DATA, result.getFailure());
            assertEquals(CloneStore.CleanupStage.REQUESTED,
                    CloneStore.getCloneCleanup(context, targetPackage, targetUser).getStage());
            assertNotNull("Sibling Clone must remain untouched",
                    CloneStore.getClone(context, siblingPackage, siblingUser));
        } finally {
            repository.close();
        }
    }

    @Test public void corruptCleanupJournalCannotBeRenderedAsNoPendingCleanup() throws Exception {
        String corrupt = "{not-valid-cleanup-json";
        assertTrue(preferences.edit().putString("clone_cleanup_journal_v1", corrupt).commit());
        AsyncCloneRepository repository = newRepositoryWithEngineAbsent();
        try {
            AsyncCloneRepository.Result<Map<String, CloneStore.CleanupStage>> result =
                    awaitResult(repository::loadCloneCleanupStages);
            assertFalse("Corrupt journal must not become an empty successful status map", result.isSuccess());
            assertEquals(AsyncCloneRepository.Failure.CORRUPT_DATA, result.getFailure());
            assertEquals(corrupt, preferences.getString("clone_cleanup_journal_v1", null));
        } finally {
            repository.close();
        }
    }

    private boolean hasRawRuntimeStatusRecord(String packageName, int userId) throws Exception {
        String raw = profileRuntimeStatusPreferences.getString("runtime_status_json", null);
        if (raw == null || raw.trim().isEmpty()) return false;
        JSONObject root = new JSONObject(raw);
        Object rawVersion = root.opt("schemaVersion");
        if (!(rawVersion instanceof Number)
                || Double.compare(((Number) rawVersion).doubleValue(), 1.0d) != 0) return false;
        Object rawProfiles = root.opt("profiles");
        if (!(rawProfiles instanceof JSONObject)) return false;
        JSONObject profiles = (JSONObject) rawProfiles;
        Object rawProfile = profiles.opt(packageName + "#" + userId);
        if (!(rawProfile instanceof JSONObject)) return false;
        JSONObject profile = (JSONObject) rawProfile;
        Object rawUserId = profile.opt("userId");
        return packageName.equals(profile.optString("packageName", ""))
                && rawUserId instanceof Number
                && Double.compare(((Number) rawUserId).doubleValue(), (double) userId) == 0;
    }

    private void recordReadbackStatus(String packageName, int userId) throws Exception {
        ProfileResolver.ResolvedProfile effective =
                ProfileRuntimeProvider.resolveMergedProfile(context, packageName, userId, null);
        java.util.Map<String, ProfileFieldRegistry.ApplyStatus> statuses =
                new java.util.LinkedHashMap<>();
        statuses.put("localeTag", ProfileFieldRegistry.ApplyStatus.NOT_TESTED);
        statuses.put("timeZoneId", ProfileFieldRegistry.ApplyStatus.NOT_TESTED);

        // These synthetic PID/token values exist only in the redirected instrumentation fixture;
        // they do not represent a real Worker PID or a production target-Application binding.
        final String processName = "com.veyravault.space:p0";
        final int processId = NEXT_SYNTHETIC_WORKER_PID.getAndIncrement();
        final String processBindingToken = java.util.UUID.randomUUID().toString();
        assertTrue("Synthetic latest Worker binding must be registered",
                ProfileRuntimeBindingRegistry.begin(
                        processId, packageName, userId, processName, processBindingToken));

        assertTrue(ProfileRuntimeStatusStore.record(
                context, packageName, userId,
                ProfileDocumentStore.readRevisionStrict(context),
                ProfileRuntimeFingerprint.compute(effective),
                processName, processId, processBindingToken, statuses));
    }

    private static final class IsolatedPreferencesContext extends ContextWrapper {
        IsolatedPreferencesContext(Context base) {
            super(base);
        }

        @Override public Context getApplicationContext() {
            return this;
        }

        @Override public SharedPreferences getSharedPreferences(String name, int mode) {
            return super.getSharedPreferences("veyra_instrumentation_" + name, mode);
        }
    }

    private interface AsyncRepositoryOperation<T> {
        void execute(AsyncCloneRepository.Callback<T> callback);
    }

    private static <T> AsyncCloneRepository.Result<T> awaitResult(
            AsyncRepositoryOperation<T> operation) throws Exception {
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<AsyncCloneRepository.Result<T>> result = new AtomicReference<>();
        operation.execute(value -> {
            result.set(value);
            done.countDown();
        });
        assertTrue("Asynchronous repository operation timed out", done.await(10, TimeUnit.SECONDS));
        assertNotNull("Repository callback returned no result", result.get());
        return result.get();
    }

    private static String[] completeLocationProfileFields() {
        return new String[]{
                "locationEnabled", "latitude", "longitude", "countryCode", "regionCode",
                "cityName", "locationResolution", "timeZoneId", "localeTag", "currencyCode",
                "dateFormat", "timeFormat", "measurementSystem", "distanceUnit",
                "temperatureUnit", "weightUnit", "lengthUnit", "weekStart"
        };
    }

    private static CloneStore.CloneEntry cloneEntry(String packageName, int userId) {
        CloneStore.CloneEntry entry = new CloneStore.CloneEntry();
        entry.packageName = packageName;
        entry.userId = userId;
        entry.displayName = "Original";
        entry.deniedPermissions = new java.util.HashSet<String>(Collections.singleton("android.permission.CAMERA"));
        return entry;
    }
}
