package com.veyravault.space.core;

import android.content.Context;
import android.content.SharedPreferences;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

public class CloneStore {
    private static final String PREF = "veyravault_clones_v2";
    private static final String KEY_CLONES = "clones_json";
    private static final String KEY_COLLAPSED = "collapsed_spaces";
    private static final String KEY_MASTER_GPS = "master_mock_gps";
    private static final String KEY_GLOBAL_DEV = "global_device_json";
    private static final String KEY_ACTIVE_LAUNCH = "active_launch_json";
    private static final String KEY_PENDING_RESERVATIONS = "pending_clone_reservations_json";
    private static final String KEY_RETIRED_IDENTITIES = "retired_clone_identities_json";
    private static final int RESERVATION_SCHEMA_VERSION = 1;
    private static final int RETIRED_IDENTITIES_SCHEMA_VERSION = 1;
    private static final String KEY_CLEANUP_JOURNAL = "clone_cleanup_journal_v1";
    private static final int CLEANUP_JOURNAL_SCHEMA_VERSION = 1;

    public enum CleanupStage {
        REQUESTED,
        ENGINE_ABSENCE_CONFIRMED,
        TYPED_PROFILE_REMOVED,
        LEGACY_PROFILE_REMOVED,
        RUNTIME_STATUS_REMOVED,
        REGISTRY_RETIRED,
        COMPLETE
    }

    /** Non-sensitive durable progress for one exact Clone cleanup operation. */
    public static final class CleanupJournalEntry {
        private final String operationId;
        private final String packageName;
        private final int userId;
        private final CleanupStage stage;
        private final long updatedAt;
        private final String errorCode;

        private CleanupJournalEntry(String operationId, String packageName, int userId,
                                    CleanupStage stage, long updatedAt, String errorCode) {
            this.operationId = operationId;
            this.packageName = packageName;
            this.userId = userId;
            this.stage = stage;
            this.updatedAt = updatedAt;
            this.errorCode = errorCode;
        }

        public String getOperationId() { return operationId; }
        public String getPackageName() { return packageName; }
        public int getUserId() { return userId; }
        public CleanupStage getStage() { return stage; }
        public long getUpdatedAt() { return updatedAt; }
        public String getErrorCode() { return errorCode; }
    }

    /** Checked signal that SharedPreferences declined a durable commit. */
    static final class PersistenceException extends Exception {
        PersistenceException(String message) { super(message); }
    }

    /** Immutable handle for a durable package/user creation reservation. */
    public static final class CloneReservation {
        private final String token;
        private final String packageName;
        private final int userId;
        private final String engineAbi;

        private CloneReservation(String token, String packageName, int userId, String engineAbi) {
            this.token = token;
            this.packageName = packageName;
            this.userId = userId;
            this.engineAbi = canonicalEngineAbi(engineAbi);
        }

        public String getToken() { return token; }
        public String getPackageName() { return packageName; }
        public int getUserId() { return userId; }
        public String getEngineAbi() { return engineAbi; }
    }

    public static class CloneEntry {
        public String packageName;
        public int userId; // Space N -> userId = N - 1
        /** "host" for the primary Engine, or an exact alternate Engine ABI. */
        public String engineAbi = "host";
        public String displayName;
        public boolean mockGpsEnabled;
        public double latitude;
        public double longitude;
        public String locationLabel = "";
        public boolean customDeviceEnabled;
        public String deviceBrand = "";
        public String deviceModel = "";
        public Set<String> deniedPermissions = new HashSet<String>();

        public int getSpaceNumber() {
            return userId + 1;
        }
    }

    public static class GlobalEnvConfig {
        public boolean enabled = true;
        public String brand = "samsung";
        public String manufacturer = "samsung";
        public String model = "SM-S928B"; // Saved profile metadata; not applied by the pinned engine.
        public String device = "e3q";
        public String countryIso = "us";
        public String simOperator = "310260";
        public String simOperatorName = "T-Mobile";
    }


    private static String canonicalEngineAbi(String value) {
        if (value == null || value.trim().isEmpty() || "host".equals(value)) return "host";
        if ("armeabi-v7a".equals(value) || "arm64-v8a".equals(value)) return value;
        throw new IllegalArgumentException("Clone Engine ABI assignment is invalid");
    }

    /** Exports a pending, exact reservation snapshot before the Clone row is committed. */
    static synchronized RuntimeCloneSnapshot exportRuntimeCloneSnapshotForReservation(
            Context context, CloneEntry supplied, CloneReservation reservation) throws Exception {
        requirePendingReservationForEngineOperation(context, reservation);
        if (supplied == null || !supplied.packageName.equals(reservation.packageName)
                || supplied.userId != reservation.userId
                || !canonicalEngineAbi(supplied.engineAbi).equals(reservation.engineAbi)
                || supplied.deniedPermissions == null) {
            throw new IllegalArgumentException("Clone snapshot does not match the pending reservation and Engine route");
        }
        if (supplied.mockGpsEnabled && (Double.isNaN(supplied.latitude)
                || Double.isInfinite(supplied.latitude) || Double.isNaN(supplied.longitude)
                || Double.isInfinite(supplied.longitude) || supplied.latitude < -90.0d
                || supplied.latitude > 90.0d || supplied.longitude < -180.0d
                || supplied.longitude > 180.0d)) {
            throw new IllegalArgumentException("Enabled Clone location is invalid");
        }
        readGlobalEnvStrict(context);
        boolean masterGps = readMasterMockGpsEnabledStrict(context);
        Map<String, ?> values = prefs(context).getAll();
        String globalJson = null;
        if (values.containsKey(KEY_GLOBAL_DEV)) {
            Object raw = values.get(KEY_GLOBAL_DEV);
            if (!(raw instanceof String)) throw new IllegalStateException("Global device profile is not a String");
            globalJson = (String) raw;
        }
        CloneEntry copy = new CloneEntry();
        copy.packageName = supplied.packageName;
        copy.userId = supplied.userId;
        copy.engineAbi = canonicalEngineAbi(supplied.engineAbi);
        copy.displayName = supplied.displayName;
        copy.mockGpsEnabled = supplied.mockGpsEnabled;
        copy.latitude = supplied.latitude;
        copy.longitude = supplied.longitude;
        copy.locationLabel = supplied.locationLabel;
        copy.customDeviceEnabled = supplied.customDeviceEnabled;
        copy.deviceBrand = supplied.deviceBrand;
        copy.deviceModel = supplied.deviceModel;
        copy.deniedPermissions.addAll(supplied.deniedPermissions);
        return new RuntimeCloneSnapshot(copy, globalJson, masterGps);
    }

    /**
     * Imports one exact, authenticated main-app Clone into the companion runtime's
     * local metadata. It never imports reservations, retirement journals, or other
     * Clone identities. The helper has its own Engine and only needs the selected
     * row plus Global profile inputs to resolve this Clone's hooks/providers.
     */
    public static synchronized boolean synchronizeRuntimeClone(
            Context context, CloneEntry supplied, String globalDeviceJson,
            boolean masterMockGpsEnabled) {
        if (context == null || !"com.veyravault.space.runtime32".equals(context.getPackageName())
                || !ProcessUtils.isMainProcess(context)
                || supplied == null || supplied.packageName == null
                || supplied.packageName.trim().isEmpty() || supplied.userId < 0
                || supplied.deniedPermissions == null) return false;
        try {
            if (supplied.mockGpsEnabled && (Double.isNaN(supplied.latitude)
                    || Double.isInfinite(supplied.latitude)
                    || Double.isNaN(supplied.longitude) || Double.isInfinite(supplied.longitude)
                    || supplied.latitude < -90.0d || supplied.latitude > 90.0d
                    || supplied.longitude < -180.0d || supplied.longitude > 180.0d)) return false;

            if (globalDeviceJson != null && !globalDeviceJson.trim().isEmpty()) {
                JSONObject global = new JSONObject(globalDeviceJson);
                readOptionalBoolean(global, "enabled", true);
                readOptionalString(global, "brand", null);
                readOptionalString(global, "manufacturer", null);
                readOptionalString(global, "model", null);
                readOptionalString(global, "device", null);
                readOptionalString(global, "countryIso", null);
                readOptionalString(global, "simOperator", null);
                readOptionalString(global, "simOperatorName", null);
            }

            List<CloneEntry> current = readAllStrict(context);
            List<CloneReservation> reservations = readPendingReservationsStrict(context);
            Set<String> retired = readRetiredIdentitiesStrict(context);
            Map<String, CleanupJournalEntry> journal = readCleanupJournalStrict(context);
            String identity = identityKey(supplied.packageName, supplied.userId);
            if (retired.contains(identity) || journal.containsKey(identity)
                    || containsReservation(reservations, supplied.packageName, supplied.userId)) {
                return false;
            }

            CloneEntry local = new CloneEntry();
            local.packageName = supplied.packageName;
            local.userId = supplied.userId;
            local.engineAbi = "host";
            local.displayName = supplied.displayName == null ? supplied.packageName : supplied.displayName;
            local.mockGpsEnabled = supplied.mockGpsEnabled;
            local.latitude = supplied.latitude;
            local.longitude = supplied.longitude;
            local.locationLabel = supplied.locationLabel == null ? "" : supplied.locationLabel;
            local.customDeviceEnabled = supplied.customDeviceEnabled;
            local.deviceBrand = supplied.deviceBrand == null ? "" : supplied.deviceBrand;
            local.deviceModel = supplied.deviceModel == null ? "" : supplied.deviceModel;
            local.deniedPermissions.addAll(supplied.deniedPermissions);

            boolean found = false;
            for (int i = 0; i < current.size(); i++) {
                CloneEntry old = current.get(i);
                if (old.packageName.equals(local.packageName) && old.userId == local.userId) {
                    current.set(i, local);
                    found = true;
                    break;
                }
            }
            if (!found) current.add(local);

            SharedPreferences.Editor editor = prefs(context).edit()
                    .putString(KEY_CLONES, serializeEntries(current))
                    .putBoolean(KEY_MASTER_GPS, masterMockGpsEnabled);
            if (globalDeviceJson == null || globalDeviceJson.trim().isEmpty()) {
                editor.remove(KEY_GLOBAL_DEV);
            } else {
                editor.putString(KEY_GLOBAL_DEV, globalDeviceJson);
            }
            return editor.commit();
        } catch (Exception invalidSnapshot) {
            return false;
        }
    }

