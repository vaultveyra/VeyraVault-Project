package com.veyravault.space.core;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Stores only verified per-Clone runtime status metadata.
 * All public status operations serialize on CloneStore.class so Worker begin-binding, status writes,
 * cleanup, and UI reads share one lock order and cannot invert Provider/Store locks.
 * No profile values, credentials, accounts, sessions, package data or network identifiers are stored.
 */
public final class ProfileRuntimeStatusStore {
    private static final String PREFS = "veyra_profile_runtime_status_v1";
    private static final String KEY = "runtime_status_json";
    private static final int SCHEMA_VERSION = 1;

    public static final class Snapshot {
        public final boolean exists;
        public final boolean current;
        public final long profileRevision;
        public final long updatedAt;
        public final String processName;
        /** Actual host Worker PID obtained from Binder by the Provider, never caller extras. */
        public final int processId;
        /** Fresh UUID for one target Application binding within the Worker. */
        public final String processBindingToken;
        public final Map<String, ProfileFieldRegistry.ApplyStatus> statuses;

        private Snapshot(boolean exists, boolean current, long profileRevision,
                         long updatedAt, String processName, int processId,
                         String processBindingToken,
                         Map<String, ProfileFieldRegistry.ApplyStatus> statuses) {
            this.exists = exists;
            this.current = current;
            this.profileRevision = profileRevision;
            this.updatedAt = updatedAt;
            this.processName = processName;
            this.processId = processId;
            this.processBindingToken = processBindingToken;
            this.statuses = Collections.unmodifiableMap(new LinkedHashMap<>(statuses));
        }

        static Snapshot empty(long currentRevision) {
            return new Snapshot(false, false, currentRevision, 0L, null, -1, null,
                    Collections.<String, ProfileFieldRegistry.ApplyStatus>emptyMap());
        }
    }

    private ProfileRuntimeStatusStore() { }

    public static boolean record(Context context, String packageName, int userId,
                                              long profileRevision, String profileFingerprint,
                                              String processName, int processId,
                                              String processBindingToken,
                                              Map<String, ProfileFieldRegistry.ApplyStatus> statuses) {
        synchronized (CloneStore.class) {
            if (context == null || !validIdentity(packageName, userId) || profileRevision < 0
                    || !ProfileRuntimeFingerprint.isValid(profileFingerprint)
                    || processName == null || processName.trim().isEmpty()
                    || processName.length() > 255 || processId <= 0
                    || !ProfileRuntimeBindingRegistry.isValidBindingToken(processBindingToken)
                    || !ProfileRuntimeBindingRegistry.matchesLatestForClone(processId, packageName, userId,
                            processName, processBindingToken)
                    || statuses == null || statuses.isEmpty()) return false;
            try {
                long currentRevision = ProfileDocumentStore.readRevisionStrict(context);
                if (currentRevision != profileRevision) return false;
                String currentFingerprint = currentRuntimeFingerprint(context, packageName, userId);
                long verifiedRevision = ProfileDocumentStore.readRevisionStrict(context);
                if (verifiedRevision != currentRevision
                        || !ProfileRuntimeFingerprint.matches(profileFingerprint, currentFingerprint)) return false;
                JSONObject root = readRoot(context);
                if (root == null) return false;
                JSONObject profiles = root.optJSONObject("profiles");
                if (profiles == null) profiles = new JSONObject();

                JSONObject fields = new JSONObject();
                for (Map.Entry<String, ProfileFieldRegistry.ApplyStatus> entry : statuses.entrySet()) {
                    String key = entry.getKey();
                    ProfileFieldRegistry.Field definition = ProfileFieldRegistry.get(key);
                    ProfileFieldRegistry.ApplyStatus status = entry.getValue();
                    if (definition == null
                            || definition.capability != ProfileFieldRegistry.Capability.PROCESS_SCOPED
                            || (status != ProfileFieldRegistry.ApplyStatus.APPLIED
                                && status != ProfileFieldRegistry.ApplyStatus.FAILED
                                && status != ProfileFieldRegistry.ApplyStatus.NOT_TESTED)) return false;
                    fields.put(key, status.name());
                }

                JSONObject profile = new JSONObject();
                profile.put("packageName", packageName);
                profile.put("userId", userId);
                profile.put("profileRevision", profileRevision);
                // Persist only a digest of effective Locale/Time Zone, never the raw values.
                profile.put("profileFingerprint", profileFingerprint);
                profile.put("updatedAt", System.currentTimeMillis());
                profile.put("processName", processName);
                profile.put("processId", processId);
                profile.put("processBindingToken", processBindingToken);
                profile.put("fields", fields);
                profiles.put(cloneKey(packageName, userId), profile);
                root.put("schemaVersion", SCHEMA_VERSION);
                root.put("profiles", profiles);
                return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                        .edit().putString(KEY, root.toString()).commit();
            } catch (Exception invalid) {
                return false;
            }
    
        }
    }

