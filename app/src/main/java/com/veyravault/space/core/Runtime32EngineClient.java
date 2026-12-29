package com.veyravault.space.core;

import android.content.ContentResolver;
import android.content.Context;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;

import java.util.ArrayList;
import java.util.List;

/** Host-side, signature-checked client for the independent ARMv7 companion Engine. */
public final class Runtime32EngineClient {
    public static final String COMPANION_PACKAGE = "com.veyravault.space.runtime32";
    private static final String AUTHORITY = COMPANION_PACKAGE + ".runtime-bridge";
    private static final Uri BRIDGE_URI = Uri.parse("content://" + AUTHORITY);

    public static final class InstallReply {
        public final boolean installed;
        public final Engine.CloneInstallState state;
        public final String diagnostic;

        InstallReply(boolean installed, Engine.CloneInstallState state, String diagnostic) {
            this.installed = installed;
            this.state = state;
            this.diagnostic = diagnostic;
        }
    }

    public static final class LaunchReply {
        public final boolean launched;
        public final String failure;
        public final VirtualHookManager.LocationApplyResult locationResult;

        LaunchReply(boolean launched, String failure,
                    VirtualHookManager.LocationApplyResult locationResult) {
            this.launched = launched;
            this.failure = failure;
            this.locationResult = locationResult;
        }
    }

    /** Minimal readback metadata; deliberately excludes profile values and binding tokens. */
    public static final class RuntimeStatus {
        public final boolean available;
        public final boolean exists;
        public final boolean current;
        public final int processId;
        public final String localeStatus;
        public final String timeZoneStatus;

        RuntimeStatus(boolean available, boolean exists, boolean current, int processId,
                      String localeStatus, String timeZoneStatus) {
            this.available = available;
            this.exists = exists;
            this.current = current;
            this.processId = processId;
            this.localeStatus = localeStatus;
            this.timeZoneStatus = timeZoneStatus;
        }
    }

    private Runtime32EngineClient() { }

