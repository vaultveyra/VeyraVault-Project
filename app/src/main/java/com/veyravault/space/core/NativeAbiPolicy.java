package com.veyravault.space.core;

import java.util.Collections;
import java.util.Locale;
import java.util.List;
import java.util.Set;

/**
 * Pure-Java policy for the ABI selection behavior of the pinned virtualization Engine.
 *
 * This class does not read packages, install applications, or mutate Clone state.
 */
public final class NativeAbiPolicy {
    public enum HostBitness {
        BIT_32,
        BIT_64,
        UNKNOWN
    }

    public enum Decision {
        ALLOW_PURE_JAVA,
        ALLOW_ARM32,
        ALLOW_ARM64,
        REJECT_SPLIT_APK,
        REJECT_UNSUPPORTED_HOST_ABI,
        REJECT_HOST_BITNESS_MISMATCH,
        REJECT_TARGET_ABI_MISMATCH,
        REJECT_EXTRACTOR_ABI_MISSING,
        REJECT_UNSUPPORTED_NATIVE_ABI,
        UNKNOWN_HOST_BITNESS,
        UNKNOWN_APK_METADATA,
        REJECT_UNSUPPORTED_ENGINE_HOST_ABI,
        REJECT_ARMV7_NEON_UNSUPPORTED,
        UNKNOWN_ARMV7_NEON_CAPABILITY
    }

    public static final class Result {
        private final Decision decision;

        private Result(Decision decision) {
            this.decision = decision;
        }

        public Decision getDecision() {
            return decision;
        }

        public String getDiagnosticCode() {
            return "NATIVE_ABI_PREFLIGHT_" + decision.name();
        }

        public boolean isAllowed() {
            return decision == Decision.ALLOW_PURE_JAVA
                    || decision == Decision.ALLOW_ARM32
                    || decision == Decision.ALLOW_ARM64;
        }

        public String getUserMessage(boolean persian) {
            switch (decision) {
                case ALLOW_PURE_JAVA:
                case ALLOW_ARM32:
                case ALLOW_ARM64:
                    return "";
                case REJECT_SPLIT_APK:
                    return persian
                            ? "این بستهٔ Split به وابستگی‌های ایزولهٔ Feature نیاز دارد که بارگذار فعلی پشتیبانی نمی‌کند؛ برای جلوگیری از اجرای ناقص، ساخت Clone متوقف شد."
                            : "This split package uses isolated feature-split dependencies that the current loader does not support; cloning was blocked to prevent an incomplete app.";
                case REJECT_UNSUPPORTED_HOST_ABI:
                    return persian
                            ? "معماری پردازنده این دستگاه با ABIهای پشتیبانی‌شده موتور مجازی‌سازی سازگار نیست."
                            : "The device's primary ABI is not supported by the pinned virtualization Engine.";
                case REJECT_HOST_BITNESS_MISMATCH:
                    return persian
                            ? "نوع پردازش موتور با ABI انتخابی خودش ناسازگار است؛ راه‌اندازی موتور متوقف شد."
                            : "The Engine process bitness does not match its own selected native ABI; Engine startup was blocked.";
                case REJECT_TARGET_ABI_MISMATCH:
                    return persian
                            ? "برنامهٔ انتخاب‌شده کتابخانهٔ Native سازگار با معماری موتور فعال را ندارد؛ برای نصب آن به موتور هم‌معماری نیاز است."
                            : "The selected app has no native library for the active Engine ABI; a matching-bitness runtime is required.";
                case REJECT_EXTRACTOR_ABI_MISSING:
                    return persian
                            ? "APK برنامه کتابخانه‌ای برای مسیر استخراج انتخاب‌شده توسط موتور ندارد؛ نصب متوقف شد تا از Clone ناقص جلوگیری شود."
                            : "The APK has no native library for the ABI paths selected by the current Engine extractor.";
                case REJECT_UNSUPPORTED_NATIVE_ABI:
                    return persian
                            ? "این برنامه فقط کتابخانه‌های Native با معماری پشتیبانی‌نشده دارد."
                            : "This app contains native libraries only for architectures unsupported by the pinned Engine.";
                case UNKNOWN_HOST_BITNESS:
                    return persian
                            ? "نوع پردازش موتور با اطمینان قابل تشخیص نیست؛ نصب امن انجام نشد."
                            : "The Engine process bitness could not be determined safely; installation was blocked.";
                case REJECT_UNSUPPORTED_ENGINE_HOST_ABI:
                    return persian
                            ? "معماری پردازندهٔ میزبان با کتابخانه‌های Native موتور سازگار نیست."
                            : "The device CPU ABI is not supported by the pinned Engine.";
                case REJECT_ARMV7_NEON_UNSUPPORTED:
                    return persian
                            ? "پردازندهٔ ۳۲ بیتی ARM این دستگاه از NEON پشتیبانی نمی‌کند؛ برای جلوگیری از Crash، موتور بارگذاری نشد."
                            : "This 32-bit ARM CPU does not support NEON; the Engine was not loaded to prevent a native crash.";
                case UNKNOWN_ARMV7_NEON_CAPABILITY:
                    return persian
                            ? "پشتیبانی NEON در پردازندهٔ ARM قابل تأیید نیست؛ برای ایمنی موتور بارگذاری نشد."
                            : "ARM NEON capability could not be verified; the Engine was not loaded for safety.";
                case UNKNOWN_APK_METADATA:
                default:
                    return persian
                            ? "اطلاعات APK برای بررسی سازگاری کامل یا قابل‌خواندن نیست؛ نصب متوقف شد."
                            : "The APK metadata could not be read completely; installation was blocked.";
            }
        }
    }