    /** Removes only one exact Clone's readback metadata; does not affect any other identity. */
    public static boolean remove(Context context, String packageName, int userId) {
        synchronized (CloneStore.class) {
            if (context == null || !validIdentity(packageName, userId)) return false;
            try {
                JSONObject root = readRoot(context);
                if (root == null) return false;
                Object rawVersion = root.opt("schemaVersion");
                if (rawVersion != null && (!(rawVersion instanceof Number)
                        || Double.compare(((Number) rawVersion).doubleValue(), SCHEMA_VERSION) != 0)) {
                    return false;
                }
                Object rawProfiles = root.opt("profiles");
                if (rawProfiles == null) return true;
                if (!(rawProfiles instanceof JSONObject)) return false;
                JSONObject profiles = (JSONObject) rawProfiles;
                String identity = cloneKey(packageName, userId);
                Object rawProfile = profiles.opt(identity);
                if (rawProfile == null) return true;
                if (!(rawProfile instanceof JSONObject)) return false;
                JSONObject profile = (JSONObject) rawProfile;
                Object storedPackage = profile.opt("packageName");
                Object storedUserId = profile.opt("userId");
                if (!(storedPackage instanceof String) || !packageName.equals(storedPackage)
                        || !(storedUserId instanceof Number)
                        || Double.compare(((Number) storedUserId).doubleValue(), (double) userId) != 0) {
                    return false;
                }
                profiles.remove(identity);
                if (profiles.length() == 0) root.remove("profiles");
                else root.put("profiles", profiles);
                return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                        .edit().putString(KEY, root.toString()).commit();
            } catch (Exception invalidOrCorrupt) {
                return false;
            }
    
        }
    }

