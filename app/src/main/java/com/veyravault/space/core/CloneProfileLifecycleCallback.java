package com.veyravault.space.core;

import android.content.Context;
import android.util.Log;

import java.util.UUID;

import top.niunaijun.blackbox.app.configuration.AppLifecycleCallback;

/**
 * Runs inside each BlackBox virtual package/user process at the Engine's verified
 * Application lifecycle boundaries. Profile data is read-only here; writes stay in
 * the host repository. Trace records contain only bounded technical metadata.
 */
public final class CloneProfileLifecycleCallback extends AppLifecycleCallback {
    private static final String TAG = "VeyraCloneProfile";
    private final Context appContext;

    public CloneProfileLifecycleCallback(Context context) {
        Context application = context == null ? null : context.getApplicationContext();
        this.appContext = application == null ? context : application;
    }

    private static String statusSummary(ProfileRuntimeClient.ResolvedDocument document) {
        int applied = 0, stored = 0, unsupported = 0, notTested = 0, failed = 0, notApplicable = 0;
        for (ProfileRuntimeClient.ResolvedField field : document.fields().values()) {
            switch (field.status) {
                case APPLIED: applied++; break;
                case STORED_ONLY: stored++; break;
                case UNSUPPORTED: unsupported++; break;
                case NOT_TESTED: notTested++; break;
                case FAILED: failed++; break;
                case NOT_APPLICABLE: notApplicable++; break;
                default: notTested++; break;
            }
        }
        return "revision_" + document.revision + "_fields_" + document.fields().size()
                + "_applied_" + applied + "_stored_" + stored + "_unsupported_" + unsupported
                + "_not_tested_" + notTested + "_failed_" + failed + "_not_applicable_" + notApplicable;
    }

    private void applySafeDefaultsOrFail(Context packageContext, String packageName,
                                          int userId, String stage) {
        try {
            ProfileRuntimeApplier.applySafeDefaults(packageContext);
        } catch (RuntimeException failure) {
            CloneRuntimeTrace.recordFailure(
                    CloneRuntimeTrace.Event.PROFILE_DEFAULTS_APPLY_FAILED,
                    packageName, userId, failure);
            throw new IllegalStateException(
                    "VEYRAVAULT_PROFILE_SAFE_DEFAULTS_FAILED:" + stage, failure);
        }
    }

    private static String safeFailureCode(Exception error) {
        if (error == null) return "UNKNOWN";
        String message = error.getMessage();
        if (message == null || message.isEmpty() || message.length() > 96) {
            return error.getClass().getSimpleName();
        }
        for (int i = 0; i < message.length(); i++) {
            char value = message.charAt(i);
            boolean allowed = (value >= 'A' && value <= 'Z')
                    || (value >= '0' && value <= '9')
                    || value == '_' || value == ':' || value == '-';
            if (!allowed) return error.getClass().getSimpleName();
        }
        return message;
    }

    private boolean isTargetProcess(String packageName, int userId) {
        return appContext != null && packageName != null && !packageName.trim().isEmpty()
                && !packageName.equals(appContext.getPackageName()) && userId >= 0;
    }

    private String currentHostProcessName() {
        // Do not query ActivityManager here: BlackBox virtualizes its process list and
        // may return the target app process rather than the real host :pN Worker.
        String processName = Engine.getCurrentHostWorkerProcessName(appContext);
        return processName == null || processName.trim().isEmpty()
                ? "unknown" : processName;
    }

