package com.veyravault.space.core;

import androidx.test.ext.junit.runners.AndroidJUnit4;

import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertEquals;

/** Pure policy tests; these cases never load the native Engine or touch Clone state. */
@RunWith(AndroidJUnit4.class)
public final class NativeNeonPolicyInstrumentationTest {

    @Test
    public void arm64HostAbiIsAcceptedWithoutOptionalArmv7Probe() {
        assertEquals(NativeAbiPolicy.Decision.ALLOW_ARM64,
                NativeAbiPolicy.evaluateHostCpu("arm64-v8a",
                        NativeAbiPolicy.HostBitness.BIT_64, NativeNeonProbe.UNKNOWN).getDecision());
    }

    @Test
    public void bit32ProcessSelectsArmv7AbiOnDualAbiCapableDevice() {
        assertEquals("armeabi-v7a", NativeAbiPolicy.selectEngineAbi(
                NativeAbiPolicy.HostBitness.BIT_32,
                new String[]{"armeabi-v7a", "armeabi"},
                new String[]{"arm64-v8a"},
                "arm64-v8a"));
    }

    @Test
    public void bit64ProcessSelectsArm64AbiOnDualAbiCapableDevice() {
        assertEquals("arm64-v8a", NativeAbiPolicy.selectEngineAbi(
                NativeAbiPolicy.HostBitness.BIT_64,
                new String[]{"armeabi-v7a"},
                new String[]{"arm64-v8a"},
                "arm64-v8a"));
    }

    @Test
    public void translatedArm64AbiIsNotSelectedOnX86_64Host() {
        assertEquals(null, NativeAbiPolicy.selectEngineAbi(
                NativeAbiPolicy.HostBitness.BIT_64,
                new String[]{"armeabi-v7a"},
                new String[]{"arm64-v8a"},
                "x86_64"));
    }

    @Test
    public void armv7NativeDeviceSelectsArmv7ForIts32BitProcess() {
        assertEquals("armeabi-v7a", NativeAbiPolicy.selectEngineAbi(
                NativeAbiPolicy.HostBitness.BIT_32,
                new String[]{"armeabi-v7a"},
                new String[0],
                "armeabi-v7a"));
    }

    @Test
    public void x86DeviceCannotBorrowTranslatedArmv7Abi() {
        assertEquals(null, NativeAbiPolicy.selectEngineAbi(
                NativeAbiPolicy.HostBitness.BIT_32,
                new String[]{"armeabi-v7a"},
                new String[]{"arm64-v8a"},
                "x86_64"));
    }

    @Test
    public void armv7RequiresPositiveRuntimeNeonDetection() {
        assertEquals(NativeAbiPolicy.Decision.ALLOW_ARM32,
                NativeAbiPolicy.evaluateHostCpu("armeabi-v7a",
                        NativeAbiPolicy.HostBitness.BIT_32, NativeNeonProbe.SUPPORTED).getDecision());
    }

    @Test
    public void armv7WithoutNeonIsRejected() {
        assertEquals(NativeAbiPolicy.Decision.REJECT_ARMV7_NEON_UNSUPPORTED,
                NativeAbiPolicy.evaluateHostCpu("armeabi-v7a",
                        NativeAbiPolicy.HostBitness.BIT_32, NativeNeonProbe.UNSUPPORTED).getDecision());
    }

    @Test
    public void unknownArmv7CapabilityFailsClosed() {
        assertEquals(NativeAbiPolicy.Decision.UNKNOWN_ARMV7_NEON_CAPABILITY,
                NativeAbiPolicy.evaluateHostCpu("armeabi-v7a",
                        NativeAbiPolicy.HostBitness.BIT_32, NativeNeonProbe.UNKNOWN).getDecision());
    }

    @Test
    public void unsupportedHostAbiIsRejected() {
        assertEquals(NativeAbiPolicy.Decision.REJECT_UNSUPPORTED_ENGINE_HOST_ABI,
                NativeAbiPolicy.evaluateHostCpu("x86_64",
                        NativeAbiPolicy.HostBitness.BIT_64, NativeNeonProbe.UNKNOWN).getDecision());
    }

    @Test
    public void genericArmeabiIsRejectedBecauseReleaseDoesNotPackageIt() {
        assertEquals(NativeAbiPolicy.Decision.REJECT_UNSUPPORTED_ENGINE_HOST_ABI,
                NativeAbiPolicy.evaluateHostCpu("armeabi",
                        NativeAbiPolicy.HostBitness.BIT_32, NativeNeonProbe.SUPPORTED).getDecision());
    }
    @Test
    public void processBitnessMismatchIsRejectedBeforeEngineStartup() {
        assertEquals(NativeAbiPolicy.Decision.REJECT_HOST_BITNESS_MISMATCH,
                NativeAbiPolicy.evaluateHostCpu("arm64-v8a",
                        NativeAbiPolicy.HostBitness.BIT_32,
                        NativeNeonProbe.UNKNOWN).getDecision());
    }

    @Test
    public void unknownProcessBitnessFailsClosed() {
        assertEquals(NativeAbiPolicy.Decision.UNKNOWN_HOST_BITNESS,
                NativeAbiPolicy.evaluateHostCpu("armeabi-v7a",
                        NativeAbiPolicy.HostBitness.UNKNOWN,
                        NativeNeonProbe.SUPPORTED).getDecision());
    }

    @Test
    public void mismatchedNativeAbisAcrossBaseAndFeatureAreRejected() {
        List<Set<String>> parts = Arrays.asList(
                abiSet("arm64-v8a"),
                abiSet("armeabi-v7a"));
        assertEquals(NativeAbiPolicy.Decision.REJECT_UNSUPPORTED_NATIVE_ABI,
                NativeAbiPolicy.evaluateParts(parts, 1,
                        NativeAbiPolicy.HostBitness.BIT_64, "arm64-v8a", true).getDecision());
    }

    @Test
    public void alternateRuntimeIsSelectedOnlyWhenEveryNativePartSupportsIt() {
        List<Set<String>> parts = Arrays.asList(
                abiSet("arm64-v8a", "armeabi-v7a"),
                abiSet("armeabi-v7a"));
        assertEquals(NativeAbiPolicy.Decision.REJECT_TARGET_ABI_MISMATCH,
                NativeAbiPolicy.evaluateParts(parts, 1,
                        NativeAbiPolicy.HostBitness.BIT_64, "arm64-v8a", true).getDecision());
    }

    @Test
    public void javaOnlySplitDoesNotInvalidateCompatibleNativeBase() {
        List<Set<String>> parts = Arrays.asList(
                abiSet("arm64-v8a"),
                new HashSet<String>());
        assertEquals(NativeAbiPolicy.Decision.ALLOW_ARM64,
                NativeAbiPolicy.evaluateParts(parts, 1,
                        NativeAbiPolicy.HostBitness.BIT_64, "arm64-v8a", true).getDecision());
    }

    @Test
    public void armv7RuntimeAcceptsEveryNativePartWithV7aOrGenericArmeabi() {
        List<Set<String>> parts = Arrays.asList(
                abiSet("armeabi-v7a"),
                abiSet("armeabi"));
        assertEquals(NativeAbiPolicy.Decision.ALLOW_ARM32,
                NativeAbiPolicy.evaluateParts(parts, 1,
                        NativeAbiPolicy.HostBitness.BIT_32, "armeabi-v7a", true).getDecision());
    }

    private static Set<String> abiSet(String... values) {
        return new HashSet<String>(Arrays.asList(values));
    }

}
