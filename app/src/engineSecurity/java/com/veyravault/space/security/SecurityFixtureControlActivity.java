package com.veyravault.space.security;

import android.app.Activity;
import android.os.Bundle;
import android.os.Process;
import android.util.Log;

/** Shell-only readiness surface; protected by android.permission.DUMP in the fixture Manifest. */
public final class SecurityFixtureControlActivity extends Activity {
    private static final String TAG = "SecurityFixtureControl";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Log.i(TAG, "CONTROL_ACTIVITY_READY"
                + ";package=" + getPackageName()
                + ";uid=" + Process.myUid()
                + ";pid=" + Process.myPid());
        finish();
    }
}