    @Override
    public void beforeCreateApplication(String packageName, String processName,
                                        Context packageContext, int userId) {
        if (!isTargetProcess(packageName, userId) || packageContext == null) return;

        // Capture the host worker identity once; keep the Engine-supplied target process
        // name separate so traces can correlate registration with actual callback entry.
        String hostProcessName = currentHostProcessName();
        CloneRuntimeTrace.record(CloneRuntimeTrace.Event.VIRTUAL_PROCESS_BEFORE_APP_CREATE,
                packageName, processName, userId, hostProcessName, "callback_entered");

        // Locale.setDefault and TimeZone.setDefault are process-global. Never execute them
        // in VeyraVault's main host process; only a pinned BlackBox host:pN worker may bind
        // a virtual package/user and receive these process-scoped settings.
        if (!ProcessUtils.isBlackBoxWorkerProcess(hostProcessName, appContext.getPackageName())) {
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.PROFILE_PROCESS_BOUNDARY_REJECTED,
                    packageName, processName, userId, hostProcessName,
                    "unknown".equals(hostProcessName) ? "host_process_unknown" : "not_blackbox_worker");
            Log.w(TAG, "Clone profile application rejected outside a BlackBox host worker for "
                    + packageName + "#" + userId);
            return;
        }
        if (!packageName.equals(packageContext.getPackageName())) {
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.PROFILE_PROCESS_BOUNDARY_REJECTED,
                    packageName, processName, userId, hostProcessName, "target_context_mismatch");
            Log.w(TAG, "Clone profile application rejected because target Context identity mismatched for "
                    + packageName + "#" + userId);
            return;
        }

        String profileStage = "safe_defaults";
        try {
            // Never expose a previously bound Clone while this target process is being prepared.
            // The host main process has already been excluded by the worker-process gate above.
            applySafeDefaultsOrFail(packageContext, packageName, userId, "before_profile_resolution");

            // A fresh token is minted for every target Application binding, including Worker reuse.
            profileStage = "begin_binding";
            String processBindingToken = UUID.randomUUID().toString();
            if (!ProfileRuntimeClient.beginRuntimeBinding(
                    appContext, packageName, userId, processName, processBindingToken)) {
                throw new IllegalStateException("PROFILE_PROCESS_BINDING_REJECTED:"
                        + ProfileRuntimeClient.getLastRuntimeBindingFailureCode());
            }

            profileStage = "resolve_document";
            ProfileRuntimeClient.ResolvedDocument document =
                    ProfileRuntimeClient.resolveDocument(appContext, packageName, userId);
            profileStage = "resolve_runtime_profile";
            ProfileResolver.ResolvedProfile resolved = document.toRuntimeProfile();
            profileStage = "apply_and_verify";
            ProfileRuntimeApplier.RuntimeApplyResult verification =
                    ProfileRuntimeApplier.applyAndVerify(packageContext, packageName, resolved);
            document = document.withRuntimeVerification(verification);
            profileStage = "record_status";
            boolean statusPersisted = ProfileRuntimeClient.recordRuntimeVerification(
                    appContext, packageName, userId, document.revision,
                    document.runtimeFingerprint, processName, processBindingToken, verification);
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.PROFILE_DOCUMENT_RESOLVED,
                    packageName, processName, userId,
                    hostProcessName, statusSummary(document) + "_status_persisted_" + statusPersisted);
            String verificationOutcome = "locale_" + verification.localeStatus.name()
                    + "_timezone_" + verification.timeZoneStatus.name()
                    + "_context_" + (verification.targetIdentityMatches ? "MATCH" : "MISMATCH");
            CloneRuntimeTrace.record(verification.isFullyVerified()
                            ? CloneRuntimeTrace.Event.PROFILE_READBACK_VERIFIED
                            : CloneRuntimeTrace.Event.PROFILE_READBACK_FAILED,
                    packageName, processName, userId, hostProcessName, verificationOutcome);
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.PROFILE_APPLY_RETURNED,
                    packageName, processName, userId, hostProcessName,
                    verification.isFullyVerified() ? "readback_verified" : "readback_incomplete");
            if (verification.isFullyVerified()) {
                Log.i(TAG, "Clone locale/time-zone readback verified before Application creation: "
                        + packageName + "#" + userId
                        + " localeSource=" + resolved.localeSource
                        + " timeZoneSource=" + resolved.timeZoneSource);
            } else {
                Log.w(TAG, "Clone locale/time-zone readback did not verify for "
                        + packageName + "#" + userId + " (" + verificationOutcome + ")");
            }
        } catch (Exception error) {
            // A malformed profile must not crash the target app or expose host/previous Clone
            // values. Keep the deterministic isolated defaults already applied above.
            // Stage and bounded symbolic code distinguish IPC routing, authorization and
            // document decoding failures without logging profile values or Binder payloads.
            String failureCode = safeFailureCode(error);
            String diagnostic = "stage_" + profileStage + "_reason_" + failureCode;
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.PROFILE_FALLBACK,
                    packageName, processName, userId, hostProcessName, diagnostic);
            applySafeDefaultsOrFail(packageContext, packageName, userId, "profile_fallback");
            Log.w(TAG, "Clone profile fallback applied for " + packageName + "#" + userId
                    + " stage=" + profileStage + " reason=" + failureCode);
        }
    }

    @Override
    public void beforeApplicationOnCreate(String packageName, String processName,
                                          android.app.Application application, int userId) {
        if (!isTargetProcess(packageName, userId)) return;
        CloneRuntimeTrace.record(CloneRuntimeTrace.Event.TARGET_APPLICATION_ONCREATE_BEGIN,
                packageName, processName, userId, currentHostProcessName(), "entered");
    }

    @Override
    public void afterApplicationOnCreate(String packageName, String processName,
                                         android.app.Application application, int userId) {
        if (!isTargetProcess(packageName, userId)) return;
        CloneRuntimeTrace.record(CloneRuntimeTrace.Event.TARGET_APPLICATION_ONCREATE_COMPLETE,
                packageName, processName, userId, currentHostProcessName(), "returned");
    }
}
