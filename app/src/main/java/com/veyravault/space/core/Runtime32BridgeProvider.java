package com.veyravault.space.core;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Binder;
import android.os.Bundle;
import android.os.Process;

import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Signature-protected control plane for the isolated ARMv7 companion Engine.
 *
 * The companion keeps its own BlackBox process and private data root. Only one exact
 * main-app Clone and the two filtered profile snapshots are synchronized into it.
 * The main app remains the authoritative Clone registry and reservation owner.
 */
public final class Runtime32BridgeProvider extends ContentProvider {
    public static final String METHOD_PING = "runtime32Ping";
    public static final String METHOD_SYNC_CLONE = "runtime32SyncClone";
    public static final String METHOD_INSTALL = "runtime32Install";
    public static final String METHOD_QUERY = "runtime32Query";
    public static final String METHOD_LAUNCH = "runtime32Launch";
    public static final String METHOD_STOP = "runtime32Stop";
    public static final String METHOD_CLEAR = "runtime32Clear";
    public static final String METHOD_UNINSTALL = "runtime32Uninstall";
    public static final String METHOD_ROLLBACK = "runtime32RollbackPending";
    public static final String METHOD_SYNC_HOOKS = "runtime32SyncHooks";
    public static final String METHOD_READ_PROFILE_STATUS = "runtime32ReadProfileStatus";

    @Override public boolean onCreate() {
        return getContext() != null;
    }

    @Override public Bundle call(String method, String arg, Bundle extras) {
        Bundle response = new Bundle();
        Context context = getContext();
        if (context == null || !"com.veyravault.space.runtime32".equals(context.getPackageName())
                || !ProcessUtils.isMainProcess(context)) {
            return failure("RUNTIME32_PROVIDER_PROCESS_INVALID");
        }
        if (!isTrustedMainAppCaller(context)) {
            return failure("RUNTIME32_CALLER_NOT_AUTHORIZED");
        }

        if (METHOD_PING.equals(method)) return ping();
        // Mirror writes share the companion FIFO with install, launch, cleanup and hooks.
        if (METHOD_SYNC_CLONE.equals(method)) {
            if (extras == null) return failure("RUNTIME32_SYNC_REQUEST_MISSING");
            return runEngine(() -> synchronizeClone(context, extras));
        }
        if (extras == null) return failure("RUNTIME32_REQUEST_MISSING");

        final String packageName = extras.getString("packageName");
        final int userId = extras.getInt("userId", -1);
        if (packageName == null || packageName.trim().isEmpty() || userId < 0) {
            return failure("RUNTIME32_CLONE_IDENTITY_INVALID");
        }

        try {
            if (METHOD_INSTALL.equals(method)) {
                return runEngine(() -> install(context, packageName, userId));
            }
            if (METHOD_QUERY.equals(method)) {
                return runEngine(() -> query(packageName, userId));
            }
            if (METHOD_LAUNCH.equals(method)) {
                return runEngine(() -> launch(context, packageName, userId));
            }
            if (METHOD_STOP.equals(method)) {
                return runEngine(() -> {
                    boolean stopped = Engine.stopClone(packageName, userId);
                    return result(stopped, stopped ? "STOP_REQUESTED" : "STOP_NOT_CONFIRMED");
                });
            }
            if (METHOD_CLEAR.equals(method)) {
                return runEngine(() -> result(Engine.clearCloneData(packageName, userId),
                        "CLEAR_COMPLETED_OR_FAILED"));
            }
            if (METHOD_UNINSTALL.equals(method)) {
                return runEngine(() -> remove(context, packageName, userId, false));
            }
            if (METHOD_ROLLBACK.equals(method)) {
                return runEngine(() -> remove(context, packageName, userId, true));
            }
            if (METHOD_SYNC_HOOKS.equals(method)) {
                return runEngine(() -> syncHooks(context, packageName, userId));
            }
            if (METHOD_READ_PROFILE_STATUS.equals(method)) {
                return runEngine(() -> readProfileStatus(context, packageName, userId));
            }
            return failure("RUNTIME32_METHOD_UNSUPPORTED");
        } catch (Exception error) {
            return failure("RUNTIME32_OPERATION_FAILED:" + error.getClass().getSimpleName());
        }
    }

