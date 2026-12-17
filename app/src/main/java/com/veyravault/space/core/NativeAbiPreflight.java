package com.veyravault.space.core;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Process;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Enumeration;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/**
 * Read-only preflight for apps already installed on the host device.
 *
 * It only reads PackageManager metadata and APK ZIP entry names. It does not
 * install, launch, uninstall, clear, or modify a target app or Clone.
 */
public final class NativeAbiPreflight {
    public static final class Result {
        private final String packageName;
        private final String packageFingerprint;
        private final NativeAbiPolicy.Result policyResult;
        private final int splitCount;
        private final String diagnosticOverride;
        private final DiagnosticSnapshot diagnosticSnapshot;

        private Result(String packageName, String packageFingerprint,
                       NativeAbiPolicy.Result policyResult, int splitCount) {
            this(packageName, packageFingerprint, policyResult, splitCount, null, null);
        }

        private Result(String packageName, String packageFingerprint,
                       NativeAbiPolicy.Result policyResult, int splitCount,
                       String diagnosticOverride) {
            this(packageName, packageFingerprint, policyResult, splitCount,
                    diagnosticOverride, null);
        }

        private Result(String packageName, String packageFingerprint,
                       NativeAbiPolicy.Result policyResult, int splitCount,
                       String diagnosticOverride, DiagnosticSnapshot diagnosticSnapshot) {
            this.packageName = packageName;
            this.packageFingerprint = packageFingerprint;
            this.policyResult = policyResult;
            this.splitCount = splitCount;
            this.diagnosticOverride = diagnosticOverride;
            this.diagnosticSnapshot = diagnosticSnapshot;
        }

        /** Human-readable, redacted ABI facts for the selected package and host process. */
        public String getDiagnosticDetails(boolean persian) {
            if (diagnosticSnapshot == null) {
                return NativeAbiPreflight.getHostEnvironmentSummary(persian);
            }
            return diagnosticSnapshot.format(packageName, getDiagnosticCode(), persian);
        }

        public boolean hasSplits() {
            return splitCount > 0;
        }

        public int getSplitCount() {
            return splitCount;
        }

        public boolean isAllowed() {
            return policyResult != null && policyResult.isAllowed();
        }

        public NativeAbiPolicy.Decision getDecision() {
            return policyResult == null
                    ? NativeAbiPolicy.Decision.UNKNOWN_APK_METADATA
                    : policyResult.getDecision();
        }

        /**
         * True when the host Engine is healthy but the selected app's installed
         * Base/Split APK set does not contain the ABI of this Engine process.
         * This is an app-runtime routing requirement, not a host CPU failure.
         */
        public boolean requiresAlternateEngine() {
            return getDecision() == NativeAbiPolicy.Decision.REJECT_TARGET_ABI_MISMATCH;
        }

        /** ABI required by the selected app's complete Base/Split set when the host ABI differs. */
        public String getRequiredEngineAbi() {
            if (!requiresAlternateEngine() || diagnosticSnapshot == null) return null;
            String available = diagnosticSnapshot.targetNativeAbis;
            if (available == null) return null;
            String normalized = available.toLowerCase(java.util.Locale.US);
            if (normalized.contains("armeabi-v7a") || normalized.contains("armeabi")) {
                return "armeabi-v7a";
            }
            if (normalized.contains("arm64-v8a")) return "arm64-v8a";
            return null;
        }

        public String getDiagnosticCode() {
            if (diagnosticOverride != null) return diagnosticOverride;
            return policyResult == null
                    ? "NATIVE_ABI_PREFLIGHT_UNKNOWN_APK_METADATA"
                    : policyResult.getDiagnosticCode();
        }

        public String getUserMessage(boolean persian) {
            if (requiresAlternateEngine() && diagnosticSnapshot != null) {
                return targetAbiMismatchMessage(
                        diagnosticSnapshot.primaryAbi,
                        diagnosticSnapshot.targetNativeAbis,
                        persian);
            }
            return policyResult == null
                    ? NativeAbiPolicy.unknownResult().getUserMessage(persian)
                    : policyResult.getUserMessage(persian);
        }

        /**
         * Re-check PackageManager identity and APK file stamps immediately before
         * Engine installation. A package update between preflight and install fails closed.
         */
        public boolean matchesInstalledPackage(Context context, String requestedPackageName) {
            if (!isAllowed() || context == null || packageName == null
                    || !packageName.equals(requestedPackageName) || packageFingerprint == null) {
                return false;
            }
            try {
                ApplicationInfo info = getApplicationInfo(context.getPackageManager(), packageName);
                return packageFingerprint.equals(fingerprint(info));
            } catch (Exception failure) {
                return false;
            }
        }
    }

    private static final class DiagnosticSnapshot {
        final NativeAbiPolicy.HostBitness processBitness;
        final String primaryAbi;
        final String supportedAbis;
        final String targetNativeAbis;
        final int splitCount;
        final boolean hostGateAllowed;
        final String scanStatus;
        final String origin;

