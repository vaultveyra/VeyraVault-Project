package com.veyravault.space.core;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Executor;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;

/**
 * Serialized asynchronous compatibility facade over the existing CloneStore.
 *
 * This class deliberately does not use Room or perform Engine install/uninstall operations.
 * Cleanup resume performs a read-only exact Engine absence check before host-side cleanup.
 * Existing synchronous CloneStore callers are not serialized with this queue.
 */
public final class AsyncCloneRepository implements AutoCloseable {
    public enum Failure {
        INVALID_INPUT,
        CORRUPT_DATA,
        PERSISTENCE_FAILURE,
        EXECUTOR_CLOSED,
        INTERNAL_ERROR,
        ENGINE_STATE_UNCONFIRMED
    }

    public static final class Result<T> {
        private final T value;
        private final Failure failure;
        private final String message;

        private Result(T value, Failure failure, String message) {
            this.value = value;
            this.failure = failure;
            this.message = message;
        }

        static <T> Result<T> success(T value) {
            return new Result<T>(value, null, null);
        }

        static <T> Result<T> failure(Failure failure, String message) {
            return new Result<T>(null, failure, message);
        }

        public boolean isSuccess() { return failure == null; }
        public T getValue() { return value; }
        public Failure getFailure() { return failure; }
        public String getMessage() { return message; }
    }

    public interface Callback<T> {
        void onComplete(Result<T> result);
    }

    private interface Operation<T> {
        T run() throws Exception;
    }

    interface EngineAbsenceVerifier {
        boolean isConfirmedAbsent(String packageName, int userId);
    }

    private static volatile AsyncCloneRepository instance;

    public static synchronized AsyncCloneRepository getInstance(Context context) {
        if (context == null) throw new IllegalArgumentException("Context is required");
        AsyncCloneRepository current = instance;
        if (current == null || current.closed) {
            current = new AsyncCloneRepository(context);
            instance = current;
        }
        return current;
    }

    private final Context appContext;
    private final ExecutorService worker;
    private final Executor callbackExecutor;
    private final EngineAbsenceVerifier engineAbsenceVerifier;
    private volatile boolean closed;

    public AsyncCloneRepository(Context context) {
        this(context, Engine::isCloneConfirmedAbsent);
    }

    // Package-private verifier injection keeps cleanup tests deterministic without weakening production checks.
    AsyncCloneRepository(Context context, EngineAbsenceVerifier engineAbsenceVerifier) {
        if (context == null || engineAbsenceVerifier == null)
            throw new IllegalArgumentException("Context and Engine verifier are required");
        Context application = context.getApplicationContext();
        this.appContext = application == null ? context : application;
        this.worker = Executors.newSingleThreadExecutor(r -> {
            Thread thread = new Thread(r, "veyravault-persistence");
            thread.setDaemon(true);
            return thread;
        });
        final Handler main = new Handler(Looper.getMainLooper());
        this.callbackExecutor = command -> main.post(command);
        this.engineAbsenceVerifier = engineAbsenceVerifier;
    }

    // Package-private injection point for deterministic tests.
    AsyncCloneRepository(Context context, ExecutorService worker, Executor callbackExecutor) {
        this(context, worker, callbackExecutor,
                (packageName, userId) ->
                        Runtime32EngineClient.isCloneConfirmedAbsent(context, packageName, userId));
    }

    AsyncCloneRepository(Context context, ExecutorService worker, Executor callbackExecutor,
                         EngineAbsenceVerifier engineAbsenceVerifier) {
        if (context == null || worker == null || callbackExecutor == null || engineAbsenceVerifier == null)
            throw new IllegalArgumentException("Context, executors and Engine verifier are required");
        Context application = context.getApplicationContext();
        this.appContext = application == null ? context : application;
        this.worker = worker;
        this.callbackExecutor = callbackExecutor;
        this.engineAbsenceVerifier = engineAbsenceVerifier;
    }

    public void loadClones(Callback<List<CloneStore.CloneEntry>> callback) {
        enqueue(() -> copyEntries(CloneStore.readAllStrict(appContext)), callback);
    }

    /**
     * Loads non-COMPLETE cleanup stages by exact packageName#userId identity.
     * Strict journal parse failures are surfaced so the UI can block ambiguous Clone actions.
     */
    public void loadCloneCleanupStages(
            Callback<Map<String, CloneStore.CleanupStage>> callback) {
        enqueue(() -> CloneStore.readActiveCloneCleanupStagesStrict(appContext), callback);
    }

    /**
     * Reads the exact Clone identities that have an explicit per-Clone environment override.
     * All profile IO is performed in one repository worker operation; global-only values do not
     * make a Clone appear customized. A failed/corrupt read fails the whole snapshot closed.
     */
    public void loadCloneProfileConfiguredIdentities(
            List<CloneStore.CloneEntry> clones, Callback<Set<String>> callback) {
        if (clones == null) {
            deliver(callback, Result.<Set<String>>failure(
                    Failure.INVALID_INPUT, "Clone snapshot is required"));
            return;
        }
        final List<CloneStore.CloneEntry> snapshot = copyEntries(clones);
        enqueue(() -> {
            Set<String> configured = new HashSet<String>();
            for (CloneStore.CloneEntry clone : snapshot) {
                if (clone == null || clone.packageName == null
                        || clone.packageName.trim().isEmpty() || clone.userId < 0) {
                    throw new IllegalStateException("Clone identity is invalid in profile snapshot");
                }
                boolean legacyMetadata = clone.mockGpsEnabled || clone.customDeviceEnabled;
                ProfileSettings legacy = ProfileStore.readCloneOverrideStrict(
                        appContext, clone.packageName, clone.userId);
                ProfileDocument typed = ProfileDocumentStore.readCloneStrict(
                        appContext, clone.packageName, clone.userId);
                ProfileDocument merged = ProfileRuntimeProvider.mergeLegacyFields(typed, legacy);
                merged = ProfileLegacyEnvironmentBridge.mergeClone(
                        appContext, clone.packageName, clone.userId, merged);
                boolean explicitTypedOverride = !merged.values().isEmpty()
                        || merged.fieldStates().containsValue(ProfileDocument.FieldState.SAFE_DEFAULT);
                if (legacyMetadata || explicitTypedOverride) {
                    configured.add(clone.packageName + "#" + clone.userId);
                }
            }
            return java.util.Collections.unmodifiableSet(configured);
        }, callback);
    }

