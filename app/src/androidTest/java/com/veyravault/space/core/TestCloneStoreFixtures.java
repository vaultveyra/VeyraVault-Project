package com.veyravault.space.core;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Test-APK-only fixture writer. It seeds synthetic Clone registry rows directly into
 * isolated instrumentation preferences; no production insertion API is exposed.
 */
final class TestCloneStoreFixtures {
    private static final String PREFS = "veyravault_clones_v2";
    private static final String KEY_CLONES = "clones_json";

    private TestCloneStoreFixtures() { }

    static boolean seedClones(Context context, CloneStore.CloneEntry... entries) throws Exception {
        if (context == null || entries == null) throw new IllegalArgumentException("Fixture inputs are required");
        JSONArray array = new JSONArray();
        for (CloneStore.CloneEntry entry : entries) {
            if (entry == null || entry.packageName == null || entry.packageName.trim().isEmpty()
                    || entry.userId < 0) {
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
            array.put(object);
        }
        SharedPreferences preferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        if (!preferences.edit().putString(KEY_CLONES, array.toString()).commit()) {
            throw new IllegalStateException("Synthetic Clone registry fixture could not be committed");
        }
        return true;
    }

    static boolean seedClone(Context context, CloneStore.CloneEntry entry) throws Exception {
        return seedClones(context, entry);
    }
}
