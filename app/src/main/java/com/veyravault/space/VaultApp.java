package com.veyravault.space;

import android.app.Application;
import android.content.Context;
import android.util.Log;

import com.veyravault.space.core.AsyncLocationHookRepository;
import com.veyravault.space.core.AppearanceManager;
import com.veyravault.space.core.Engine;
import com.veyravault.space.core.CloneStore;
import com.veyravault.space.core.HostCpuCompatibility;
import com.veyravault.space.core.NativeAbiPolicy;
import com.veyravault.space.core.LocaleHelper;
import com.veyravault.space.core.ProfileStore;
import com.veyravault.space.core.ProfileRuntimeApplier;
import com.veyravault.space.core.ProcessUtils;
import com.veyravault.space.security.AppLockLifecycleController;

public class VaultApp extends Application {
    private static final String TAG = "VeyraVault";
    private static VaultApp instance;
    private boolean engineAttachInvocationCompleted;
    private boolean engineCreateInvocationCompleted;

    @Override
    protected void attachBaseContext(Context base) {
        Context localized = LocaleHelper.applyLocale(base);
        super.attachBaseContext(localized);
        instance = this;

        // Run before Engine initialization: NativeCore loads libblackbox.so during startup.
        NativeAbiPolicy.Result hostCompatibility = HostCpuCompatibility.initialize();
        if (hostCompatibility.isAllowed()) {
            engineAttachInvocationCompleted = Engine.doAttachBaseContext(this, localized);
        } else {
            Log.e(TAG, "Engine startup blocked by host CPU preflight: "
                    + hostCompatibility.getDiagnosticCode());
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        instance = this;
        LocaleHelper.applyLocale(this);
        AppearanceManager.apply(this);
        // Capture the actual system baseline before any virtual app can override process defaults.
        ProfileRuntimeApplier.initializeSystemFallback(this);
        engineCreateInvocationCompleted = engineAttachInvocationCompleted && Engine.doOnCreate(this);
        if (!engineCreateInvocationCompleted) {
            Log.e(TAG, "Engine bootstrap is not available for this process: "
                    + Engine.getBootstrapDiagnostic());
        }

        // SharedPreferences migration and bulk hook reconciliation belong to the default process.
        // Virtual :pN processes must not race writes or redundantly synchronize every clone.
        if (ProcessUtils.isMainProcess(this)) {
            // App-lock lifecycle belongs only to the main host process, never clone processes.
            AppLockLifecycleController.initialize(this);
            try {
                int recoveredCleanupCompletions = CloneStore.recoverRetiredCloneCleanupCompletions(this);
                if (recoveredCleanupCompletions > 0) {
                    Log.i(TAG, "Recovered " + recoveredCleanupCompletions
                            + " already-retired Clone cleanup completion(s)");
                }
            } catch (Exception recoveryFailure) {
                // Preserve uncertain journal state; earlier stages need an explicit Engine absence check.
                Log.w(TAG, "Retired Clone cleanup completion recovery deferred: " + recoveryFailure);
            }
            ProfileStore.migrateLegacyLocationSettings(this);
            AsyncLocationHookRepository.getInstance(this).syncAllCloneLocationHooks((summary, error) -> {
                if (error != null) {
                    Log.w(TAG, "Startup location hook reconciliation could not run: " + error);
                } else if (summary == null || !summary.registryReadable
                        || summary.failed > 0 || summary.unsupported > 0) {
                    Log.w(TAG, "Startup location hook reconciliation incomplete: "
                            + (summary == null ? "NO_SUMMARY" : summary.detail)
                            + (summary == null ? "" : " applied=" + summary.applied
                                    + " disabled=" + summary.disabled
                                    + " unsupported=" + summary.unsupported
                                    + " failed=" + summary.failed));
                }
            });
        }

        // Each BlackBox host process owns its own Engine callback list. Record the
        // registration result explicitly; this is diagnostic only and never gates launch.
        String hostProcessName = safeHostProcessName();
        if (engineCreateInvocationCompleted) {
            boolean lifecycleCallbackRegistered =
                    Engine.registerCloneProfileLifecycleCallback(this);
            String lifecycleDiagnostic = Engine.getProfileLifecycleDiagnostic();
            if (lifecycleCallbackRegistered) {
                Log.i(TAG, "Clone lifecycle callback registered for host process "
                        + hostProcessName + " (" + lifecycleDiagnostic + ")");
            } else {
                Log.e(TAG, "Clone lifecycle callback registration failed for host process "
                        + hostProcessName + " (" + lifecycleDiagnostic + ")");
            }
        } else {
            Log.e(TAG, "Clone lifecycle callback registration skipped because Engine bootstrap did not complete: "
                    + Engine.getBootstrapDiagnostic());
        }
    }

    private String safeHostProcessName() {
        try {
            String processName = ProcessUtils.currentProcessName(this);
            return processName == null || processName.trim().isEmpty()
                    ? "unknown" : processName;
        } catch (RuntimeException unavailable) {
            return "unknown";
        }
    }

    public static VaultApp get() {
        return instance;
    }
}
