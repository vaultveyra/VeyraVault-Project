package com.veyravault.space.core;

import android.content.Context;

import androidx.test.platform.app.InstrumentationRegistry;
import androidx.test.ext.junit.runners.AndroidJUnit4;

import org.junit.Test;

import java.util.Collections;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

/** Read-only smoke tests for PackageManager/APK inspection in the instrumentation APK. */
@RunWith(AndroidJUnit4.class)
public final class NativeAbiPreflightInstrumentationTest {

    @Test
    public void instrumentationHarnessApkIsReadAsPureJavaAndSnapshotRemainsBoundToPackage() {
        // Inspect the separate Android test APK, not the Debug target APK. The target
        // intentionally contains an x86_64-only test Probe so it can install on the
        // x86_64 emulator; that Probe must not make the test APK appear non-Java.
        Context context = InstrumentationRegistry.getInstrumentation().getContext();

        NativeAbiPreflight.Result result =
                NativeAbiPreflight.inspectInstalledPackage(context, context.getPackageName());

        assertNotNull("Preflight must always return a result", result);
        assertEquals("The instrumentation APK should remain pure Java",
                NativeAbiPolicy.Decision.ALLOW_PURE_JAVA, result.getDecision());
        assertTrue("A readable unchanged instrumentation APK should pass its file-stamp check",
                result.matchesInstalledPackage(context, context.getPackageName()));
        assertFalse("A preflight result must not be reusable for a different package",
                result.matchesInstalledPackage(context, context.getPackageName() + ".different"));

        String diagnostics = result.getDiagnosticDetails(false);
        assertTrue("Diagnostics must include actual process bitness",
                diagnostics.contains("Engine process bitness:"));
        assertTrue("Diagnostics must include ordered device ABIs",
                diagnostics.contains("Device-supported ABIs:"));
        assertTrue("Diagnostics must include the Engine-selected primary ABI",
                diagnostics.contains("Engine-selected primary ABI:"));
        assertTrue("Diagnostics must include the complete scanned target ABI set",
                diagnostics.contains("Native ABI directories in Base and all Splits:"));
    }

    @Test
    public void bitnessMismatchOriginSeparatesHostGateFromTargetApkCoverage() {
        NativeAbiPolicy.Result targetMismatch = NativeAbiPolicy.evaluate(
                Collections.singleton("armeabi-v7a"), 0,
                NativeAbiPolicy.HostBitness.BIT_64, "arm64-v8a", true);
        assertEquals(NativeAbiPolicy.Decision.REJECT_TARGET_ABI_MISMATCH,
                targetMismatch.getDecision());
        assertEquals("TARGET_APK_ABI_COVERAGE",
                NativeAbiPolicy.classifyDiagnosticOrigin(true, targetMismatch.getDecision()));
        String targetCode = NativeAbiPreflight.targetAbiMismatchMessage(
                "arm64-v8a", "armeabi-v7a", false);
        assertTrue("Target diagnostics must name the required 64-bit Engine ABI",
                targetCode.contains("arm64-v8a"));
        assertTrue("Target diagnostics must name the installed 32-bit APK ABI",
                targetCode.contains("armeabi-v7a"));
        String targetPersian = NativeAbiPreflight.targetAbiMismatchMessage(
                "arm64-v8a", "armeabi-v7a", true);
        assertTrue("Persian target diagnostics must distinguish target APK coverage",
                targetPersian.contains("ABI موردنیاز موتور"));

        NativeAbiPolicy.Result targetMismatchOnArm32 = NativeAbiPolicy.evaluate(
                Collections.singleton("arm64-v8a"), 0,
                NativeAbiPolicy.HostBitness.BIT_32, "armeabi-v7a", true);
        assertEquals(NativeAbiPolicy.Decision.REJECT_TARGET_ABI_MISMATCH,
                targetMismatchOnArm32.getDecision());
        assertEquals("TARGET_APK_ABI_COVERAGE",
                NativeAbiPolicy.classifyDiagnosticOrigin(false, targetMismatchOnArm32.getDecision()));

        NativeAbiPolicy.Result universalForArm64 = NativeAbiPolicy.evaluate(
                new java.util.HashSet<String>(java.util.Arrays.asList("arm64-v8a", "armeabi-v7a")),
                0, NativeAbiPolicy.HostBitness.BIT_64, "arm64-v8a", true);
        assertEquals(NativeAbiPolicy.Decision.ALLOW_ARM64, universalForArm64.getDecision());

        NativeAbiPolicy.Result universalForArm32 = NativeAbiPolicy.evaluate(
                new java.util.HashSet<String>(java.util.Arrays.asList("arm64-v8a", "armeabi-v7a")),
                0, NativeAbiPolicy.HostBitness.BIT_32, "armeabi-v7a", true);
        assertEquals(NativeAbiPolicy.Decision.ALLOW_ARM32, universalForArm32.getDecision());

        NativeAbiPolicy.Result hostMismatch = NativeAbiPolicy.evaluateHostCpu(
                "arm64-v8a", NativeAbiPolicy.HostBitness.BIT_32, 0);
        assertEquals(NativeAbiPolicy.Decision.REJECT_HOST_BITNESS_MISMATCH,
                hostMismatch.getDecision());
        assertEquals("HOST_ENGINE_ABI_SELECTION",
                NativeAbiPolicy.classifyDiagnosticOrigin(false, hostMismatch.getDecision()));
    }

    @Test
    public void missingPackageMetadataFailsClosedWithoutEngineOrCloneMutation() {
        Context context = InstrumentationRegistry.getInstrumentation().getContext();

        NativeAbiPreflight.Result result = NativeAbiPreflight.inspectInstalledPackage(
                context, "com.veyravault.test.package.that.does.not.exist");

        assertNotNull(result);
        assertEquals(NativeAbiPolicy.Decision.UNKNOWN_APK_METADATA, result.getDecision());
        assertFalse(result.isAllowed());
    }
}