    private boolean isTrustedMainAppCaller(Context context) {
        int callingUid = Binder.getCallingUid();
        if (callingUid <= 0 || callingUid == Process.myUid()) return false;
        String[] packages = context.getPackageManager().getPackagesForUid(callingUid);
        if (packages == null) return false;
        for (String packageName : packages) {
            if (!"com.veyravault.space".equals(packageName)
                    && !"com.veyravault.space.instrumentation".equals(packageName)) continue;
            try {
                if (context.getPackageManager().getApplicationInfo(packageName, 0).uid != callingUid)
                    continue;
                if (context.getPackageManager().checkSignatures(
                        packageName, context.getPackageName()) == PackageManager.SIGNATURE_MATCH) {
                    return true;
                }
            } catch (PackageManager.NameNotFoundException ignored) {
                // A package disappearing during the authorization check is rejected.
            }
        }
        return false;
    }

    private Bundle ping() {
        try {
            HostCpuCompatibility.Snapshot hostSnapshot = HostCpuCompatibility.snapshot();
            NativeAbiPolicy.HostBitness bitness = hostSnapshot.processBitness;
            String abi = hostSnapshot.primaryAbi;
            boolean coreAvailable = Engine.getCore() != null;
            boolean ready = coreAvailable && Engine.isCreateInvocationCompleted();
            Bundle out = new Bundle();
            out.putBoolean("ok", bitness == NativeAbiPolicy.HostBitness.BIT_32
                    && "armeabi-v7a".equals(abi) && ready);
            out.putBoolean("is64Bit", bitness == NativeAbiPolicy.HostBitness.BIT_64);
            out.putBoolean("coreAvailable", coreAvailable);
            out.putBoolean("engineReady", ready);
            out.putString("processAbi", abi == null ? "unknown" : abi);
            out.putString("diagnostic", Engine.getBootstrapDiagnostic());
            return out;
        } catch (Throwable failure) {
            return failure("RUNTIME32_PING_FAILED:" + failure.getClass().getSimpleName());
        }
    }

    private Bundle synchronizeClone(Context context, Bundle extras) {
        if (extras == null) return failure("RUNTIME32_SYNC_REQUEST_MISSING");
        String packageName = extras.getString("packageName");
        int userId = extras.getInt("userId", -1);
        if (packageName == null || packageName.trim().isEmpty() || userId < 0)
            return failure("RUNTIME32_SYNC_IDENTITY_INVALID");

        String legacySnapshot = extras.getString("legacyProfileSnapshot");
        String typedSnapshot = extras.getString("typedProfileSnapshot");
        if (legacySnapshot == null || typedSnapshot == null)
            return failure("RUNTIME32_PROFILE_SNAPSHOT_MISSING");

        // Publish the exact profiles first. The Clone row is committed last, so no
        // target process can start with a partially synchronized identity.
        if (!ProfileStore.synchronizeRuntimeSnapshot(context, legacySnapshot))
            return failure("RUNTIME32_LEGACY_PROFILE_SYNC_FAILED");
        if (!ProfileDocumentStore.synchronizeRuntimeSnapshot(context, typedSnapshot))
            return failure("RUNTIME32_TYPED_PROFILE_SYNC_FAILED");

        CloneStore.CloneEntry entry = new CloneStore.CloneEntry();
        entry.packageName = packageName;
        entry.userId = userId;
        entry.engineAbi = "host";
        entry.displayName = extras.getString("displayName", packageName);
        entry.mockGpsEnabled = extras.getBoolean("mockGpsEnabled", false);
        entry.latitude = extras.getDouble("latitude", 0d);
        entry.longitude = extras.getDouble("longitude", 0d);
        entry.locationLabel = extras.getString("locationLabel", "");
        entry.customDeviceEnabled = extras.getBoolean("customDeviceEnabled", false);
        entry.deviceBrand = extras.getString("deviceBrand", "");
        entry.deviceModel = extras.getString("deviceModel", "");
        String[] denied = extras.getStringArray("deniedPermissions");
        if (denied != null) {
            for (String permission : denied) {
                if (permission == null || permission.trim().isEmpty())
                    return failure("RUNTIME32_DENIED_PERMISSION_INVALID");
                entry.deniedPermissions.add(permission);
            }
        }
        String globalDeviceJson = extras.getString("globalDeviceJson");
        boolean masterGps = extras.getBoolean("masterMockGpsEnabled", true);
        if (!CloneStore.synchronizeRuntimeClone(context, entry, globalDeviceJson, masterGps))
            return failure("RUNTIME32_CLONE_REGISTRY_SYNC_FAILED");

        Bundle out = new Bundle();
        out.putBoolean("ok", true);
        out.putString("engineAbi", "armeabi-v7a");
        out.putInt("userId", userId);
        return out;
    }

