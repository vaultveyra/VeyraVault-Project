package com.veyravault.space.security;

import android.app.Application;
import android.content.Context;
import android.os.Build;
import android.os.Process;
import android.util.Log;

import com.veyravault.space.BuildConfig;
import com.veyravault.space.core.Engine;
import com.veyravault.space.core.HostCpuCompatibility;
import com.veyravault.space.core.NativeAbiPolicy;

/**
 * Minimal Application used only by the disposable Engine security fixture.
 * It deliberately avoids production CloneStore, account and hook reconciliation.
 */
public final class SecurityHostApplication extends Application {
    private static final String TAG = "SecurityHost";

    @Override
    protected void attachBaseContext(Context base) {
        super.attachBaseContext(base);

        if (BuildConfig.DEBUG) {
            throw new IllegalStateException("Security fixture must not use the Debug pure-Java Engine bypass");
        }

        NativeAbiPolicy.Result compatibility = HostCpuCompatibility.initialize();
        if (compatibility == null || !compatibility.isAllowed()) {
            String code = compatibility == null ? "NO_RESULT" : compatibility.getDiagnosticCode();
            throw new IllegalStateException("Security fixture native ABI gate rejected Host: " + code);
        }

        // Mirrors the normal Engine attach call without running VaultApp startup tasks.
        Engine.doAttachBaseContext(this, base);
    }

    @Override
    public void onCreate() {
        super.onCreate();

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
