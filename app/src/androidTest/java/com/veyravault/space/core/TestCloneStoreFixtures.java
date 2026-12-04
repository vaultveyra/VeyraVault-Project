package com.veyravault.space.core;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.HashSet;
import java.util.Set;

/** Test-APK-only synthetic Clone registry fixture writer. */
final class TestCloneStoreFixtures {
    private static final String PREFS = "veyravault_clones_v2";
    private static final String KEY_CLONES = "clones_json";
    private static final String KEY_RETIRED_IDENTITIES = "retired_clone_identities_json";

    private TestCloneStoreFixtures() { }

    /** Replaces the complete synthetic registry snapshot with the supplied rows. */
    static boolean seedClones(Context context, CloneStore.CloneEntry... entries) throws Exception {
        if (context == null || entries == null) {
            throw new IllegalArgumentException("Fixture inputs are required");
        }
        JSONArray array = new JSONArray();
        Set<String> identities = new HashSet<String>();
        for (CloneStore.CloneEntry entry : entries) {
            JSONObject object = toJson(entry);
            if (!identities.add(identityKey(entry.packageName, entry.userId))) {
                throw new IllegalArgumentException("Synthetic Clone fixture contains a duplicate identity");
            }
            array.put(object);
        }
        SharedPreferences preferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        if (!preferences.edit().putString(KEY_CLONES, array.toString()).commit()) {
            throw new IllegalStateException("Synthetic Clone registry fixture could not be committed");
        }
        return true;
    }

    /** Appends or replaces one exact identity without disturbing unrelated registry rows. */
    static boolean seedClone(Context context, CloneStore.CloneEntry entry) throws Exception {
        if (context == null) throw new IllegalArgumentException("Fixture context is required");
        JSONObject replacement = toJson(entry);
        SharedPreferences preferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String raw = preferences.getString(KEY_CLONES, null);
        JSONArray array = raw == null ? new JSONArray() : new JSONArray(raw);

        int matchingIndex = -1;
        Set<String> identities = new HashSet<String>();
        for (int i = 0; i < array.length(); i++) {
            JSONObject existing = array.optJSONObject(i);
            if (existing == null) {
                throw new IllegalStateException("Existing synthetic Clone registry row is malformed");
            }
            String packageName = readPackageName(existing);
            int userId = readUserId(existing);
            if (!identities.add(identityKey(packageName, userId))) {
                throw new IllegalStateException("Existing synthetic Clone registry contains duplicate identities");
            }
            if (packageName.equals(entry.packageName) && userId == entry.userId) matchingIndex = i;
        }
        if (matchingIndex >= 0) array.put(matchingIndex, replacement);
        else array.put(replacement);

        if (!preferences.edit().putString(KEY_CLONES, array.toString()).commit()) {
            throw new IllegalStateException("Synthetic Clone registry fixture could not be committed");
        }
        return true;
    }

    /** Removes only one exact synthetic row and its corresponding test tombstone. */
    static boolean removeCloneForTest(Context context, String packageName, int userId)
            throws Exception {
        if (context == null || packageName == null || packageName.trim().isEmpty()
                || packageName.length() > 255 || userId < 0) {
            throw new IllegalArgumentException("Synthetic Clone identity is invalid");
        }
        SharedPreferences preferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String raw = preferences.getString(KEY_CLONES, null);
        if (raw == null) return false;

        JSONArray rows = new JSONArray(raw);
        JSONArray retained = new JSONArray();
        Set<String> identities = new HashSet<String>();
        boolean found = false;
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = rows.optJSONObject(i);
            if (row == null) throw new IllegalStateException("Existing synthetic Clone registry row is malformed");
            String rowPackage = readPackageName(row);
            int rowUser = readUserId(row);
            if (!identities.add(identityKey(rowPackage, rowUser))) {
                throw new IllegalStateException("Existing synthetic Clone registry contains duplicate identities");
            }
            if (rowPackage.equals(packageName) && rowUser == userId) found = true;
            else retained.put(row);
        }
        if (!found) return false;