    private NativeAbiPolicy() { }

    static Result resultFor(Decision decision) {
        return new Result(decision == null ? Decision.UNKNOWN_APK_METADATA : decision);
    }

    /** Pure host-CPU decision policy; native-probe results are injected by the caller. */
    public static Result evaluateHostCpu(
            String primaryDeviceAbi, HostBitness hostBitness, int neonProbeStatus) {
        String primary = primaryDeviceAbi == null ? ""
                : primaryDeviceAbi.trim().toLowerCase(Locale.US);

        HostBitness expected = bitnessForAbi(primary);
        if (hostBitness == null || hostBitness == HostBitness.UNKNOWN)
            return new Result(Decision.UNKNOWN_HOST_BITNESS);
        if (expected == HostBitness.UNKNOWN)
            return new Result(Decision.REJECT_UNSUPPORTED_ENGINE_HOST_ABI);
        if (expected != hostBitness)
            return new Result(Decision.REJECT_HOST_BITNESS_MISMATCH);

        if ("arm64-v8a".equals(primary))
            return new Result(Decision.ALLOW_ARM64);

        if ("armeabi-v7a".equals(primary)) {
            if (neonProbeStatus == 1) return new Result(Decision.ALLOW_ARM32);
            if (neonProbeStatus == 0)
                return new Result(Decision.REJECT_ARMV7_NEON_UNSUPPORTED);
            return new Result(Decision.UNKNOWN_ARMV7_NEON_CAPABILITY);
        }

        return new Result(Decision.REJECT_UNSUPPORTED_ENGINE_HOST_ABI);
    }