        DiagnosticSnapshot(NativeAbiPolicy.HostBitness processBitness, String primaryAbi,
                           String supportedAbis, String targetNativeAbis, int splitCount,
                           boolean hostGateAllowed, String scanStatus,
                           NativeAbiPolicy.Decision decision) {
            this.processBitness = processBitness == null
                    ? NativeAbiPolicy.HostBitness.UNKNOWN : processBitness;
            this.primaryAbi = primaryAbi;
            this.supportedAbis = supportedAbis;
            this.targetNativeAbis = targetNativeAbis;
            this.splitCount = splitCount;
            this.hostGateAllowed = hostGateAllowed;
            this.scanStatus = scanStatus;
            this.origin = NativeAbiPolicy.classifyDiagnosticOrigin(hostGateAllowed, decision);
        }

        String format(String packageName, String diagnosticCode, boolean persian) {
            StringBuilder output = new StringBuilder();
            if (persian) {
                output.append("بسته: ").append(packageName == null ? "نامشخص" : packageName);
                output.append("\nکد تشخیص: ").append(diagnosticCode);
                output.append("\nپردازش موتور: ").append(bitnessLabel(processBitness));
                output.append("\nABIهای پشتیبانی‌شدهٔ دستگاه: ").append(safe(supportedAbis));
                output.append("\nABI اصلی انتخاب‌شده برای موتور: ").append(safe(primaryAbi));
                output.append("\nABIهای Native در Base و تمام Splitها: ").append(safe(targetNativeAbis));
                output.append("\nتعداد Splitهای نصب‌شده: ").append(splitCount < 0 ? "نامشخص" : splitCount);
                output.append("\nکنترل ABI میزبان: ").append(hostGateAllowed ? "مجاز" : "رد شده");
                output.append("\nمنشأ تشخیص: ").append(originLabel(origin, true));
                output.append("\nوضعیت خواندن APKها: ").append(safe(scanStatus));
                output.append("\nاین گزارش فقط فرادادهٔ بسته و معماری را می‌خواند؛ داده یا تنظیمات Clone را تغییر نمی‌دهد.");
            } else {
                output.append("Package: ").append(packageName == null ? "unknown" : packageName);
                output.append("\nDiagnostic code: ").append(diagnosticCode);
                output.append("\nEngine process bitness: ").append(bitnessLabel(processBitness));
                output.append("\nDevice-supported ABIs: ").append(safe(supportedAbis));
                output.append("\nEngine-selected primary ABI: ").append(safe(primaryAbi));
                output.append("\nNative ABI directories in Base and all Splits: ").append(safe(targetNativeAbis));
                output.append("\nInstalled split count: ").append(splitCount < 0 ? "unknown" : splitCount);
                output.append("\nHost ABI gate: ").append(hostGateAllowed ? "allowed" : "rejected");
                output.append("\nDiagnostic origin: ").append(originLabel(origin, false));
                output.append("\nAPK read status: ").append(safe(scanStatus));
                output.append("\nThis report reads package metadata only; it does not modify Clone data or settings.");
            }
            return output.toString();
        }

        private static String safe(String value) {
            return value == null || value.trim().isEmpty() ? "unavailable" : value;
        }

        private static String bitnessLabel(NativeAbiPolicy.HostBitness bitness) {
            if (bitness == NativeAbiPolicy.HostBitness.BIT_64) return "64-bit";
            if (bitness == NativeAbiPolicy.HostBitness.BIT_32) return "32-bit";
            return "unknown";
        }

        private static String originLabel(String origin, boolean persian) {
            if ("HOST_ENGINE_ABI_SELECTION".equals(origin))
                return persian ? "انتخاب ABI پردازش موتور میزبان" : "host Engine ABI selection";
            if ("TARGET_APK_ABI_COVERAGE".equals(origin))
                return persian ? "نبود ABI سازگار در APK هدف" : "target APK lacks the Engine-compatible ABI";
            if ("TARGET_APK_COMPATIBILITY".equals(origin))
                return persian ? "سازگاری کتابخانه‌های Native در APK هدف" : "target APK native-library compatibility";
            if ("HOST_ENGINE_COMPATIBILITY".equals(origin))
                return persian ? "سازگاری معماری موتور میزبان" : "host Engine compatibility";
            if ("APK_METADATA".equals(origin))
                return persian ? "فراداده یا ساختار APK" : "APK metadata or structure";
            return persian ? "مورد رد ABI مشخص نشد" : "no ABI rejection identified";
        }
    }

