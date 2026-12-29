package com.veyravault.space.core;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.os.Process;
import android.os.SystemClock;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.util.Arrays;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.Assert.*;

/**
 * Exercises the separately installed ARMv7 Engine on an ARM64 Android host:
 * package signing, target-only ABI preflight, exact Clone reservation, real install,
 * Worker profile readback, process stop/relaunch and safe cleanup.
 */
@RunWith(AndroidJUnit4.class)
public final class Runtime32CompanionInstrumentationTest {
    private static final String PACKAGE = "com.veyravault.splitfixture";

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

        NativeAbiPreflight.Result preflight =
                NativeAbiPreflight.inspectInstalledPackage(context, PACKAGE);
        assertNotNull(preflight);
        assertFalse("The ARMv7-only fixture must not be accepted by the ARM64 host Engine",
                preflight.isAllowed());
        assertTrue("The fixture must select an alternate Engine, not reject the host CPU",
                preflight.requiresAlternateEngine());
        assertEquals("armeabi-v7a", preflight.getRequiredEngineAbi());
        assertTrue("The device-targeted AAB must retain its feature and ARMv7 configuration splits",
                preflight.getSplitCount() >= 2);

        final AtomicReference<AsyncCloneProvisionRepository.Outcome> provision =
                new AtomicReference<>();
        final CountDownLatch provisionLatch = new CountDownLatch(1);
        AsyncCloneProvisionRepository.getInstance(context).createClone(
                PACKAGE, "Runtime32 E2E Fixture", false, outcome -> {
                    provision.set(outcome);
                    provisionLatch.countDown();
                });
        assertTrue("Runtime32 Clone provisioning did not complete",
                provisionLatch.await(300, TimeUnit.SECONDS));
        AsyncCloneProvisionRepository.Outcome created = provision.get();
        assertNotNull("Runtime32 provisioning returned no outcome", created);
        assertTrue("The real Runtime32 provisioning path failed: "
                + created.message, created.success);
        assertNotNull(created.clone);
        int userId = created.clone.userId;
        try {
            assertEquals("armeabi-v7a", created.clone.engineAbi);
            assertEquals(Engine.CloneInstallState.INSTALLED,
                    Engine.getCloneInstallState(PACKAGE, userId));
            Runtime32EngineClient.RuntimeStatus firstStatus =
                    launchAndWaitForProfile(context, userId, -1);
            assertTrue("The 32-bit Worker did not publish a current Clone profile readback",
                    firstStatus.exists && firstStatus.current);
            assertTrue("The helper must return a real positive Worker PID",
                    firstStatus.processId > 0);
            assertEquals("APPLIED", firstStatus.localeStatus);
            assertEquals("APPLIED", firstStatus.timeZoneStatus);

            assertTrue("The Clone process could not be stopped through the selected Runtime32 Engine",
                    Engine.stopClone(PACKAGE, userId));
            assertEquals("Stopping a process must not uninstall the virtual package",
                    Engine.CloneInstallState.INSTALLED,
                    Engine.getCloneInstallState(PACKAGE, userId));

            Runtime32EngineClient.RuntimeStatus restartedStatus =
                    launchAndWaitForProfile(context, userId, firstStatus.processId);
            assertTrue("The relaunched 32-bit Worker must publish a current profile readback",
                    restartedStatus.exists && restartedStatus.current);
            assertTrue("The restarted Worker must have a different Binder PID",
                    restartedStatus.processId > 0
                            && restartedStatus.processId != firstStatus.processId);
            assertEquals("APPLIED", restartedStatus.localeStatus);
            assertEquals("APPLIED", restartedStatus.timeZoneStatus);
            assertEquals("The original Clone identity must remain installed after relaunch",
                    Engine.CloneInstallState.INSTALLED,
                    Engine.getCloneInstallState(PACKAGE, userId));
        } finally {
            // Preserve the host registry and ID reservation unless the companion Engine
            // positively confirms absence for the exact ARMv7 package/user identity.
            Engine.CloneInstallState state = Engine.getCloneInstallState(PACKAGE, userId);
            if (state == Engine.CloneInstallState.INSTALLED) {
                assertTrue("Runtime32 Engine could not confirm uninstall of the test Clone",
                        Engine.uninstallClone(PACKAGE, userId));
                state = Engine.getCloneInstallState(PACKAGE, userId);
            }
            assertEquals("Runtime32 package absence must be confirmed before host profile cleanup",
                    Engine.CloneInstallState.ABSENT, state);

            final AtomicReference<AsyncCloneRepository.Result<Boolean>> cleanup =
                    new AtomicReference<>();
            final CountDownLatch cleanupLatch = new CountDownLatch(1);
            AsyncCloneRepository.getInstance(context).resumeCloneCleanup(
                    PACKAGE, userId, result -> {
                        cleanup.set(result);
                        cleanupLatch.countDown();
                    });
            assertTrue("Host-side Clone/profile cleanup did not complete after Engine absence",
                    cleanupLatch.await(180, TimeUnit.SECONDS));
            assertNotNull(cleanup.get());
            assertTrue("Host-side Clone/profile cleanup failed: "
                    + cleanup.get().getMessage(), cleanup.get().isSuccess());
            assertEquals("The exact Clone registry row must be absent after completed cleanup",
                    null, CloneStore.getClone(context, PACKAGE, userId));
        }
    }

    @Test
    public void failedTypedSnapshotIsRolledBackBeforePendingIdentityCanBeReused() throws Exception {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        assertTrue("Runtime32 companion must be ready for rollback qualification",
                Runtime32EngineClient.isReady(context));

        final int userId = 2147483000;
        Bundle request = new Bundle();
        request.putString("packageName", PACKAGE);
        request.putInt("userId", userId);
        request.putString("legacyProfileSnapshot",
                ProfileStore.exportRuntimeSnapshot(context, PACKAGE, userId));
        // Deliberately fail the second mirror write after the legacy snapshot has been accepted.
        request.putString("typedProfileSnapshot", "{invalid-json");

        Uri bridge = Uri.parse("content://"
                + Runtime32EngineClient.COMPANION_PACKAGE + ".runtime-bridge");
        Bundle sync = context.getContentResolver().call(
                bridge, Runtime32BridgeProvider.METHOD_SYNC_CLONE, null, request);
        assertNotNull("Companion must return the typed-snapshot failure", sync);
        assertFalse("Malformed typed snapshot must not be accepted", sync.getBoolean("ok", false));
        assertEquals("RUNTIME32_TYPED_PROFILE_SYNC_FAILED", sync.getString("error"));

        assertTrue("Rollback must confirm Engine absence and remove the partial helper mirror",
                Runtime32EngineClient.rollbackPendingClone(context, PACKAGE, userId));
        Context companion = context.createPackageContext(
                Runtime32EngineClient.COMPANION_PACKAGE, 0);
        assertNull("A failed pre-commit mirror must not leave a helper Clone row",
                CloneStore.getClone(companion, PACKAGE, userId));
    }

    private static Runtime32EngineClient.RuntimeStatus launchAndWaitForProfile(
            Context context, int userId, int previousPid) throws Exception {
        final AtomicReference<AsyncCloneLaunchRepository.Outcome> launch =
                new AtomicReference<>();
        final CountDownLatch launchLatch = new CountDownLatch(1);
        AsyncCloneLaunchRepository.getInstance(context).launchClone(
                PACKAGE, userId, outcome -> {
                    launch.set(outcome);
                    launchLatch.countDown();
                });
        assertTrue("The actual Runtime32 Clone launch did not complete",
                launchLatch.await(180, TimeUnit.SECONDS));
        AsyncCloneLaunchRepository.Outcome result = launch.get();
        assertNotNull("Runtime32 launch returned no outcome", result);
        assertTrue("The actual Runtime32 BlackBox launch path failed: "
                        + (result.error == null && result.launchResult != null
                            ? result.launchResult.failure : result.error),
                result.isLaunched());

        long deadline = SystemClock.elapsedRealtime() + TimeUnit.SECONDS.toMillis(120);
        Runtime32EngineClient.RuntimeStatus latest =
                Runtime32EngineClient.readRuntimeStatus(context, PACKAGE, userId);
        while (SystemClock.elapsedRealtime() < deadline) {
            latest = Runtime32EngineClient.readRuntimeStatus(context, PACKAGE, userId);
            if (latest.available && latest.exists && latest.current
                    && latest.processId > 0
                    && (previousPid < 0 || latest.processId != previousPid)
                    && "APPLIED".equals(latest.localeStatus)
                    && "APPLIED".equals(latest.timeZoneStatus)) {
                return latest;
            }
            SystemClock.sleep(500);
        }
        fail("Runtime32 Worker readback did not become current: exists="
                + latest.exists + "; current=" + latest.current
                + "; pid=" + latest.processId
                + "; locale=" + latest.localeStatus
                + "; timeZone=" + latest.timeZoneStatus);
        return latest;
    }
}