    /**
     * Selects the Engine ABI for the actual host process bitness, but only when
     * the physical device's primary ABI is ARM. Android may append ARM ABIs to
     * SUPPORTED_ABIS through Native Bridge on x86 devices; those translated ABIs
     * must never be treated as native Engine support.
     *
     * nativeDeviceAbi is Build.CPU_ABI (the device's primary ABI), not the
     * process-selected ABI. A 32-bit process on an ARM64 device may still choose
     * ARMv7 from SUPPORTED_32_BIT_ABIS.
     *
     * Only ABIs shipped by this ARM Engine build are eligible.
     */
    public static String selectEngineAbi(
            HostBitness processBitness,
            String[] supported32BitAbis,
            String[] supported64BitAbis,
            String nativeDeviceAbi) {
        final String deviceAbi = nativeDeviceAbi == null ? ""
                : nativeDeviceAbi.trim().toLowerCase(Locale.US);
        // Fail closed on x86/x86_64 hosts even when Native Bridge advertises
        // translated ARM ABIs in Build.SUPPORTED_*_ABIS.
        if (!"arm64-v8a".equals(deviceAbi)
                && !"armeabi-v7a".equals(deviceAbi)
                && !"armeabi".equals(deviceAbi)) {
            return null;
        }
        final String expected;
        final String[] candidates;
        if (processBitness == HostBitness.BIT_64) {
            expected = "arm64-v8a";
            candidates = supported64BitAbis;
        } else if (processBitness == HostBitness.BIT_32) {
            expected = "armeabi-v7a";
            candidates = supported32BitAbis;
        } else {
            return null;
        }

        if (candidates != null) {
            for (String candidate : candidates) {
                if (expected.equals(candidate)) return expected;
            }
        }
        // Pre-API-21 fallback only. Modern Android must expose the expected process
        // ABI in its bitness-specific array; never infer it from a translated ABI.
        return expected.equals(deviceAbi) ? expected : null;
    }

    static Result unknownResult() {
        return new Result(Decision.UNKNOWN_APK_METADATA);
    }

    static Result unsupportedSplitDependencies() {
        return new Result(Decision.REJECT_SPLIT_APK);
    }

    /**
     * Identifies which side produced the existing bitness-mismatch decision.
     * This is diagnostic-only; it never changes the policy decision.
     */
    public static String classifyDiagnosticOrigin(boolean hostGateAllowed, Decision decision) {
        if (decision == null) return "UNKNOWN";
        switch (decision) {
            case REJECT_HOST_BITNESS_MISMATCH:
                return "HOST_ENGINE_ABI_SELECTION";
            case REJECT_TARGET_ABI_MISMATCH:
                return "TARGET_APK_ABI_COVERAGE";
            case REJECT_UNSUPPORTED_NATIVE_ABI:
            case REJECT_EXTRACTOR_ABI_MISSING:
            case REJECT_SPLIT_APK:
                return "TARGET_APK_COMPATIBILITY";
            case UNKNOWN_APK_METADATA:
                return "APK_METADATA";
            case UNKNOWN_HOST_BITNESS:
            case REJECT_UNSUPPORTED_ENGINE_HOST_ABI:
            case REJECT_ARMV7_NEON_UNSUPPORTED:
            case UNKNOWN_ARMV7_NEON_CAPABILITY:
            case REJECT_UNSUPPORTED_HOST_ABI:
                return "HOST_ENGINE_COMPATIBILITY";
            default:
                return "NONE";
        }
    }

    public static HostBitness bitnessForAbi(String abi) {
        if (abi == null) return HostBitness.UNKNOWN;
        String value = abi.trim().toLowerCase(Locale.US);
        if ("arm64-v8a".equals(value) || "x86_64".equals(value)) return HostBitness.BIT_64;
        if ("armeabi-v7a".equals(value) || "armeabi".equals(value) || "x86".equals(value))
            return HostBitness.BIT_32;
        return HostBitness.UNKNOWN;
    }

    /**
     * Backward-compatible single-archive entry point. Production preflight supplies
     * the ABI set for every installed Base/Split part through evaluateParts().
     */
    public static Result evaluate(
            Set<String> nativeAbiDirectories,
            int splitCount,
            HostBitness hostBitness,
            String primaryDeviceAbi,
            boolean baseArchiveReadable) {
        return evaluateParts(Collections.singletonList(nativeAbiDirectories),
                splitCount, hostBitness, primaryDeviceAbi, baseArchiveReadable);
    }