    static String targetAbiMismatchMessage(String engineAbi, String targetAbis, boolean persian) {
        String required = engineAbi == null || engineAbi.trim().isEmpty()
                ? "unknown" : engineAbi.trim();
        String available = targetAbis == null || targetAbis.trim().isEmpty()
                ? "unknown" : targetAbis.trim();
        if (persian) {
            return "کتابخانهٔ Native سازگار با موتور فعال در APK این برنامه پیدا نشد. "
                    + "ABI موردنیاز موتور: " + required
                    + "؛ ABIهای موجود در Base و Splitها: " + available
                    + ". نصب با این پردازش متوقف شد تا از اجرای ناقص یا Crash جلوگیری شود.";
        }
        return "The installed APK set has no native library compatible with the active Engine. "
                + "Required Engine ABI: " + required
                + "; ABIs found in Base and Splits: " + available
                + ". Installation was blocked to prevent an incomplete launch or native crash.";
    }

    private static volatile String lastSnapshotDiagnostic = "NOT_STARTED";

    public static String getLastSnapshotDiagnostic() {
        return lastSnapshotDiagnostic;
    }

    private static File snapshotFailure(String code, Throwable failure) {
        lastSnapshotDiagnostic = code;
        if (failure == null) {
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_INSTALL_SOURCE_SNAPSHOT_FAILED,
                    null, null, -1, code);
        } else {
            CloneRuntimeTrace.recordFailure(CloneRuntimeTrace.Event.ENGINE_INSTALL_SOURCE_SNAPSHOT_FAILED,
                    null, -1, failure);
        }
        return null;
    }

    private NativeAbiPreflight() { }

    public static Result inspectInstalledPackage(Context context, String packageName) {
        Context app = context == null ? null : context.getApplicationContext();
        if (app == null) app = context;
        if (app == null || packageName == null || packageName.trim().isEmpty()) {
            return unknown(packageName, null, "PREFLIGHT_INVALID_INPUT");
        }

        // Capture the process facts before the gate. The host decision remains authoritative
        // and fail-closed; package inspection below is read-only and exists only to explain it.
        HostCpuCompatibility.Snapshot hostSnapshot = HostCpuCompatibility.snapshot();
        NativeAbiPolicy.HostBitness bitness = hostSnapshot.processBitness;
        String primaryAbi = hostSnapshot.primaryAbi;
        NativeAbiPolicy.Result hostCompatibility = hostSnapshot.result;
        boolean hostGateAllowed = hostCompatibility.isAllowed();

        final ApplicationInfo info;
        try {
            info = getApplicationInfo(app.getPackageManager(), packageName);
        } catch (PackageManager.NameNotFoundException missing) {
            DiagnosticSnapshot snapshot = diagnosticSnapshot(bitness, primaryAbi, null, -1,
                    hostGateAllowed, "PACKAGE_NOT_FOUND",
                    hostGateAllowed ? NativeAbiPolicy.Decision.UNKNOWN_APK_METADATA
                            : hostCompatibility.getDecision());
            return failedInspection(packageName, null, hostCompatibility, hostGateAllowed,
                    "PREFLIGHT_PACKAGE_NOT_FOUND", snapshot);
        } catch (Exception packageManagerFailure) {
            DiagnosticSnapshot snapshot = diagnosticSnapshot(bitness, primaryAbi, null, -1,
                    hostGateAllowed, "PACKAGE_MANAGER_READ_FAILED",
                    hostGateAllowed ? NativeAbiPolicy.Decision.UNKNOWN_APK_METADATA
                            : hostCompatibility.getDecision());
            return failedInspection(packageName, null, hostCompatibility, hostGateAllowed,
                    "PREFLIGHT_PACKAGE_MANAGER_READ_FAILED", snapshot);
        }
        if (info == null) {
            DiagnosticSnapshot snapshot = diagnosticSnapshot(bitness, primaryAbi, null, -1,
                    hostGateAllowed, "PACKAGE_INFO_NULL",
                    hostGateAllowed ? NativeAbiPolicy.Decision.UNKNOWN_APK_METADATA
                            : hostCompatibility.getDecision());
            return failedInspection(packageName, null, hostCompatibility, hostGateAllowed,
                    "PREFLIGHT_PACKAGE_INFO_NULL", snapshot);
        }
        if (info.sourceDir == null || info.sourceDir.trim().isEmpty()) {
            DiagnosticSnapshot snapshot = diagnosticSnapshot(bitness, primaryAbi, null, -1,
                    hostGateAllowed, "BASE_APK_MISSING",
                    hostGateAllowed ? NativeAbiPolicy.Decision.UNKNOWN_APK_METADATA
                            : hostCompatibility.getDecision());
            return failedInspection(packageName, null, hostCompatibility, hostGateAllowed,
                    "PREFLIGHT_BASE_APK_MISSING", snapshot);
        }

        String[] splitPaths = info.splitSourceDirs;
        int splitCount = splitPaths == null ? 0 : splitPaths.length;
        try {
            validateSplitMetadata(info, splitCount);
        } catch (Exception malformed) {
            DiagnosticSnapshot snapshot = diagnosticSnapshot(bitness, primaryAbi, null, splitCount,
                    hostGateAllowed, "SPLIT_METADATA_INVALID",
                    hostGateAllowed ? NativeAbiPolicy.Decision.UNKNOWN_APK_METADATA
                            : hostCompatibility.getDecision());
            return failedInspection(packageName, null, hostCompatibility, hostGateAllowed,
                    "PREFLIGHT_SPLIT_METADATA_INVALID", snapshot);
        }

        String packageFingerprint = fingerprint(info);
        final List<Set<String>> nativeAbisByPart;
        final Set<String> nativeAbis;
        try {
            // Keep each PackageManager-selected APK part separate: the Engine extracts
            // native libraries from each Base/Config/Feature APK independently.
            nativeAbisByPart = scanInstalledApkSet(info);
            nativeAbis = unionNativeAbis(nativeAbisByPart);
        } catch (IOException archiveFailure) {
            DiagnosticSnapshot snapshot = diagnosticSnapshot(bitness, primaryAbi, null, splitCount,
                    hostGateAllowed, "APK_ARCHIVE_SCAN_FAILED",
                    hostGateAllowed ? NativeAbiPolicy.Decision.UNKNOWN_APK_METADATA
                            : hostCompatibility.getDecision());
            return failedInspection(packageName, packageFingerprint, hostCompatibility,
                    hostGateAllowed, "PREFLIGHT_APK_ARCHIVE_SCAN_FAILED", snapshot);
        } catch (Exception scanFailure) {
            DiagnosticSnapshot snapshot = diagnosticSnapshot(bitness, primaryAbi, null, splitCount,
                    hostGateAllowed, "APK_SCAN_FAILED",
                    hostGateAllowed ? NativeAbiPolicy.Decision.UNKNOWN_APK_METADATA
                            : hostCompatibility.getDecision());
            return failedInspection(packageName, packageFingerprint, hostCompatibility,
                    hostGateAllowed, "PREFLIGHT_APK_SCAN_FAILED", snapshot);
        }

        if (!hostGateAllowed) {
            DiagnosticSnapshot snapshot = diagnosticSnapshot(bitness, primaryAbi, nativeAbis,
                    splitCount, false, "SCANNED", hostCompatibility.getDecision());
            return new Result(packageName, packageFingerprint, hostCompatibility,
                    splitCount, null, snapshot);
        }

        NativeAbiPolicy.Result decision = NativeAbiPolicy.evaluateParts(
                nativeAbisByPart, splitCount, bitness, primaryAbi, true);
        DiagnosticSnapshot snapshot = diagnosticSnapshot(bitness, primaryAbi, nativeAbis,
                splitCount, true, "SCANNED", decision.getDecision());
        return new Result(packageName, packageFingerprint, decision, splitCount, null, snapshot);
    }

    private static Result failedInspection(String packageName, String fingerprint,
                                           NativeAbiPolicy.Result hostCompatibility,
                                           boolean hostGateAllowed, String diagnosticCode,
                                           DiagnosticSnapshot snapshot) {
        if (!hostGateAllowed) {
            // Preserve the host-gate rejection as the primary decision, as before this
            // diagnostic enhancement. The package scan never makes this result allowable.
            return new Result(packageName, fingerprint, hostCompatibility, -1,
                    null, snapshot);
        }
        return unknown(packageName, fingerprint, diagnosticCode, snapshot);
    }

    private static DiagnosticSnapshot diagnosticSnapshot(
            NativeAbiPolicy.HostBitness bitness, String primaryAbi, Set<String> targetAbis,
            int splitCount, boolean hostGateAllowed, String scanStatus,
            NativeAbiPolicy.Decision decision) {
        return new DiagnosticSnapshot(bitness, primaryAbi, joinAbis(Build.SUPPORTED_ABIS),
                formatAbiSet(targetAbis), splitCount, hostGateAllowed, scanStatus, decision);
    }

    private static String joinAbis(String[] values) {
        if (values == null || values.length == 0) return "unavailable";
        StringBuilder output = new StringBuilder();
        for (String value : values) {
            if (value == null || value.trim().isEmpty()) continue;
            if (output.length() > 0) output.append(", ");
            output.append(value.trim());
        }
        return output.length() == 0 ? "unavailable" : output.toString();
    }

    private static String formatAbiSet(Set<String> values) {
        if (values == null) return "not scanned";
        if (values.isEmpty()) return "none (pure-Java APK set)";
        List<String> sorted = new ArrayList<String>(values);
        Collections.sort(sorted);
        StringBuilder output = new StringBuilder();
        for (String value : sorted) {
            if (output.length() > 0) output.append(", ");
            output.append(value);
        }
        return output.toString();
    }

    private static Result unknown(String packageName, String fingerprint) {
        return unknown(packageName, fingerprint, null);
    }

    private static Result unknown(String packageName, String fingerprint, String diagnosticCode) {
        return unknown(packageName, fingerprint, diagnosticCode, null);
    }

    private static Result unknown(String packageName, String fingerprint, String diagnosticCode,
                                   DiagnosticSnapshot snapshot) {
        NativeAbiPolicy.Result decision = NativeAbiPolicy.evaluate(
                null, -1, NativeAbiPolicy.HostBitness.UNKNOWN, null, false);
        return new Result(packageName, fingerprint, decision, -1, diagnosticCode, snapshot);
    }

    private static List<Set<String>> scanInstalledApkSet(ApplicationInfo info)
            throws IOException {
        List<Set<String>> abisByPart = new ArrayList<Set<String>>();
        abisByPart.add(scanApkPart(info.sourceDir));
        String[] splits = info.splitSourceDirs;
        if (splits != null) {
            for (String split : splits) abisByPart.add(scanApkPart(split));
        }
        return abisByPart;
    }

    private static Set<String> unionNativeAbis(List<Set<String>> abisByPart) {
        Set<String> combined = new LinkedHashSet<String>();
        if (abisByPart != null) {
            for (Set<String> partAbis : abisByPart) {
                if (partAbis != null) combined.addAll(partAbis);
            }
        }
        return combined;
    }

    private static Set<String> scanApkPart(String path) throws IOException {
        if (path == null || path.trim().isEmpty()) throw new IOException("APK part path missing");
        File file = new File(path);
        if (!file.isFile() || !file.canRead())
            throw new IOException("APK part is not a readable regular file");
        Set<String> abis = new LinkedHashSet<String>();
        try (ZipFile archive = new ZipFile(file)) {
            Enumeration<? extends ZipEntry> entries = archive.entries();
            while (entries.hasMoreElements()) {
                ZipEntry entry = entries.nextElement();
                if (entry.isDirectory()) continue;
                String[] parts = entry.getName().split("/");
                if (parts.length == 3 && "lib".equals(parts[0])
                        && parts[2].endsWith(".so") && !parts[1].trim().isEmpty()) {
                    abis.add(parts[1]);
                }
            }
        }
        return abis;
    }

    private static void validateSplitMetadata(ApplicationInfo info, int splitCount) throws Exception {
        if (splitCount < 0) throw new IOException("Split count is invalid");
        String[] splits = info.splitSourceDirs;
        if (splitCount == 0) return;
        Set<String> paths = new LinkedHashSet<String>();
        File baseFile = new File(info.sourceDir);
        if (!baseFile.isFile() || !baseFile.canRead()) {
            throw new IOException("Base APK metadata is not a readable file");
        }
        File canonicalBase = baseFile.getCanonicalFile();
        File packageDirectory = canonicalBase.getParentFile();
        if (packageDirectory == null) throw new IOException("Base APK package directory is missing");
        paths.add(canonicalBase.getPath());
        for (String split : splits) {
            if (split == null || split.trim().isEmpty()) {
                throw new IOException("Split APK metadata is incomplete");
            }
            File splitFile = new File(split);
            File canonicalSplit = splitFile.getCanonicalFile();
            if (!splitFile.isFile() || !splitFile.canRead()
                    || !canonicalSplit.getParentFile().equals(packageDirectory)
                    || !paths.add(canonicalSplit.getPath())) {
                throw new IOException("Split APK path is outside or duplicated in the installed package directory");
            }
        }
        if (Build.VERSION.SDK_INT >= 26) {
            java.lang.reflect.Field namesField = ApplicationInfo.class.getField("splitNames");
            Object value = namesField.get(info);
            if (!(value instanceof String[]) || ((String[]) value).length != splitCount) {
                throw new IOException("Split names do not match split APK paths");
            }
            Set<String> names = new LinkedHashSet<String>();
            for (String name : (String[]) value) {
                if (name == null || name.trim().isEmpty() || !names.add(name)) {
                    throw new IOException("Split names are invalid or duplicated");
                }
            }
            // The installed PackageManager package already passed the platform's
            // split dependency validation; the Engine reparses the full cluster before staging.
        }
    }

    /**
     * Snapshots the exact PackageManager-selected base and split APKs into a private
     * temporary cluster directory. The pinned Engine parses this directory as a
     * PackageParser cluster; source files are never moved or modified.
     */
    public static File prepareInstallSource(Context context, String packageName, Result preflight) {
        lastSnapshotDiagnostic = "SNAPSHOT_STARTED";
        Context app = context == null ? null : context.getApplicationContext();
        if (app == null) app = context;
        if (app == null || packageName == null || preflight == null || !preflight.hasSplits()) {
            return snapshotFailure("SNAPSHOT_INPUT_INVALID", null);
        }
        if (!preflight.matchesInstalledPackage(app, packageName)) {
            return snapshotFailure("SNAPSHOT_PACKAGE_CHANGED_BEFORE_COPY", null);
        }
        File cluster = null;
        try {
            ApplicationInfo info = getApplicationInfo(app.getPackageManager(), packageName);
            validateSplitMetadata(info, info.splitSourceDirs == null ? 0 : info.splitSourceDirs.length);
            File cacheDirectory = app.getCacheDir();
            File filesDirectory = app.getFilesDir();
            if (cacheDirectory == null || filesDirectory == null) {
                return snapshotFailure("SNAPSHOT_CACHE_PATH_UNSAFE", null);
            }
            // Android may expose an app-private cache path through a canonical alias
            // (for example /data/data vs /data/user/0). Create the cache if the OS
            // evicted it, then validate containment inside this app's data directory
            // instead of requiring the alias string to equal its canonical form.
            if (!cacheDirectory.isDirectory()
                    && !cacheDirectory.mkdirs() && !cacheDirectory.isDirectory()) {
                return snapshotFailure("SNAPSHOT_CACHE_CREATE_FAILED", null);
            }
            File appDataRoot = filesDirectory.getCanonicalFile().getParentFile();
            File cache = cacheDirectory.getCanonicalFile();
            if (appDataRoot == null || !cache.isDirectory() || !cache.canWrite()
                    || !isDescendantOf(cache, appDataRoot)) {
                return snapshotFailure("SNAPSHOT_CACHE_PATH_UNSAFE", null);
            }

            File rootCandidate = new File(cache, "veyravault-engine-install-input");
            if (!rootCandidate.isDirectory()
                    && !rootCandidate.mkdirs() && !rootCandidate.isDirectory()) {
                return snapshotFailure("SNAPSHOT_ROOT_CREATE_FAILED", null);
            }
            File root = rootCandidate.getCanonicalFile();
            if (!rootCandidate.getAbsoluteFile().equals(rootCandidate.getCanonicalFile())
                    || !root.isDirectory() || !root.canWrite()
                    || !root.getParentFile().equals(cache)) {
                return snapshotFailure("SNAPSHOT_ROOT_PATH_UNSAFE", null);
            }
            cluster = new File(root, "set-" + UUID.randomUUID().toString());
            if (!cluster.mkdir()) {
                return snapshotFailure("SNAPSHOT_CLUSTER_CREATE_FAILED", null);
            }
            cluster = cluster.getCanonicalFile();
            if (!cluster.getAbsoluteFile().equals(cluster.getCanonicalFile())
                    || !cluster.getParentFile().equals(root) || !cluster.isDirectory()) {
                return snapshotFailure("SNAPSHOT_CLUSTER_PATH_UNSAFE", null);
            }
            File sourceBase = new File(info.sourceDir);
            File packageDirectory = sourceBase.getCanonicalFile().getParentFile();
            copyVerified(info.sourceDir, new File(cluster, "base.apk"), packageDirectory);
            String[] splitPaths = info.splitSourceDirs;
            for (int i = 0; i < splitPaths.length; i++) {
                copyVerified(splitPaths[i], new File(cluster, "split_" + i + ".apk"), packageDirectory);
            }
            if (!preflight.matchesInstalledPackage(app, packageName)) {
                deleteInstallInput(cluster, root);
                return snapshotFailure("SNAPSHOT_PACKAGE_CHANGED_DURING_COPY", null);
            }
            lastSnapshotDiagnostic = "SNAPSHOT_READY";
            return cluster;
        } catch (Exception failure) {
            if (cluster != null) {
                try {
                    File cache = app.getCacheDir().getCanonicalFile();
                    File root = new File(cache, "veyravault-engine-install-input");
                    deleteInstallInput(cluster, root);
                } catch (Exception ignored) { }
            }
            return snapshotFailure("SNAPSHOT_COPY_OR_VALIDATION_FAILED", failure);
        }
    }



    private static boolean isDescendantOf(File child, File parent) throws IOException {
        if (child == null || parent == null) return false;
        String parentPath = parent.getCanonicalPath();
        String childPath = child.getCanonicalPath();
        return childPath.startsWith(parentPath + File.separator);
    }

    private static void copyVerified(
            String sourcePath, File destination, File expectedPackageDirectory) throws IOException {
        if (sourcePath == null || destination == null || expectedPackageDirectory == null) {
            throw new IOException("APK source or destination path missing");
        }
        File source = new File(sourcePath);
        File canonicalSource = source.getCanonicalFile();
        File canonicalPackageDirectory = expectedPackageDirectory.getCanonicalFile();
        if (!source.isFile() || !source.canRead()
                || !canonicalSource.getParentFile().equals(canonicalPackageDirectory)) {
            throw new IOException("APK source is not a readable package member");
        }
        File canonicalDestinationParent = destination.getParentFile().getCanonicalFile();
        if (!destination.getCanonicalFile().getParentFile().equals(canonicalDestinationParent)) {
            throw new IOException("APK snapshot destination escaped its cluster");
        }
        long length = source.length();
        long modified = source.lastModified();
        try (InputStream input = new FileInputStream(source);
             FileOutputStream output = new FileOutputStream(destination, false)) {
            byte[] buffer = new byte[32768];
            int count;
            while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
            output.flush();
            output.getFD().sync();
        }
        if (!destination.isFile() || destination.length() != length
                || source.length() != length || source.lastModified() != modified
                || !destination.setReadOnly()) {
            destination.delete();
            throw new IOException("APK part changed while being snapshotted");
        }
    }

    public static void discardInstallSource(Context context, File cluster) {
        Context app = context == null ? null : context.getApplicationContext();
        if (app == null) app = context;
        if (app == null || cluster == null) return;
        try {
            File cache = app.getCacheDir().getCanonicalFile();
            File root = new File(cache, "veyravault-engine-install-input");
            deleteInstallInput(cluster, root);
        } catch (Exception ignored) { }
    }

    private static void deleteInstallInput(File cluster, File root) {
        try {
            if (cluster == null || root == null || !root.isDirectory()
                    || !root.getAbsoluteFile().equals(root.getCanonicalFile())
                    || !cluster.getAbsoluteFile().equals(cluster.getCanonicalFile())
                    || !cluster.getCanonicalFile().getParentFile().equals(root.getCanonicalFile())
                    || !cluster.getName().startsWith("set-")) return;
            File[] children = cluster.listFiles();
            if (children != null) for (File child : children) {
                if (!child.getAbsoluteFile().equals(child.getCanonicalFile())) return;
                if (child.isDirectory()) deleteTree(child);
                else child.delete();
            }
            cluster.delete();
        } catch (Exception ignored) { }
    }

    private static void deleteTree(File directory) {
        if (directory == null) return;
        try {
            if (!directory.getAbsoluteFile().equals(directory.getCanonicalFile())) return;
            File[] children = directory.listFiles();
            if (children != null) {
                for (File child : children) {
                    try {
                        if (!child.getAbsoluteFile().equals(child.getCanonicalFile())) return;
                        if (child.isDirectory()) deleteTree(child);
                        else child.delete();
                    } catch (IOException unsafeChild) {
                        return;
                    } catch (SecurityException deniedChild) {
                        return;
                    }
                }
            }
            directory.delete();
        } catch (IOException unsafeDirectory) {
            // Fail closed: leave an unverified directory in place rather than
            // traverse or delete outside the VeyraVault-owned temporary snapshot.
        } catch (SecurityException deniedDirectory) {
            // Cleanup failures never escape into Clone installation or mutate other data.
        }
    }

    @SuppressWarnings("deprecation")
    private static ApplicationInfo getApplicationInfo(
            PackageManager packageManager, String packageName)
            throws PackageManager.NameNotFoundException {
        if (Build.VERSION.SDK_INT >= 33) {
            return packageManager.getApplicationInfo(
                    packageName, PackageManager.ApplicationInfoFlags.of(0));
        }
        return packageManager.getApplicationInfo(packageName, 0);
    }

    /** Read-only host snapshot used by the Compatibility Report. */
    public static String getHostEnvironmentSummary(boolean persian) {
        HostCpuCompatibility.Snapshot hostSnapshot = HostCpuCompatibility.snapshot();
        NativeAbiPolicy.HostBitness processBitness = hostSnapshot.processBitness;
        String primaryAbi = hostSnapshot.primaryAbi;
        String supported = joinAbis(Build.SUPPORTED_ABIS);
        boolean consistent = processBitness != NativeAbiPolicy.HostBitness.UNKNOWN
                && NativeAbiPolicy.bitnessForAbi(primaryAbi) == processBitness;
        if (persian) {
            return "پردازش واقعی موتور: " + DiagnosticSnapshot.bitnessLabel(processBitness)
                    + "\nABI اصلی انتخاب‌شده برای موتور: "
                    + (primaryAbi == null ? "نامشخص" : primaryAbi)
                    + "\nABIهای پشتیبانی‌شدهٔ دستگاه: " + supported
                    + "\nسازگاری بیت پردازش با ABI انتخابی: " + (consistent ? "سازگار" : "نامشخص/ناسازگار")
                    + "\nاین بخش فقط وضعیت میزبان را نشان می‌دهد و جایگزین بررسی ABI هر APK نیست.";
        }
        return "Actual Engine process: " + DiagnosticSnapshot.bitnessLabel(processBitness)
                + "\nEngine-selected primary ABI: " + (primaryAbi == null ? "unavailable" : primaryAbi)
                + "\nDevice-supported ABIs: " + supported
                + "\nProcess/selected-ABI bitness consistency: "
                + (consistent ? "consistent" : "unknown or inconsistent")
                + "\nHost-only facts; each target APK still requires its own ABI inspection.";
    }

    public static boolean isHostAbiSelectionConsistent() {
        HostCpuCompatibility.Snapshot hostSnapshot = HostCpuCompatibility.snapshot();
        return hostSnapshot.processBitness != NativeAbiPolicy.HostBitness.UNKNOWN
                && NativeAbiPolicy.bitnessForAbi(hostSnapshot.primaryAbi)
                        == hostSnapshot.processBitness;
    }

    static String resolveHostPrimaryAbi() {
        return resolveHostPrimaryAbi(resolveHostBitness(null));
    }

    /**
     * Selects the Engine ABI from the exact process-bitness observation already captured
     * by the caller. Do not query Process/VMRuntime again between bitness and ABI selection.
     */
    static String resolveHostPrimaryAbi(NativeAbiPolicy.HostBitness processBitness) {
        if (Build.VERSION.SDK_INT >= 21) {
            return NativeAbiPolicy.selectEngineAbi(
                    processBitness,
                    Build.SUPPORTED_32_BIT_ABIS,
                    Build.SUPPORTED_64_BIT_ABIS,
                    Build.CPU_ABI);
        }
        return NativeAbiPolicy.selectEngineAbi(
                processBitness, null, null, Build.CPU_ABI);
    }

    static NativeAbiPolicy.HostBitness resolveHostBitness(String legacyFallbackAbi) {
        if (Build.VERSION.SDK_INT >= 23) {
            return Process.is64Bit()
                    ? NativeAbiPolicy.HostBitness.BIT_64
                    : NativeAbiPolicy.HostBitness.BIT_32;
        }

        // Android 5.x does not expose Process.is64Bit(). Prefer VMRuntime's
        // actual process signal; os.arch is a secondary process-scoped fallback.
        Boolean runtimeBitness = queryLegacyRuntimeBitness();
        if (runtimeBitness != null) {
            return runtimeBitness
                    ? NativeAbiPolicy.HostBitness.BIT_64
                    : NativeAbiPolicy.HostBitness.BIT_32;
        }
        if (Build.VERSION.SDK_INT < 21) {
            return NativeAbiPolicy.bitnessForAbi(legacyFallbackAbi);
        }
        return NativeAbiPolicy.HostBitness.UNKNOWN;
    }

    private static Boolean queryLegacyRuntimeBitness() {
        try {
            Class<?> runtimeClass = Class.forName("dalvik.system.VMRuntime");
            Method getRuntime = runtimeClass.getDeclaredMethod("getRuntime");
            getRuntime.setAccessible(true);
            Object runtime = getRuntime.invoke(null);
            Method is64Bit = runtimeClass.getDeclaredMethod("is64Bit");
            is64Bit.setAccessible(true);
            Object value = is64Bit.invoke(runtime);
            if (value instanceof Boolean) return (Boolean) value;
        } catch (Throwable unavailable) {
            // Fall through to the process architecture property.
        }
        try {
            String architecture = System.getProperty("os.arch");
            if (architecture == null) return null;
            String value = architecture.trim().toLowerCase(java.util.Locale.US);
            if ("aarch64".equals(value) || "arm64".equals(value)
                    || value.startsWith("arm64")) return Boolean.TRUE;
            if ("arm".equals(value) || value.startsWith("armv")
                    || "i386".equals(value) || "i486".equals(value)
                    || "i586".equals(value) || "i686".equals(value)
                    || "x86".equals(value)) return Boolean.FALSE;
            if ("x86_64".equals(value) || "amd64".equals(value)) return Boolean.TRUE;
        } catch (Throwable unavailable) {
            // Unknown bitness remains a blocking diagnostic for native packages.
        }
        return null;
    }

    private static Set<String> scanBaseApk(String sourcePath) throws IOException {
        if (sourcePath == null || sourcePath.trim().isEmpty())
            throw new IOException("Base APK source path is unavailable");

        Set<String> abis = new LinkedHashSet<String>();
        try (ZipFile archive = new ZipFile(sourcePath)) {
            Enumeration<? extends ZipEntry> entries = archive.entries();
            while (entries.hasMoreElements()) {
                ZipEntry entry = entries.nextElement();
                if (entry.isDirectory()) continue;
                String name = entry.getName();
                if (!name.startsWith("lib/") || !name.endsWith(".so")) continue;
                String[] parts = name.split("/");
                if (parts.length == 3 && "lib".equals(parts[0]) && !parts[1].trim().isEmpty()) {
                    abis.add(parts[1]);
                }
            }
        }
        return abis;
    }

    private static String fingerprint(ApplicationInfo info) {
        if (info == null || info.sourceDir == null) return null;
        StringBuilder value = new StringBuilder();
        appendFileStamp(value, info.sourceDir);
        String[] splits = info.splitSourceDirs;
        if (splits != null) {
            for (String split : splits) appendFileStamp(value, split);
        }
        return value.toString();
    }

    private static void appendFileStamp(StringBuilder value, String path) {
        if (value.length() > 0) value.append('|');
        value.append(path == null ? "" : path);
        if (path == null) return;
        File file = new File(path);
        value.append('#').append(file.length()).append('#').append(file.lastModified());
    }
}