    private static String identityKey(String packageName, int userId) {
        return packageName + "\\u0000" + userId;
    }

    private static List<CloneReservation> readReservationsStrict(Context c) throws Exception {
        if (c == null) throw new IllegalArgumentException("Context is required");
        Map<String, ?> values = prefs(c).getAll();
        if (!values.containsKey(KEY_PENDING_RESERVATIONS)) return new ArrayList<CloneReservation>();
        Object raw = values.get(KEY_PENDING_RESERVATIONS);
        if (!(raw instanceof String)) throw new IllegalStateException("Reservation journal is not a String");
        JSONObject root = new JSONObject((String) raw);
        Object version = root.opt("schemaVersion");
        if (!(version instanceof Number)
                || ((Number) version).intValue() != RESERVATION_SCHEMA_VERSION
                || ((Number) version).doubleValue() != RESERVATION_SCHEMA_VERSION) {
            throw new IllegalStateException("Reservation journal schema is unsupported");
        }
        Object rawItems = root.opt("reservations");
        if (!(rawItems instanceof JSONArray)) throw new IllegalStateException("Reservation journal entries are invalid");
        JSONArray array = (JSONArray) rawItems;
        List<CloneReservation> result = new ArrayList<CloneReservation>();
        Set<String> tokens = new HashSet<String>();
        Set<String> identities = new HashSet<String>();
        for (int i = 0; i < array.length(); i++) {
            JSONObject item = array.optJSONObject(i);
            if (item == null) throw new IllegalStateException("Reservation entry is not an object");
            Object rawToken = item.opt("token");
            Object rawPackage = item.opt("pkg");
            Object rawUserId = item.opt("uid");
            if (!(rawToken instanceof String) || ((String) rawToken).trim().isEmpty()
                    || !(rawPackage instanceof String) || ((String) rawPackage).trim().isEmpty()
                    || !(rawUserId instanceof Number) || ((Number) rawUserId).intValue() < 0
                    || ((Number) rawUserId).doubleValue() != ((Number) rawUserId).intValue()) {
                throw new IllegalStateException("Reservation entry identity or token is invalid");
            }
            String token = (String) rawToken;
            String packageName = (String) rawPackage;
            int userId = ((Number) rawUserId).intValue();
            Object rawEngineAbi = item.opt("engineAbi");
            if (rawEngineAbi != null && !(rawEngineAbi instanceof String)) {
                throw new IllegalStateException("Reservation Engine ABI is invalid");
            }
            String engineAbi;
            try {
                // Older pending reservations predate multi-runtime routing and belong to the host Engine.
                engineAbi = canonicalEngineAbi(rawEngineAbi instanceof String
                        ? (String) rawEngineAbi : "host");
            } catch (IllegalArgumentException invalidAbi) {
                throw new IllegalStateException("Reservation Engine ABI is unsupported", invalidAbi);
            }
            if (!tokens.add(token) || !identities.add(identityKey(packageName, userId))) {
                throw new IllegalStateException("Reservation journal contains duplicate token or identity");
            }
            result.add(new CloneReservation(token, packageName, userId, engineAbi));
        }
        return result;
    }

    private static Set<String> readRetiredIdentitiesStrict(Context c) throws Exception {
        if (c == null) throw new IllegalArgumentException("Context is required");
        Map<String, ?> values = prefs(c).getAll();
        if (!values.containsKey(KEY_RETIRED_IDENTITIES)) return new HashSet<String>();
        Object raw = values.get(KEY_RETIRED_IDENTITIES);
        if (!(raw instanceof String)) throw new IllegalStateException("Retired identity journal is not a String");
        JSONObject root = new JSONObject((String) raw);
        Object version = root.opt("schemaVersion");
        if (!(version instanceof Number)
                || ((Number) version).intValue() != RETIRED_IDENTITIES_SCHEMA_VERSION
                || ((Number) version).doubleValue() != RETIRED_IDENTITIES_SCHEMA_VERSION)
            throw new IllegalStateException("Retired identity journal schema is unsupported");
        Object rawItems = root.opt("identities");
        if (!(rawItems instanceof JSONArray)) throw new IllegalStateException("Retired identity entries are invalid");
        JSONArray array = (JSONArray) rawItems;
        Set<String> result = new HashSet<String>();
        for (int i = 0; i < array.length(); i++) {
            JSONObject item = array.optJSONObject(i);
            if (item == null) throw new IllegalStateException("Retired identity entry is not an object");
            Object pkg = item.opt("pkg");
            Object uid = item.opt("uid");
            if (!(pkg instanceof String) || ((String) pkg).trim().isEmpty()
                    || !(uid instanceof Number) || ((Number) uid).intValue() < 0
                    || ((Number) uid).doubleValue() != ((Number) uid).intValue())
                throw new IllegalStateException("Retired identity entry is invalid");
            if (!result.add(identityKey((String) pkg, ((Number) uid).intValue())))
                throw new IllegalStateException("Retired identity journal contains a duplicate");
        }
        return result;
    }

    private static String serializeRetiredIdentities(Set<String> identities) throws Exception {
        JSONObject root = new JSONObject();
        root.put("schemaVersion", RETIRED_IDENTITIES_SCHEMA_VERSION);
        JSONArray array = new JSONArray();
        for (String identity : identities) {
            // Decode the internal composite key back into typed package/user fields.
            int separator = identity.lastIndexOf("\\u0000");
            if (separator <= 0) throw new IllegalStateException("Retired identity key is malformed");
            String pkg = identity.substring(0, separator);
            int userId;
            try { userId = Integer.parseInt(identity.substring(separator + 6)); }
            catch (NumberFormatException invalid) { throw new IllegalStateException("Retired identity user ID is malformed"); }
            if (userId < 0 || pkg.trim().isEmpty()) throw new IllegalStateException("Retired identity is invalid");
            JSONObject item = new JSONObject();
            item.put("pkg", pkg);
            item.put("uid", userId);
            array.put(item);
        }
        root.put("identities", array);
        return root.toString();
    }

    private static boolean isRetired(Set<String> identities, String packageName, int userId) {
        return identities.contains(identityKey(packageName, userId));
    }

    private static String serializeReservations(List<CloneReservation> reservations) throws Exception {
        JSONObject root = new JSONObject();
        root.put("schemaVersion", RESERVATION_SCHEMA_VERSION);
        JSONArray array = new JSONArray();
        for (CloneReservation reservation : reservations) {
            JSONObject item = new JSONObject();
            item.put("token", reservation.token);
            item.put("pkg", reservation.packageName);
            item.put("uid", reservation.userId);
            item.put("engineAbi", canonicalEngineAbi(reservation.engineAbi));
            array.put(item);
        }
        root.put("reservations", array);
        return root.toString();
    }

