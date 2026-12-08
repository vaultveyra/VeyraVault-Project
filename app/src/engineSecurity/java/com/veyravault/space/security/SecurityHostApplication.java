package com.veyravault.space.security;

import android.content.Context;
import android.os.Build;
import android.os.Process;
import android.util.Log;

import com.veyravault.space.BuildConfig;
import com.veyravault.space.VaultApp;
import com.veyravault.space.core.Engine;
import com.veyravault.space.core.HostCpuCompatibility;
import com.veyravault.space.core.NativeAbiPolicy;

/**
 * Minimal Application used only by the disposable Engine security fixture.
 * Reuses VaultApp's safe attach path so Engine sees its normal Host Application
 * type and static instance, but deliberately skips VaultApp.onCreate.
 */
public final class SecurityHostApplication extends VaultApp {
    private static final String TAG = "SecurityHost";

    @Override
    protected void attachBaseContext(Context base) {
        if (BuildConfig.DEBUG) {
            throw new IllegalStateException("Security fixture must not use the Debug pure-Java Engine bypass");
        }

        // VaultApp.attachBaseContext applies the disposable app locale, stores
        // VaultApp.instance, checks the real native ABI, and calls Engine attach.
        // It does not run CloneStore migrations or bulk hook reconciliation.
        super.attachBaseContext(base);

        NativeAbiPolicy.Result compatibility = HostCpuCompatibility.initialize();
        if (compatibility == null || !compatibility.isAllowed()) {
            String code = compatibility == null ? "NO_RESULT" : compatibility.getDiagnosticCode();
            throw new IllegalStateException("Security fixture native ABI gate rejected Host: " + code);
        }
    }

    @Override
    public void onCreate() {
        // Intentionally do NOT call super.onCreate(): that method performs
        // production app-lock, CloneStore recovery/migration and location sync.
        Engine.doOnCreate(this);
        Object core = Engine.getCore();
        if (core == null) {
            throw new IllegalStateException("Pinned Engine did not initialize in the security fixture");
        }

        Log.i(TAG, "ENGINE_CORE_READY"
                + ";package=" + getPackageName()
                + ";uid=" + Process.myUid()
                + ";pid=" + Process.myPid()
                + ";abi=" + Build.CPU_ABI
                + ";debug=" + BuildConfig.DEBUG);
    }
}