    /** Read-only APK/ABI validation on the repository worker; does not reserve or mutate a Clone ID. */
    public void inspectNativeAbi(String packageName, Callback<NativeAbiPreflight.Result> callback) {
        if (packageName == null || packageName.trim().isEmpty()) {
            deliver(callback, Result.<NativeAbiPreflight.Result>failure(
                    Failure.INVALID_INPUT, "Package name is required"));
            return;
        }
        enqueue(() -> NativeAbiPreflight.inspectInstalledPackage(appContext, packageName), callback);
    }

    /** Durably reserves the next package-scoped virtual user ID for the primary Engine. */
    public void reserveNextUserId(String packageName, Callback<CloneStore.CloneReservation> callback) {
        reserveNextUserId(packageName, "host", callback);
    }

    /** Durably reserves the exact ID and Engine ABI before any companion Engine mutation. */
    public void reserveNextUserId(String packageName, String engineAbi,
                                  Callback<CloneStore.CloneReservation> callback) {
        if (packageName == null || packageName.trim().isEmpty()
                || engineAbi == null || engineAbi.trim().isEmpty()) {
            deliver(callback, Result.<CloneStore.CloneReservation>failure(
                    Failure.INVALID_INPUT, "Package name and Engine ABI are required"));
            return;
        }
        enqueue(() -> CloneStore.reserveNextUserId(appContext, packageName, engineAbi), callback);
    }