    private static String serializeEntries(List<CloneEntry> list) throws Exception {
        JSONArray arr = new JSONArray();
        Set<String> identities = new HashSet<String>();
        for (CloneEntry e : list) {
            if (e == null || e.packageName == null || e.packageName.trim().isEmpty()
                    || e.userId < 0 || e.deniedPermissions == null) {
                throw new IllegalArgumentException("Clone entry is invalid");
            }
            if (e.mockGpsEnabled && (Double.isNaN(e.latitude) || Double.isInfinite(e.latitude)
                    || Double.isNaN(e.longitude) || Double.isInfinite(e.longitude)
                    || e.latitude < -90.0d || e.latitude > 90.0d
                    || e.longitude < -180.0d || e.longitude > 180.0d)) {
                throw new IllegalArgumentException("Enabled clone location is invalid");
            }
            if (!identities.add(identityKey(e.packageName, e.userId))) {
                throw new IllegalArgumentException("Duplicate clone identity");
            }
            JSONObject o = new JSONObject();
            o.put("pkg", e.packageName);
            o.put("uid", e.userId);
            o.put("engineAbi", canonicalEngineAbi(e.engineAbi));
            o.put("name", e.displayName == null ? e.packageName : e.displayName);
            o.put("gpsOn", e.mockGpsEnabled);
            o.put("lat", e.latitude);
            o.put("lng", e.longitude);
            o.put("locLabel", e.locationLabel == null ? "" : e.locationLabel);
            o.put("devOn", e.customDeviceEnabled);
            o.put("devBrand", e.deviceBrand == null ? "" : e.deviceBrand);
            o.put("devModel", e.deviceModel == null ? "" : e.deviceModel);
            JSONArray permissions = new JSONArray();
            for (String permission : e.deniedPermissions) {
                if (permission == null || permission.trim().isEmpty())
                    throw new IllegalArgumentException("Denied permission is invalid");
                permissions.put(permission);
            }
            o.put("denied", permissions);
            arr.put(o);
        }
        return arr.toString();
    }

    private static boolean containsReservation(List<CloneReservation> reservations,
                                               String packageName, int userId) {
        String identity = identityKey(packageName, userId);
        for (CloneReservation reservation : reservations) {
            if (identity.equals(identityKey(reservation.packageName, reservation.userId))) return true;
        }
        return false;
    }

    static synchronized CloneReservation reserveNextUserId(Context c, String packageName) throws Exception {
        return reserveNextUserId(c, packageName, "host");
    }

    /** Durably binds the exact pending ID to the Engine ABI selected before install begins. */
    static synchronized CloneReservation reserveNextUserId(
            Context c, String packageName, String engineAbi) throws Exception {
        requireDefaultHostProcess(c);
        if (packageName == null || packageName.trim().isEmpty())
            throw new IllegalArgumentException("Package name is required");
        String selectedEngineAbi = canonicalEngineAbi(engineAbi);
        List<CloneEntry> clones = readAllStrict(c);
        List<CloneReservation> reservations = readReservationsStrict(c);
        Set<String> retired = readRetiredIdentitiesStrict(c);
        for (CloneEntry clone : clones) {
            if (containsReservation(reservations, clone.packageName, clone.userId))
                throw new IllegalStateException("Reservation journal conflicts with the clone registry");
        }
        Set<Integer> used = new HashSet<Integer>();
        for (CloneEntry entry : clones) if (packageName.equals(entry.packageName)) used.add(entry.userId);
        for (CloneReservation reservation : reservations)
            if (packageName.equals(reservation.packageName)) used.add(reservation.userId);
        for (String retiredIdentity : retired) {
            String prefix = packageName + "\\u0000";
            if (retiredIdentity.startsWith(prefix)) {
                try { used.add(Integer.parseInt(retiredIdentity.substring(prefix.length()))); }
                catch (NumberFormatException invalid) { throw new IllegalStateException("Retired identity is malformed"); }
            }
        }
        int candidate = 0;
        while (used.contains(candidate)) {
            if (candidate == Integer.MAX_VALUE) throw new IllegalStateException("No virtual user ID is available");
            candidate++;
        }
        CloneReservation reservation = new CloneReservation(
                UUID.randomUUID().toString(), packageName, candidate, selectedEngineAbi);
        reservations.add(reservation);
        if (!prefs(c).edit().putString(KEY_PENDING_RESERVATIONS, serializeReservations(reservations)).commit())
            throw new PersistenceException("Reservation journal commit failed");
        return reservation;
    }

    /** Strictly reads the cleanup journal; corrupt or future schemas are never treated as empty. */
    static synchronized Map<String, CleanupJournalEntry> readCleanupJournalStrict(Context c) throws Exception {
        if (c == null) throw new IllegalArgumentException("Context is required");
        Map<String, ?> values = prefs(c).getAll();
        if (!values.containsKey(KEY_CLEANUP_JOURNAL))
            return new LinkedHashMap<String, CleanupJournalEntry>();
        Object raw = values.get(KEY_CLEANUP_JOURNAL);
        if (!(raw instanceof String)) throw new IllegalStateException("Cleanup journal is not a String");
        JSONObject root = new JSONObject((String) raw);
        Object version = root.opt("schemaVersion");
        if (!(version instanceof Number)
                || ((Number) version).intValue() != CLEANUP_JOURNAL_SCHEMA_VERSION
                || ((Number) version).doubleValue() != CLEANUP_JOURNAL_SCHEMA_VERSION)
            throw new IllegalStateException("Cleanup journal schema is unsupported");
        Object rawItems = root.opt("operations");
        if (!(rawItems instanceof JSONArray)) throw new IllegalStateException("Cleanup journal operations are invalid");
        JSONArray array = (JSONArray) rawItems;
        Map<String, CleanupJournalEntry> result = new LinkedHashMap<String, CleanupJournalEntry>();
        Set<String> operationIds = new HashSet<String>();
        for (int i = 0; i < array.length(); i++) {
            JSONObject item = array.optJSONObject(i);
            if (item == null) throw new IllegalStateException("Cleanup journal entry is not an object");
            Object rawId = item.opt("operationId");
            Object rawPackage = item.opt("pkg");
            Object rawUserId = item.opt("uid");
            Object rawStage = item.opt("stage");
            Object rawUpdatedAt = item.opt("updatedAt");
            Object rawError = item.opt("errorCode");
            if (!(rawId instanceof String) || ((String) rawId).trim().isEmpty()
                    || !(rawPackage instanceof String) || ((String) rawPackage).trim().isEmpty()
                    || ((String) rawPackage).length() > 255
                    || !(rawUserId instanceof Number) || ((Number) rawUserId).intValue() < 0
                    || ((Number) rawUserId).doubleValue() != ((Number) rawUserId).intValue()
                    || !(rawStage instanceof String)
                    || !(rawUpdatedAt instanceof Number) || ((Number) rawUpdatedAt).longValue() < 0
                    || ((Number) rawUpdatedAt).doubleValue() != ((Number) rawUpdatedAt).longValue()
                    || (rawError != null && !(rawError instanceof String)))
                throw new IllegalStateException("Cleanup journal entry fields are invalid");
            CleanupStage stage;
            try { stage = CleanupStage.valueOf((String) rawStage); }
            catch (IllegalArgumentException unknown) {
                throw new IllegalStateException("Cleanup journal stage is unsupported");
            }
            String operationId = (String) rawId;
            try {
                if (!UUID.fromString(operationId).toString().equals(operationId))
                    throw new IllegalStateException("Cleanup journal operation ID is not a canonical UUID");
            } catch (IllegalArgumentException invalidUuid) {
                throw new IllegalStateException("Cleanup journal operation ID is invalid");
            }
            String packageName = (String) rawPackage;
            int userId = ((Number) rawUserId).intValue();
            String identity = identityKey(packageName, userId);
            if (result.containsKey(identity) || !operationIds.add(operationId))
                throw new IllegalStateException("Cleanup journal contains duplicate identity or operation ID");
            result.put(identity, new CleanupJournalEntry(operationId, packageName, userId, stage,
                    ((Number) rawUpdatedAt).longValue(), (String) rawError));
        }
        return result;
    }

    private static String serializeCleanupJournal(Map<String, CleanupJournalEntry> entries) throws Exception {
        JSONObject root = new JSONObject();
        root.put("schemaVersion", CLEANUP_JOURNAL_SCHEMA_VERSION);
        JSONArray array = new JSONArray();
        for (CleanupJournalEntry entry : entries.values()) {
            JSONObject item = new JSONObject();
            item.put("operationId", entry.operationId);
            item.put("pkg", entry.packageName);
            item.put("uid", entry.userId);
            item.put("stage", entry.stage.name());
            item.put("updatedAt", entry.updatedAt);
            if (entry.errorCode != null && !entry.errorCode.isEmpty()) item.put("errorCode", entry.errorCode);
            array.put(item);
        }
        root.put("operations", array);
        return root.toString();
    }

    /**
     * Persists the exact cleanup intent before any Engine uninstall IPC is queued.
     * Call from EngineOperationQueue so launch and uninstall requests share FIFO ordering.
     */
    public static synchronized void requestCloneCleanup(Context c, String packageName, int userId)
            throws Exception {
        beginCloneCleanup(c, packageName, userId);
    }

