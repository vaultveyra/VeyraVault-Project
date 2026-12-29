package com.veyravault.space.core;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;

import java.util.Arrays;
import java.util.Collections;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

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

    @Test public void retiredIdentityBlocksOnlySamePackageAndUserIdFromReuse() throws Exception {
        CloneStore.CloneEntry[] entries = new CloneStore.CloneEntry[16];
        int index = 0;
        for (int userId = 0; userId <= 8; userId++) {
            CloneStore.CloneEntry entry = new CloneStore.CloneEntry();
            entry.packageName = "com.example.packagea";
            entry.userId = userId;
            entry.displayName = "Package A " + userId;
            entries[index++] = entry;
        }
        for (int userId = 0; userId <= 6; userId++) {
            CloneStore.CloneEntry entry = new CloneStore.CloneEntry();
            entry.packageName = "com.example.packageb";
            entry.userId = userId;
            entry.displayName = "Package B " + userId;
            entries[index++] = entry;
        }
        TestCloneStoreFixtures.seedClones(context, entries);

        assertTrue("Exact target removal should commit its tombstone with registry removal",
                CloneStore.removeClone(context, "com.example.packagea", 7));

        assertNull(CloneStore.getClone(context, "com.example.packagea", 7));
        assertNotNull("Same-package sibling must remain", CloneStore.getClone(context, "com.example.packagea", 8));
        assertNotNull("Other-package records must remain", CloneStore.getClone(context, "com.example.packageb", 6));
        assertEquals("Retired packageA#7 must not be reallocated", 9,
                CloneStore.nextFreeUserIdForPackage(context, "com.example.packagea"));
        assertEquals("packageA#7 tombstone must not block packageB#7", 7,
                CloneStore.nextFreeUserIdForPackage(context, "com.example.packageb"));

        CloneStore.CloneReservation reservation =
                CloneStore.reserveNextUserId(context, "com.example.packageb");
        assertEquals("Another package may still reserve its own userId 7", 7, reservation.getUserId());
        assertEquals("Reservation must belong to packageB", "com.example.packageb", reservation.getPackageName());

        CloneStore.CloneEntry resurrected = new CloneStore.CloneEntry();
        resurrected.packageName = "com.example.packagea";
        resurrected.userId = 7;
        resurrected.displayName = "Must not resurrect";
        assertFalse("Generic upsert must not resurrect a retired exact identity",
                CloneStore.upsertClone(context, resurrected));
        assertNull(CloneStore.getClone(context, "com.example.packagea", 7));
    }

    @Test public void runtime32ReservationAssignmentAndAbsenceGateAreFailClosed() throws Exception {
        CloneStore.CloneReservation runtime32 =
                CloneStore.reserveNextUserId(context, "com.example.runtime32-reserved", "armeabi-v7a");
        assertEquals("armeabi-v7a", runtime32.getEngineAbi());
        assertEquals(Boolean.TRUE,
                Runtime32EngineClient.isRuntime32Reservation(context, runtime32));

        assertFalse("Unconfirmed Engine absence must never release the exact reservation",
                CloneStore.releaseReservationAfterEngineAbsence(context, runtime32, false));
        assertEquals("The reservation must remain durable after an unconfirmed absence",
                1, CloneStore.readPendingReservationsStrict(context).size());

        assertTrue("A positively confirmed absence may release the exact token",
                CloneStore.releaseReservationAfterEngineAbsence(context, runtime32, true));
        assertTrue("Only the released reservation should disappear",
                CloneStore.readPendingReservationsStrict(context).isEmpty());

        CloneStore.CloneReservation host =
                CloneStore.reserveNextUserId(context, "com.example.host-reserved", "host");
        assertEquals(Boolean.FALSE,
                Runtime32EngineClient.isRuntime32Reservation(context, host));
        assertFalse("Host reservation also remains blocked without absence proof",
                CloneStore.releaseReservationAfterEngineAbsence(context, host, false));
    }

    @Test public void staleCreationReservationCannotCommitAfterIdentityIsRetired() throws Exception {
        CloneStore.CloneReservation reservation =
                CloneStore.reserveNextUserId(context, "com.example.reserved");
        assertEquals(0, reservation.getUserId());
        String tombstone = "{\"schemaVersion\":1,\"identities\":["
                + "{\"pkg\":\"com.example.reserved\",\"uid\":0}]}";
        assertTrue(prefs.edit().putString("retired_clone_identities_json", tombstone).commit());

        CloneStore.CloneEntry entry = new CloneStore.CloneEntry();
        entry.packageName = reservation.getPackageName();
        entry.userId = reservation.getUserId();
        entry.displayName = "Must not commit";
        try {
            CloneStore.commitReservedClone(context, entry, reservation);
            fail("A stale reservation must not commit an identity that became retired");
        } catch (IllegalStateException expected) {
            assertNotNull(expected);
        }
        assertNull(CloneStore.getClone(context, "com.example.reserved", 0));
        assertEquals("The pending reservation must remain available for explicit recovery",
                1, CloneStore.readPendingReservationsStrict(context).size());
    }

    @Test public void malformedRetiredIdentityJournalBlocksAllocationWithoutChangingBytes() {
        String malformed = "{not-json";
        assertTrue(prefs.edit().putString("retired_clone_identities_json", malformed).commit());
        assertEquals("Unknown/corrupt tombstone data must fail closed",
                -1, CloneStore.nextFreeUserIdForPackage(context, "com.example.safe"));
        try {
            CloneStore.reserveNextUserId(context, "com.example.safe");
            fail("Corrupt retired identity journal must block new reservations");
        } catch (Exception expected) {
            assertNotNull(expected);
        }
        assertEquals("Corrupt journal bytes must be preserved for recovery",
                malformed, prefs.getString("retired_clone_identities_json", null));
    }

    @Test public void cleanupJournalResumesExactIdentityAndFinalizesAtomically() throws Exception {
        CloneStore.CloneEntry target = new CloneStore.CloneEntry();
        target.packageName = "com.example.packagea";
        target.userId = 7;
        target.displayName = "Target";
        CloneStore.CloneEntry sibling = new CloneStore.CloneEntry();
        sibling.packageName = "com.example.packagea";
        sibling.userId = 8;
        sibling.displayName = "Sibling";
        CloneStore.CloneEntry neighbor = new CloneStore.CloneEntry();
        neighbor.packageName = "com.example.packageb";
        neighbor.userId = 6;
        neighbor.displayName = "Neighbor";
        CloneStore.CloneEntry[] allEntries = new CloneStore.CloneEntry[16];
        int entryIndex = 0;
        for (int id = 0; id <= 8; id++) {
            if (id == 7) allEntries[entryIndex++] = target;
            else if (id == 8) allEntries[entryIndex++] = sibling;
            else {
                CloneStore.CloneEntry entry = new CloneStore.CloneEntry();
                entry.packageName = "com.example.packagea";
                entry.userId = id;
                entry.displayName = "Package A " + id;
                allEntries[entryIndex++] = entry;
            }
        }
        for (int id = 0; id <= 6; id++) {
            if (id == 6) allEntries[entryIndex++] = neighbor;
            else {
                CloneStore.CloneEntry entry = new CloneStore.CloneEntry();
                entry.packageName = "com.example.packageb";
                entry.userId = id;
                entry.displayName = "Package B " + id;
                allEntries[entryIndex++] = entry;
            }
        }
        TestCloneStoreFixtures.seedClones(context, allEntries);
        assertTrue("Active launch marker should be seeded for the neighboring Clone",
                CloneStore.recordActiveLaunch(context, neighbor));
        String neighborLaunchMarker = prefs.getString("active_launch_json", null);

        CloneStore.CleanupJournalEntry first =
                CloneStore.beginCloneCleanup(context, target.packageName, target.userId);
        assertEquals(CloneStore.CleanupStage.REQUESTED, first.getStage());
        CloneStore.CleanupJournalEntry retry =
                CloneStore.beginCloneCleanup(context, target.packageName, target.userId);
        assertEquals("A retry must resume the same operation", first.getOperationId(), retry.getOperationId());

        assertFalse("Finalization must not skip required profile stages",
                CloneStore.finalizeCloneCleanup(context, target.packageName, target.userId));
        assertTrue(CloneStore.advanceCloneCleanup(context, target.packageName, target.userId,
                CloneStore.CleanupStage.REQUESTED, CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED));
        assertTrue(CloneStore.advanceCloneCleanup(context, target.packageName, target.userId,
                CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED, CloneStore.CleanupStage.TYPED_PROFILE_REMOVED));
        assertTrue(CloneStore.advanceCloneCleanup(context, target.packageName, target.userId,
                CloneStore.CleanupStage.TYPED_PROFILE_REMOVED, CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED));
        assertTrue(CloneStore.advanceCloneCleanup(context, target.packageName, target.userId,
                CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED, CloneStore.CleanupStage.RUNTIME_STATUS_REMOVED));

        assertTrue(CloneStore.finalizeCloneCleanup(context, target.packageName, target.userId));
        assertNull(CloneStore.getClone(context, target.packageName, target.userId));
        assertNotNull("Same-package sibling must remain", CloneStore.getClone(context, sibling.packageName, sibling.userId));
        assertNotNull("Other-package sibling must remain",
                CloneStore.getClone(context, neighbor.packageName, neighbor.userId));
        CloneStore.CleanupJournalEntry retired =
                CloneStore.getCloneCleanup(context, target.packageName, target.userId);
        assertEquals(CloneStore.CleanupStage.REGISTRY_RETIRED, retired.getStage());
        assertTrue("Completion can be retried after registry retirement",
                CloneStore.completeCloneCleanup(context, target.packageName, target.userId));
        assertEquals(CloneStore.CleanupStage.COMPLETE,
                CloneStore.getCloneCleanup(context, target.packageName, target.userId).getStage());
        assertEquals("A different Clone's active-launch marker must be preserved",
                neighborLaunchMarker, prefs.getString("active_launch_json", null));
        assertEquals("Retired identity must remain unavailable", 9,
                CloneStore.nextFreeUserIdForPackage(context, target.packageName));
        assertEquals("packageB may still allocate its next unused identity 7", 7,
                CloneStore.nextFreeUserIdForPackage(context, neighbor.packageName));
    }

    @Test public void asyncRepositoryRetryAfterCompletedCleanupReturnsSuccessWithoutTouchingSiblings()
            throws Exception {
        CloneStore.CloneEntry target = new CloneStore.CloneEntry();
        target.packageName = "com.example.retry";
        target.userId = 4;
        target.displayName = "Target";
        CloneStore.CloneEntry sibling = new CloneStore.CloneEntry();
        sibling.packageName = "com.example.retry";
        sibling.userId = 5;
        sibling.displayName = "Sibling";
        TestCloneStoreFixtures.seedClones(context, target, sibling);
        assertTrue("Active launch marker should be seeded for the target Clone",
                CloneStore.recordActiveLaunch(context, target));

        AsyncCloneRepository repository = new AsyncCloneRepository(context, (packageName, userId) -> true);
        try {
            AtomicReference<AsyncCloneRepository.Result<Boolean>> first =
                    new AtomicReference<AsyncCloneRepository.Result<Boolean>>();
            CountDownLatch firstDone = new CountDownLatch(1);
            repository.removeClone(target.packageName, target.userId, true, result -> {
                first.set(result);
                firstDone.countDown();
            });
            assertTrue("First cleanup callback should arrive", firstDone.await(10, TimeUnit.SECONDS));
            assertNotNull(first.get());
            assertTrue("First exact cleanup should complete", first.get().isSuccess());
            assertNull(CloneStore.getClone(context, target.packageName, target.userId));
            assertFalse("The exact target's active-launch marker must be retired with it",
                    prefs.contains("active_launch_json"));
            assertNotNull("Sibling Clone must remain", CloneStore.getClone(context, sibling.packageName, sibling.userId));

            AtomicReference<AsyncCloneRepository.Result<Boolean>> retry =
                    new AtomicReference<AsyncCloneRepository.Result<Boolean>>();
            CountDownLatch retryDone = new CountDownLatch(1);
            repository.removeClone(target.packageName, target.userId, true, result -> {
                retry.set(result);
                retryDone.countDown();
            });
            assertTrue("Retry callback should arrive", retryDone.await(10, TimeUnit.SECONDS));
            assertNotNull(retry.get());
            assertTrue("Retry after final commit/callback loss must report completed success",
                    retry.get().isSuccess());
            assertNotNull("Retry must not remove sibling Clone", CloneStore.getClone(context,
                    sibling.packageName, sibling.userId));
        } finally {
            repository.close();
        }
    }

    @Test public void corruptCleanupJournalBlocksNewOperationWithoutChangingRegistryOrJournalBytes()
            throws Exception {
        CloneStore.CloneEntry target = new CloneStore.CloneEntry();
        target.packageName = "com.example.corrupt";
        target.userId = 2;
        target.displayName = "Target";
        TestCloneStoreFixtures.seedClone(context, target);
        String registryBefore = prefs.getString(KEY_CLONES, null);
        String malformed = "{not-json";
        assertTrue(prefs.edit().putString("clone_cleanup_journal_v1", malformed).commit());

        try {
            CloneStore.beginCloneCleanup(context, target.packageName, target.userId);
            fail("Corrupt cleanup journal must not be interpreted as empty");
        } catch (org.json.JSONException expected) {
            assertNotNull(expected);
        }
        assertEquals(registryBefore, prefs.getString(KEY_CLONES, null));
        assertEquals(malformed, prefs.getString("clone_cleanup_journal_v1", null));
        assertNotNull(CloneStore.getClone(context, target.packageName, target.userId));
    }

    @Test public void cleanupJournalRejectsNonUuidOperationIdsWithoutOverwritingBytes() throws Exception {
        CloneStore.CloneEntry target = new CloneStore.CloneEntry();
        target.packageName = "com.example.baduuid";
        target.userId = 3;
        target.displayName = "Target";
        TestCloneStoreFixtures.seedClone(context, target);
        String invalid = "{\"schemaVersion\":1,\"operations\":[{"
                + "\"operationId\":\"not-a-uuid\","
                + "\"pkg\":\"com.example.baduuid\","
                + "\"uid\":3,\"stage\":\"REQUESTED\",\"updatedAt\":1}]}";
        assertTrue(prefs.edit().putString("clone_cleanup_journal_v1", invalid).commit());
        try {
            CloneStore.beginCloneCleanup(context, target.packageName, target.userId);
            fail("Non-UUID operation IDs must be rejected");
        } catch (IllegalStateException expected) {
            assertNotNull(expected);
        }
        assertEquals(invalid, prefs.getString("clone_cleanup_journal_v1", null));
        assertNotNull(CloneStore.getClone(context, target.packageName, target.userId));
    }

    @Test public void cleanupIntentIsDurableIdempotentAndScopedBeforeEngineRemoval() throws Exception {
        CloneStore.CloneEntry target = new CloneStore.CloneEntry();
        target.packageName = "com.example.delete-target";
        target.userId = 7;
        target.displayName = "Delete Target";
        CloneStore.CloneEntry sibling = new CloneStore.CloneEntry();
        sibling.packageName = "com.example.delete-target";
        sibling.userId = 8;
        sibling.displayName = "Keep Sibling";
        CloneStore.CloneEntry neighbor = new CloneStore.CloneEntry();
        neighbor.packageName = "com.example.delete-neighbor";
        neighbor.userId = 7;
        neighbor.displayName = "Keep Neighbor";
        TestCloneStoreFixtures.seedClones(context, target, sibling, neighbor);

        CloneStore.requestCloneCleanup(context, target.packageName, target.userId);
        CloneStore.CleanupJournalEntry first =
                CloneStore.getCloneCleanup(context, target.packageName, target.userId);
        assertNotNull("Cleanup intent must be durable before Engine uninstall starts", first);
        assertEquals(CloneStore.CleanupStage.REQUESTED, first.getStage());
        assertNotNull("Target registry identity remains until Engine absence is confirmed",
                CloneStore.getClone(context, target.packageName, target.userId));

        CloneStore.requestCloneCleanup(context, target.packageName, target.userId);
        CloneStore.CleanupJournalEntry retry =
                CloneStore.getCloneCleanup(context, target.packageName, target.userId);
        assertEquals("Repeated delete requests resume the same operation",
                first.getOperationId(), retry.getOperationId());
        assertEquals(CloneStore.CleanupStage.REQUESTED, retry.getStage());

        boolean targetBlocked = false;
        try {
            CloneStore.requireCloneOperational(context, target.packageName, target.userId);
        } catch (IllegalStateException expected) {
            targetBlocked = true;
        }
        assertTrue("Target Engine mutations must be blocked as soon as cleanup is requested",
                targetBlocked);
        CloneStore.requireCloneOperational(context, sibling.packageName, sibling.userId);
        CloneStore.requireCloneOperational(context, neighbor.packageName, neighbor.userId);

        assertNull("Sibling Clone must not receive the target cleanup journal",
                CloneStore.getCloneCleanup(context, sibling.packageName, sibling.userId));
        assertNull("Same user ID under another package must remain untouched",
                CloneStore.getCloneCleanup(context, neighbor.packageName, neighbor.userId));
        assertNotNull(CloneStore.getClone(context, sibling.packageName, sibling.userId));
        assertNotNull(CloneStore.getClone(context, neighbor.packageName, neighbor.userId));
    }

    @Test public void queuedLaunchIsRejectedAfterEarlierCleanupIntentOnEngineQueue() throws Exception {
        CloneStore.CloneEntry target = new CloneStore.CloneEntry();
        target.packageName = "com.example.launch-blocked";
        target.userId = 19;
        target.displayName = "Launch Blocked";
        TestCloneStoreFixtures.seedClone(context, target);

        CountDownLatch intentComplete = new CountDownLatch(1);
        AtomicReference<Throwable> intentFailure = new AtomicReference<>();
        EngineOperationQueue.submit(() -> {
            CloneStore.requestCloneCleanup(context, target.packageName, target.userId);
            return Boolean.TRUE;
        }, (value, failure) -> {
            intentFailure.set(failure);
            intentComplete.countDown();
        });
        assertTrue("Cleanup intent must complete on the shared Engine queue",
                intentComplete.await(10, TimeUnit.SECONDS));
        assertNull("Cleanup intent persistence must succeed", intentFailure.get());

        CountDownLatch launchComplete = new CountDownLatch(1);
        AtomicReference<AsyncCloneLaunchRepository.Outcome> launchOutcome = new AtomicReference<>();
        AsyncCloneLaunchRepository.getInstance(context).launchClone(
                target.packageName, target.userId, outcome -> {
                    launchOutcome.set(outcome);
                    launchComplete.countDown();
                });
        assertTrue("Queued launch callback must complete",
                launchComplete.await(10, TimeUnit.SECONDS));
        assertNotNull(launchOutcome.get());
        assertEquals("CLONE_CLEANUP_IN_PROGRESS", launchOutcome.get().error);
        assertNull("Launch must be rejected before Engine launch is attempted",
                launchOutcome.get().launchResult);
        assertNotNull("Registry row remains until Engine absence is confirmed",
                CloneStore.getClone(context, target.packageName, target.userId));
    }

    @Test public void cleanupJournalRejectsSkippedOrBackwardStageTransitions() throws Exception {
        CloneStore.CloneEntry target = new CloneStore.CloneEntry();
        target.packageName = "com.example.stages";
        target.userId = 1;
        target.displayName = "Target";
        TestCloneStoreFixtures.seedClone(context, target);
        CloneStore.beginCloneCleanup(context, target.packageName, target.userId);

        assertFalse("Cannot skip ENGINE_ABSENCE_CONFIRMED",
                CloneStore.advanceCloneCleanup(context, target.packageName, target.userId,
                        CloneStore.CleanupStage.REQUESTED, CloneStore.CleanupStage.TYPED_PROFILE_REMOVED));
        assertFalse("Cannot move backwards",
                CloneStore.advanceCloneCleanup(context, target.packageName, target.userId,
                        CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED, CloneStore.CleanupStage.REQUESTED));
        assertEquals(CloneStore.CleanupStage.REQUESTED,
                CloneStore.getCloneCleanup(context, target.packageName, target.userId).getStage());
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
    @Test public void activeLaunchMarkerCannotBeWrittenOrReadForExactCloneAfterCleanupIntent()
            throws Exception {
        CloneStore.CloneEntry target = new CloneStore.CloneEntry();
        target.packageName = "com.example.marker";
        target.userId = 7;
        target.displayName = "Target";
        CloneStore.CloneEntry sibling = new CloneStore.CloneEntry();
        sibling.packageName = "com.example.marker";
        sibling.userId = 8;
        sibling.displayName = "Sibling";
        TestCloneStoreFixtures.seedClones(context, target, sibling);

        assertTrue("Target marker should be writable before cleanup",
                CloneStore.recordActiveLaunch(context, target));
        assertEquals("Target", CloneStore.readLastActiveLaunchStrict(context).displayName);

        CloneStore.requestCloneCleanup(context, target.packageName, target.userId);
        assertFalse("Target marker writes must fail after exact REQUESTED intent",
                CloneStore.recordActiveLaunch(context, target));
        assertNull("A journaled Clone must not be surfaced as last active",
                CloneStore.readLastActiveLaunchStrict(context));

        assertTrue("A sibling Clone remains operational and may become active",
                CloneStore.recordActiveLaunch(context, sibling));
        CloneStore.CloneEntry active = CloneStore.readLastActiveLaunchStrict(context);
        assertNotNull(active);
        assertEquals(sibling.packageName, active.packageName);
        assertEquals(sibling.userId, active.userId);
    }

    @Test public void startupRecoveryCompletesOnlyAlreadyRetiredCleanupJournals() throws Exception {
        CloneStore.CloneEntry retiredTarget = new CloneStore.CloneEntry();
        retiredTarget.packageName = "com.example.recovery";
        retiredTarget.userId = 7;
        retiredTarget.displayName = "Retired Target";
        CloneStore.CloneEntry pendingTarget = new CloneStore.CloneEntry();
        pendingTarget.packageName = "com.example.recovery";
        pendingTarget.userId = 8;
        pendingTarget.displayName = "Still Pending";
        CloneStore.CloneEntry sibling = new CloneStore.CloneEntry();
        sibling.packageName = "com.example.recovery";
        sibling.userId = 9;
        sibling.displayName = "Sibling";
        CloneStore.CloneEntry neighbor = new CloneStore.CloneEntry();
        neighbor.packageName = "com.example.other";
        neighbor.userId = 7;
        neighbor.displayName = "Neighbor";
        TestCloneStoreFixtures.seedClones(context, retiredTarget, pendingTarget, sibling, neighbor);

        CloneStore.beginCloneCleanup(context, retiredTarget.packageName, retiredTarget.userId);
        assertTrue(CloneStore.advanceCloneCleanup(context, retiredTarget.packageName, retiredTarget.userId,
                CloneStore.CleanupStage.REQUESTED, CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED));
        assertTrue(CloneStore.advanceCloneCleanup(context, retiredTarget.packageName, retiredTarget.userId,
                CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED, CloneStore.CleanupStage.TYPED_PROFILE_REMOVED));
        assertTrue(CloneStore.advanceCloneCleanup(context, retiredTarget.packageName, retiredTarget.userId,
                CloneStore.CleanupStage.TYPED_PROFILE_REMOVED, CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED));
        assertTrue(CloneStore.advanceCloneCleanup(context, retiredTarget.packageName, retiredTarget.userId,
                CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED, CloneStore.CleanupStage.RUNTIME_STATUS_REMOVED));
        assertTrue(CloneStore.finalizeCloneCleanup(context, retiredTarget.packageName, retiredTarget.userId));

        CloneStore.requestCloneCleanup(context, pendingTarget.packageName, pendingTarget.userId);
        assertEquals(CloneStore.CleanupStage.REQUESTED,
                CloneStore.getCloneCleanup(context, pendingTarget.packageName, pendingTarget.userId).getStage());
        String pendingJournalBefore = prefs.getString("clone_cleanup_journal_v1", null);

        assertEquals("Only the already-retired journal should be finalized",
                1, CloneStore.recoverRetiredCloneCleanupCompletions(context));
        assertEquals(CloneStore.CleanupStage.COMPLETE,
                CloneStore.getCloneCleanup(context, retiredTarget.packageName, retiredTarget.userId).getStage());
        assertEquals("Repeated startup recovery is idempotent", 0,
                CloneStore.recoverRetiredCloneCleanupCompletions(context));
        assertEquals("REQUESTED must not be auto-advanced without Engine absence proof",
                CloneStore.CleanupStage.REQUESTED,
                CloneStore.getCloneCleanup(context, pendingTarget.packageName, pendingTarget.userId).getStage());
        assertNotNull("Pending target registry row must remain", CloneStore.getClone(
                context, pendingTarget.packageName, pendingTarget.userId));
        assertNotNull("Same-package sibling must remain", CloneStore.getClone(
                context, sibling.packageName, sibling.userId));
        assertNotNull("Same user ID under another package must remain", CloneStore.getClone(
                context, neighbor.packageName, neighbor.userId));
        assertNull("Retired target must remain absent", CloneStore.getClone(
                context, retiredTarget.packageName, retiredTarget.userId));
        String retiredJournal = prefs.getString("retired_clone_identities_json", "");
        assertTrue("Retired exact identity must remain tombstoned",
                retiredJournal.contains("\"pkg\":\"com.example.recovery\"")
                        && retiredJournal.contains("\"uid\":7"));
        assertNotNull("Pending journal must still exist", pendingJournalBefore);
    }

    @Test public void startupRecoveryPreservesCorruptCleanupJournalBytes() throws Exception {
        String malformed = "{not-json";
        assertTrue(prefs.edit().putString("clone_cleanup_journal_v1", malformed).commit());
        try {
            CloneStore.recoverRetiredCloneCleanupCompletions(context);
            fail("Corrupt journal must not be treated as an empty journal");
        } catch (org.json.JSONException expected) {
            assertNotNull(expected);
        }
        assertEquals(malformed, prefs.getString("clone_cleanup_journal_v1", null));
    }

}