    /** Commits the clone record and consumes its exact reservation in one SharedPreferences commit. */
    public void commitReservedClone(CloneStore.CloneEntry entry, CloneStore.CloneReservation reservation,
                                    Callback<Boolean> callback) {
        if (entry == null || reservation == null) {
            deliver(callback, Result.<Boolean>failure(
                    Failure.INVALID_INPUT, "Clone entry and reservation are required"));
            return;
        }
        final CloneStore.CloneEntry snapshot = copyEntry(entry);
        try {
            validateEntry(snapshot);
        } catch (RuntimeException invalid) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, invalid.getMessage()));
            return;
        }
        enqueue(() -> {
            if (!CloneStore.commitReservedClone(appContext, copyEntry(snapshot), reservation))
                throw new PersistenceFailureException("Reserved clone commit was not durable");
            return Boolean.TRUE;
        }, callback);
    }

    /**
     * Releases a pending reservation only after the caller has positively verified that
     * Engine reports the corresponding virtual package absent. False/unknown never releases it.
     */
    public void releaseReservationAfterEngineAbsence(CloneStore.CloneReservation reservation,
                                                       boolean engineAbsenceConfirmed,
                                                       Callback<Boolean> callback) {
        if (reservation == null) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Reservation is required"));
            return;
        }
        if (!engineAbsenceConfirmed) {
            deliver(callback, Result.<Boolean>failure(Failure.ENGINE_STATE_UNCONFIRMED,
                    "Engine absence was not confirmed; reservation remains blocked"));
            return;
        }
        enqueue(() -> {
            if (!CloneStore.releaseReservationAfterEngineAbsence(appContext, reservation, true))
                throw new PersistenceFailureException("Reservation release was not committed");
            return Boolean.TRUE;
        }, callback);
    }

    /**
     * Synchronous reservation release for use only inside EngineOperationQueue, immediately
     * after a fresh Engine ABSENT + managed-data-root absence result. Keeping the durable
     * token release in the same FIFO prevents a queued install from racing a manual release.
     */
    public boolean releaseReservationAfterEngineAbsenceOnEngineQueue(
            CloneStore.CloneReservation reservation, boolean engineAbsenceConfirmed) throws Exception {
        if (reservation == null) throw new IllegalArgumentException("Reservation is required");
        if (!engineAbsenceConfirmed) return false;
        return CloneStore.releaseReservationAfterEngineAbsence(appContext, reservation, true);
    }

    public void loadPendingReservations(Callback<List<CloneStore.CloneReservation>> callback) {
        enqueue(() -> new ArrayList<CloneStore.CloneReservation>(
                CloneStore.readPendingReservationsStrict(appContext)), callback);
    }

    /** @deprecated Use reserveNextUserId for every Engine-backed clone creation flow. */
    @Deprecated
    public void allocateNextUserId(String packageName, Callback<Integer> callback) {
        if (packageName == null || packageName.trim().isEmpty()) {
            deliver(callback, Result.<Integer>failure(Failure.INVALID_INPUT, "Package name is required"));
            return;
        }
        enqueue(() -> {
            int candidate = CloneStore.nextFreeUserIdForPackage(appContext, packageName);
            if (candidate < 0) throw new IllegalStateException(
                    "Clone registry or reservation journal could not be validated");
            return candidate;
        }, callback);
    }

    public void saveClones(List<CloneStore.CloneEntry> entries, Callback<Boolean> callback) {
        if (entries == null) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Clone list is required"));
            return;
        }
        final List<CloneStore.CloneEntry> snapshot;
        try {
            snapshot = copyEntries(entries);
            validateEntries(snapshot);
        } catch (RuntimeException invalid) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, invalid.getMessage()));
            return;
        }
        enqueue(() -> {
            CloneStore.readAllStrict(appContext);
            if (!CloneStore.saveAll(appContext, copyEntries(snapshot)))
                throw new PersistenceFailureException("Clone registry commit failed");
            return Boolean.TRUE;
        }, callback);
    }

    public void upsertClone(CloneStore.CloneEntry entry, Callback<Boolean> callback) {
        if (entry == null || entry.packageName == null || entry.packageName.trim().isEmpty()
                || entry.userId < 0) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Clone identity is invalid"));
            return;
        }
        final CloneStore.CloneEntry snapshot = copyEntry(entry);
        try {
            validateEntry(snapshot);
        } catch (RuntimeException invalid) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, invalid.getMessage()));
            return;
        }
        enqueue(() -> {
            CloneStore.readAllStrict(appContext);
            if (!CloneStore.upsertClone(appContext, copyEntry(snapshot)))
                throw new PersistenceFailureException("Clone registry upsert was not committed");
            return Boolean.TRUE;
        }, callback);
    }

    /**
     * Resumes exact host-side cleanup only after this repository independently verifies
     * Engine ABSENT and all managed package/user data roots absent. The boolean argument is
     * retained as a caller-side acknowledgement for compatibility; it is not trusted as proof.
     */
    /** Public retry entry point; Engine absence is verified internally for this exact identity. */
    public void resumeCloneCleanup(String packageName, int userId, Callback<Boolean> callback) {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0) {
            deliver(callback, Result.<Boolean>failure(
                    Failure.INVALID_INPUT, "A valid Clone identity is required"));
            return;
        }
        enqueue(() -> {
            CloneStore.CleanupStage initialStage;
            synchronized (CloneStore.class) {
                CloneStore.beginCloneCleanup(appContext, packageName, userId);
                CloneStore.CleanupJournalEntry initial =
                        CloneStore.getCloneCleanup(appContext, packageName, userId);
                if (initial == null)
                    throw new PersistenceFailureException("Exact Clone cleanup journal entry is missing");
                initialStage = initial.getStage();
                if (initialStage == CloneStore.CleanupStage.COMPLETE) return Boolean.TRUE;
                if (initialStage == CloneStore.CleanupStage.REGISTRY_RETIRED) {
                    if (!CloneStore.completeCloneCleanup(appContext, packageName, userId))
                        throw new PersistenceFailureException("Clone cleanup completion stage was not committed");
                    return Boolean.TRUE;
                }
            }

            // Never call Engine while holding CloneStore.class: Engine may cross process/Binder boundaries.
            if (!engineAbsenceVerifier.isConfirmedAbsent(packageName, userId))
                throw new EngineStateUnconfirmedException(
                        "Engine ABSENT and exact managed data-root absence could not be independently confirmed");

            synchronized (CloneStore.class) {
                while (true) {
                    CloneStore.CleanupJournalEntry operation =
                            CloneStore.getCloneCleanup(appContext, packageName, userId);
                    if (operation == null)
                        throw new PersistenceFailureException("Exact Clone cleanup journal entry is missing");
                    CloneStore.CleanupStage stage = operation.getStage();
                    if (stage == CloneStore.CleanupStage.COMPLETE) return Boolean.TRUE;
                    if (stage == CloneStore.CleanupStage.REGISTRY_RETIRED) {
                        if (!CloneStore.completeCloneCleanup(appContext, packageName, userId))
                            throw new PersistenceFailureException("Clone cleanup completion stage was not committed");
                        continue;
                    }
                    if (stage == CloneStore.CleanupStage.REQUESTED) {
                        if (!CloneStore.advanceCloneCleanup(appContext, packageName, userId,
                                CloneStore.CleanupStage.REQUESTED,
                                CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED))
                            throw new PersistenceFailureException("Engine absence stage was not committed");
                        continue;
                    }
                    if (stage == CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED) {
                        if (!ProfileDocumentStore.removeCloneDocument(appContext, packageName, userId))
                            throw new PersistenceFailureException("Typed Clone profile cleanup failed");
                        if (!CloneStore.advanceCloneCleanup(appContext, packageName, userId,
                                CloneStore.CleanupStage.ENGINE_ABSENCE_CONFIRMED,
                                CloneStore.CleanupStage.TYPED_PROFILE_REMOVED))
                            throw new PersistenceFailureException("Typed profile cleanup stage was not committed");
                        continue;
                    }
                    if (stage == CloneStore.CleanupStage.TYPED_PROFILE_REMOVED) {
                        if (!ProfileStore.removeCloneOverride(appContext, packageName, userId))
                            throw new PersistenceFailureException("Legacy Clone profile cleanup failed");
                        if (!CloneStore.advanceCloneCleanup(appContext, packageName, userId,
                                CloneStore.CleanupStage.TYPED_PROFILE_REMOVED,
                                CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED))
                            throw new PersistenceFailureException("Legacy profile cleanup stage was not committed");
                        continue;
                    }
                    if (stage == CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED) {
                        if (!ProfileRuntimeStatusStore.remove(appContext, packageName, userId))
                            throw new PersistenceFailureException("Clone runtime readback cleanup failed");
                        if (!CloneStore.advanceCloneCleanup(appContext, packageName, userId,
                                CloneStore.CleanupStage.LEGACY_PROFILE_REMOVED,
                                CloneStore.CleanupStage.RUNTIME_STATUS_REMOVED))
                            throw new PersistenceFailureException("Runtime cleanup stage was not committed");
                        continue;
                    }
                    if (stage == CloneStore.CleanupStage.RUNTIME_STATUS_REMOVED) {
                        if (!CloneStore.finalizeCloneCleanup(appContext, packageName, userId))
                            throw new PersistenceFailureException(
                                    "Exact Clone registry retirement, tombstone and journal commit failed");
                        continue;
                    }
                    throw new PersistenceFailureException("Unknown Clone cleanup journal stage");
                }
            }
        }, callback);
    }

    /**
     * Compatibility bridge. The caller flag is only an acknowledgement, never proof;
     * true delegates to the independently verified retry path.
     */
    @Deprecated
    public void removeClone(String packageName, int userId, boolean engineAbsenceAcknowledged,
                            Callback<Boolean> callback) {
        if (!engineAbsenceAcknowledged) {
            deliver(callback, Result.<Boolean>failure(
                    Failure.INVALID_INPUT, "Engine absence acknowledgement is required"));
            return;
        }
        resumeCloneCleanup(packageName, userId, callback);
    }

    public void loadCollapsedSpaces(Callback<Set<Integer>> callback) {
        enqueue(() -> new HashSet<Integer>(CloneStore.readCollapsedSpaceNumbersStrict(appContext)), callback);
    }

    public void setSpaceCollapsed(int spaceNumber, boolean collapsed, Callback<Boolean> callback) {
        if (spaceNumber < 1) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Space number must be positive"));
            return;
        }
        enqueue(() -> {
            CloneStore.readCollapsedSpaceNumbersStrict(appContext);
            if (!CloneStore.setSpaceCollapsed(appContext, spaceNumber, collapsed))
                throw new PersistenceFailureException("Collapsed Spaces update was not committed");
            return Boolean.TRUE;
        }, callback);
    }

    public void loadMasterMockGpsEnabled(Callback<Boolean> callback) {
        enqueue(() -> CloneStore.readMasterMockGpsEnabledStrict(appContext), callback);
    }

    public void setMasterMockGpsEnabled(boolean enabled, Callback<Boolean> callback) {
        enqueue(() -> {
            CloneStore.readMasterMockGpsEnabledStrict(appContext);
            if (!CloneStore.setMasterMockGpsEnabled(appContext, enabled))
                throw new PersistenceFailureException("Master GPS update was not committed");
            return Boolean.TRUE;
        }, callback);
    }

    public void loadGlobalEnvironment(Callback<CloneStore.GlobalEnvConfig> callback) {
        enqueue(() -> copyGlobalEnvironment(CloneStore.readGlobalEnvStrict(appContext)), callback);
    }

    public void saveGlobalEnvironment(CloneStore.GlobalEnvConfig config, Callback<Boolean> callback) {
        if (config == null || config.brand == null || config.manufacturer == null
                || config.model == null || config.device == null || config.countryIso == null
                || config.simOperator == null || config.simOperatorName == null) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Global environment profile is invalid"));
            return;
        }
        final CloneStore.GlobalEnvConfig snapshot = copyGlobalEnvironment(config);
        enqueue(() -> {
            CloneStore.readGlobalEnvStrict(appContext);
            if (!CloneStore.saveGlobalEnv(appContext, snapshot))
                throw new PersistenceFailureException("Global environment profile was not committed");
            return Boolean.TRUE;
        }, callback);
    }

    public void loadLastActiveLaunch(Callback<CloneStore.CloneEntry> callback) {
        enqueue(() -> {
            CloneStore.CloneEntry entry = CloneStore.readLastActiveLaunchStrict(appContext);
            return entry == null ? null : copyEntry(entry);
        }, callback);
    }

    public void recordActiveLaunch(CloneStore.CloneEntry entry, Callback<Boolean> callback) {
        if (entry == null || entry.packageName == null || entry.packageName.trim().isEmpty()
                || entry.userId < 0) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Active clone identity is invalid"));
            return;
        }
        final CloneStore.CloneEntry snapshot = copyEntry(entry);
        enqueue(() -> {
            CloneStore.readAllStrict(appContext);
            if (!CloneStore.recordActiveLaunch(appContext, snapshot))
                throw new PersistenceFailureException("Active launch marker was not committed");
            return Boolean.TRUE;
        }, callback);
    }

    public void loadGlobalProfile(Callback<ProfileSettings> callback) {
        enqueue(() -> {
            ProfileSettings legacy = ProfileStore.readGlobalStrict(appContext);
            ProfileDocument typed = ProfileDocumentStore.readGlobalStrict(appContext);
            return ProfileRuntimeProvider.mergeDocumentFields(legacy,
                    ProfileRuntimeProvider.mergeLegacyFields(typed, legacy));
        }, callback);
    }

    public void saveGlobalProfile(ProfileSettings settings, Callback<Boolean> callback) {
        if (settings == null || !settings.isValid()) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Global profile is invalid"));
            return;
        }
        final ProfileSettings snapshot = settings.copy();
        enqueue(() -> {
            ProfileSettings legacy = ProfileStore.readGlobalStrict(appContext);
            ProfileDocument typed = ProfileDocumentStore.readGlobalStrict(appContext);
            if (snapshot.localeTag != null && !typed.put("localeTag", snapshot.localeTag)) throw new IllegalArgumentException("Global locale is invalid");
            if (snapshot.timeZoneId != null && !typed.put("timeZoneId", snapshot.timeZoneId)) throw new IllegalArgumentException("Global time zone is invalid");
            if (snapshot.locationEnabled != null && !typed.put("locationEnabled", snapshot.locationEnabled)) throw new IllegalArgumentException("Global location gate is invalid");
            if (snapshot.latitude != null && !typed.put("latitude", snapshot.latitude)) throw new IllegalArgumentException("Global latitude is invalid");
            if (snapshot.longitude != null && !typed.put("longitude", snapshot.longitude)) throw new IllegalArgumentException("Global longitude is invalid");
            if (!ProfileDocumentStore.saveGlobalDocument(appContext, typed)) throw new PersistenceFailureException("Typed Global profile was not committed");
            if (snapshot.localeTag != null) legacy.localeTag = snapshot.localeTag;
            if (snapshot.timeZoneId != null) legacy.timeZoneId = snapshot.timeZoneId;
            if (snapshot.locationEnabled != null) legacy.locationEnabled = snapshot.locationEnabled;
            if (snapshot.latitude != null) legacy.latitude = snapshot.latitude;
            if (snapshot.longitude != null) legacy.longitude = snapshot.longitude;
            if (!ProfileStore.saveGlobal(appContext, legacy)) throw new PersistenceFailureException("Typed Global profile is authoritative, but Legacy mirror failed");
            return Boolean.TRUE;
        }, callback);
    }

    public void loadCloneProfile(String packageName, int userId, Callback<ProfileSettings> callback) {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0) {
            deliver(callback, Result.<ProfileSettings>failure(Failure.INVALID_INPUT, "Clone identity is invalid"));
            return;
        }
        enqueue(() -> {
            synchronized (CloneStore.class) {
                CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId);
                ProfileSettings legacy = ProfileStore.readCloneOverrideStrict(appContext, packageName, userId);
                ProfileDocument typed = ProfileDocumentStore.readCloneStrict(appContext, packageName, userId);
                return ProfileRuntimeProvider.mergeDocumentFields(legacy,
                        ProfileRuntimeProvider.mergeLegacyFields(typed, legacy));
            }
        }, callback);
    }

    public void saveCloneProfile(String packageName, int userId, ProfileSettings settings,
                                 Callback<Boolean> callback) {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0
                || settings == null || !settings.isValid()) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Clone profile is invalid"));
            return;
        }
        final ProfileSettings snapshot = settings.copy();
        enqueue(() -> {
            synchronized (CloneStore.class) {
                CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId);
                ProfileSettings legacy = ProfileStore.readCloneOverrideStrict(appContext, packageName, userId);
                ProfileDocument typed = ProfileDocumentStore.readCloneStrict(appContext, packageName, userId);
                if (snapshot.localeTag != null && !typed.put("localeTag", snapshot.localeTag)) throw new IllegalArgumentException("Clone locale is invalid");
                if (snapshot.timeZoneId != null && !typed.put("timeZoneId", snapshot.timeZoneId)) throw new IllegalArgumentException("Clone time zone is invalid");
                if (snapshot.locationEnabled != null && !typed.put("locationEnabled", snapshot.locationEnabled)) throw new IllegalArgumentException("Clone location gate is invalid");
                if (snapshot.latitude != null && !typed.put("latitude", snapshot.latitude)) throw new IllegalArgumentException("Clone latitude is invalid");
                if (snapshot.longitude != null && !typed.put("longitude", snapshot.longitude)) throw new IllegalArgumentException("Clone longitude is invalid");
                if (!ProfileDocumentStore.saveCloneDocument(appContext, packageName, userId, typed)) throw new PersistenceFailureException("Typed Clone profile was not committed");
                if (snapshot.localeTag != null) legacy.localeTag = snapshot.localeTag;
                if (snapshot.timeZoneId != null) legacy.timeZoneId = snapshot.timeZoneId;
                if (snapshot.locationEnabled != null) legacy.locationEnabled = snapshot.locationEnabled;
                if (snapshot.latitude != null) legacy.latitude = snapshot.latitude;
                if (snapshot.longitude != null) legacy.longitude = snapshot.longitude;
                if (!ProfileStore.saveCloneOverride(appContext, packageName, userId, legacy)) throw new PersistenceFailureException("Typed Clone profile is authoritative, but Legacy mirror failed");
                return Boolean.TRUE;
            }
        }, callback);
    }

    private static final String[] LOCATION_PROFILE_FIELDS = new String[]{
            "locationEnabled", "latitude", "longitude", "countryCode", "regionCode",
            "cityName", "locationResolution", "timeZoneId", "localeTag", "currencyCode",
            "dateFormat", "timeFormat", "measurementSystem", "distanceUnit",
            "temperatureUnit", "weightUnit", "lengthUnit", "weekStart"
    };

    /** Resets the complete typed location tuple to Global in one document revision. */
    public void clearCloneLocationOverrides(String packageName, int userId,
                                             Callback<Boolean> callback) {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Clone identity is invalid"));
            return;
        }
        enqueue(() -> {
            synchronized (CloneStore.class) {
                CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId);
                ProfileDocument typed = ProfileDocumentStore.readCloneStrict(appContext, packageName, userId);
                for (String field : LOCATION_PROFILE_FIELDS) typed.markInheritGlobal(field);
                if (!ProfileDocumentStore.saveCloneDocument(appContext, packageName, userId, typed))
                    throw new PersistenceFailureException("Complete typed Clone location inheritance was not committed");
                try {
                    if (!ProfileStore.clearCloneLocationOverrides(appContext, packageName, userId))
                        throw new IllegalStateException("Legacy Clone location tombstone cleanup returned false");
                    for (String field : new String[]{"localeTag", "timeZoneId"}) {
                        if (!ProfileStore.clearCloneOverrideField(appContext, packageName, userId, field))
                            throw new IllegalStateException("Legacy Clone preference cleanup returned false: " + field);
                    }
                } catch (Exception mirrorFailure) {
                    throw new PersistenceFailureException(
                            "Typed Clone location now inherits Global, but legacy mirror cleanup failed: "
                                    + safeMessage(mirrorFailure));
                }
                return Boolean.TRUE;
            }
        }, callback);
    }

    public void clearCloneProfileField(String packageName, int userId, String field,
                                       Callback<Boolean> callback) {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0
                || !isSupportedProfileField(field)) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Clone profile field request is invalid"));
            return;
        }
        enqueue(() -> {
            synchronized (CloneStore.class) {
                CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId);
                if (!ProfileDocumentStore.clearCloneField(appContext, packageName, userId, field))
                    throw new PersistenceFailureException("Typed Clone inheritance marker was not committed");
                if (!ProfileStore.clearCloneOverrideField(appContext, packageName, userId, field))
                    throw new PersistenceFailureException("Clone inherits Global safely, but Legacy cleanup is incomplete");
                return Boolean.TRUE;
            }
        }, callback);
    }

    /** Atomically replaces only global location fields; locale/time-zone defaults are preserved. */
    public void saveGlobalLocationProfile(Boolean enabled, Double latitude, Double longitude,
                                          Callback<Boolean> callback) {
        if (!ProfileSettings.isLatitudeValid(latitude) || !ProfileSettings.isLongitudeValid(longitude)
                || (Boolean.TRUE.equals(enabled) && (latitude == null || longitude == null))) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT,
                    "Enabled global location requires valid latitude and longitude"));
            return;
        }
        enqueue(() -> {
            ProfileDocument typed = ProfileDocumentStore.readGlobalStrict(appContext);
            if (enabled == null) typed.markSafeDefault("locationEnabled");
            else if (!typed.put("locationEnabled", enabled)) throw new IllegalArgumentException("Global location gate is invalid");
            if (latitude == null) typed.markSafeDefault("latitude");
            else if (!typed.put("latitude", latitude)) throw new IllegalArgumentException("Global latitude is invalid");
            if (longitude == null) typed.markSafeDefault("longitude");
            else if (!typed.put("longitude", longitude)) throw new IllegalArgumentException("Global longitude is invalid");
            if (!ProfileDocumentStore.saveGlobalDocument(appContext, typed)) throw new PersistenceFailureException("Typed Global location profile was not committed");
            if (!ProfileStore.saveGlobalLocationOverrides(appContext, enabled, latitude, longitude)) throw new PersistenceFailureException("Typed location profile saved, but Legacy mirror failed");
            return Boolean.TRUE;
        }, callback);
    }

    /** Clears global location defaults atomically without changing locale/time-zone defaults. */
    public void clearGlobalLocationOverrides(Callback<Boolean> callback) {
        enqueue(() -> {
            String[] fields = new String[]{
                    "locationEnabled", "latitude", "longitude", "countryCode", "regionCode",
                    "cityName", "locationResolution", "timeZoneId", "localeTag", "currencyCode",
                    "dateFormat", "timeFormat", "measurementSystem", "distanceUnit",
                    "temperatureUnit", "weightUnit", "lengthUnit", "weekStart"
            };
            if (!ProfileDocumentStore.clearGlobalFieldsToSafeDefaults(appContext, fields)) {
                throw new PersistenceFailureException(
                        "Complete Global Safe Default location/environment batch was not committed");
            }
            if (!ProfileStore.clearGlobalLocationProfileToSafeDefaults(appContext)) {
                throw new PersistenceFailureException(
                        "Global Safe Defaults saved, but Legacy full-reset cleanup failed");
            }
            return Boolean.TRUE;
        }, callback);
    }

    /** Public UI contract for resetting the complete Global location tuple to Safe Defaults. */
    public void resetGlobalLocationProfileToSafeDefaults(Callback<Boolean> callback) {
        clearGlobalLocationOverrides(callback);
    }

    public void clearGlobalProfileField(String field, Callback<Boolean> callback) {
        if (!isSupportedProfileField(field)) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Profile field is unsupported or missing"));
            return;
        }
        enqueue(() -> {
            if (!ProfileDocumentStore.clearGlobalField(appContext, field))
                throw new PersistenceFailureException("Typed Global Safe Default marker was not committed");
            if (!ProfileStore.clearGlobalField(appContext, field))
                throw new PersistenceFailureException("Safe Default is authoritative, but Legacy cleanup is incomplete");
            return Boolean.TRUE;
        }, callback);
    }

    /** Reads the expanded Global profile document on the repository worker. */
    public void loadGlobalProfileDocument(Callback<ProfileDocument> callback) {
        enqueue(() -> {
            ProfileSettings legacy = ProfileStore.readGlobalStrict(appContext);
            ProfileDocument typed = ProfileDocumentStore.readGlobalStrict(appContext);
            ProfileDocument merged = ProfileRuntimeProvider.mergeLegacyFields(typed, legacy);
            return ProfileLegacyEnvironmentBridge.mergeGlobal(appContext, merged);
        }, callback);
    }

    /** Reads one Clone's expanded profile document without consulting another Clone. */
    public void loadCloneProfileDocument(String packageName, int userId,
                                         Callback<ProfileDocument> callback) {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0) {
            deliver(callback, Result.<ProfileDocument>failure(
                    Failure.INVALID_INPUT, "Clone identity is invalid"));
            return;
        }
        enqueue(() -> {
            synchronized (CloneStore.class) {
                CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId);
            ProfileSettings legacy = ProfileStore.readCloneOverrideStrict(appContext, packageName, userId);
            ProfileDocument typed = ProfileDocumentStore.readCloneStrict(appContext, packageName, userId);
            ProfileDocument merged = ProfileRuntimeProvider.mergeLegacyFields(typed, legacy);
            return ProfileLegacyEnvironmentBridge.mergeClone(appContext, packageName, userId, merged);
            }
        }, callback);
    }

    /** Reads only current-revision runtime readback metadata for one Clone. */
    public void loadCloneRuntimeStatus(String packageName, int userId,
                                       Callback<ProfileRuntimeStatusStore.Snapshot> callback) {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0) {
            deliver(callback, Result.<ProfileRuntimeStatusStore.Snapshot>failure(
                    Failure.INVALID_INPUT, "Clone identity is invalid"));
            return;
        }
        enqueue(() -> {
            synchronized (CloneStore.class) {
                CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId);
                return ProfileRuntimeStatusStore.read(appContext, packageName, userId);
            }
        }, callback);
    }

    /** Replaces editable Global fields only; storage I/O remains off the UI thread. */
    public void saveGlobalProfileDocument(ProfileDocument document, Callback<Boolean> callback) {
        if (!isValidDocument(document)) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Global profile document is invalid"));
            return;
        }
        ProfileDocument snapshot = document.copy();
        enqueue(() -> {
            ProfileDocumentStore.readGlobalStrict(appContext);
            if (!ProfileDocumentStore.saveGlobalDocument(appContext, snapshot))
                throw new PersistenceFailureException("Global profile document was not committed");
            return Boolean.TRUE;
        }, callback);
    }

    /** Replaces only the requested Clone document; CloneStore and session records are untouched. */
    public void saveCloneProfileDocument(String packageName, int userId, ProfileDocument document,
                                         Callback<Boolean> callback) {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0
                || !isValidDocument(document)) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Clone profile document is invalid"));
            return;
        }
        ProfileDocument snapshot = document.copy();
        enqueue(() -> {
            synchronized (CloneStore.class) {
                CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId);
            ProfileDocumentStore.readCloneStrict(appContext, packageName, userId);
            if (!ProfileDocumentStore.saveCloneDocument(appContext, packageName, userId, snapshot))
                throw new PersistenceFailureException("Clone profile document was not committed");
            return Boolean.TRUE;
            }
        }, callback);
    }

    public void saveGlobalProfileField(String field, Object value, Callback<Boolean> callback) {
        if (!isValidDocumentField(field, value)) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Global profile field is invalid"));
            return;
        }
        enqueue(() -> {
            if (!ProfileDocumentStore.saveGlobalField(appContext, field, value))
                throw new PersistenceFailureException("Global profile field was not committed");
            return Boolean.TRUE;
        }, callback);
    }

    public void saveCloneProfileField(String packageName, int userId, String field, Object value,
                                      Callback<Boolean> callback) {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0
                || !isValidDocumentField(field, value)) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Clone profile field is invalid"));
            return;
        }
        enqueue(() -> {
            synchronized (CloneStore.class) {
                CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId);
            if (!ProfileDocumentStore.saveCloneField(appContext, packageName, userId, field, value))
                throw new PersistenceFailureException("Clone profile field was not committed");
            return Boolean.TRUE;
            }
        }, callback);
    }

    /** Atomically persists a complete Global location/profile tuple in one document revision. */
    public void saveGlobalProfileFields(Map<String, ?> fields, Callback<Boolean> callback) {
        if (!isValidDocumentFieldMap(fields)) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Global profile field set is invalid"));
            return;
        }
        Map<String, Object> snapshot = new java.util.LinkedHashMap<String, Object>();
        for (Map.Entry<String, ?> entry : fields.entrySet()) snapshot.put(entry.getKey(), entry.getValue());
        enqueue(() -> {
            if (!ProfileDocumentStore.saveGlobalFields(appContext, snapshot))
                throw new PersistenceFailureException("Global profile field set was not committed");
            if (containsLegacyRuntimeFields(snapshot)) {
                try {
                    ProfileSettings legacy = ProfileStore.readGlobalStrict(appContext);
                    mergeLegacyRuntimeFields(legacy, snapshot);
                    if (!ProfileStore.saveGlobal(appContext, legacy))
                        throw new IllegalStateException("Legacy Global mirror commit returned false");
                } catch (Exception mirrorFailure) {
                    throw new PersistenceFailureException(
                            "Typed Global profile was saved, but its legacy runtime mirror failed: "
                                    + safeMessage(mirrorFailure));
                }
            }
            return Boolean.TRUE;
        }, callback);
    }

    /** Atomically persists a complete location/profile tuple for one exact Clone identity. */
    public void saveCloneProfileFields(String packageName, int userId, Map<String, ?> fields,
                                       Callback<Boolean> callback) {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0
                || !isValidDocumentFieldMap(fields)) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Clone profile field set is invalid"));
            return;
        }
        Map<String, Object> snapshot = new java.util.LinkedHashMap<String, Object>();
        for (Map.Entry<String, ?> entry : fields.entrySet()) snapshot.put(entry.getKey(), entry.getValue());
        enqueue(() -> {
            synchronized (CloneStore.class) {
                CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId);
            if (!ProfileDocumentStore.saveCloneFields(appContext, packageName, userId, snapshot))
                throw new PersistenceFailureException("Clone profile field set was not committed");
            if (containsLegacyRuntimeFields(snapshot)) {
                try {
                    ProfileSettings legacy = ProfileStore.readCloneOverrideStrict(appContext, packageName, userId);
                    mergeLegacyRuntimeFields(legacy, snapshot);
                    if (!ProfileStore.saveCloneOverride(appContext, packageName, userId, legacy))
                        throw new IllegalStateException("Legacy Clone mirror commit returned false");
                } catch (Exception mirrorFailure) {
                    throw new PersistenceFailureException(
                            "Typed Clone profile was saved, but its legacy runtime mirror failed: "
                                    + safeMessage(mirrorFailure));
                }
            }
            return Boolean.TRUE;
            }
        }, callback);
    }

    private static boolean containsLegacyRuntimeFields(Map<String, ?> fields) {
        return fields.containsKey("localeTag") || fields.containsKey("timeZoneId")
                || fields.containsKey("locationEnabled") || fields.containsKey("latitude")
                || fields.containsKey("longitude");
    }

    private static void mergeLegacyRuntimeFields(ProfileSettings target, Map<String, ?> fields) {
        if (fields.containsKey("localeTag")) target.localeTag = (String) fields.get("localeTag");
        if (fields.containsKey("timeZoneId")) target.timeZoneId = (String) fields.get("timeZoneId");
        if (fields.containsKey("locationEnabled")) target.locationEnabled = (Boolean) fields.get("locationEnabled");
        if (fields.containsKey("latitude")) target.latitude = (Double) fields.get("latitude");
        if (fields.containsKey("longitude")) target.longitude = (Double) fields.get("longitude");
    }

    private static boolean isValidDocumentFieldMap(Map<String, ?> fields) {
        if (fields == null || fields.isEmpty()) return false;
        boolean latitude = fields.containsKey("latitude");
        boolean longitude = fields.containsKey("longitude");
        if (latitude != longitude) return false;
        if (Boolean.TRUE.equals(fields.get("locationEnabled")) && (!latitude || !longitude)) return false;
        for (Map.Entry<String, ?> entry : fields.entrySet()) {
            if (!isValidDocumentField(entry.getKey(), entry.getValue())) return false;
        }
        return true;
    }

    public void clearGlobalProfileDocumentField(String field, Callback<Boolean> callback) {
        ProfileFieldRegistry.Field registered = ProfileFieldRegistry.get(field);
        if (registered == null || !registered.canBeStoredAsProfileInput()) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Global profile field is unsupported"));
            return;
        }
        enqueue(() -> {
            if (!ProfileDocumentStore.clearGlobalField(appContext, field))
                throw new PersistenceFailureException("Global profile field reset was not committed");
            if (isLegacyRuntimeProfileField(field) && !ProfileStore.clearGlobalField(appContext, field))
                throw new PersistenceFailureException(
                        "Typed Global Safe Default is saved, but legacy value cleanup failed");
            return Boolean.TRUE;
        }, callback);
    }

    public void clearCloneProfileDocumentField(String packageName, int userId, String field,
                                               Callback<Boolean> callback) {
        ProfileFieldRegistry.Field registered = ProfileFieldRegistry.get(field);
        if (packageName == null || packageName.trim().isEmpty() || userId < 0
                || registered == null || !registered.canBeStoredAsProfileInput()) {
            deliver(callback, Result.<Boolean>failure(Failure.INVALID_INPUT, "Clone profile field is unsupported"));
            return;
        }
        enqueue(() -> {
            synchronized (CloneStore.class) {
                CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId);
            if (!ProfileDocumentStore.clearCloneField(appContext, packageName, userId, field))
                throw new PersistenceFailureException("Clone profile field reset was not committed");
            if (isLegacyRuntimeProfileField(field)
                    && !ProfileStore.clearCloneOverrideField(appContext, packageName, userId, field))
                throw new PersistenceFailureException(
                        "Typed Clone inheritance is saved, but legacy override cleanup failed");
            return Boolean.TRUE;
            }
        }, callback);
    }

    /** Selects the registry Safe Default for one Clone field without touching other profile data. */
    public void setCloneProfileFieldSafeDefault(String packageName, int userId, String field,
                                                Callback<Boolean> callback) {
        ProfileFieldRegistry.Field registered = ProfileFieldRegistry.get(field);
        if (packageName == null || packageName.trim().isEmpty() || userId < 0
                || registered == null || !registered.canBeStoredAsProfileInput()
                || registered.safeDefault == null) {
            deliver(callback, Result.<Boolean>failure(
                    Failure.INVALID_INPUT, "Clone Safe Default request is invalid"));
            return;
        }
        enqueue(() -> {
            synchronized (CloneStore.class) {
                CloneStore.requireActiveCloneForProfileWrite(appContext, packageName, userId);
            ProfileDocument document = ProfileDocumentStore.readCloneStrict(appContext, packageName, userId);
            document.markSafeDefault(field);
            if (!ProfileDocumentStore.saveCloneDocument(appContext, packageName, userId, document))
                throw new PersistenceFailureException("Clone Safe Default state was not committed");
            if (isLegacyRuntimeProfileField(field)
                    && !ProfileStore.clearCloneOverrideField(appContext, packageName, userId, field)) {
                throw new PersistenceFailureException(
                        "Typed Clone Safe Default is saved, but legacy override cleanup failed");
            }
            return Boolean.TRUE;
            }
        }, callback);
    }

    private static boolean isLegacyRuntimeProfileField(String field) {
        return "localeTag".equals(field) || "timeZoneId".equals(field)
                || "locationEnabled".equals(field) || "latitude".equals(field)
                || "longitude".equals(field);
    }

    private static boolean isValidDocument(ProfileDocument document) {
        if (document == null) return false;
        for (java.util.Map.Entry<String, Object> entry : document.values().entrySet()) {
            if (!isValidDocumentField(entry.getKey(), entry.getValue())) return false;
        }
        return true;
    }

    private static boolean isValidDocumentField(String key, Object value) {
        ProfileFieldRegistry.Field field = ProfileFieldRegistry.get(key);
        return field != null && field.canBeStoredAsProfileInput()
                && ProfileFieldRegistry.isValidValue(field, value);
    }

    public void migrateLegacyLocationProfiles(Callback<Boolean> callback) {
        enqueue(() -> {
            if (!ProfileStore.migrateLegacyLocationSettings(appContext))
                throw new PersistenceFailureException("Legacy profile import was not completed");
            return Boolean.TRUE;
        }, callback);
    }

    private <T> void enqueue(Operation<T> operation, Callback<T> callback) {
        if (callback == null) return;
        if (closed) {
            deliver(callback, Result.<T>failure(Failure.EXECUTOR_CLOSED, "Repository is closed"));
            return;
        }
        try {
            worker.execute(() -> {
                Result<T> result;
                try {
                    result = Result.success(operation.run());
                } catch (Exception error) {
                    result = Result.failure(classify(error), safeMessage(error));
                }
                deliver(callback, result);
            });
        } catch (RejectedExecutionException rejected) {
            deliver(callback, Result.<T>failure(
                    closed ? Failure.EXECUTOR_CLOSED : Failure.INTERNAL_ERROR,
                    "Persistence task was rejected"));
        }
    }

    private <T> void deliver(Callback<T> callback, Result<T> result) {
        if (callback == null) return;
        try {
            callbackExecutor.execute(() -> callback.onComplete(result));
        } catch (RuntimeException ignored) {
            // A shutting-down callback executor must not cause a false persistence result.
        }
    }

    static Failure classify(Throwable error) {
        if (error instanceof EngineStateUnconfirmedException) return Failure.ENGINE_STATE_UNCONFIRMED;
        if (error instanceof PersistenceFailureException
                || error instanceof CloneStore.PersistenceException) return Failure.PERSISTENCE_FAILURE;
        if (error instanceof IllegalArgumentException) return Failure.INVALID_INPUT;
        if (error instanceof IllegalStateException
                || error instanceof org.json.JSONException) return Failure.CORRUPT_DATA;
        return Failure.INTERNAL_ERROR;
    }

    private static String safeMessage(Throwable error) {
        String message = error == null ? null : error.getMessage();
        return message == null || message.trim().isEmpty()
                ? "Persistence operation failed" : message;
    }

    private static boolean isSupportedProfileField(String field) {
        return "localeTag".equals(field) || "timeZoneId".equals(field)
                || "locationEnabled".equals(field) || "latitude".equals(field)
                || "longitude".equals(field);
    }

    private static void validateEntries(List<CloneStore.CloneEntry> entries) {
        Set<String> identities = new HashSet<String>();
        for (CloneStore.CloneEntry entry : entries) {
            validateEntry(entry);
            if (!identities.add(entry.packageName + "\\u0000" + entry.userId))
                throw new IllegalArgumentException("Duplicate clone identity");
        }
    }

    private static void validateEntry(CloneStore.CloneEntry entry) {
        if (entry == null || entry.packageName == null || entry.packageName.trim().isEmpty()
                || entry.userId < 0 || entry.deniedPermissions == null)
            throw new IllegalArgumentException("Clone entry is invalid");
        if (!"host".equals(entry.engineAbi) && !"armeabi-v7a".equals(entry.engineAbi)
                && !"arm64-v8a".equals(entry.engineAbi))
            throw new IllegalArgumentException("Clone Engine ABI assignment is invalid");
        if (entry.mockGpsEnabled && (Double.isNaN(entry.latitude) || Double.isInfinite(entry.latitude)
                || Double.isNaN(entry.longitude) || Double.isInfinite(entry.longitude)
                || entry.latitude < -90.0d || entry.latitude > 90.0d
                || entry.longitude < -180.0d || entry.longitude > 180.0d))
            throw new IllegalArgumentException("Enabled clone location is invalid");
        for (String permission : entry.deniedPermissions) {
            if (permission == null || permission.trim().isEmpty())
                throw new IllegalArgumentException("Denied permission is invalid");
        }
    }

    private static CloneStore.GlobalEnvConfig copyGlobalEnvironment(CloneStore.GlobalEnvConfig source) {
        CloneStore.GlobalEnvConfig copy = new CloneStore.GlobalEnvConfig();
        copy.enabled = source.enabled;
        copy.brand = source.brand;
        copy.manufacturer = source.manufacturer;
        copy.model = source.model;
        copy.device = source.device;
        copy.countryIso = source.countryIso;
        copy.simOperator = source.simOperator;
        copy.simOperatorName = source.simOperatorName;
        return copy;
    }

    private static List<CloneStore.CloneEntry> copyEntries(List<CloneStore.CloneEntry> entries) {
        List<CloneStore.CloneEntry> copy = new ArrayList<CloneStore.CloneEntry>(entries.size());
        for (CloneStore.CloneEntry entry : entries) copy.add(copyEntry(entry));
        return copy;
    }

    private static CloneStore.CloneEntry copyEntry(CloneStore.CloneEntry source) {
        if (source == null) throw new IllegalArgumentException("Clone entry is null");
        CloneStore.CloneEntry copy = new CloneStore.CloneEntry();
        copy.packageName = source.packageName;
        copy.userId = source.userId;
        copy.engineAbi = source.engineAbi == null ? "host" : source.engineAbi;
        copy.displayName = source.displayName;
        copy.mockGpsEnabled = source.mockGpsEnabled;
        copy.latitude = source.latitude;
        copy.longitude = source.longitude;
        copy.locationLabel = source.locationLabel;
        copy.customDeviceEnabled = source.customDeviceEnabled;
        copy.deviceBrand = source.deviceBrand;
        copy.deviceModel = source.deviceModel;
        copy.deniedPermissions = source.deniedPermissions == null
                ? null : new HashSet<String>(source.deniedPermissions);
        return copy;
    }

    @Override
    public void close() {
        synchronized (AsyncCloneRepository.class) {
            if (!closed) {
                closed = true;
                worker.shutdown();
                if (instance == this) instance = null;
            }
        }
    }

    private static final class EngineStateUnconfirmedException extends Exception {
        EngineStateUnconfirmedException(String message) { super(message); }
    }

    private static final class PersistenceFailureException extends Exception {
        PersistenceFailureException(String message) { super(message); }
    }
}
