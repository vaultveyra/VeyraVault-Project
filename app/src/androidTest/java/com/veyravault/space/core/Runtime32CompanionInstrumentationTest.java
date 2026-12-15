package com.veyravault.space.core;

import android.content.Context;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.os.Process;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

/** Verifies the separately installed Runtime32 process is genuinely ARMv7 on an ARM64 host. */
@RunWith(AndroidJUnit4.class)
public final class Runtime32CompanionInstrumentationTest {
    @Test
    public void companionBootsAs32BitAndAcceptsOnlySignedHostBridge() throws Exception {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        PackageManager pm = context.getPackageManager();

        assertTrue("The emulator host process must be 64-bit for this test",
                Process.is64Bit());
        assertNotNull("The ARMv7 companion must be installed before instrumentation",
                pm.getPackageInfo(Runtime32EngineClient.COMPANION_PACKAGE, 0));
        assertEquals("Host and companion must use the same release/debug signing certificate",
                PackageManager.SIGNATURE_MATCH,
                pm.checkSignatures(context.getPackageName(),
                        Runtime32EngineClient.COMPANION_PACKAGE));
        assertEquals("The host caller must hold the signature-only bridge permission",
                PackageManager.PERMISSION_GRANTED,
                pm.checkPermission("com.veyravault.space.permission.RUNTIME32_BRIDGE",
                        context.getPackageName()));

        Uri bridge = Uri.parse("content://"
                + Runtime32EngineClient.COMPANION_PACKAGE + ".runtime-bridge");
        Bundle reply = context.getContentResolver().call(
                bridge, Runtime32BridgeProvider.METHOD_PING, null, null);
        assertNotNull("Runtime32 Bridge must respond", reply);
        assertTrue("Companion Engine startup must complete: " + reply.getString("diagnostic"),
                reply.getBoolean("ok", false));
        assertFalse("Companion process must not be 64-bit",
                reply.getBoolean("is64Bit", true));
        assertEquals("armeabi-v7a", reply.getString("processAbi"));
        assertTrue("BlackBox Core must be resolved", reply.getBoolean("coreAvailable", false));
        assertTrue("BlackBox attach/create must complete", reply.getBoolean("engineReady", false));
    }
}