    static synchronized CleanupJournalEntry beginCloneCleanup(Context c, String packageName, int userId)
            throws Exception {
        requireDefaultHostProcess(c);
        if (packageName == null || packageName.trim().isEmpty() || packageName.length() > 255 || userId < 0)
            throw new IllegalArgumentException("Exact Clone identity is invalid");
        List<CloneEntry> clones = readAllStrict(c);
        readPendingReservationsStrict(c);
        Set<String> retired = readRetiredIdentitiesStrict(c);
        Map<String, CleanupJournalEntry> journal = readCleanupJournalStrict(c);
        String identity = identityKey(packageName, userId);
        CleanupJournalEntry existing = journal.get(identity);
        boolean found = false;
        for (CloneEntry clone : clones) {
            if (packageName.equals(clone.packageName) && userId == clone.userId) { found = true; break; }
        }
        if (existing != null) {
            boolean retiredNow = retired.contains(identity);
            if (existing.stage.ordinal() < CleanupStage.REGISTRY_RETIRED.ordinal()) {
                if (!found || retiredNow)
                    throw new IllegalStateException("In-progress cleanup journal conflicts with registry or tombstone");
            } else if (found || !retiredNow) {
                throw new IllegalStateException("Retired cleanup journal conflicts with registry or tombstone");
            }
            return existing;
        }
        if (retired.contains(identity))
            throw new IllegalStateException("Retired Clone identity has no matching cleanup journal");
        if (!found) throw new IllegalStateException("Exact Clone registry identity is missing");
        CleanupJournalEntry created = new CleanupJournalEntry(UUID.randomUUID().toString(),
                packageName, userId, CleanupStage.REQUESTED, System.currentTimeMillis(), null);
        journal.put(identity, created);
        if (!prefs(c).edit().putString(KEY_CLEANUP_JOURNAL, serializeCleanupJournal(journal)).commit())
            throw new PersistenceException("Cleanup journal request commit failed");
        return created;
    }

    static synchronized CleanupJournalEntry getCloneCleanup(Context c, String packageName, int userId)
            throws Exception {
        if (c == null || packageName == null || userId < 0) throw new IllegalArgumentException("Identity is invalid");
        return readCleanupJournalStrict(c).get(identityKey(packageName, userId));
    }

    /**
     * Returns only in-progress cleanup stages after validating every journal entry against
     * the exact registry row and retirement tombstone. Contradictions fail closed.
     */
    static synchronized Map<String, CleanupStage> readActiveCloneCleanupStagesStrict(Context c)
            throws Exception {
        requireDefaultHostProcess(c);
        List<CloneEntry> clones = readAllStrict(c);
        Set<String> retired = readRetiredIdentitiesStrict(c);
        Map<String, CleanupJournalEntry> journal = readCleanupJournalStrict(c);
        Map<String, CleanupStage> active = new LinkedHashMap<String, CleanupStage>();
        for (Map.Entry<String, CleanupJournalEntry> item : journal.entrySet()) {
            CleanupJournalEntry entry = item.getValue();
            String journalIdentity = identityKey(entry.packageName, entry.userId);
            if (!journalIdentity.equals(item.getKey()))
                throw new IllegalStateException("Cleanup journal key does not match its exact identity");
            boolean found = false;
            for (CloneEntry clone : clones) {
                if (entry.packageName.equals(clone.packageName) && entry.userId == clone.userId) {
                    found = true;
                    break;
                }
            }
            boolean isRetired = retired.contains(journalIdentity);
            if (entry.stage.ordinal() < CleanupStage.REGISTRY_RETIRED.ordinal()) {
                if (!found || isRetired)
                    throw new IllegalStateException("In-progress cleanup journal conflicts with exact registry/tombstone state");
                String identity = entry.packageName + "#" + entry.userId;
                active.put(identity, entry.stage);
            } else if (found || !isRetired) {
                throw new IllegalStateException("Retired cleanup journal conflicts with exact registry/tombstone state");
            }
        }
        return java.util.Collections.unmodifiableMap(active);
    }

    /** Rejects new Engine mutations once exact Clone cleanup has been requested. */
    public static synchronized void requireCloneOperational(
            Context c, String packageName, int userId) throws Exception {
        requireDefaultHostProcess(c);
        if (packageName == null || packageName.trim().isEmpty() || userId < 0)
            throw new IllegalArgumentException("Clone identity is invalid");
        String identity = identityKey(packageName, userId);
        if (readRetiredIdentitiesStrict(c).contains(identity)
                || readCleanupJournalStrict(c).containsKey(identity))
            throw new IllegalStateException("Clone is retired or cleanup is in progress");
        boolean found = false;
        for (CloneEntry entry : readAllStrict(c)) {
            if (packageName.equals(entry.packageName) && userId == entry.userId) {
                found = true;
                break;
            }
        }
        if (!found) throw new IllegalStateException("Exact Clone identity is not registered");
    }

    /** Rejects profile writes once exact Clone cleanup has begun or the identity is retired. */
    static synchronized void requireActiveCloneForProfileWrite(
            Context c, String packageName, int userId) throws Exception {
        requireDefaultHostProcess(c);
        if (packageName == null || packageName.trim().isEmpty() || userId < 0)
            throw new IllegalArgumentException("Clone identity is invalid");
        String identity = identityKey(packageName, userId);
        if (readRetiredIdentitiesStrict(c).contains(identity))
            throw new IllegalStateException("Retired Clone identity cannot receive profile writes");
        if (readCleanupJournalStrict(c).containsKey(identity))
            throw new IllegalStateException("Clone profile writes are blocked while cleanup is journaled");
        boolean found = false;
        for (CloneEntry entry : readAllStrict(c)) {
            if (packageName.equals(entry.packageName) && userId == entry.userId) {
                found = true;
                break;
            }
        }
        if (!found) throw new IllegalStateException("Clone profile write target is not registered");
    }

    static synchronized boolean advanceCloneCleanup(Context c, String packageName, int userId,
                                                     CleanupStage expected, CleanupStage next) throws Exception {
        requireDefaultHostProcess(c);
        if (expected == null || next == null || next.ordinal() != expected.ordinal() + 1)
            return false;
        Map<String, CleanupJournalEntry> journal = readCleanupJournalStrict(c);
        String identity = identityKey(packageName, userId);
        CleanupJournalEntry current = journal.get(identity);
        if (current == null) return false;
        if (current.stage.ordinal() >= next.ordinal()) return true;
        if (current.stage != expected) return false;
        CleanupJournalEntry updated = new CleanupJournalEntry(current.operationId, current.packageName,
                current.userId, next, System.currentTimeMillis(), null);
        journal.put(identity, updated);
        return prefs(c).edit().putString(KEY_CLEANUP_JOURNAL, serializeCleanupJournal(journal)).commit();
    }

    /** Returns true only for a well-formed active-launch marker owned by this exact Clone. */
    private static boolean activeLaunchMarkerMatches(Context c, String packageName, int userId) {
        try {
            Map<String, ?> values = prefs(c).getAll();
            if (!values.containsKey(KEY_ACTIVE_LAUNCH)) return false;
            Object raw = values.get(KEY_ACTIVE_LAUNCH);
            if (!(raw instanceof String)) return false;
            JSONObject marker = new JSONObject((String) raw);
            Object storedPackage = marker.opt("pkg");
            Object storedUserId = marker.opt("uid");
            return storedPackage instanceof String && packageName.equals(storedPackage)
                    && storedUserId instanceof Number
                    && ((Number) storedUserId).intValue() == userId
                    && ((Number) storedUserId).doubleValue() == userId;
        } catch (Exception malformedMarker) {
            // Unknown marker ownership is not grounds to delete or rewrite it.
            return false;
        }
    }