    public static boolean isCompanionInstalled(Context context) {
        if (context == null) return false;
        try {
            context.getPackageManager().getPackageInfo(COMPANION_PACKAGE, 0);
            return true;
        } catch (PackageManager.NameNotFoundException missing) {
            return false;
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    private static boolean hasMatchingSignature(Context context) {
        if (context == null || !isCompanionInstalled(context)) return false;
        try {
            return context.getPackageManager().checkSignatures(
                    context.getPackageName(), COMPANION_PACKAGE) == PackageManager.SIGNATURE_MATCH;
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    private static Bundle call(Context context, String method, Bundle extras) {
        if (!hasMatchingSignature(context)) return error("RUNTIME32_COMPANION_MISSING_OR_SIGNATURE_MISMATCH");
        try {
            ContentResolver resolver = context.getContentResolver();
            Bundle reply = resolver.call(BRIDGE_URI, method, null, extras);
            return reply == null ? error("RUNTIME32_EMPTY_PROVIDER_RESPONSE") : reply;
        } catch (SecurityException denied) {
            return error("RUNTIME32_BRIDGE_PERMISSION_DENIED");
        } catch (RuntimeException unavailable) {
            return error("RUNTIME32_BRIDGE_UNAVAILABLE:" + unavailable.getClass().getSimpleName());
        }
    }

    public static boolean isReady(Context context) {
        Bundle reply = call(context, Runtime32BridgeProvider.METHOD_PING, null);
        return reply.getBoolean("ok", false)
                && !reply.getBoolean("is64Bit", true)
                && reply.getBoolean("coreAvailable", false)
                && reply.getBoolean("engineReady", false)
                && "armeabi-v7a".equals(reply.getString("processAbi"));
    }

    /** Installs one pending Clone only after the host has selected ABI32 and reserved its exact ID. */
    public static InstallReply installReservedClone(Context context, CloneStore.CloneEntry entry,
                                                    CloneStore.CloneReservation reservation) {
        if (context == null || entry == null || reservation == null
                || !"armeabi-v7a".equals(entry.engineAbi)
                || !entry.packageName.equals(reservation.getPackageName())
                || entry.userId != reservation.getUserId()) {
            return new InstallReply(false, Engine.CloneInstallState.UNKNOWN,
                    "RUNTIME32_INVALID_RESERVED_CLONE");
        }
        if (!isReady(context)) {
            return new InstallReply(false, Engine.CloneInstallState.UNKNOWN,
                    "RUNTIME32_COMPANION_NOT_READY_OR_NOT_INSTALLED");
        }
        if (!synchronizePendingClone(context, entry, reservation)) {
            // Snapshot synchronization can fail after the legacy mirror was already written.
            // Roll back the exact pending identity before allowing the host reservation to release.
            boolean rolledBack = rollbackPendingClone(context, entry.packageName, entry.userId);
            return new InstallReply(false,
                    rolledBack ? Engine.CloneInstallState.ABSENT : Engine.CloneInstallState.UNKNOWN,
                    rolledBack ? "RUNTIME32_CLONE_SNAPSHOT_SYNC_FAILED_ROLLED_BACK"
                            : "RUNTIME32_SNAPSHOT_SYNC_ROLLBACK_NOT_CONFIRMED");
        }
        Bundle request = identity(entry.packageName, entry.userId);
        Bundle reply = call(context, Runtime32BridgeProvider.METHOD_INSTALL, request);
        Engine.CloneInstallState state = decodeState(reply.getString("state"));
        boolean installed = reply.getBoolean("ok", false)
                && state == Engine.CloneInstallState.INSTALLED;
        if (!installed && state == Engine.CloneInstallState.ABSENT) {
            // Do not release the host reservation until the helper confirms that its own
            // pending mirror and all Engine-scoped package data have also been rolled back.
            if (!rollbackPendingClone(context, entry.packageName, entry.userId)) {
                state = Engine.CloneInstallState.UNKNOWN;
            }
        }
        String diagnostic = reply.getString("diagnostic");
        if (diagnostic == null) diagnostic = reply.getString("error", "RUNTIME32_INSTALL_FAILED");
        if (!installed && state == Engine.CloneInstallState.UNKNOWN
                && "ABSENT".equals(reply.getString("state"))) {
            diagnostic = "RUNTIME32_PENDING_ROLLBACK_NOT_CONFIRMED";
        }
        return new InstallReply(installed, state, diagnostic);
    }

    /** Synchronizes one already-committed Clone before every launch/hook operation. */
    public static boolean synchronizeClone(Context context, CloneStore.CloneEntry entry) {
        if (context == null || entry == null || !"armeabi-v7a".equals(entry.engineAbi)
                || !isReady(context)) return false;
        try {
            CloneStore.RuntimeCloneSnapshot snapshot =
                    CloneStore.exportRuntimeCloneSnapshot(context, entry.packageName, entry.userId);
            return sendSnapshot(context, snapshot, entry.packageName, entry.userId);
        } catch (Exception invalidSnapshot) {
            return false;
        }
    }

    private static boolean synchronizePendingClone(Context context, CloneStore.CloneEntry entry,
                                                    CloneStore.CloneReservation reservation) {
        try {
            CloneStore.RuntimeCloneSnapshot snapshot =
                    CloneStore.exportRuntimeCloneSnapshotForReservation(context, entry, reservation);
            return sendSnapshot(context, snapshot, entry.packageName, entry.userId);
        } catch (Exception invalidSnapshot) {
            return false;
        }
    }

    private static boolean sendSnapshot(Context context, CloneStore.RuntimeCloneSnapshot snapshot,
                                        String packageName, int userId) throws Exception {
        Bundle request = identity(packageName, userId);
        request.putString("displayName", snapshot.clone.displayName);
        request.putBoolean("mockGpsEnabled", snapshot.clone.mockGpsEnabled);
        request.putDouble("latitude", snapshot.clone.latitude);
        request.putDouble("longitude", snapshot.clone.longitude);
        request.putString("locationLabel", snapshot.clone.locationLabel);
        request.putBoolean("customDeviceEnabled", snapshot.clone.customDeviceEnabled);
        request.putString("deviceBrand", snapshot.clone.deviceBrand);
        request.putString("deviceModel", snapshot.clone.deviceModel);
        List<String> denied = new ArrayList<>(snapshot.clone.deniedPermissions);
        request.putStringArray("deniedPermissions", denied.toArray(new String[0]));
        request.putString("globalDeviceJson", snapshot.globalDeviceJson);
        request.putBoolean("masterMockGpsEnabled", snapshot.masterMockGpsEnabled);
        request.putString("legacyProfileSnapshot",
                ProfileStore.exportRuntimeSnapshot(context, packageName, userId));
        request.putString("typedProfileSnapshot",
                ProfileDocumentStore.exportRuntimeSnapshot(context, packageName, userId));
        Bundle reply = call(context, Runtime32BridgeProvider.METHOD_SYNC_CLONE, request);
        return reply.getBoolean("ok", false)
                && userId == reply.getInt("userId", -1)
                && "armeabi-v7a".equals(reply.getString("engineAbi"));
    }

    public static Engine.CloneInstallState getCloneInstallState(
            Context context, String packageName, int userId) {
        Bundle reply = call(context, Runtime32BridgeProvider.METHOD_QUERY, identity(packageName, userId));
        return decodeState(reply.getString("state"));
    }

    public static boolean isCloneConfirmedAbsent(Context context, String packageName, int userId) {
        if (context == null || packageName == null || packageName.trim().isEmpty() || userId < 0)
            return false;
        // Engine resolves committed Clone rows AND durable pending reservations. A missing,
        // malformed or ambiguous route returns UNKNOWN instead of querying the wrong 64-bit Core.
        return Engine.getCloneInstallState(packageName, userId) == Engine.CloneInstallState.ABSENT;
    }

    /**
     * Resolves the Engine assigned to an exact pending reservation.
     * Null means the reservation journal is unreadable or ambiguous and must remain blocked.
     */
    public static Boolean isRuntime32Reservation(
            Context context, CloneStore.CloneReservation reservation) {
        if (context == null || reservation == null) return null;
        try {
            String abi = CloneStore.readEngineAbiForIdentityOrReservationStrict(
                    context, reservation.getPackageName(), reservation.getUserId());
            return "armeabi-v7a".equals(abi);
        } catch (Exception unreadableOrAmbiguousReservation) {
            return null;
        }
    }

    public static boolean isRuntime32Clone(CloneStore.CloneEntry entry) {
        return entry != null && "armeabi-v7a".equals(entry.engineAbi);
    }

    public static LaunchReply launchClone(Context context, CloneStore.CloneEntry entry) {
        if (!synchronizeClone(context, entry))
            return new LaunchReply(false, "RUNTIME32_CLONE_PROFILE_SYNC_FAILED", null);
        Bundle reply = call(context, Runtime32BridgeProvider.METHOD_LAUNCH,
                identity(entry.packageName, entry.userId));
        VirtualHookManager.LocationApplyResult location =
                decodeLocationResult(reply, entry.packageName, entry.userId);
        return new LaunchReply(reply.getBoolean("ok", false),
                reply.getString("failure", reply.getString("error")), location);
    }

    /** Read-only helper-side proof of the exact 32-bit Clone Worker binding. */
    public static RuntimeStatus readRuntimeStatus(Context context, String packageName, int userId) {
        if (context == null || packageName == null || packageName.trim().isEmpty() || userId < 0)
            return new RuntimeStatus(false, false, false, -1, "UNKNOWN", "UNKNOWN");
        Bundle reply = call(context, Runtime32BridgeProvider.METHOD_READ_PROFILE_STATUS,
                identity(packageName, userId));
        boolean available = reply.getBoolean("ok", false);
        return new RuntimeStatus(available, reply.getBoolean("exists", false),
                reply.getBoolean("current", false), reply.getInt("processId", -1),
                reply.getString("localeStatus", "UNKNOWN"),
                reply.getString("timeZoneStatus", "UNKNOWN"));
    }

    public static boolean stopClone(Context context, String packageName, int userId) {
        Bundle reply = call(context, Runtime32BridgeProvider.METHOD_STOP,
                identity(packageName, userId));
        return reply.getBoolean("ok", false);
    }

    public static boolean clearCloneData(Context context, String packageName, int userId) {
        Bundle reply = call(context, Runtime32BridgeProvider.METHOD_CLEAR,
                identity(packageName, userId));
        return reply.getBoolean("ok", false);
    }

    /** Removes a committed Clone in the helper and records its own retirement tombstone. */
    public static boolean uninstallClone(Context context, String packageName, int userId) {
        Bundle reply = call(context, Runtime32BridgeProvider.METHOD_UNINSTALL,
                identity(packageName, userId));
        return reply.getBoolean("ok", false) && reply.getBoolean("engineAbsent", false);
    }

    /** Rolls back a not-yet-committed reservation without creating a permanent helper tombstone. */
    public static boolean rollbackPendingClone(Context context, String packageName, int userId) {
        Bundle reply = call(context, Runtime32BridgeProvider.METHOD_ROLLBACK,
                identity(packageName, userId));
        return reply.getBoolean("ok", false) && reply.getBoolean("engineAbsent", false);
    }

    public static VirtualHookManager.LocationApplyResult syncCloneHooksDetailed(
            Context context, String packageName, int userId) {
        if (!synchronizeExistingIdentity(context, packageName, userId)) return null;
        Bundle reply = call(context, Runtime32BridgeProvider.METHOD_SYNC_HOOKS,
                identity(packageName, userId));
        if (!reply.getBoolean("ok", false)) return null;
        return decodeLocationResult(reply, packageName, userId);
    }

    public static boolean syncCloneHooks(Context context, String packageName, int userId) {
        VirtualHookManager.LocationApplyResult result =
                syncCloneHooksDetailed(context, packageName, userId);
        return result != null && result.status != VirtualHookManager.LocationStatus.FAILED;
    }

    private static boolean synchronizeExistingIdentity(Context context, String packageName, int userId) {
        try {
            for (CloneStore.CloneEntry entry : CloneStore.readAllStrict(context)) {
                if (packageName.equals(entry.packageName) && userId == entry.userId
                        && "armeabi-v7a".equals(entry.engineAbi)) {
                    return synchronizeClone(context, entry);
                }
            }
        } catch (Exception ignored) {
            // Strict registry failures must not be treated as an empty successful sync.
        }
        return false;
    }

    private static VirtualHookManager.LocationApplyResult decodeLocationResult(
            Bundle reply, String packageName, int userId) {
        if (reply == null) return null;
        String rawStatus = reply.getString("locationStatus");
        if (rawStatus == null) return null;
        try {
            VirtualHookManager.LocationStatus status =
                    VirtualHookManager.LocationStatus.valueOf(rawStatus);
            ProfileResolver.Source enabled = decodeSource(reply.getString("enabledSource"));
            ProfileResolver.Source latitude = decodeSource(reply.getString("latitudeSource"));
            ProfileResolver.Source longitude = decodeSource(reply.getString("longitudeSource"));
            String detail = reply.getString("locationDetail", "");
            return VirtualHookManager.LocationApplyResult.bindToClone(
                    packageName, userId,
                    new VirtualHookManager.LocationApplyResult(
                            status, detail, enabled, latitude, longitude));
        } catch (RuntimeException invalid) {
            return null;
        }
    }

    private static ProfileResolver.Source decodeSource(String raw) {
        if (raw == null || "NONE".equals(raw)) return null;
        try { return ProfileResolver.Source.valueOf(raw); }
        catch (RuntimeException invalid) { return null; }
    }

    private static Engine.CloneInstallState decodeState(String raw) {
        if (raw == null) return Engine.CloneInstallState.UNKNOWN;
        try { return Engine.CloneInstallState.valueOf(raw); }
        catch (RuntimeException invalid) { return Engine.CloneInstallState.UNKNOWN; }
    }

    private static Bundle identity(String packageName, int userId) {
        Bundle out = new Bundle();
        out.putString("packageName", packageName);
        out.putInt("userId", userId);
        return out;
    }

    private static Bundle error(String code) {
        Bundle out = new Bundle();
        out.putBoolean("ok", false);
        out.putString("error", code);
        return out;
    }
}
