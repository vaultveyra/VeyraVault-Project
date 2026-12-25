package com.veyravault.space.core;

import android.content.Context;
import android.content.Intent;
import com.veyravault.space.VaultApp;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.SystemClock;

import androidx.test.platform.app.InstrumentationRegistry;
import androidx.test.ext.junit.runners.AndroidJUnit4;

import org.junit.After;
import org.junit.Assume;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.FileOutputStream;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public final class SplitApkEngineEndToEndInstrumentationTest {
    private static final String PACKAGE = "com.veyravault.splitfixture";
    private static final String FEATURE_SPLIT = "feature";
    private static final String EXPECTED_MARKER = "FEATURE_SPLIT_E2E_PASS";
    private static final String PREFS = "veyravault_clones_v2";

    private Context context;
    private SharedPreferences clonePreferences;
    private Map<String, Object> originalPreferences;
    private int cloneUserId = -1;

    @Before
    public void setUp() {
        context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        clonePreferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        originalPreferences = copyPreferences(clonePreferences.getAll());
    }

    @Test
    public void realInstallTimeFeatureSplitInstallsLaunchesAndRejectsIncompleteCluster()
            throws Exception {
        Assume.assumeTrue("Real BlackBox Split E2E runs only on a 64-bit ARM Android emulator",
                Build.VERSION.SDK_INT >= 23
                        && Arrays.asList(Build.SUPPORTED_64_BIT_ABIS).contains("arm64-v8a")
                        && android.os.Process.is64Bit());

        // Record bootstrap state before assertions so even an early attach failure
        // leaves durable evidence in the target application's private files.
        dumpBootstrapPreflight(context);

        HostCpuCompatibility.Snapshot hostAbi = HostCpuCompatibility.snapshot();
        assertEquals("The ARM64 test process must use the matching 64-bit Engine ABI",
                NativeAbiPolicy.HostBitness.BIT_64, hostAbi.processBitness);
        assertEquals("The ARM64 test process selected an ABI for the wrong bitness",
                "arm64-v8a", hostAbi.primaryAbi);

        assertTrue("Split E2E must run with the production VaultApp, not RoomTestApplication",
                context.getApplicationContext() instanceof VaultApp);
        assertTrue("VaultApp did not complete the Engine attach bootstrap: "
                        + Engine.getBootstrapDiagnostic(),
                Engine.isAttachInvocationCompleted());
        assertTrue("VaultApp did not complete the Engine create bootstrap: "
                        + Engine.getBootstrapDiagnostic(),
                Engine.isCreateInvocationCompleted());

        ApplicationInfo hostPackage = getApplicationInfo(context.getPackageManager(), PACKAGE);
        assertNotNull("The App Bundle fixture must be installed in the host PackageManager",
                hostPackage.sourceDir);
        assertNotNull("The App Bundle must expose PackageManager split paths",
                hostPackage.splitSourceDirs);
        assertTrue("The App Bundle must install at least one split APK",
                hostPackage.splitSourceDirs.length > 0);

        String[] splitNames = readSplitNames(hostPackage);
        assertNotNull("Android must expose split names for this package", splitNames);
        assertEquals("Split names and paths must be one-to-one",
                hostPackage.splitSourceDirs.length, splitNames.length);
        assertTrue("The install-time dynamic feature split is missing: "
                        + Arrays.toString(splitNames),
                Arrays.asList(splitNames).contains(FEATURE_SPLIT));
        boolean hasArm64ConfigurationSplit = false;
        for (String splitName : splitNames) {
            if (splitName != null
                    && splitName.toLowerCase(java.util.Locale.US).contains("arm64")) {
                hasArm64ConfigurationSplit = true;
                break;
            }
        }
        assertTrue("The device-targeted AAB must contain its ARM64 configuration split: "
                        + Arrays.toString(splitNames), hasArm64ConfigurationSplit);

        NativeAbiPreflight.Result preflight =
                NativeAbiPreflight.inspectInstalledPackage(context, PACKAGE);
        assertNotNull(preflight);
        assertTrue("Real PackageManager preflight rejected the valid AAB split set: "
                + preflight.getDiagnosticCode(), preflight.isAllowed());
        assertEquals(hostPackage.splitSourceDirs.length, preflight.getSplitCount());

        final AtomicReference<AsyncCloneProvisionRepository.Outcome> provisionOutcome =
                new AtomicReference<>();
        final CountDownLatch provisionLatch = new CountDownLatch(1);
        AsyncCloneProvisionRepository.getInstance(context).createClone(
                PACKAGE, "Split E2E Fixture", false, outcome -> {
                    provisionOutcome.set(outcome);
                    provisionLatch.countDown();
                });
        assertTrue("Clone provisioning did not complete",
                provisionLatch.await(300, TimeUnit.SECONDS));

        AsyncCloneProvisionRepository.Outcome created = provisionOutcome.get();
        dumpEngineServiceDiagnostics("AFTER_PROVISION", created);
        assertNotNull("Clone provisioning returned no outcome", created);
        assertTrue("VeyraVault provisioning rejected a valid AAB split set: "
                + created.message, created.success);
        assertNotNull(created.clone);
        cloneUserId = created.clone.userId;
        assertEquals(Engine.CloneInstallState.INSTALLED,
                Engine.getCloneInstallState(PACKAGE, cloneUserId));
        File virtualNativeLibraryDirectory = engineFile("getAppLibDir",
                new Class<?>[]{String.class}, new Object[]{PACKAGE});
        assertTrue("The base-module native library was not extracted from the ABI split",
                new File(virtualNativeLibraryDirectory, "libsplitfixture.so").isFile());
        assertTrue("The feature-module native library was not extracted from its ABI split",
                new File(virtualNativeLibraryDirectory, "libfeatureprobe.so").isFile());

        // Browser-launch regression: this fixture intentionally exposes both a normal
        // CATEGORY_LAUNCHER Activity and a diagnostic CATEGORY_INFO Activity. The
        // virtual Engine must select MainActivity, never the informational screen.
        Object launcherCore = Engine.getCore();
        assertNotNull("The pinned Engine is unavailable for launcher resolution", launcherCore);
        Method packageManagerGetter = launcherCore.getClass().getMethod("getBPackageManager");
        Object virtualPackageManager = packageManagerGetter.invoke(null);
        assertNotNull("The virtual PackageManager facade is unavailable", virtualPackageManager);
        Method launchIntentResolver = virtualPackageManager.getClass().getMethod(
                "getLaunchIntentForPackage", String.class, int.class);
        Intent resolvedLaunchIntent = (Intent) launchIntentResolver.invoke(
                virtualPackageManager, PACKAGE, cloneUserId);
        assertNotNull("The virtual PackageManager did not resolve the Clone launcher",
                resolvedLaunchIntent);
        assertNotNull("The virtual launcher Intent has no explicit Activity component",
                resolvedLaunchIntent.getComponent());
        assertEquals("Launcher resolution escaped the requested virtual package",
                PACKAGE, resolvedLaunchIntent.getComponent().getPackageName());
        assertEquals("The higher-priority launcher alias must win over the earlier manifest entry",
                PACKAGE + ".PreferredLauncherAlias", resolvedLaunchIntent.getComponent().getClassName());
        assertTrue("The selected entry must retain CATEGORY_LAUNCHER",
                resolvedLaunchIntent.hasCategory(Intent.CATEGORY_LAUNCHER));
        assertFalse("The selected entry must not be the CATEGORY_INFO diagnostic screen",
                resolvedLaunchIntent.hasCategory(Intent.CATEGORY_INFO));

        File virtualAppDirectory = engineFile("getAppDir",
                new Class<?>[]{String.class}, new Object[]{PACKAGE});
        assertTrue("BlackBox did not publish a virtual package-code directory",
                virtualAppDirectory.isDirectory());
        assertTrue("BlackBox did not stage base.apk with the split set",
                countApkFiles(virtualAppDirectory) >= hostPackage.splitSourceDirs.length + 1);

        final AtomicReference<AsyncCloneLaunchRepository.Outcome> launchOutcome =
                new AtomicReference<>();
        final CountDownLatch launchLatch = new CountDownLatch(1);
        AsyncCloneLaunchRepository.getInstance(context).launchClone(
                PACKAGE, cloneUserId, outcome -> {
                    launchOutcome.set(outcome);
                    launchLatch.countDown();
                });
        assertTrue("Clone launch did not complete",
                launchLatch.await(180, TimeUnit.SECONDS));
        AsyncCloneLaunchRepository.Outcome launched = launchOutcome.get();
        assertNotNull(launched);
        assertTrue("The real BlackBox launch path rejected the split fixture: "
                + (launched.error == null
                        ? launched.launchResult == null ? "NO_LAUNCH_RESULT"
                        : launched.launchResult.failure
                        : launched.error),
                launched.isLaunched());

        File virtualFiles = engineFile("getDataFilesDir",
                new Class<?>[]{String.class, int.class},
                new Object[]{PACKAGE, cloneUserId});
        File marker = new File(virtualFiles, "split-e2e-result.txt");
        waitForFile(marker, 120);
        String markerValue = readText(marker).trim();
        assertEquals("Feature-only DEX class or feature-only resource failed inside the Clone",
                EXPECTED_MARKER, markerValue);

        // The Worker identity gate must use BlackBoxCore process state rather than
        // ActivityManager's virtualized process list. Prove the lifecycle callback
        // resolved this exact Clone and recorded current Locale/Time Zone readback.
        ProfileRuntimeStatusStore.Snapshot profileStatus =
                ProfileRuntimeStatusStore.read(context, PACKAGE, cloneUserId);
        assertTrue("BlackBox Worker was rejected before Clone profile binding; no readback exists",
                profileStatus.exists);
        assertTrue("Clone profile readback is not current for the actual Worker binding",
                profileStatus.current);
        assertEquals(ProfileFieldRegistry.ApplyStatus.APPLIED,
                profileStatus.statuses.get("localeTag"));
        assertEquals(ProfileFieldRegistry.ApplyStatus.APPLIED,
                profileStatus.statuses.get("timeZoneId"));
        assertTrue("The first Clone Worker PID must be a real positive Binder caller PID",
                profileStatus.processId > 0);
        assertNotNull("The first Clone binding token must be persisted", profileStatus.processBindingToken);
        assertNotNull("The first Clone Worker process name must be persisted", profileStatus.processName);
        assertTrue("The exact first Clone Worker PID/name must be visible before stop",
                isExactProcessRunning(context, profileStatus.processId, profileStatus.processName));
        String workerStartTime = exactProcessStartTime(
                profileStatus.processId, profileStatus.processName);
        assertNotNull("The exact Worker kernel starttime must be readable before stop",
                workerStartTime);

        // Existing-Clone regression: stop only the virtual process, then relaunch the same
        // installed package/user without reinstalling, clearing data, changing IDs or
        // replacing the CloneStore row. The persisted counter proves app-private data survives.
        File launchCounter = new File(virtualFiles, "split-e2e-launch-count.txt");
        waitForText(launchCounter, "1", 120);
        String installDiagnosticBeforeRestart = Engine.getLastInstallDiagnostic();
        CloneStore.CloneEntry registeredBeforeRestart = null;
        for (CloneStore.CloneEntry entry : CloneStore.readAllStrict(context)) {
            if (PACKAGE.equals(entry.packageName) && entry.userId == cloneUserId) {
                registeredBeforeRestart = entry;
                break;
            }
        }
        assertNotNull("The exact Clone registry row must exist before process restart",
                registeredBeforeRestart);
        assertEquals(Engine.CloneInstallState.INSTALLED,
                Engine.getCloneInstallState(PACKAGE, cloneUserId));
        boolean cloneStopVerified = runOnEngineQueue(
                () -> Engine.stopClone(PACKAGE, cloneUserId));
        String workerStateAfterStop = exactProcessDiagnostic(
                profileStatus.processId, profileStatus.processName);
        assertTrue("The existing Clone process could not be stopped and its exit verified"
                        + "; stopVerified=" + cloneStopVerified
                        + "; workerPid=" + profileStatus.processId
                        + "; workerName=" + safeToken(profileStatus.processName)
                        + "; procStateAfterStop=" + workerStateAfterStop
                        + "; installState=" + Engine.getCloneInstallState(PACKAGE, cloneUserId),
                cloneStopVerified);
        waitForExactProcessExit(
                context, profileStatus.processId, workerStartTime, 30000L);
        assertEquals("Stopping a Clone process must not uninstall its package",
                Engine.CloneInstallState.INSTALLED,
                Engine.getCloneInstallState(PACKAGE, cloneUserId));
        assertEquals("Stopping a Clone process must preserve its existing app-private data",
                "1", readText(launchCounter).trim());
        assertEquals("The feature marker must remain present across process stop",
                EXPECTED_MARKER, readText(marker).trim());

        // This file is a completion sentinel, not user data. Remove only the sentinel so
        // the next assertion proves that the restarted Worker wrote a fresh result.
        assertTrue("Could not invalidate the first-run feature completion sentinel", marker.delete());
        assertFalse("The first-run feature completion sentinel must be absent before relaunch",
                marker.exists());

        final AtomicReference<AsyncCloneLaunchRepository.Outcome> restartOutcome =
                new AtomicReference<>();
        final CountDownLatch restartLatch = new CountDownLatch(1);
        AsyncCloneLaunchRepository.getInstance(context).launchClone(
                PACKAGE, cloneUserId, outcome -> {
                    restartOutcome.set(outcome);
                    restartLatch.countDown();
                });
        assertTrue("Previously installed Clone relaunch did not complete",
                restartLatch.await(180, TimeUnit.SECONDS));
        AsyncCloneLaunchRepository.Outcome restarted = restartOutcome.get();
        assertNotNull("Previously installed Clone relaunch returned no outcome", restarted);
        assertTrue("Previously installed Clone was rejected on relaunch: "
                        + (restarted.error == null
                            ? restarted.launchResult == null ? "NO_LAUNCH_RESULT"
                            : restarted.launchResult.failure
                            : restarted.error),
                restarted.isLaunched());
        waitForText(launchCounter, "2", 120);
        waitForFile(marker, 120);
        assertEquals("The same Clone's split feature must remain usable after process restart",
                EXPECTED_MARKER, readText(marker).trim());
        assertEquals("Relaunch must not reinstall or replace the existing virtual package",
                Engine.CloneInstallState.INSTALLED,
                Engine.getCloneInstallState(PACKAGE, cloneUserId));
        assertEquals("Relaunch must not trigger a new install operation",
                installDiagnosticBeforeRestart, Engine.getLastInstallDiagnostic());

        CloneStore.CloneEntry registeredAfterRestart = null;
        for (CloneStore.CloneEntry entry : CloneStore.readAllStrict(context)) {
            if (PACKAGE.equals(entry.packageName) && entry.userId == cloneUserId) {
                registeredAfterRestart = entry;
                break;
            }
        }
        assertNotNull("The original Clone registry row must survive process restart",
                registeredAfterRestart);
        assertEquals("Process restart must preserve the exact virtual user ID",
                registeredBeforeRestart.userId, registeredAfterRestart.userId);

        ProfileRuntimeStatusStore.Snapshot restartedProfileStatus =
                waitForProfileRuntimeRebind(context, PACKAGE, cloneUserId,
                        profileStatus.processId, profileStatus.processBindingToken, 120);
        assertTrue("Relaunched Clone profile readback is not current",
                restartedProfileStatus.current);
        assertNotEquals("A real Worker restart must receive a new Binder PID",
                profileStatus.processId, restartedProfileStatus.processId);
        assertNotEquals("A new Application binding must receive a fresh binding token",
                profileStatus.processBindingToken, restartedProfileStatus.processBindingToken);
        assertEquals(ProfileFieldRegistry.ApplyStatus.APPLIED,
                restartedProfileStatus.statuses.get("localeTag"));
        assertEquals(ProfileFieldRegistry.ApplyStatus.APPLIED,
                restartedProfileStatus.statuses.get("timeZoneId"));

        // Negative case: after confirmed uninstallation, pass a base-only directory to
        // the pinned Engine's real File-based cluster API. It must reject the incomplete set.
        boolean uninstalled = runOnEngineQueue(() ->
                Engine.uninstallClone(PACKAGE, cloneUserId));
        assertTrue("The valid test Clone could not be removed before the negative case", uninstalled);
        assertEquals(Engine.CloneInstallState.ABSENT,
                Engine.getCloneInstallState(PACKAGE, cloneUserId));
        assertTrue("The exact Clone registry row could not be retired after Engine absence",
                CloneStore.removeClone(context, PACKAGE, cloneUserId));

        File incompleteCluster = new File(context.getCacheDir(), "split-e2e-incomplete-cluster");
        deleteRecursively(incompleteCluster);
        assertTrue("Could not create malformed cluster fixture", incompleteCluster.mkdirs());
        copyFile(new File(hostPackage.sourceDir), new File(incompleteCluster, "base.apk"));

        Object core = Engine.getCore();
        assertNotNull("The pinned BlackBox Engine is not available in the E2E variant", core);
        boolean malformedAccepted = runOnEngineQueue(() -> {
            Method install = core.getClass().getMethod(
                    "installPackageAsUser", File.class, int.class);
            Object result = install.invoke(core, incompleteCluster, cloneUserId);
            if (result == null) throw new IllegalStateException("Engine returned no InstallResult");
            Field success = result.getClass().getField("success");
            return success.getBoolean(result);
        });
        assertFalse("The Engine accepted a base-only directory for an installed Split package",
                malformedAccepted);
        assertEquals("The rejected incomplete set must leave the virtual package absent",
                Engine.CloneInstallState.ABSENT,
                Engine.getCloneInstallState(PACKAGE, cloneUserId));
        deleteRecursively(incompleteCluster);
    }

    @After
    public void cleanOnlyAfterEngineAbsenceIsVerified() throws Exception {
        if (context == null || clonePreferences == null) return;

        boolean safeToRestorePreferences = true;
        List<CloneStore.CloneEntry> clones = CloneStore.readAllStrict(context);
        for (CloneStore.CloneEntry entry : clones) {
            if (entry == null || !PACKAGE.equals(entry.packageName)) continue;
            Engine.CloneInstallState state =
                    Engine.getCloneInstallState(PACKAGE, entry.userId);
            if (state == Engine.CloneInstallState.UNKNOWN) {
                safeToRestorePreferences = false;
                continue;
            }
            ensureEnginePackageAbsent(entry.userId);
            assertTrue("Could not remove the test Clone row after Engine absence",
                    CloneStore.removeClone(context, PACKAGE, entry.userId));
        }

        List<CloneStore.CloneReservation> reservations =
                CloneStore.readPendingReservationsStrict(context);
        for (CloneStore.CloneReservation reservation : reservations) {
            if (reservation == null || !PACKAGE.equals(reservation.getPackageName())) continue;
            Engine.CloneInstallState state =
                    Engine.getCloneInstallState(PACKAGE, reservation.getUserId());
            if (state == Engine.CloneInstallState.UNKNOWN) {
                safeToRestorePreferences = false;
                continue;
            }
            ensureEnginePackageAbsent(reservation.getUserId());
            assertTrue("Could not release the exact test reservation after Engine absence",
                    CloneStore.releaseReservationAfterEngineAbsence(context, reservation, true));
        }

        if (cloneUserId >= 0) {
            Engine.CloneInstallState state = Engine.getCloneInstallState(PACKAGE, cloneUserId);
            if (state == Engine.CloneInstallState.UNKNOWN) safeToRestorePreferences = false;
            else ensureEnginePackageAbsent(cloneUserId);
        }

        if (!safeToRestorePreferences) {
            android.util.Log.e("VeyraSplitEngineDiag",
                    "SPLIT_E2E_CLEANUP_PRESERVED: Engine state UNKNOWN; registry, reservation, "
                            + "and isolated preferences were intentionally retained.");
            return;
        }

        for (CloneStore.CloneEntry entry : CloneStore.readAllStrict(context)) {
            assertFalse("A test Clone row remains after cleanup",
                    entry != null && PACKAGE.equals(entry.packageName));
        }
        for (CloneStore.CloneReservation reservation : CloneStore.readPendingReservationsStrict(context)) {
            assertFalse("A test reservation remains after cleanup",
                    reservation != null && PACKAGE.equals(reservation.getPackageName()));
        }

        // Restore only after Engine absence and exact registry cleanup are confirmed.
        restorePreferences(clonePreferences, originalPreferences);
    }

    private void ensureEnginePackageAbsent(int userId) throws Exception {
        Engine.CloneInstallState state = Engine.getCloneInstallState(PACKAGE, userId);
        if (state == Engine.CloneInstallState.INSTALLED) {
            boolean removed = runOnEngineQueue(() -> Engine.uninstallClone(PACKAGE, userId));
            assertTrue("Engine could not confirm cleanup of the test Clone", removed);
            state = Engine.getCloneInstallState(PACKAGE, userId);
        }
        assertEquals("Engine state is not confirmed absent; preserve the registry and reservation",
                Engine.CloneInstallState.ABSENT, state);
    }


    /**
     * Emits bounded, message-free diagnostics for the actual BlackBox PackageManager
     * Binder path. This intentionally runs after provisioning so it cannot prime the
     * service cache or change the install attempt being measured.
     */
    private static void dumpEngineServiceDiagnostics(String phase,
            AsyncCloneProvisionRepository.Outcome outcome) {
        StringBuilder report = new StringBuilder();
        File diagnosticFile = new File(
                InstrumentationRegistry.getInstrumentation().getTargetContext().getFilesDir(),
                "split-engine-diagnostics.txt");
        report.append("phase=").append(phase)
                .append(";pid=").append(android.os.Process.myPid())
                .append(";provisionSuccess=").append(outcome != null && outcome.success)
                .append(";reservationRetained=").append(outcome != null && outcome.reservationRetained)
                .append(";outcome=").append(outcome == null ? "NULL" : safeToken(outcome.message));
        persistDiagnostic(diagnosticFile, report);

        try {
            Class<?> coreClass = Class.forName("top.niunaijun.blackbox.BlackBoxCore");
            Object core = coreClass.getMethod("get").invoke(null);
            report.append(";core=").append(core == null ? "NULL" : "PRESENT");
            appendField(report, coreClass, core, "mServicesInitialized");
            appendField(report, coreClass, core, "sContext");
            // BlackBoxCore caches Binder handles in this map. Inspect the cached
            // package_manager handle directly; do not call getService() or retry.
            appendField(report, coreClass, core, "mServices");
            try {
                Class<?> manifest = Class.forName("top.niunaijun.blackbox.proxy.ProxyManifest");
                Object authority = manifest.getMethod("getBindProvider").invoke(null);
                report.append(";bindProvider=").append(safeToken(String.valueOf(authority)));
            } catch (Throwable failure) {
                report.append(";bindProviderRead=").append(failure.getClass().getSimpleName());
            }
            persistDiagnostic(diagnosticFile, report);
        } catch (Throwable failure) {
            report.append(";coreRead=").append(failure.getClass().getSimpleName());
            persistDiagnostic(diagnosticFile, report);
        }

        // BPackageManager is the concrete singleton; its service state is inherited
        // from BlackManager. Reflection walks that superclass without invoking getService().
        try {
            Class<?> managerClass = Class.forName(
                    "top.niunaijun.blackbox.fake.frameworks.BPackageManager");
            Object manager = managerClass.getMethod("get").invoke(null);
            report.append(";packageManagerFacade=").append(manager == null ? "NULL" : "PRESENT");
            if (manager != null) {
                appendField(report, managerClass, manager, "mService");
                appendField(report, managerClass, manager, "mServiceCreationFailed");
                appendField(report, managerClass, manager, "mLastRetryTime");
            }
        } catch (Throwable failure) {
            report.append(";packageManagerRead=").append(failure.getClass().getSimpleName());
        }
        persistDiagnostic(diagnosticFile, report);
    }

    private static void dumpBootstrapPreflight(Context context) {
        StringBuilder report = new StringBuilder();
        report.append("phase=BOOTSTRAP_PREFLIGHT")
                .append(";application=")
                .append(safeToken(context.getApplicationContext().getClass().getName()))
                .append(";attachCompleted=").append(Engine.isAttachInvocationCompleted())
                .append(";createCompleted=").append(Engine.isCreateInvocationCompleted())
                .append(";bootstrapDiagnostic=")
                .append(safeDiagnostic(Engine.getBootstrapDiagnostic()));
        persistDiagnostic(new File(context.getFilesDir(), "split-engine-diagnostics.txt"), report);
    }

    private static String safeDiagnostic(String value) {
        if (value == null) return "NULL";
        StringBuilder safe = new StringBuilder();
        for (int i = 0; i < value.length() && safe.length() < 300; i++) {
            char c = value.charAt(i);
            safe.append((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
                    || (c >= '0' && c <= '9') || "._-:[]=/;".indexOf(c) >= 0 ? c : '_');
        }
        return safe.length() == 0 ? "EMPTY" : safe.toString();
    }

    private static void persistDiagnostic(File file, StringBuilder report) {
        String line = "SPLIT_ENGINE_DIAG:" + report;
        try (FileOutputStream output = new FileOutputStream(file, false)) {
            output.write(line.getBytes(StandardCharsets.UTF_8));
            output.flush();
            output.getFD().sync();
        } catch (Throwable ignored) {}
        android.util.Log.e("VeyraSplitEngineDiag", line);
        System.out.println(line);
    }

    private static void appendField(StringBuilder report, Class<?> owner,
            Object target, String name) {
        try {
            Field field = null;
            Class<?> cursor = owner;
            while (cursor != null && field == null) {
                try {
                    field = cursor.getDeclaredField(name);
                } catch (NoSuchFieldException ignored) {
                    cursor = cursor.getSuperclass();
                }
            }
            if (field == null) {
                report.append(";").append(name).append("=NO_FIELD");
                return;
            }
            field.setAccessible(true);
            Object value = field.get(target);
            if (value instanceof android.content.Context) {
                value = "CONTEXT_PRESENT";
            } else if (value instanceof android.os.IInterface) {
                value = binderState(((android.os.IInterface) value).asBinder());
            } else if (value instanceof android.os.IBinder) {
                value = binderState((android.os.IBinder) value);
            } else if (value instanceof java.util.concurrent.atomic.AtomicBoolean) {
                value = ((java.util.concurrent.atomic.AtomicBoolean) value).get();
            } else if (value instanceof Map<?, ?>) {
                Map<?, ?> services = (Map<?, ?>) value;
                Object packageManager = services.get("package_manager");
                value = "MAP_SIZE_" + services.size()
                        + "_PACKAGE_MANAGER_" + binderState(
                                packageManager instanceof android.os.IBinder
                                        ? (android.os.IBinder) packageManager : null);
            }
            report.append(";").append(name).append("=")
                    .append(safeToken(String.valueOf(value)));
        } catch (Throwable failure) {
            report.append(";").append(name).append("=READ_")
                    .append(failure.getClass().getSimpleName());
        }
    }

    private static String binderState(android.os.IBinder binder) {
        if (binder == null) return "NULL";
        try {
            return "BINDER(alive=" + binder.isBinderAlive()
                    + ",ping=" + binder.pingBinder() + ")";
        } catch (Throwable failure) {
            return "BINDER_READ_" + failure.getClass().getSimpleName();
        }
    }

    private static String safeProcessName() {
        try {
            android.app.ActivityManager manager = (android.app.ActivityManager)
                    InstrumentationRegistry.getInstrumentation().getTargetContext()
                            .getSystemService(Context.ACTIVITY_SERVICE);
            if (manager != null) {
                for (android.app.ActivityManager.RunningAppProcessInfo process
                        : manager.getRunningAppProcesses()) {
                    if (process != null && process.pid == android.os.Process.myPid()) {
                        return safeToken(process.processName);
                    }
                }
            }
        } catch (Throwable ignored) {}
        return "UNKNOWN";
    }

    private static String safeToken(String value) {
        if (value == null) return "NULL";
        StringBuilder safe = new StringBuilder();
        for (int i = 0; i < value.length() && safe.length() < 96; i++) {
            char c = value.charAt(i);
            safe.append((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
                    || (c >= '0' && c <= '9') || "._-:[]".indexOf(c) >= 0 ? c : '_');
        }
        return safe.length() == 0 ? "EMPTY" : safe.toString();
    }

    private static ApplicationInfo getApplicationInfo(PackageManager manager, String packageName)
            throws Exception {
        if (Build.VERSION.SDK_INT >= 33) {
            return manager.getApplicationInfo(
                    packageName, PackageManager.ApplicationInfoFlags.of(0));
        }
        return manager.getApplicationInfo(packageName, 0);
    }

    private static String[] readSplitNames(ApplicationInfo info) throws Exception {
        Field field = ApplicationInfo.class.getField("splitNames");
        Object value = field.get(info);
        return value instanceof String[] ? (String[]) value : null;
    }

    private static File engineFile(String methodName, Class<?>[] parameterTypes, Object[] args)
            throws Exception {
        Class<?> environment = Class.forName(
                "top.niunaijun.blackbox.core.env.BEnvironment");
        return (File) environment.getMethod(methodName, parameterTypes).invoke(null, args);
    }

    private static int countApkFiles(File root) {
        if (root == null || !root.isDirectory()) return 0;
        int count = 0;
        File[] children = root.listFiles();
        if (children == null) return 0;
        for (File child : children) {
            if (child.isDirectory()) count += countApkFiles(child);
            else if (child.isFile() && child.getName().toLowerCase().endsWith(".apk")) count++;
        }
        return count;
    }

    /**
     * Verifies the Binder-reported Worker PID against the kernel process command line.
     * ActivityManager's process list is virtualized by BlackBox and may omit or rename
     * host Worker processes, so it is not authoritative for this exact-PID assertion.
     *
     * @return true only when this PID currently belongs to the exact expected process;
     *         false when the PID has exited or has been reused by a different process.
     */
    private static boolean isExactProcessRunning(
            Context context, int processId, String processName) {
        if (processId <= 0 || processName == null || processName.trim().isEmpty()) {
            throw new IllegalArgumentException("Invalid exact Worker identity");
        }
        File procDirectory = new File("/proc/" + processId);
        if (!procDirectory.isDirectory()) return false;

        File commandLine = new File(procDirectory, "cmdline");
        byte[] buffer = new byte[512];
        try (FileInputStream input = new FileInputStream(commandLine)) {
            int count = input.read(buffer);
            if (count <= 0) {
                throw new IllegalStateException("Worker /proc cmdline is empty for PID " + processId);
            }
            int length = 0;
            while (length < count && buffer[length] != 0) length++;
            String actualProcessName = new String(buffer, 0, length, StandardCharsets.UTF_8);
            return processName.equals(actualProcessName);
        } catch (java.io.FileNotFoundException exitedDuringRead) {
            if (!procDirectory.isDirectory()) return false;
            throw new IllegalStateException(
                    "Cannot read live Worker cmdline for PID " + processId, exitedDuringRead);
        } catch (java.io.IOException unreadable) {
            throw new IllegalStateException(
                    "Cannot verify exact Worker PID/name from procfs for PID " + processId,
                    unreadable);
        }
    }

    private static String exactProcessStartTime(int processId, String processName) {
        File procDirectory = new File("/proc/" + processId);
        if (!procDirectory.isDirectory()) return null;
        try (FileInputStream input = new FileInputStream(new File(procDirectory, "cmdline"))) {
            byte[] buffer = new byte[512];
            int count = input.read(buffer);
            if (count <= 0) return null;
            int length = 0;
            while (length < count && buffer[length] != 0) length++;
            String actual = new String(buffer, 0, length, StandardCharsets.UTF_8);
            if (!processName.equals(actual)) return null;
            String[] stat = readProcStatFields(procDirectory);
            if (stat == null || "Z".equals(stat[0]) || "X".equals(stat[0])) return null;
            return stat[1];
        } catch (IOException unreadable) {
            return null;
        }
    }

    private static String[] readProcStatFields(File procDirectory) throws IOException {
        byte[] buffer = new byte[4096];
        try (FileInputStream input = new FileInputStream(new File(procDirectory, "stat"))) {
            int count = input.read(buffer);
            if (count <= 0 || count == buffer.length) return null;
            String value = new String(buffer, 0, count, StandardCharsets.US_ASCII).trim();
            int closeParen = value.lastIndexOf(')');
            if (closeParen < 0 || closeParen + 1 >= value.length()) return null;
            String[] fields = value.substring(closeParen + 1).trim().split("\\s+");
            if (fields.length <= 19 || fields[0].length() != 1
                    || !fields[19].matches("[0-9]+")) return null;
            return new String[] { fields[0], fields[19] };
        }
    }

    private static String exactProcessDiagnostic(int processId, String processName) {
        File procDirectory = new File("/proc/" + processId);
        if (!procDirectory.isDirectory()) return "PROC_DIRECTORY_ABSENT";
        try {
            String[] stat = readProcStatFields(procDirectory);
            String cmdlineState;
            try (FileInputStream input = new FileInputStream(new File(procDirectory, "cmdline"))) {
                byte[] buffer = new byte[512];
                int count = input.read(buffer);
                if (count <= 0) {
                    cmdlineState = "CMDLINE_EMPTY";
                } else {
                    int length = 0;
                    while (length < count && buffer[length] != 0) length++;
                    String actual = new String(buffer, 0, length, StandardCharsets.UTF_8);
                    cmdlineState = processName.equals(actual)
                            ? "EXACT_WORKER_STILL_RUNNING"
                            : "CMDLINE_OTHER_" + safeToken(actual);
                }
            }
            if (stat == null) return cmdlineState + ";PROC_STAT_UNREADABLE";
            return cmdlineState + ";PROC_STATE=" + stat[0] + ";STARTTIME=" + stat[1];
        } catch (IOException unreadable) {
            return "PROC_READ_FAILED_" + unreadable.getClass().getSimpleName();
        }
    }

    private static void waitForExactProcessExit(
            Context context, int processId, String expectedStartTime, long timeoutMs) {
        File procDirectory = new File("/proc/" + processId);
        long deadline = SystemClock.elapsedRealtime() + timeoutMs;
        do {
            if (!procDirectory.exists()) return;
            if (!procDirectory.isDirectory()) {
                fail("The original Clone Worker procfs identity became unreadable");
            }
            try {
                String[] stat = readProcStatFields(procDirectory);
                if (stat != null && (!expectedStartTime.equals(stat[1])
                        || "Z".equals(stat[0]) || "X".equals(stat[0]))) return;
            } catch (IOException unreadable) {
                // Retry briefly; unreadable procfs is never treated as proof of exit.
            }
            SystemClock.sleep(100L);
        } while (SystemClock.elapsedRealtime() < deadline);
        if (!procDirectory.exists()) return;
        fail("The original Clone Worker PID/starttime is still live after stop request");
    }

    private static void waitForText(File file, String expected, int timeoutSeconds)
            throws Exception {
        long deadline = SystemClock.elapsedRealtime() + timeoutSeconds * 1000L;
        while (SystemClock.elapsedRealtime() < deadline) {
            if (file.isFile() && expected.equals(readText(file).trim())) return;
            SystemClock.sleep(500);
        }
        String actual = file.isFile() ? readText(file).trim() : "MISSING";
        fail("Expected persisted Clone file " + file.getName() + " to contain "
                + expected + " but was " + actual);
    }

    private static ProfileRuntimeStatusStore.Snapshot waitForProfileRuntimeRebind(
            Context context, String packageName, int userId, int previousPid,
            String previousBindingToken, int timeoutSeconds) {
        long deadline = SystemClock.elapsedRealtime() + timeoutSeconds * 1000L;
        ProfileRuntimeStatusStore.Snapshot latest =
                ProfileRuntimeStatusStore.read(context, packageName, userId);
        while (SystemClock.elapsedRealtime() < deadline) {
            latest = ProfileRuntimeStatusStore.read(context, packageName, userId);
            if (latest.exists && latest.current && latest.processId > 0
                    && latest.processId != previousPid
                    && latest.processBindingToken != null
                    && !latest.processBindingToken.equals(previousBindingToken)) {
                return latest;
            }
            SystemClock.sleep(500);
        }
        fail("Clone did not publish a current readback for a new Worker PID/binding token; "
                + "exists=" + latest.exists + "; current=" + latest.current
                + "; pid=" + latest.processId);
        return latest;
    }

    private static void waitForFile(File file, int timeoutSeconds) {
        long deadline = SystemClock.elapsedRealtime() + timeoutSeconds * 1000L;
        while (SystemClock.elapsedRealtime() < deadline) {
            if (file.isFile()) return;
            SystemClock.sleep(500);
        }
        fail("The Clone did not write the feature-split completion marker: " + file);
    }

    private static String readText(File file) throws Exception {
        try (FileInputStream input = new FileInputStream(file)) {
            byte[] data = new byte[(int) Math.min(file.length(), 4096)];
            int count = input.read(data);
            return new String(data, 0, Math.max(0, count), StandardCharsets.UTF_8);
        }
    }

    private static void copyFile(File source, File destination) throws Exception {
        try (FileInputStream input = new FileInputStream(source);
             FileOutputStream output = new FileOutputStream(destination, false)) {
            byte[] buffer = new byte[32768];
            int count;
            while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
            output.flush();
            output.getFD().sync();
        }
    }

    private static void deleteRecursively(File file) {
        if (file == null || !file.exists()) return;
        File[] children = file.listFiles();
        if (children != null) for (File child : children) deleteRecursively(child);
        file.delete();
    }

    private static Map<String, Object> copyPreferences(Map<String, ?> source) {
        Map<String, Object> copy = new HashMap<>();
        for (Map.Entry<String, ?> entry : source.entrySet()) {
            Object value = entry.getValue();
            if (value instanceof Set<?>) copy.put(entry.getKey(), new HashSet<>((Set<String>) value));
            else copy.put(entry.getKey(), value);
        }
        return copy;
    }

    private static void restorePreferences(
            SharedPreferences preferences, Map<String, Object> values) {
        SharedPreferences.Editor editor = preferences.edit().clear();
        for (Map.Entry<String, Object> entry : values.entrySet()) {
            Object value = entry.getValue();
            String key = entry.getKey();
            if (value instanceof String) editor.putString(key, (String) value);
            else if (value instanceof Boolean) editor.putBoolean(key, (Boolean) value);
            else if (value instanceof Integer) editor.putInt(key, (Integer) value);
            else if (value instanceof Long) editor.putLong(key, (Long) value);
            else if (value instanceof Float) editor.putFloat(key, (Float) value);
            else if (value instanceof Set<?>) editor.putStringSet(key, (Set<String>) value);
            else throw new IllegalStateException("Unsupported CloneStore preference type");
        }
        assertTrue("Could not restore isolated instrumentation preferences", editor.commit());
    }

    private static <T> T runOnEngineQueue(Callable<T> operation) throws Exception {
        CountDownLatch latch = new CountDownLatch(1);
        AtomicReference<T> value = new AtomicReference<>();
        AtomicReference<Throwable> failure = new AtomicReference<>();
        EngineOperationQueue.submit(operation, (result, error) -> {
            value.set(result);
            failure.set(error);
            latch.countDown();
        });
        assertTrue("Engine operation did not complete",
                latch.await(180, TimeUnit.SECONDS));
        if (failure.get() != null) {
            Throwable error = failure.get();
            if (error instanceof Exception) throw (Exception) error;
            throw new AssertionError("Engine operation failed", error);
        }
        return value.get();
    }
}