    public static Snapshot read(Context context, String packageName, int userId) {
        synchronized (CloneStore.class) {
            if (context == null || !validIdentity(packageName, userId)) {
                return Snapshot.empty(-1L);
            }
            try {
                long currentRevision = ProfileDocumentStore.readRevisionStrict(context);
                JSONObject root = readRoot(context);
                if (root == null) return Snapshot.empty(currentRevision);
                JSONObject profiles = root.optJSONObject("profiles");
                if (profiles == null) return Snapshot.empty(currentRevision);
                JSONObject profile = profiles.optJSONObject(cloneKey(packageName, userId));
                if (profile == null
                        || !packageName.equals(profile.optString("packageName", ""))
                        || profile.optInt("userId", -1) != userId) return Snapshot.empty(currentRevision);

                long revision = profile.optLong("profileRevision", -1L);
                long updatedAt = profile.optLong("updatedAt", 0L);
                String processName = profile.optString("processName", null);
                int processId = profile.optInt("processId", -1);
                String processBindingToken = profile.optString("processBindingToken", null);
                String storedFingerprint = profile.optString("profileFingerprint", null);
                JSONObject fields = profile.optJSONObject("fields");
                if (revision < 0 || updatedAt <= 0 || processName == null || fields == null) {
                    return Snapshot.empty(currentRevision);
                }
                // Legacy name-only entries cannot prove which Worker PID/Binding produced the readback.
                if (processId <= 0 || !ProfileRuntimeBindingRegistry.isValidBindingToken(processBindingToken)) {
                    return new Snapshot(true, false, revision, updatedAt, processName, processId,
                            processBindingToken,
                            Collections.<String, ProfileFieldRegistry.ApplyStatus>emptyMap());
                }
                // A new bind for this PID (or Provider process restart) invalidates the old readback.
                if (!ProfileRuntimeBindingRegistry.matchesLatestForClone(processId, packageName, userId,
                        processName, processBindingToken)) {
                    return new Snapshot(true, false, revision, updatedAt, processName, processId,
                            processBindingToken,
                            Collections.<String, ProfileFieldRegistry.ApplyStatus>emptyMap());
                }
                // The document revision is global across Global and every Clone. This status only
                // certifies the effective process-scoped Locale/Time Zone values, so an unrelated
                // edit must not invalidate this Clone's readback. Reject impossible future revisions;
                // the fingerprint below determines whether the verified runtime values still match.
                if (revision > currentRevision || !ProfileRuntimeFingerprint.isValid(storedFingerprint)) {
                    return new Snapshot(true, false, revision, updatedAt, processName, processId,
                            processBindingToken,
                            Collections.<String, ProfileFieldRegistry.ApplyStatus>emptyMap());
                }
                String currentFingerprint = currentRuntimeFingerprint(context, packageName, userId);
                long verifiedRevision = ProfileDocumentStore.readRevisionStrict(context);
                if (verifiedRevision != currentRevision
                        || !ProfileRuntimeFingerprint.matches(storedFingerprint, currentFingerprint)) {
                    return new Snapshot(true, false, revision, updatedAt, processName, processId,
                            processBindingToken,
                            Collections.<String, ProfileFieldRegistry.ApplyStatus>emptyMap());
                }

                Map<String, ProfileFieldRegistry.ApplyStatus> decoded = new LinkedHashMap<>();
                java.util.Iterator<String> keys = fields.keys();
                while (keys.hasNext()) {
                    String key = keys.next();
                    ProfileFieldRegistry.Field definition = ProfileFieldRegistry.get(key);
                    if (definition == null
                            || definition.capability != ProfileFieldRegistry.Capability.PROCESS_SCOPED) {
                        return Snapshot.empty(currentRevision);
                    }
                    String raw = fields.optString(key, null);
                    try {
                        ProfileFieldRegistry.ApplyStatus status =
                                ProfileFieldRegistry.ApplyStatus.valueOf(raw);
                        if (status != ProfileFieldRegistry.ApplyStatus.APPLIED
                                && status != ProfileFieldRegistry.ApplyStatus.FAILED
                                && status != ProfileFieldRegistry.ApplyStatus.NOT_TESTED) {
                            return Snapshot.empty(currentRevision);
                        }
                        decoded.put(key, status);
                    } catch (RuntimeException invalid) {
                        return Snapshot.empty(currentRevision);
                    }
                }
                return new Snapshot(true, true, revision, updatedAt, processName, processId,
                        processBindingToken, decoded);
            } catch (Exception invalid) {
                return Snapshot.empty(-1L);
            }
    
        }
    }

    private static String currentRuntimeFingerprint(Context context, String packageName, int userId)
            throws Exception {
        ProfileResolver.ResolvedProfile current = ProfileRuntimeProvider.resolveMergedProfile(
                context, packageName, userId, null);
        return ProfileRuntimeFingerprint.compute(current);
    }

    private static JSONObject readRoot(Context context) throws JSONException {
        SharedPreferences preferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String raw = preferences.getString(KEY, null);
        if (raw == null || raw.trim().isEmpty()) return new JSONObject();
        JSONObject root = new JSONObject(raw);
        int version = root.optInt("schemaVersion", SCHEMA_VERSION);
        if (version != SCHEMA_VERSION) return null;
        return root;
    }

    private static boolean validIdentity(String packageName, int userId) {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0
                || packageName.length() > 255) return false;
        for (int i = 0; i < packageName.length(); i++) {
            char c = packageName.charAt(i);
            if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
                    || (c >= '0' && c <= '9') || c == '.' || c == '_')) return false;
        }
        return true;
    }

    private static String cloneKey(String packageName, int userId) {
        return packageName + "#" + userId;
    }
}
