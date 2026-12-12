package com.veyravault.space.core;

import android.util.Log;

/**
 * Bounded, local-only lifecycle breadcrumbs for diagnosing virtual app startup.
 *
 * This class intentionally has no persistence, file, network, account, or session access.
 * The only output is a small allowlisted line to Android Logcat.
 */
public final class CloneRuntimeTrace {
    public static final String TAG = "VeyraCloneRuntime";

    public enum Event {
        ENGINE_LAUNCH_REQUEST,
        ENGINE_INSTALL_STATE_UNKNOWN,
        ENGINE_INSTALL_REQUIRED,
        ENGINE_INSTALL_FAILED,
        ENGINE_HOOK_SYNC_BEGIN,
        ENGINE_HOOK_SYNC_COMPLETE,
        ENGINE_HOOK_SYNC_FAILED,
        ENGINE_LAUNCH_CALL,
        ENGINE_LAUNCH_ACCEPTED,
        ENGINE_LAUNCH_REJECTED,
        ENGINE_LAUNCH_EXCEPTION,
        ENGINE_INSTALL_EXCEPTION,
        ENGINE_INSTALL_SOURCE_SNAPSHOT_FAILED,
        ACTIVE_LAUNCH_MARKER_WRITE_FAILED,
        ENGINE_BOOTSTRAP_ATTACH_COMPLETED,
        ENGINE_BOOTSTRAP_CREATE_COMPLETED,
        ENGINE_BOOTSTRAP_FAILED,
        ENGINE_BOOTSTRAP_INTERNAL_DIAGNOSTIC,
        ENGINE_LIFECYCLE_CALLBACK_REGISTERED,
        ENGINE_LIFECYCLE_CALLBACK_REGISTRATION_FAILED,
        VIRTUAL_PROCESS_BEFORE_APP_CREATE,
        TARGET_APPLICATION_ONCREATE_BEGIN,
        TARGET_APPLICATION_ONCREATE_COMPLETE,
        PROFILE_DOCUMENT_RESOLVED,
        PROFILE_APPLY_RETURNED,
        PROFILE_READBACK_VERIFIED,
        PROFILE_READBACK_FAILED,
        PROFILE_PROCESS_BOUNDARY_REJECTED,
        PROFILE_FALLBACK,
        PROFILE_DEFAULTS_APPLY_FAILED
    }

    private CloneRuntimeTrace() { }

    public static void record(Event event, String packageName, String processName,
                              int virtualUserId, String outcome) {
        record(event, packageName, processName, virtualUserId, null, outcome);
    }

    /**
     * Records target-process identity separately from the host :pN worker identity.
     * The optional host field is diagnostic only and is never used for authorization.
     */
    public static void record(Event event, String packageName, String processName,
                              int virtualUserId, String hostProcessName, String outcome) {
        if (event == null) return;
        StringBuilder line = new StringBuilder(192);
        line.append("event=").append(event.name());
        append(line, "package", packageName);
        append(line, "process", processName);
        append(line, "hostProcess", hostProcessName);
        if (virtualUserId >= 0) {
            line.append(" userId=").append(virtualUserId);
        }
        append(line, "outcome", outcome);
        Log.i(TAG, line.toString());
    }

    /**
     * Emits a bounded exception cause chain and stack frames for local diagnosis.
     * Throwable messages are intentionally excluded because framework/app messages may
     * contain user data. Only class/method/file/line metadata is recorded.
     */
    public static void recordFailure(Event event, String packageName, int virtualUserId,
                                     Throwable failure) {
        record(event, packageName, null, virtualUserId, "exception");
        Throwable current = failure;
        for (int depth = 0; current != null && depth < 4; depth++) {
            Log.e(TAG, "exception depth=" + depth + " type="
                    + sanitize(current.getClass().getName()));
            StackTraceElement[] frames = current.getStackTrace();
            int limit = Math.min(frames == null ? 0 : frames.length, 8);
            for (int i = 0; i < limit; i++) {
                StackTraceElement frame = frames[i];
                if (frame == null) continue;
                String location = frame.getClassName() + "." + frame.getMethodName()
                        + ":" + frame.getLineNumber();
                Log.e(TAG, "frame depth=" + depth + " index=" + i
                        + " location=" + sanitize(location));
            }
            Throwable next = current.getCause();
            if (next == current) break;
            current = next;
        }
    }

    private static void append(StringBuilder target, String key, String value) {
        if (value == null || value.trim().isEmpty()) return;
        target.append(' ').append(key).append('=').append(sanitize(value));
    }

    /** Prevents control characters, whitespace and unbounded values from entering Logcat. */
    private static String sanitize(String value) {
        int length = Math.min(value.length(), 96);
        StringBuilder safe = new StringBuilder(length);
        for (int i = 0; i < length; i++) {
            char c = value.charAt(i);
            boolean allowed = (c >= 'a' && c <= 'z')
                    || (c >= 'A' && c <= 'Z')
                    || (c >= '0' && c <= '9')
                    || c == '.' || c == '_' || c == ':' || c == '-';
            safe.append(allowed ? c : '_');
        }
        return safe.toString();
    }
}