    /** Atomically retires the exact registry row, records its tombstone and advances the journal. */
    static synchronized boolean finalizeCloneCleanup(Context c, String packageName, int userId) throws Exception {
        requireDefaultHostProcess(c);
        String identity = identityKey(packageName, userId);
        Map<String, CleanupJournalEntry> journal = readCleanupJournalStrict(c);
        CleanupJournalEntry current = journal.get(identity);
        if (current == null) return false;
        List<CloneEntry> clones = readAllStrict(c);
        Set<String> retired = readRetiredIdentitiesStrict(c);
        boolean found = false;
        List<CloneEntry> kept = new ArrayList<CloneEntry>();
        for (CloneEntry entry : clones) {
            if (packageName.equals(entry.packageName) && userId == entry.userId) found = true;
            else kept.add(entry);
        }
        if (current.stage.ordinal() >= CleanupStage.REGISTRY_RETIRED.ordinal()) {
            boolean alreadyRetired = !found && retired.contains(identity);
            if (alreadyRetired) {
                // Idempotently reconcile host-process memory after a durable retirement.
                ProfileRuntimeBindingRegistry.retireClone(packageName, userId);
            }
            return alreadyRetired;
        }
        if (current.stage != CleanupStage.RUNTIME_STATUS_REMOVED || !found || retired.contains(identity))
            return false;
        retired.add(identity);
        journal.put(identity, new CleanupJournalEntry(current.operationId, packageName, userId,
                CleanupStage.REGISTRY_RETIRED, System.currentTimeMillis(), null));
        SharedPreferences.Editor editor = prefs(c).edit()
                .putString(KEY_CLONES, serializeEntries(kept))
                .putString(KEY_RETIRED_IDENTITIES, serializeRetiredIdentities(retired))
                .putString(KEY_CLEANUP_JOURNAL, serializeCleanupJournal(journal));
        if (activeLaunchMarkerMatches(c, packageName, userId)) editor.remove(KEY_ACTIVE_LAUNCH);
        if (!editor.commit()) return false;
        // Durable registry row + tombstone + journal retirement must win before memory is pruned.
        ProfileRuntimeBindingRegistry.retireClone(packageName, userId);
        return true;
    }

    static synchronized boolean completeCloneCleanup(Context c, String packageName, int userId) throws Exception {
        requireDefaultHostProcess(c);
        String identity = identityKey(packageName, userId);
        Map<String, CleanupJournalEntry> journal = readCleanupJournalStrict(c);
        CleanupJournalEntry current = journal.get(identity);
        if (current == null) return false;
        for (CloneEntry entry : readAllStrict(c))
            if (packageName.equals(entry.packageName) && userId == entry.userId) return false;
        if (!readRetiredIdentitiesStrict(c).contains(identity)) return false;
        if (current.stage == CleanupStage.COMPLETE) {
            // A repeated completion must also clear any stale in-memory residue for this exact identity.
            ProfileRuntimeBindingRegistry.retireClone(packageName, userId);
            return true;
        }
        if (current.stage != CleanupStage.REGISTRY_RETIRED) return false;
        // REGISTRY_RETIRED already proves the exact row/tombstone transition is durable.
        ProfileRuntimeBindingRegistry.retireClone(packageName, userId);
        journal.put(identity, new CleanupJournalEntry(current.operationId, packageName, userId,
                CleanupStage.COMPLETE, System.currentTimeMillis(), null));
        return prefs(c).edit().putString(KEY_CLEANUP_JOURNAL, serializeCleanupJournal(journal)).commit();
    }

    /**
     * Recovers only the non-destructive final journal transition after process death.
     * Earlier stages require a fresh Engine absence/data-root proof and are never replayed here.
     */
    public static synchronized int recoverRetiredCloneCleanupCompletions(Context c) throws Exception {
        requireDefaultHostProcess(c);
        Map<String, CleanupJournalEntry> journal = readCleanupJournalStrict(c);
        int completed = 0;
        for (CleanupJournalEntry entry : new ArrayList<CleanupJournalEntry>(journal.values())) {
            if (entry.getStage() != CleanupStage.REGISTRY_RETIRED) continue;
            // completeCloneCleanup independently rechecks exact registry absence and tombstone.
            if (completeCloneCleanup(c, entry.getPackageName(), entry.getUserId())) completed++;
        }
        return completed;
    }

    /** Strictly resolves the assigned Engine for either a committed Clone or pending reservation.
     * An absent identity defaults to the primary host Engine; corrupt state throws instead of guessing.
     */
    static synchronized String readEngineAbiForIdentityOrReservationStrict(
            Context context, String packageName, int userId) throws Exception {
        requireDefaultHostProcess(context);
        if (packageName == null || packageName.trim().isEmpty() || userId < 0) {
            throw new IllegalArgumentException("Clone Engine identity is invalid");
        }
        List<CloneEntry> clones = readAllStrict(context);
        // Read and validate the reservation journal before choosing either route. This
        // rejects a Clone/reservation identity collision instead of preferring one Engine.
        List<CloneReservation> reservations = readPendingReservationsStrict(context);
        String assignedAbi = null;
        for (CloneEntry entry : clones) {
            if (packageName.equals(entry.packageName) && userId == entry.userId) {
                assignedAbi = canonicalEngineAbi(entry.engineAbi);
                break;
            }
        }
        for (CloneReservation reservation : reservations) {
            if (packageName.equals(reservation.packageName) && userId == reservation.userId) {
                if (assignedAbi != null) {
                    throw new IllegalStateException("Clone identity is both committed and reserved");
                }
                assignedAbi = canonicalEngineAbi(reservation.engineAbi);
                break;
            }
        }
        return assignedAbi == null ? "host" : assignedAbi;
    }

    static synchronized List<CloneReservation> readPendingReservationsStrict(Context c) throws Exception {
        List<CloneEntry> clones = readAllStrict(c);
        List<CloneReservation> reservations = readReservationsStrict(c);
        for (CloneReservation reservation : reservations) {
            for (CloneEntry clone : clones) {
                if (clone.packageName.equals(reservation.packageName) && clone.userId == reservation.userId)
                    throw new IllegalStateException("Reserved identity is already present in the clone registry");
            }
        }
        return new ArrayList<CloneReservation>(reservations);
    }

    static synchronized boolean commitReservedClone(Context c, CloneEntry entry,
                                                     CloneReservation supplied) throws Exception {
        requireDefaultHostProcess(c);
        if (entry == null || supplied == null)
            throw new IllegalArgumentException("Clone entry and reservation are required");
        if (entry.packageName == null || !entry.packageName.equals(supplied.packageName)
                || entry.userId != supplied.userId
                || !canonicalEngineAbi(entry.engineAbi).equals(supplied.engineAbi))
            throw new IllegalArgumentException("Clone identity or Engine route does not match its reservation");
        List<CloneEntry> clones = readAllStrict(c);
        List<CloneReservation> reservations = readPendingReservationsStrict(c);
        Set<String> retired = readRetiredIdentitiesStrict(c);
        Map<String, CleanupJournalEntry> cleanupJournal = readCleanupJournalStrict(c);
        String exactIdentity = identityKey(supplied.packageName, supplied.userId);
        if (isRetired(retired, supplied.packageName, supplied.userId)
                || cleanupJournal.containsKey(exactIdentity))
            throw new IllegalStateException("Retired or cleanup-in-progress Clone identity cannot be committed");
        CloneReservation owned = null;
        for (CloneReservation reservation : reservations) {
            if (reservation.token.equals(supplied.token)) { owned = reservation; break; }
        }
        if (owned == null || !owned.packageName.equals(supplied.packageName)
                || owned.userId != supplied.userId
                || !owned.engineAbi.equals(supplied.engineAbi))
            throw new IllegalStateException("Reservation is missing or does not belong to this Engine route");
        for (CloneEntry clone : clones) {
            if (clone.packageName.equals(entry.packageName) && clone.userId == entry.userId)
                throw new IllegalStateException("Reserved clone identity already exists");
        }
        clones.add(entry);
        List<CloneReservation> remaining = new ArrayList<CloneReservation>();
        for (CloneReservation reservation : reservations)
            if (!reservation.token.equals(supplied.token)) remaining.add(reservation);
        SharedPreferences.Editor editor = prefs(c).edit().putString(KEY_CLONES, serializeEntries(clones));
        if (remaining.isEmpty()) editor.remove(KEY_PENDING_RESERVATIONS);
        else editor.putString(KEY_PENDING_RESERVATIONS, serializeReservations(remaining));
        // A single Editor commit makes clone insertion and reservation consumption one transaction.
        return editor.commit();
    }

    /**
     * Verifies that a queued Engine mutation still owns the exact unconsumed reservation.
     * This is checked immediately before queued Engine install or rollback uninstall. A released/consumed token,
     * committed Clone row, retired identity or cleanup journal must never authorize rollback.
     */
    static synchronized void requirePendingReservationForEngineOperation(
            Context c, CloneReservation supplied) throws Exception {
        requireDefaultHostProcess(c);
        if (supplied == null || supplied.packageName == null
                || supplied.packageName.trim().isEmpty() || supplied.userId < 0
                || supplied.token == null || supplied.token.trim().isEmpty()) {
            throw new IllegalArgumentException("Exact Clone reservation is required");
        }
        List<CloneEntry> clones = readAllStrict(c);
        List<CloneReservation> reservations = readPendingReservationsStrict(c);
        Set<String> retired = readRetiredIdentitiesStrict(c);
        Map<String, CleanupJournalEntry> journal = readCleanupJournalStrict(c);
        String identity = identityKey(supplied.packageName, supplied.userId);
        if (retired.contains(identity) || journal.containsKey(identity)) {
            throw new IllegalStateException("Reserved identity is retired or has cleanup in progress");
        }
        boolean owned = false;
        for (CloneReservation reservation : reservations) {
            if (supplied.token.equals(reservation.token)
                    && supplied.packageName.equals(reservation.packageName)
                    && supplied.userId == reservation.userId
                    && supplied.engineAbi.equals(reservation.engineAbi)) {
                owned = true;
                break;
            }
        }
        if (!owned) {
            throw new IllegalStateException("Exact reservation is no longer pending for this Engine operation");
        }
        for (CloneEntry clone : clones) {
            if (supplied.packageName.equals(clone.packageName)
                    && supplied.userId == clone.userId) {
                throw new IllegalStateException("A committed Clone now owns the reserved identity");
            }
        }
    }

