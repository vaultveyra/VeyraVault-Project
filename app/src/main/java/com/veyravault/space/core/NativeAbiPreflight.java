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

        private Result(String packageName, String packageFingerprint,
                       NativeAbiPolicy.Result policyResult, int splitCount) {
            this(packageName, packageFingerprint, policyResult, splitCount, null);
        }

        private Result(String packageName, String packageFingerprint,
                       NativeAbiPolicy.Result policyResult, int splitCount,
                       String diagnosticOverride) {
            this.packageName = packageName;
            this.packageFingerprint = packageFingerprint;
            this.policyResult = policyResult;
            this.splitCount = splitCount;
            this.diagnosticOverride = diagnosticOverride;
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

        public String getDiagnosticCode() {
            if (diagnosticOverride != null) return diagnosticOverride;
            return policyResult == null
                    ? "NATIVE_ABI_PREFLIGHT_UNKNOWN_APK_METADATA"
                    : policyResult.getDiagnosticCode();
        }

        public String getUserMessage(boolean persian) {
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

        NativeAbiPolicy.Result hostCompatibility = HostCpuCompatibility.initialize();
        if (!hostCompatibility.isAllowed()) {
            return new Result(packageName, null, hostCompatibility, -1);
        }

        final ApplicationInfo info;
        try {
            info = getApplicationInfo(app.getPackageManager(), packageName);
        } catch (PackageManager.NameNotFoundException missing) {
            return unknown(packageName, null, "PREFLIGHT_PACKAGE_NOT_FOUND");
        } catch (Exception packageManagerFailure) {
            return unknown(packageName, null, "PREFLIGHT_PACKAGE_MANAGER_READ_FAILED");
        }
        if (info == null) return unknown(packageName, null, "PREFLIGHT_PACKAGE_INFO_NULL");
        if (info.sourceDir == null || info.sourceDir.trim().isEmpty()) {
            return unknown(packageName, null, "PREFLIGHT_BASE_APK_MISSING");
        }

        String[] splitPaths = info.splitSourceDirs;
        int splitCount = splitPaths == null ? 0 : splitPaths.length;
        try {
            validateSplitMetadata(info, splitCount);
        } catch (Exception malformed) {
            return unknown(packageName, null, "PREFLIGHT_SPLIT_METADATA_INVALID");
        }

        String packageFingerprint = fingerprint(info);
        String primaryAbi = resolveHostPrimaryAbi();
        NativeAbiPolicy.HostBitness bitness = resolveHostBitness(primaryAbi);
        final Set<String> nativeAbis;
        try {
            nativeAbis = scanInstalledApkSet(info);
        } catch (IOException archiveFailure) {
            return unknown(packageName, null, "PREFLIGHT_APK_ARCHIVE_SCAN_FAILED");
        } catch (Exception scanFailure) {
            return unknown(packageName, null, "PREFLIGHT_APK_SCAN_FAILED");
        }
        NativeAbiPolicy.Result decision = NativeAbiPolicy.evaluate(
                nativeAbis, splitCount, bitness, primaryAbi, true);
        return new Result(packageName, packageFingerprint, decision, splitCount);
    }

    private static Result unknown(String packageName, String fingerprint) {
        return unknown(packageName, fingerprint, null);
    }

    private static Result unknown(String packageName, String fingerprint, String diagnosticCode) {
        NativeAbiPolicy.Result decision = NativeAbiPolicy.evaluate(
                null, -1, NativeAbiPolicy.HostBitness.UNKNOWN, null, false);
        return new Result(packageName, fingerprint, decision, -1, diagnosticCode);
    }

    private static Set<String> scanInstalledApkSet(ApplicationInfo info) throws IOException {
        Set<String> abis = new LinkedHashSet<String>();
        scanApkPart(info.sourceDir, abis);
        String[] splits = info.splitSourceDirs;
        if (splits != null) {
            for (String split : splits) scanApkPart(split, abis);
        }
        return abis;
    }

    private static void scanApkPart(String path, Set<String> abis) throws IOException {
        if (path == null || path.trim().isEmpty()) throw new IOException("APK part path missing");
        File file = new File(path);
        if (!file.isFile() || !file.canRead())
            throw new IOException("APK part is not a readable regular file");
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
            // Validate, but do not blanket-reject, isolated feature-split topology.
            validateSplitDependencyGraph(info, splitCount);
        }
    }

    private static void validateSplitDependencyGraph(ApplicationInfo info, int splitCount)
            throws Exception {
        java.lang.reflect.Field dependencyField;
        try {
            dependencyField = ApplicationInfo.class.getField("splitDependencies");
        } catch (NoSuchFieldException unavailableBeforeO) {
            return;
        }
        Object value = dependencyField.get(info);
        if (value == null) return;
        if (!(value instanceof android.util.SparseArray)) {
            throw new IOException("Split dependency graph has an unsupported representation");
        }
        android.util.SparseArray<?> graph = (android.util.SparseArray<?>) value;
        if (graph.size() == 0) return;

        boolean[] represented = new boolean[splitCount + 1];
        boolean[] configSplit = new boolean[splitCount + 1];
        for (int i = 0; i < graph.size(); i++) {
            int key = graph.keyAt(i);
            Object rawDependencies = graph.valueAt(i);
            if (key < 0 || key > splitCount || !(rawDependencies instanceof int[])) {
                throw new IOException("Split dependency graph contains an invalid node");
            }
            int[] dependencies = (int[]) rawDependencies;
            if (dependencies.length == 0) {
                throw new IOException("Split dependency node has no parent slot");
            }
            represented[key] = true;
            int parent = dependencies[0];
            if (key == 0) {
                if (parent != -1) throw new IOException("Base split has an invalid parent");
            } else if (parent < 0 || parent > splitCount || parent == key
                    || graph.indexOfKey(parent) < 0) {
                throw new IOException("Feature split parent is missing or invalid");
            }
            for (int j = 1; j < dependencies.length; j++) {
                int configIndex = dependencies[j];
                if (configIndex < 1 || configIndex > splitCount
                        || configIndex == key || configSplit[configIndex]) {
                    throw new IOException("Configuration split index is invalid or duplicated");
                }
                configSplit[configIndex] = true;
                represented[configIndex] = true;
            }
        }

        for (int index = 1; index <= splitCount; index++) {
            if (!represented[index]) {
                throw new IOException("Installed split is not represented in its dependency graph");
            }
        }

        for (int i = 0; i < graph.size(); i++) {
            int split = graph.keyAt(i);
            Set<Integer> visited = new LinkedHashSet<Integer>();
            while (split != -1) {
                if (split < 0 || split > splitCount || !visited.add(split)) {
                    throw new IOException("Split dependency graph contains a cycle or invalid parent");
                }
                Object raw = graph.get(split);
                if (!(raw instanceof int[]) || ((int[]) raw).length == 0) {
                    throw new IOException("Split dependency parent chain is incomplete");
                }
                split = ((int[]) raw)[0];
            }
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
            if (FileUtils.isSymlink(rootCandidate) || !root.isDirectory() || !root.canWrite()
                    || !root.getParentFile().equals(cache)) {
                return snapshotFailure("SNAPSHOT_ROOT_PATH_UNSAFE", null);
            }
            cluster = new File(root, "set-" + UUID.randomUUID().toString());
            if (!cluster.mkdir()) {
                return snapshotFailure("SNAPSHOT_CLUSTER_CREATE_FAILED", null);
            }
            cluster = cluster.getCanonicalFile();
            if (FileUtils.isSymlink(cluster)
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

    static String resolveHostPrimaryAbi() {
        NativeAbiPolicy.HostBitness processBitness = resolveHostBitness(null);
        if (Build.VERSION.SDK_INT >= 21) {
            return NativeAbiPolicy.selectEngineAbi(
                    processBitness,
                    Build.SUPPORTED_32_BIT_ABIS,
                    Build.SUPPORTED_64_BIT_ABIS,
                    null);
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