    private Bundle install(Context context, String packageName, int userId) {
        try {
            NativeAbiPreflight.Result preflight =
                    NativeAbiPreflight.inspectInstalledPackage(context, packageName);
            if (!preflight.isAllowed()) {
                Bundle denied = failure("RUNTIME32_PREFLIGHT_BLOCKED:" + preflight.getDiagnosticCode());
                denied.putString("diagnostic", preflight.getUserMessage(false));
                return denied;
            }
            boolean installed = Engine.installPackageAsUser(context, packageName, userId, preflight);
            Engine.CloneInstallState state = Engine.getCloneInstallState(packageName, userId);
            Bundle out = new Bundle();
            out.putBoolean("ok", installed && state == Engine.CloneInstallState.INSTALLED);
            out.putString("state", state.name());
            out.putString("diagnostic", Engine.getLastInstallDiagnostic());
            return out;
        } catch (Exception error) {
            return failure("RUNTIME32_INSTALL_FAILED:" + error.getClass().getSimpleName());
        }
    }

    private Bundle query(String packageName, int userId) {
        Engine.CloneInstallState state = Engine.getCloneInstallState(packageName, userId);
        Bundle out = new Bundle();
        out.putBoolean("ok", state != Engine.CloneInstallState.UNKNOWN);
        out.putString("state", state.name());
        return out;
    }

    private Bundle launch(Context context, String packageName, int userId) {
        try {
            CloneStore.CloneEntry entry = findLocalClone(context, packageName, userId);
            if (entry == null) return failure("RUNTIME32_CLONE_NOT_SYNCHRONIZED");
            try {
                CloneStore.requireCloneOperational(context, packageName, userId);
            } catch (Exception cleanup) {
                return failure("RUNTIME32_CLONE_CLEANUP_IN_PROGRESS");
            }
            Engine.CloneLaunchResult launched = Engine.launchCloneDetailed(context, entry);
            Bundle out = new Bundle();
            out.putBoolean("ok", launched.launched);
            out.putString("failure", launched.failure);
            if (launched.locationResult != null) {
                out.putString("locationStatus", launched.locationResult.status.name());
                out.putString("locationDetail", launched.locationResult.detail);
                out.putString("enabledSource", sourceName(launched.locationResult.enabledSource));
                out.putString("latitudeSource", sourceName(launched.locationResult.latitudeSource));
                out.putString("longitudeSource", sourceName(launched.locationResult.longitudeSource));
            }
            return out;
        } catch (Exception error) {
            return failure("RUNTIME32_LAUNCH_FAILED:" + error.getClass().getSimpleName());
        }
    }

    private Bundle remove(Context context, String packageName, int userId, boolean pendingRollback) {
        boolean absent = Engine.isCloneConfirmedAbsent(packageName, userId);
        if (!absent) {
            boolean uninstallReturned = Engine.uninstallClone(packageName, userId);
            absent = uninstallReturned && Engine.isCloneConfirmedAbsent(packageName, userId);
        }
        if (!absent) return failure("RUNTIME32_UNINSTALL_ABSENCE_UNCONFIRMED");

        boolean typedRemoved = ProfileDocumentStore.removeCloneDocument(context, packageName, userId);
        boolean legacyRemoved = ProfileStore.removeCloneOverride(context, packageName, userId);
        boolean statusRemoved = ProfileRuntimeStatusStore.remove(context, packageName, userId);
        boolean rowRemoved = pendingRollback
                ? CloneStore.rollbackSynchronizedCloneAfterConfirmedAbsence(
                        context, packageName, userId, true)
                : CloneStore.removeClone(context, packageName, userId);

        Bundle out = new Bundle();
        out.putBoolean("ok", typedRemoved && legacyRemoved && statusRemoved && rowRemoved);
        out.putBoolean("engineAbsent", true);
        out.putBoolean("typedProfileRemoved", typedRemoved);
        out.putBoolean("legacyProfileRemoved", legacyRemoved);
        out.putBoolean("runtimeStatusRemoved", statusRemoved);
        out.putBoolean("cloneRowRemoved", rowRemoved);
        return out;
    }