    static synchronized boolean releaseReservationAfterEngineAbsence(
            Context c, CloneReservation supplied, boolean engineAbsenceConfirmed) throws Exception {
        requireDefaultHostProcess(c);
        if (supplied == null) throw new IllegalArgumentException("Reservation is required");
        if (!engineAbsenceConfirmed) return false;
        List<CloneReservation> reservations = readPendingReservationsStrict(c);
        boolean found = false;
        List<CloneReservation> remaining = new ArrayList<CloneReservation>();
        for (CloneReservation reservation : reservations) {
            if (reservation.token.equals(supplied.token)
                    && reservation.packageName.equals(supplied.packageName)
                    && reservation.userId == supplied.userId) found = true;
            else remaining.add(reservation);
        }
        if (!found) return false;
        SharedPreferences.Editor editor = prefs(c).edit();
        if (remaining.isEmpty()) editor.remove(KEY_PENDING_RESERVATIONS);
        else editor.putString(KEY_PENDING_RESERVATIONS, serializeReservations(remaining));
        return editor.commit();
    }

    /**
     * Removes only a pre-commit Runtime32 mirror after the helper independently confirms
     * Engine ABSENT and exact managed-data absence. Unlike committed removal, this does not
     * create a permanent tombstone because the host reservation may be retried with the same ID.
     */
    static synchronized boolean rollbackSynchronizedCloneAfterConfirmedAbsence(
            Context context, String packageName, int userId, boolean engineAbsenceConfirmed) {
        if (context == null || !"com.veyravault.space.runtime32".equals(context.getPackageName())
                || !ProcessUtils.isMainProcess(context) || !engineAbsenceConfirmed
                || packageName == null || packageName.trim().isEmpty() || userId < 0) return false;
        try {
            List<CloneEntry> all = readAllStrict(context);
            List<CloneEntry> kept = new ArrayList<CloneEntry>();
            boolean found = false;
            for (CloneEntry entry : all) {
                if (packageName.equals(entry.packageName) && userId == entry.userId) found = true;
                else kept.add(entry);
            }
            if (!found) return true;
            return prefs(context).edit().putString(KEY_CLONES, serializeEntries(kept)).commit();
        } catch (Exception invalidState) {
            return false;
        }
    }

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PREF, Context.MODE_PRIVATE);
    }

    /**
     * Strict registry reader for mutation paths. Unlike getAll(), this never converts
     * malformed or ambiguous persisted data into an empty registry.
     */
    static List<CloneEntry> readAllStrict(Context c) throws Exception {
        if (c == null) throw new IllegalArgumentException("Context is required");
        SharedPreferences store = prefs(c);
        Map<String, ?> values = store.getAll();
        Object rawValue = values.get(KEY_CLONES);
        if (rawValue == null) {
            if (values.containsKey(KEY_CLONES)) throw new IllegalStateException("Clone registry value is null");
            return new ArrayList<CloneEntry>();
        }
        if (!(rawValue instanceof String)) throw new IllegalStateException("Clone registry is not a String");
        JSONArray arr = new JSONArray((String) rawValue);
        List<CloneEntry> out = new ArrayList<CloneEntry>();
        Set<String> identities = new HashSet<String>();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.optJSONObject(i);
            if (o == null) throw new IllegalStateException("Clone registry entry " + i + " is not an object");
            CloneEntry e = new CloneEntry();
            Object pkg = o.opt("pkg");
            Object uid = o.opt("uid");
            if (!(pkg instanceof String) || ((String) pkg).trim().isEmpty()) {
                throw new IllegalStateException("Clone registry entry " + i + " has an invalid package name");
            }
            if (!(uid instanceof Number) || ((Number) uid).intValue() < 0
                    || ((Number) uid).doubleValue() != ((Number) uid).intValue()) {
                throw new IllegalStateException("Clone registry entry " + i + " has an invalid virtual user ID");
            }
            e.packageName = (String) pkg;
            e.userId = ((Number) uid).intValue();
            e.engineAbi = canonicalEngineAbi(readOptionalString(o, "engineAbi", "host"));

            e.displayName = readOptionalString(o, "name", e.packageName);
            e.mockGpsEnabled = readOptionalBoolean(o, "gpsOn", false);
            e.latitude = readOptionalDouble(o, "lat", 0.0d);
            e.longitude = readOptionalDouble(o, "lng", 0.0d);
            e.locationLabel = readOptionalString(o, "locLabel", "");
            e.customDeviceEnabled = readOptionalBoolean(o, "devOn", false);
            e.deviceBrand = readOptionalString(o, "devBrand", "");
            e.deviceModel = readOptionalString(o, "devModel", "");

            if (e.mockGpsEnabled && (Double.isNaN(e.latitude) || Double.isInfinite(e.latitude)
                    || Double.isNaN(e.longitude) || Double.isInfinite(e.longitude)
                    || e.latitude < -90.0d || e.latitude > 90.0d
                    || e.longitude < -180.0d || e.longitude > 180.0d)) {
                throw new IllegalStateException("Clone registry entry " + i + " has invalid enabled-location coordinates");
            }

            Object denied = o.opt("denied");
            if (denied != null) {
                if (!(denied instanceof JSONArray)) throw new IllegalStateException("Denied permissions are not an array");
                JSONArray permissions = (JSONArray) denied;
                for (int j = 0; j < permissions.length(); j++) {
                    Object permission = permissions.get(j);
                    if (!(permission instanceof String) || ((String) permission).trim().isEmpty()) {
                        throw new IllegalStateException("Denied permission at entry " + i + " is invalid");
                    }
                    e.deniedPermissions.add((String) permission);
                }
            }

            String identity = e.packageName + "\\u0000" + e.userId;
            if (!identities.add(identity)) throw new IllegalStateException("Duplicate clone identity");
            out.add(e);
        }
        Collections.sort(out, new Comparator<CloneEntry>() {
            @Override public int compare(CloneEntry a, CloneEntry b) {
                if (a.userId != b.userId) return a.userId - b.userId;
                return a.displayName.compareToIgnoreCase(b.displayName);
            }
        });
        return out;
    }

    private static String readOptionalString(JSONObject object, String key, String fallback) throws Exception {
        Object value = object.opt(key);
        if (value == null) return fallback;
        if (!(value instanceof String)) throw new IllegalStateException("Field " + key + " is not a String");
        return (String) value;
    }

    private static boolean readOptionalBoolean(JSONObject object, String key, boolean fallback) {
        Object value = object.opt(key);
        if (value == null) return fallback;
        if (!(value instanceof Boolean)) throw new IllegalStateException("Field " + key + " is not a Boolean");
        return (Boolean) value;
    }

    private static double readOptionalDouble(JSONObject object, String key, double fallback) {
        Object value = object.opt(key);
        if (value == null) return fallback;
        if (!(value instanceof Number)) throw new IllegalStateException("Field " + key + " is not numeric");
        return ((Number) value).doubleValue();
    }

    public static List<CloneEntry> getAll(Context c) {
        try {
            return readAllStrict(c);
        } catch (Exception ignored) {
            // Legacy UI callers retain their historical empty-list fallback.
            // All mutation/allocation paths use readAllStrict and fail closed.
            return new ArrayList<CloneEntry>();
        }
    }

    /**
     * Metadata-only whole-registry update. The identity set must exactly match the
     * current strict registry; this API cannot create or remove Clone identities.
     * New rows are inserted only by commitReservedClone with the exact reservation token.
     */
    public static synchronized boolean saveAll(Context c, List<CloneEntry> list) {
        if (c == null || list == null) return false;
        try {
            requireDefaultHostProcess(c);
            List<CloneEntry> existing = readAllStrict(c);
            readPendingReservationsStrict(c);
            Set<String> retired = readRetiredIdentitiesStrict(c);
            Map<String, CleanupJournalEntry> cleanupJournal = readCleanupJournalStrict(c);
            if (existing.size() != list.size()) return false;
            Set<String> identities = new HashSet<String>();
            for (CloneEntry entry : existing)
                identities.add(identityKey(entry.packageName, entry.userId));
            for (CloneEntry entry : list) {
                if (entry == null || !identities.contains(identityKey(entry.packageName, entry.userId))
                        || isRetired(retired, entry.packageName, entry.userId)
                        || cleanupJournal.containsKey(identityKey(entry.packageName, entry.userId)))
                    return false;
            }
            return writeRegistryEntries(c, list);
        } catch (Exception ignored) {
            return false;
        }
    }

    private static boolean writeRegistryEntries(Context c, List<CloneEntry> list) throws Exception {
        requireDefaultHostProcess(c);
        return prefs(c).edit().putString(KEY_CLONES, serializeEntries(list)).commit();
    }

    private static void requireDefaultHostProcess(Context c) {
        if (c == null || !ProcessUtils.isMainProcess(c)) {
            throw new IllegalStateException(
                    "CloneStore registry and reservation writes are restricted to the default host process");
        }
    }

    public static CloneEntry getClone(Context c, String pkg, int userId) {
        for (CloneEntry e : getAll(c)) {
            if (e.packageName.equals(pkg) && e.userId == userId) return e;
        }
        return null;
    }

    /** Updates metadata for an existing identity; generic insertion is forbidden. */
    public static synchronized boolean upsertClone(Context c, CloneEntry entry) {
        if (c == null || entry == null || entry.packageName == null
                || entry.packageName.trim().isEmpty() || entry.userId < 0) return false;
        try {
            requireDefaultHostProcess(c);
            List<CloneEntry> all = readAllStrict(c);
            boolean found = false;
            for (int i = 0; i < all.size(); i++) {
                CloneEntry current = all.get(i);
                if (current.packageName.equals(entry.packageName) && current.userId == entry.userId) {
                    all.set(i, entry);
                    found = true;
                    break;
                }
            }
            if (!found) return false;
            readPendingReservationsStrict(c);
            if (isRetired(readRetiredIdentitiesStrict(c), entry.packageName, entry.userId)
                    || readCleanupJournalStrict(c).containsKey(identityKey(entry.packageName, entry.userId)))
                return false;
            return writeRegistryEntries(c, all);
        } catch (Exception ignored) {
            return false;
        }
    }

    /**
     * Internal removal primitive. Public repository removal must first confirm Engine
     * absence and complete profile cleanup; this method never creates new identities.
     */
    static synchronized boolean removeClone(Context c, String pkg, int userId) {
        if (c == null || pkg == null || pkg.trim().isEmpty() || userId < 0) return false;
        try {
            requireDefaultHostProcess(c);
            List<CloneEntry> all = readAllStrict(c);
            List<CloneEntry> kept = new ArrayList<CloneEntry>();
            boolean found = false;
            for (CloneEntry entry : all) {
                if (entry.packageName.equals(pkg) && entry.userId == userId) found = true;
                else kept.add(entry);
            }
            if (!found) return false;
            readPendingReservationsStrict(c);
            Set<String> retired = readRetiredIdentitiesStrict(c);
            retired.add(identityKey(pkg, userId));
            SharedPreferences.Editor editor = prefs(c).edit()
                    .putString(KEY_CLONES, serializeEntries(kept))
                    .putString(KEY_RETIRED_IDENTITIES, serializeRetiredIdentities(retired));
            return editor.commit();
        } catch (Exception ignored) {
            return false;
        }
    }

        public static synchronized int nextFreeUserIdForPackage(Context c, String pkg) {
        if (c == null || pkg == null || pkg.trim().isEmpty()) return -1;
        try {
            Set<Integer> used = new HashSet<Integer>();
            for (CloneEntry entry : readAllStrict(c))
                if (entry.packageName.equals(pkg)) used.add(entry.userId);
            for (CloneReservation reservation : readReservationsStrict(c))
                if (reservation.packageName.equals(pkg)) used.add(reservation.userId);
            for (String retiredIdentity : readRetiredIdentitiesStrict(c)) {
                String prefix = pkg + "\\u0000";
                if (retiredIdentity.startsWith(prefix)) {
                    try { used.add(Integer.parseInt(retiredIdentity.substring(prefix.length()))); }
                    catch (NumberFormatException invalid) { return -1; }
                }
            }
            int uid = 0;
            while (used.contains(uid)) {
                if (uid == Integer.MAX_VALUE) return -1;
                uid++;
            }
            return uid;
        } catch (Exception ignored) {
            return -1;
        }
    }

        public static Map<Integer, List<CloneEntry>> getGroupedBySpace(Context c) {
        Map<Integer, List<CloneEntry>> map = new LinkedHashMap<Integer, List<CloneEntry>>();
        for (CloneEntry e : getAll(c)) {
            int spaceNum = e.getSpaceNumber();
            if (!map.containsKey(spaceNum)) map.put(spaceNum, new ArrayList<CloneEntry>());
            map.get(spaceNum).add(e);
        }
        if (map.isEmpty()) {
            map.put(1, new ArrayList<CloneEntry>());
        }
        return map;
    }

    static Set<Integer> readCollapsedSpaceNumbersStrict(Context c) throws Exception {
        if (c == null) throw new IllegalArgumentException("Context is required");
        Map<String, ?> values = prefs(c).getAll();
        if (!values.containsKey(KEY_COLLAPSED)) return new HashSet<Integer>();
        Object raw = values.get(KEY_COLLAPSED);
        if (!(raw instanceof Set)) throw new IllegalStateException("Collapsed Spaces value is not a String set");
        Set<Integer> result = new HashSet<Integer>();
        for (Object item : (Set<?>) raw) {
            if (!(item instanceof String)) throw new IllegalStateException("Collapsed Space key is not a String");
            int number;
            try { number = Integer.parseInt((String) item); }
            catch (NumberFormatException invalid) { throw new IllegalStateException("Collapsed Space key is invalid"); }
            if (number < 1 || !result.add(number)) throw new IllegalStateException("Collapsed Space key is out of range or duplicated");
        }
        return result;
    }

    public static boolean isSpaceCollapsed(Context c, int spaceNum) {
        if (spaceNum < 1) return false;
        try { return readCollapsedSpaceNumbersStrict(c).contains(spaceNum); }
        catch (Exception invalid) { return false; }
    }

    public static boolean setSpaceCollapsed(Context c, int spaceNum, boolean collapsed) {
        if (c == null || spaceNum < 1) return false;
        try {
            requireDefaultHostProcess(c);
            Set<String> values = new HashSet<String>();
            for (Integer number : readCollapsedSpaceNumbersStrict(c)) values.add(String.valueOf(number));
            if (collapsed) values.add(String.valueOf(spaceNum));
            else values.remove(String.valueOf(spaceNum));
            return prefs(c).edit().putStringSet(KEY_COLLAPSED, values).commit();
        } catch (Exception invalid) { return false; }
    }

    static boolean readMasterMockGpsEnabledStrict(Context c) throws Exception {
        if (c == null) throw new IllegalArgumentException("Context is required");
        Map<String, ?> values = prefs(c).getAll();
        if (!values.containsKey(KEY_MASTER_GPS)) return true;
        Object raw = values.get(KEY_MASTER_GPS);
        if (!(raw instanceof Boolean)) throw new IllegalStateException("Master GPS value is not Boolean");
        return (Boolean) raw;
    }

    public static boolean isMasterMockGpsEnabled(Context c) {
        try { return readMasterMockGpsEnabledStrict(c); }
        catch (Exception invalid) { return true; }
    }

    public static boolean setMasterMockGpsEnabled(Context c, boolean enabled) {
        if (c == null) return false;
        try {
            requireDefaultHostProcess(c);
            readMasterMockGpsEnabledStrict(c);
            return prefs(c).edit().putBoolean(KEY_MASTER_GPS, enabled).commit();
        } catch (Exception invalid) { return false; }
    }

    static GlobalEnvConfig readGlobalEnvStrict(Context c) throws Exception {
        if (c == null) throw new IllegalArgumentException("Context is required");
        GlobalEnvConfig cfg = new GlobalEnvConfig();
        Map<String, ?> values = prefs(c).getAll();
        if (!values.containsKey(KEY_GLOBAL_DEV)) return cfg;
        Object raw = values.get(KEY_GLOBAL_DEV);
        if (!(raw instanceof String)) throw new IllegalStateException("Global device profile is not a String");
        String json = (String) raw;
        if (json.trim().isEmpty()) return cfg;
        JSONObject o = new JSONObject(json);
        cfg.enabled = readOptionalBoolean(o, "enabled", cfg.enabled);
        cfg.brand = readOptionalString(o, "brand", cfg.brand);
        cfg.manufacturer = readOptionalString(o, "manufacturer", cfg.manufacturer);
        cfg.model = readOptionalString(o, "model", cfg.model);
        cfg.device = readOptionalString(o, "device", cfg.device);
        cfg.countryIso = readOptionalString(o, "countryIso", cfg.countryIso);
        cfg.simOperator = readOptionalString(o, "simOperator", cfg.simOperator);
        cfg.simOperatorName = readOptionalString(o, "simOperatorName", cfg.simOperatorName);
        return cfg;
    }

    /**
     * Read-only compatibility view of explicitly saved Global device metadata.
     *
     * The default GlobalEnvConfig values are deliberately NOT imported when the
     * legacy key is absent. These values remain metadata-only; this method does
     * not apply Build, SIM, network, or service-owned identity values.
     */
    static synchronized ProfileDocument readGlobalEnvironmentMetadataProfileStrict(Context c)
            throws Exception {
        if (c == null) throw new IllegalArgumentException("Context is required");
        Map<String, ?> values = prefs(c).getAll();
        if (!values.containsKey(KEY_GLOBAL_DEV)) return new ProfileDocument();

        // Validate the complete legacy object before exposing any of its fields.
        readGlobalEnvStrict(c);
        Object raw = values.get(KEY_GLOBAL_DEV);
        if (!(raw instanceof String)) {
            throw new IllegalStateException("Global device profile is not a String");
        }
        String json = (String) raw;
        if (json.trim().isEmpty()) return new ProfileDocument();

        JSONObject object = new JSONObject(json);
        if (!readOptionalBoolean(object, "enabled", true)) return new ProfileDocument();

        ProfileDocument metadata = new ProfileDocument();
        String manufacturer = object.has("manufacturer")
                ? readOptionalString(object, "manufacturer", null) : null;
        if (manufacturer == null || manufacturer.trim().isEmpty()) {
            manufacturer = object.has("brand")
                    ? readOptionalString(object, "brand", null) : null;
        }
        if (manufacturer != null && !manufacturer.trim().isEmpty()) {
            metadata.put("manufacturer", manufacturer.trim());
        }

        if (object.has("model")) {
            String model = readOptionalString(object, "model", null);
            if (model != null && !model.trim().isEmpty()) {
                metadata.put("deviceModel", model.trim());
            }
        }
        if (object.has("countryIso")) {
            String country = readOptionalString(object, "countryIso", null);
            if (country != null && !country.trim().isEmpty()) {
                // Registry validation rejects non-ISO alpha-2 values field-by-field.
                metadata.put("countryCode", country.trim());
            }
        }
        // SIM operator, phone, account, and attestation fields are intentionally
        // excluded: they are service/platform-owned, not editable profile inputs.
        return metadata;
    }

    public static GlobalEnvConfig getGlobalEnv(Context c) {
        try { return readGlobalEnvStrict(c); }
        catch (Exception ignored) { return new GlobalEnvConfig(); }
    }

    public static boolean saveGlobalEnv(Context c, GlobalEnvConfig cfg) {
        if (c == null || cfg == null || cfg.brand == null || cfg.manufacturer == null
                || cfg.model == null || cfg.device == null || cfg.countryIso == null
                || cfg.simOperator == null || cfg.simOperatorName == null) return false;
        try {
            requireDefaultHostProcess(c);
            readGlobalEnvStrict(c);
            JSONObject o = new JSONObject();
            o.put("enabled", cfg.enabled);
            o.put("brand", cfg.brand);
            o.put("manufacturer", cfg.manufacturer);
            o.put("model", cfg.model);
            o.put("device", cfg.device);
            o.put("countryIso", cfg.countryIso);
            o.put("simOperator", cfg.simOperator);
            o.put("simOperatorName", cfg.simOperatorName);
            return prefs(c).edit().putString(KEY_GLOBAL_DEV, o.toString()).commit();
        } catch (Exception ignored) { return false; }
    }

    /** A validated, exact Clone snapshot exported only by the default host process. */
    static final class RuntimeCloneSnapshot {
        final CloneEntry clone;
        final String globalDeviceJson;
        final boolean masterMockGpsEnabled;

        RuntimeCloneSnapshot(CloneEntry clone, String globalDeviceJson, boolean masterMockGpsEnabled) {
            this.clone = clone;
            this.globalDeviceJson = globalDeviceJson;
            this.masterMockGpsEnabled = masterMockGpsEnabled;
        }
    }

    /**
     * Exports one registered Clone plus the Global device metadata needed by the
     * companion Engine. Reservations, cleanup journals and other Clone rows are excluded.
     */
    static synchronized RuntimeCloneSnapshot exportRuntimeCloneSnapshot(
            Context context, String packageName, int userId) throws Exception {
        requireDefaultHostProcess(context);
        requireCloneOperational(context, packageName, userId);
        CloneEntry selected = null;
        for (CloneEntry entry : readAllStrict(context)) {
            if (packageName.equals(entry.packageName) && userId == entry.userId) {
                selected = entry;
                break;
            }
        }
        if (selected == null) throw new IllegalStateException("Exact Clone is not registered");
        readPendingReservationsStrict(context);
        readGlobalEnvStrict(context);
        boolean masterGps = readMasterMockGpsEnabledStrict(context);
        Map<String, ?> values = prefs(context).getAll();
        String globalJson = null;
        if (values.containsKey(KEY_GLOBAL_DEV)) {
            Object raw = values.get(KEY_GLOBAL_DEV);
            if (!(raw instanceof String)) throw new IllegalStateException("Global device profile is not a String");
            globalJson = (String) raw;
        }

        CloneEntry copy = new CloneEntry();
        copy.packageName = selected.packageName;
        copy.userId = selected.userId;
        copy.engineAbi = canonicalEngineAbi(selected.engineAbi);
        copy.displayName = selected.displayName;
        copy.mockGpsEnabled = selected.mockGpsEnabled;
        copy.latitude = selected.latitude;
        copy.longitude = selected.longitude;
        copy.locationLabel = selected.locationLabel;
        copy.customDeviceEnabled = selected.customDeviceEnabled;
        copy.deviceBrand = selected.deviceBrand;
        copy.deviceModel = selected.deviceModel;
        copy.deniedPermissions.addAll(selected.deniedPermissions);
        return new RuntimeCloneSnapshot(copy, globalJson, masterGps);
    }

    static synchronized CloneEntry readLastActiveLaunchStrict(Context c) throws Exception {
        if (c == null) throw new IllegalArgumentException("Context is required");
        Map<String, ?> values = prefs(c).getAll();
        if (!values.containsKey(KEY_ACTIVE_LAUNCH)) return null;
        Object raw = values.get(KEY_ACTIVE_LAUNCH);
        if (!(raw instanceof String)) throw new IllegalStateException("Active launch marker is not a String");
        String json = (String) raw;
        if (json.trim().isEmpty()) return null;
        JSONObject marker = new JSONObject(json);
        Object pkg = marker.opt("pkg");
        Object uid = marker.opt("uid");
        if (!(pkg instanceof String) || ((String) pkg).trim().isEmpty()
                || !(uid instanceof Number) || ((Number) uid).intValue() < 0
                || ((Number) uid).doubleValue() != ((Number) uid).intValue())
            throw new IllegalStateException("Active launch marker identity is invalid");
        String packageName = (String) pkg;
        int userId = ((Number) uid).intValue();
        String identity = identityKey(packageName, userId);
        // A REQUESTED cleanup hides the stale marker immediately, before the registry row
        // is finally retired. Corrupt journals/tombstones remain strict read failures.
        if (readRetiredIdentitiesStrict(c).contains(identity)
                || readCleanupJournalStrict(c).containsKey(identity)) return null;
        for (CloneEntry entry : readAllStrict(c)) {
            if (entry.packageName.equals(packageName) && entry.userId == userId) return entry;
        }
        return null;
    }

    public static synchronized boolean recordActiveLaunch(Context c, CloneEntry entry) {
        if (c == null || entry == null || entry.packageName == null
                || entry.packageName.trim().isEmpty() || entry.userId < 0) return false;
        try {
            // Share the CloneStore monitor with cleanup intent/finalization. If marker
            // persistence wins, cleanup later removes it; if REQUESTED wins, this is denied.
            requireCloneOperational(c, entry.packageName, entry.userId);
            JSONObject o = new JSONObject();
            o.put("pkg", entry.packageName);
            o.put("uid", entry.userId);
            return prefs(c).edit().putString(KEY_ACTIVE_LAUNCH, o.toString()).commit();
        } catch (Exception ignored) { return false; }
    }

    public static CloneEntry getLastActiveLaunch(Context c) {
        try { return readLastActiveLaunchStrict(c); }
        catch (Exception ignored) { return null; }
    }

    public static VirtualHookManager.SyncSummary syncAllHooks(Context c) {
        // Location settings are applied through verified engine APIs scoped to each package/user.
        // Strict registry reads prevent corrupt data from being reported as an empty successful sync.
        // Device/SIM profile fields remain metadata until a supported scoped engine API exists.
        return VirtualHookManager.syncAllClones(c);
    }
}
