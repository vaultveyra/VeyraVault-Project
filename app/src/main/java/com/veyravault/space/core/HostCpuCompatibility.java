package com.veyravault.space.core;

import com.veyravault.space.BuildConfig;

/** Startup gate for the pinned Engine host-native ABI requirements. */
public final class HostCpuCompatibility {
    /** One immutable observation of this process and its Engine ABI selection. */
    static final class Snapshot {
        final NativeAbiPolicy.HostBitness processBitness;
        final String primaryAbi;
        final NativeAbiPolicy.Result result;

        Snapshot(NativeAbiPolicy.HostBitness processBitness, String primaryAbi,
                 NativeAbiPolicy.Result result) {
            this.processBitness = processBitness;
            this.primaryAbi = primaryAbi;
            this.result = result;
        }
    }

    private static volatile Snapshot cachedSnapshot;

    private HostCpuCompatibility() { }

    static Snapshot snapshot() {
        Snapshot current = cachedSnapshot;
        if (current != null) return current;
        synchronized (HostCpuCompatibility.class) {
            current = cachedSnapshot;
            if (current != null) return current;

            // Read process bitness once and select the ABI from that exact observation.
            NativeAbiPolicy.HostBitness processBitness =
                    NativeAbiPreflight.resolveHostBitness(null);
            String primaryAbi =
                    NativeAbiPreflight.resolveHostPrimaryAbi(processBitness);

            NativeAbiPolicy.Result result;
            if (BuildConfig.DEBUG) {
                // Debug instrumentation omits the runtime Engine native module.
                result = NativeAbiPolicy.resultFor(NativeAbiPolicy.Decision.ALLOW_PURE_JAVA);
            } else {
                int neonStatus = NativeNeonProbe.UNKNOWN;
                if ("armeabi-v7a".equalsIgnoreCase(primaryAbi)) {
                    neonStatus = NativeNeonProbe.detect();
                }
                result = NativeAbiPolicy.evaluateHostCpu(primaryAbi, processBitness, neonStatus);
            }

            current = new Snapshot(processBitness, primaryAbi, result);
            cachedSnapshot = current;
            return current;
        }
    }

    public static NativeAbiPolicy.Result initialize() {
        return snapshot().result;
    }

    public static boolean isEngineSupported() {
        return initialize().isAllowed();
    }
}