    /**
     * Read-only proof that the exact helper Clone has a current Worker-bound profile readback.
     * Only symbolic apply statuses, a Binder-captured PID and booleans leave the companion;
     * profile values, binding tokens and application data are never exposed.
     */
    private Bundle readProfileStatus(Context context, String packageName, int userId) {
        try {
            if (findLocalClone(context, packageName, userId) == null)
                return failure("RUNTIME32_CLONE_NOT_SYNCHRONIZED");
            ProfileRuntimeStatusStore.Snapshot snapshot =
                    ProfileRuntimeStatusStore.read(context, packageName, userId);
            Bundle out = new Bundle();
            out.putBoolean("ok", true);
            out.putBoolean("exists", snapshot.exists);
            out.putBoolean("current", snapshot.current);
            out.putInt("processId", snapshot.processId);
            out.putString("localeStatus", statusName(snapshot.statuses.get("localeTag")));
            out.putString("timeZoneStatus", statusName(snapshot.statuses.get("timeZoneId")));
            return out;
        } catch (Exception failure) {
            return failure("RUNTIME32_PROFILE_STATUS_READ_FAILED:"
                    + failure.getClass().getSimpleName());
        }
    }

    private static String statusName(ProfileFieldRegistry.ApplyStatus status) {
        return status == null ? "UNKNOWN" : status.name();
    }

    private Bundle syncHooks(Context context, String packageName, int userId) throws Exception {
        CloneStore.CloneEntry entry = findLocalClone(context, packageName, userId);
        if (entry == null) return failure("RUNTIME32_CLONE_NOT_SYNCHRONIZED");
        VirtualHookManager.LocationApplyResult result =
                VirtualHookManager.syncCloneHooks(context, entry);
        Bundle out = new Bundle();
        out.putBoolean("ok", result.status != VirtualHookManager.LocationStatus.FAILED);
        out.putString("locationStatus", result.status.name());
        out.putString("locationDetail", result.detail);
        out.putString("enabledSource", sourceName(result.enabledSource));
        out.putString("latitudeSource", sourceName(result.latitudeSource));
        out.putString("longitudeSource", sourceName(result.longitudeSource));
        return out;
    }

    private static CloneStore.CloneEntry findLocalClone(Context context, String packageName, int userId)
            throws Exception {
        for (CloneStore.CloneEntry entry : CloneStore.readAllStrict(context)) {
            if (packageName.equals(entry.packageName) && userId == entry.userId) return entry;
        }
        return null;
    }

    private static String sourceName(ProfileResolver.Source source) {
        return source == null ? "NONE" : source.name();
    }

    private static Bundle result(boolean ok, String diagnostic) {
        Bundle out = new Bundle();
        out.putBoolean("ok", ok);
        out.putString("diagnostic", diagnostic);
        return out;
    }

    private static Bundle failure(String code) {
        Bundle out = new Bundle();
        out.putBoolean("ok", false);
        out.putString("error", code == null ? "RUNTIME32_UNKNOWN_FAILURE" : code);
        return out;
    }

    private static <T> Bundle runEngine(Callable<T> operation) {
        final CountDownLatch latch = new CountDownLatch(1);
        final AtomicReference<T> value = new AtomicReference<>();
        final AtomicReference<Throwable> failure = new AtomicReference<>();
        // This Provider call runs on a Binder thread. Do not route its completion
        // through EngineOperationQueue's main-thread callback: the Binder caller is
        // waiting here, and a busy companion main looper must not turn a completed
        // Engine operation into a false 180-second timeout.
        try {
            EngineOperationQueue.execute(() -> {
                try {
                    value.set(operation.call());
                } catch (Throwable error) {
                    failure.set(error);
                } finally {
                    latch.countDown();
                }
            });
        } catch (RuntimeException rejected) {
            return failure("RUNTIME32_ENGINE_QUEUE_REJECTED:"
                    + rejected.getClass().getSimpleName());
        }
        try {
            if (!latch.await(180, TimeUnit.SECONDS)) return failure("RUNTIME32_ENGINE_TIMEOUT");
            if (failure.get() != null)
                return failure("RUNTIME32_ENGINE_OPERATION_FAILED:"
                        + failure.get().getClass().getSimpleName());
            Object result = value.get();
            if (!(result instanceof Bundle)) return failure("RUNTIME32_ENGINE_RESULT_INVALID");
            return (Bundle) result;
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            return failure("RUNTIME32_ENGINE_OPERATION_INTERRUPTED");
        }
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection,
                                  String[] selectionArgs, String sortOrder) { return null; }
    @Override public String getType(Uri uri) { return null; }
    @Override public Uri insert(Uri uri, ContentValues values) { return null; }
    @Override public int delete(Uri uri, String selection, String[] selectionArgs) { return 0; }
    @Override public int update(Uri uri, ContentValues values, String selection,
                                String[] selectionArgs) { return 0; }
}