        JSONObject retiredRoot = null;
        String retiredRaw = preferences.getString(KEY_RETIRED_IDENTITIES, null);
        if (retiredRaw != null) {
            retiredRoot = new JSONObject(retiredRaw);
            Object version = retiredRoot.opt("schemaVersion");
            if (!(version instanceof Number) || ((Number) version).intValue() != 1
                    || ((Number) version).doubleValue() != 1.0d) {
                throw new IllegalStateException("Retired identity fixture schema is invalid");
            }
            JSONArray retired = retiredRoot.optJSONArray("identities");
            if (retired == null) throw new IllegalStateException("Retired identity fixture rows are invalid");
            JSONArray retainedRetired = new JSONArray();
            Set<String> retiredKeys = new HashSet<String>();
            for (int i = 0; i < retired.length(); i++) {
                JSONObject item = retired.optJSONObject(i);
                if (item == null) throw new IllegalStateException("Retired identity fixture row is malformed");
                String retiredPackage = readPackageName(item);
                int retiredUser = readUserId(item);
                if (!retiredKeys.add(identityKey(retiredPackage, retiredUser))) {
                    throw new IllegalStateException("Retired identity fixture contains duplicates");
                }
                if (!retiredPackage.equals(packageName) || retiredUser != userId) retainedRetired.put(item);
            }
            retiredRoot.put("identities", retainedRetired);
        }

        SharedPreferences.Editor editor = preferences.edit().putString(KEY_CLONES, retained.toString());
        if (retiredRoot != null) editor.putString(KEY_RETIRED_IDENTITIES, retiredRoot.toString());
        if (!editor.commit()) throw new IllegalStateException("Synthetic Clone fixture cleanup could not be committed");
        return true;
    }

    private static JSONObject toJson(CloneStore.CloneEntry entry) throws Exception {
        if (entry == null || entry.packageName == null || entry.packageName.trim().isEmpty()
                || entry.packageName.length() > 255 || entry.userId < 0) {
            throw new IllegalArgumentException("Synthetic Clone identity is invalid");
        }
        JSONObject object = new JSONObject();
        object.put("pkg", entry.packageName);
        object.put("uid", entry.userId);
        object.put("name", entry.displayName == null ? entry.packageName : entry.displayName);
        object.put("gpsOn", entry.mockGpsEnabled);
        object.put("lat", entry.latitude);
        object.put("lng", entry.longitude);
        object.put("locLabel", entry.locationLabel == null ? "" : entry.locationLabel);
        object.put("devOn", entry.customDeviceEnabled);
        object.put("devBrand", entry.deviceBrand == null ? "" : entry.deviceBrand);
        object.put("devModel", entry.deviceModel == null ? "" : entry.deviceModel);
        JSONArray denied = new JSONArray();
        if (entry.deniedPermissions != null) {
            for (String permission : entry.deniedPermissions) denied.put(permission);
        }
        object.put("denied", denied);
        return object;
    }

    private static String readPackageName(JSONObject object) {
        Object raw = object.opt("pkg");
        if (!(raw instanceof String) || ((String) raw).trim().isEmpty()
                || ((String) raw).length() > 255) {
            throw new IllegalStateException("Synthetic Clone package identity is invalid");
        }
        return (String) raw;
    }

    private static int readUserId(JSONObject object) {
        Object raw = object.opt("uid");
        if (!(raw instanceof Number)) throw new IllegalStateException("Synthetic Clone user identity is invalid");
        double value = ((Number) raw).doubleValue();
        long longValue = ((Number) raw).longValue();
        if (Double.isNaN(value) || Double.isInfinite(value) || value != (double) longValue
                || longValue < 0L || longValue > Integer.MAX_VALUE) {
            throw new IllegalStateException("Synthetic Clone user identity is invalid");
        }
        return (int) longValue;
    }

    private static String identityKey(String packageName, int userId) {
        return packageName + "\u0000" + userId;
    }
}