    /**
     * A package is compatible only when one Engine ABI is present in every APK part
     * that contains native libraries. Java-only parts impose no ABI requirement.
     * This prevents a false positive where Base has ARM64 but a Feature split has
     * only ARMv7 (or vice versa): the union contains both ABIs, but neither Engine
     * can extract and load every part.
     */
    public static Result evaluateParts(
            List<Set<String>> nativeAbisByPart,
            int splitCount,
            HostBitness hostBitness,
            String primaryDeviceAbi,
            boolean baseArchiveReadable) {

        if (splitCount < 0 || !baseArchiveReadable
                || nativeAbisByPart == null || nativeAbisByPart.isEmpty()) {
            return new Result(Decision.UNKNOWN_APK_METADATA);
        }

        boolean hasNativeLibraries = false;
        boolean allPartsSupportArm64 = true;
        boolean allPartsSupportArm32 = true;
        boolean allPartsSupportGenericArmeabi = true;

        for (Set<String> partAbis : nativeAbisByPart) {
            if (partAbis == null) return new Result(Decision.UNKNOWN_APK_METADATA);
            if (partAbis.isEmpty()) continue;

            hasNativeLibraries = true;
            boolean partSupportsArm64 = partAbis.contains("arm64-v8a");
            boolean partSupportsArm32 = partAbis.contains("armeabi-v7a")
                    || partAbis.contains("armeabi");
            boolean partSupportsGenericArmeabi = partAbis.contains("armeabi");

            if (!partSupportsArm64 && !partSupportsArm32) {
                return new Result(Decision.REJECT_UNSUPPORTED_NATIVE_ABI);
            }
            allPartsSupportArm64 &= partSupportsArm64;
            allPartsSupportArm32 &= partSupportsArm32;
            allPartsSupportGenericArmeabi &= partSupportsGenericArmeabi;
        }

        if (!hasNativeLibraries) return new Result(Decision.ALLOW_PURE_JAVA);

        if (hostBitness == null || hostBitness == HostBitness.UNKNOWN)
            return new Result(Decision.UNKNOWN_HOST_BITNESS);

        if (primaryDeviceAbi == null || primaryDeviceAbi.trim().isEmpty())
            return new Result(Decision.UNKNOWN_HOST_BITNESS);

        String primaryAbi = primaryDeviceAbi.trim().toLowerCase(Locale.US);
        if (!"arm64-v8a".equals(primaryAbi)
                && !"armeabi-v7a".equals(primaryAbi)
                && !"armeabi".equals(primaryAbi)) {
            return new Result(Decision.REJECT_UNSUPPORTED_HOST_ABI);
        }

        HostBitness primaryBitness = bitnessForAbi(primaryAbi);
        if (primaryBitness != hostBitness)
            return new Result(Decision.REJECT_HOST_BITNESS_MISMATCH);

        if (HostBitness.BIT_64 == hostBitness) {
            if (allPartsSupportArm64) return new Result(Decision.ALLOW_ARM64);
            if (allPartsSupportArm32) return new Result(Decision.REJECT_TARGET_ABI_MISMATCH);
            return new Result(Decision.REJECT_UNSUPPORTED_NATIVE_ABI);
        }

        if ("armeabi-v7a".equals(primaryAbi)) {
            if (allPartsSupportArm32) return new Result(Decision.ALLOW_ARM32);
            if (allPartsSupportArm64) return new Result(Decision.REJECT_TARGET_ABI_MISMATCH);
            return new Result(Decision.REJECT_UNSUPPORTED_NATIVE_ABI);
        }

        if ("armeabi".equals(primaryAbi)) {
            if (allPartsSupportGenericArmeabi) return new Result(Decision.ALLOW_ARM32);
            if (allPartsSupportArm64 || allPartsSupportArm32)
                return new Result(Decision.REJECT_EXTRACTOR_ABI_MISSING);
            return new Result(Decision.REJECT_UNSUPPORTED_NATIVE_ABI);
        }

        return new Result(Decision.REJECT_UNSUPPORTED_NATIVE_ABI);
    }
}
