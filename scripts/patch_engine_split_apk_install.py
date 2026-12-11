#!/usr/bin/env python3
"""Add end-to-end split-set staging/loading to the generated immutable Engine workspace."""
from pathlib import Path

MARKER = "VEYRAVAULT_SPLIT_APK_INSTALL"
FILES = {
    "manager": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageManagerService.java",
    "copy": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/CopyExecutor.java",
    "compat": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/PackageManagerCompat.java",
    "thread": "Bcore/src/main/java/top/niunaijun/blackbox/app/BActivityThread.java",
}


def method_span(source: str, signature: str):
    if source.count(signature) != 1:
        raise RuntimeError("Pinned Engine method is missing or ambiguous: " + signature)
    start = source.index(signature)
    opening = source.find("{", start + len(signature))
    if opening < 0:
        raise RuntimeError("Pinned Engine method body is missing: " + signature)
    depth = 0
    quote = None
    escaped = False
    line_comment = False
    block_comment = False
    index = opening
    while index < len(source):
        char = source[index]
        next_char = source[index + 1] if index + 1 < len(source) else ""
        if line_comment:
            if char == "\n":
                line_comment = False
        elif block_comment:
            if char == "*" and next_char == "/":
                block_comment = False
                index += 1
        elif quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char == "/" and next_char == "/":
            line_comment = True
            index += 1
        elif char == "/" and next_char == "*":
            block_comment = True
            index += 1
        elif char in ("'", '"'):
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return start, index + 1, opening, index
        index += 1
    raise RuntimeError("Unbalanced Java method: " + signature)


def replace_method_body(source: str, signature: str, body: str) -> str:
    _, _, opening, closing = method_span(source, signature)
    return source[:opening + 1] + "\n" + body.strip("\n") + "\n    " + source[closing:]


def add_import(source: str, statement: str) -> str:
    if statement in source:
        return source
    package_end = source.find(";")
    if package_end < 0:
        raise RuntimeError("Java package declaration is missing while adding " + statement)
    return source[:package_end + 1] + "\n\n" + statement + source[package_end + 1:]


def method_body(source: str, signature: str) -> str:
    _, _, opening, closing = method_span(source, signature)
    return source[opening + 1:closing]


def apply(workspace: str) -> None:
    root = Path(workspace)
    loaded = {}
    source = {}
    for key, relative in FILES.items():
        path = root / relative
        if not path.is_file():
            raise RuntimeError("Pinned Engine split-install source is missing: " + relative)
        loaded[key] = path
        source[key] = path.read_text(encoding="utf-8")

    marked = [MARKER in value for value in source.values()]
    if all(marked):
        required = (
            "validateSplitPackageDirectory",
            "isSplitPackageAbiSupported",
            "copyPackageNativeLibraries",
            "splitSourceDirs",
            "splitPublicSourceDirs",
            "aPackage.applicationInfo.splitSourceDirs = splitPaths.clone();",
            "splitDependencies",
            "((SparseArray<?>) graph).size() > 0",
            "VEYRAVAULT_SPLIT_APK_INSTALL",
        )
        if any(token not in "\n".join(source.values()) for token in required):
            raise RuntimeError("Partially applied split APK workspace patch")
        return
    if any(marked):
        raise RuntimeError("Partially applied split APK workspace patch; refusing to continue")

    # The host-side snapshot supplies a flat directory containing base.apk and
    # every PackageManager-selected split APK. PackageParser's cluster parser is
    # responsible for package/version/split-name and signing-certificate coherence.
    manager = source["manager"]
    manager = add_import(manager, "import android.os.Build;")
    manager = add_import(manager, "import android.util.SparseArray;")
    manager = add_import(manager, "import java.io.IOException;")
    manager = add_import(manager, "import java.lang.reflect.Field;")
    manager = add_import(manager, "import java.util.Enumeration;")
    manager = add_import(manager, "import java.util.HashSet;")
    manager = add_import(manager, "import java.util.Set;")
    manager = add_import(manager, "import java.util.zip.ZipEntry;")
    manager = add_import(manager, "import java.util.zip.ZipFile;")

    manager_sig = "private InstallResult installPackageAsUserLocked(String file, InstallOption option, int userId)"
    manager_body = method_body(manager, manager_sig)
    start_anchor = "            PackageInfo packageArchiveInfo = BlackBoxCore.getPackageManager().getPackageArchiveInfo("
    end_anchor = "            if (option.isFlag(InstallOption.FLAG_SYSTEM))"
    if manager_body.count(start_anchor) != 1 or manager_body.count(end_anchor) != 1:
        raise RuntimeError("Pinned PackageManager single-APK install anchors changed")
    start = manager_body.index(start_anchor)
    end = manager_body.index(end_anchor, start)
    install_prefix = r'''
            // VEYRAVAULT_SPLIT_APK_INSTALL
            PackageInfo packageArchiveInfo = null;
            PackageParser.Package aPackage = parserApk(apkFile.getAbsolutePath());
            if (aPackage == null || aPackage.applicationInfo == null
                    || aPackage.packageName == null || aPackage.packageName.trim().isEmpty()) {
                return result.installError("parser apk or split cluster error.");
            }
            String packageName = aPackage.packageName;
            if (apkFile.isDirectory()) {
                if (option.isFlag(InstallOption.FLAG_SYSTEM)
                        || !validateSplitPackageDirectory(apkFile, aPackage)
                        || !isSplitPackageAbiSupported(apkFile, aPackage)) {
                    return result.installError("Split APK package set is malformed or incompatible with this Engine.");
                }
            } else {
                packageArchiveInfo = BlackBoxCore.getPackageManager()
                        .getPackageArchiveInfo(apkFile.getAbsolutePath(), 0);
                if (packageArchiveInfo == null || !packageName.equals(packageArchiveInfo.packageName)) {
                    return result.installError("getPackageArchiveInfo error.Please check whether APK is normal.");
                }
                boolean support = AbiUtils.isSupport(apkFile);
                if (!support) {
                    String label = packageName;
                    try {
                        label = aPackage.applicationInfo.loadLabel(
                                BlackBoxCore.getPackageManager()).toString();
                    } catch (Throwable ignored) { }
                    String msg = label + "[" + packageName + "]";
                    return result.installError(packageName,
                            msg + "\n" + (BlackBoxCore.is64Bit()
                                    ? "The box does not support 32-bit Application"
                                    : "The box does not support 64-bit Application"));
                }
            }

            String hostPackageName = BlackBoxCore.getHostPkg();
            if (packageName.equals(hostPackageName)) {
                return result.installError("Cannot clone BlackBox app from within BlackBox. This would create infinite recursion and is not allowed for security reasons.");
            }
            if (packageName.contains("blackbox") || packageName.contains("niunaijun")
                    || packageName.contains("vspace") || packageName.contains("virtual")) {
                Slog.w(TAG, "Installing potentially BlackBox-related app: "
                        + packageName + ". Proceed with caution.");
            }
            result.packageName = packageName;

'''
    manager_body = manager_body[:start] + install_prefix + manager_body[end:]
    manager = replace_method_body(manager, manager_sig, manager_body)

    helpers = r'''
    // VEYRAVAULT_SPLIT_APK_INSTALL: validate the exact PackageParser cluster before staging.
    private boolean validateSplitPackageDirectory(File directory, PackageParser.Package parsed) {
        try {
            if (directory == null || parsed == null || parsed.applicationInfo == null
                    || !directory.isDirectory()
                    || !directory.getAbsoluteFile().equals(directory.getCanonicalFile())
                    || FileUtils.isSymlink(directory)) return false;
            String basePath = parsed.baseCodePath;
            if (basePath == null || basePath.trim().isEmpty()) return false;
            File canonicalDirectory = directory.getCanonicalFile();
            File base = new File(basePath);
            File canonicalBase = base.getCanonicalFile();
            if (!canonicalBase.getParentFile().equals(canonicalDirectory)
                    || !base.isFile() || !base.canRead() || FileUtils.isSymlink(base)) return false;

            String[] splitPaths = parsed.applicationInfo.splitSourceDirs;
            if (splitPaths == null || splitPaths.length == 0) return false;
            Set<String> canonicalPaths = new HashSet<String>();
            canonicalPaths.add(canonicalBase.getPath());
            for (String path : splitPaths) {
                if (path == null || path.trim().isEmpty()) return false;
                File split = new File(path);
                File canonicalSplit = split.getCanonicalFile();
                if (!canonicalSplit.getParentFile().equals(canonicalDirectory)
                        || !split.isFile() || !split.canRead() || FileUtils.isSymlink(split)
                        || !canonicalPaths.add(canonicalSplit.getPath())) return false;
            }

            File[] children = directory.listFiles();
            if (children == null || children.length != splitPaths.length + 1) return false;
            for (File child : children) {
                if (FileUtils.isSymlink(child) || !child.isFile()
                        || !child.getName().toLowerCase(java.util.Locale.US).endsWith(".apk")) {
                    return false;
                }
            }

            if (Build.VERSION.SDK_INT >= 26) {
                Field dependencyField = ApplicationInfo.class.getField("splitDependencies");
                Object dependencyGraph = dependencyField.get(parsed.applicationInfo);
                if (dependencyGraph != null && (!(dependencyGraph instanceof SparseArray)
                        || ((SparseArray<?>) dependencyGraph).size() > 0)) return false;
                Field namesField = ApplicationInfo.class.getField("splitNames");
                Object value = namesField.get(parsed.applicationInfo);
                if (!(value instanceof String[]) || ((String[]) value).length != splitPaths.length) {
                    return false;
                }
                Set<String> names = new HashSet<String>();
                for (String name : (String[]) value) {
                    if (name == null || name.trim().isEmpty() || !names.add(name)) return false;
                }
            }
            // PackageParserCompat.parsePackage(directory) plus collectCertificates()
            // validates the cluster's package/version/split graph and signer consistency.
            return true;
        } catch (Throwable failure) {
            return false;
        }
    }

    private boolean isSplitPackageAbiSupported(File directory, PackageParser.Package parsed) {
        try {
            String primaryAbi = Build.CPU_ABI;
            boolean process64 = BlackBoxCore.is64Bit();
            if (process64 && !"arm64-v8a".equals(primaryAbi)) return false;
            if (!process64 && !"armeabi-v7a".equals(primaryAbi)
                    && !"armeabi".equals(primaryAbi)) return false;

            Set<String> nativeAbis = new HashSet<String>();
            File base = new File(parsed.baseCodePath);
            scanSplitApkAbis(base, nativeAbis);
            String[] splitPaths = parsed.applicationInfo.splitSourceDirs;
            for (String path : splitPaths) scanSplitApkAbis(new File(path), nativeAbis);
            if (nativeAbis.isEmpty()) return true;
            if (process64) return nativeAbis.contains("arm64-v8a");
            if ("armeabi-v7a".equals(primaryAbi)) {
                return nativeAbis.contains("armeabi-v7a") || nativeAbis.contains("armeabi");
            }
            return nativeAbis.contains("armeabi");
        } catch (Throwable failure) {
            return false;
        }
    }

    private void scanSplitApkAbis(File apk, Set<String> nativeAbis) throws IOException {
        if (apk == null || !apk.isFile() || !apk.canRead() || FileUtils.isSymlink(apk)) {
            throw new IOException("Split APK part is unreadable");
        }
        try (ZipFile archive = new ZipFile(apk)) {
            Enumeration<? extends ZipEntry> entries = archive.entries();
            while (entries.hasMoreElements()) {
                ZipEntry entry = entries.nextElement();
                if (entry.isDirectory()) continue;
                String[] parts = entry.getName().split("/");
                if (parts.length == 3 && "lib".equals(parts[0])
                        && parts[2].endsWith(".so") && !parts[1].trim().isEmpty()) {
                    nativeAbis.add(parts[1]);
                }
            }
        }
    }

'''
    manager_end = manager.rfind("}")
    if manager_end < 0:
        raise RuntimeError("Pinned PackageManager class end is missing")
    manager = manager[:manager_end] + helpers + manager[manager_end:]

    # Android 8.1 PackageParser stores parsed split paths in Package.splitCodePaths
    # and names in Package.splitNames; ApplicationInfo.splitSourceDirs is not
    # populated by parseClusterPackage. Bridge them before BPackage snapshots appInfo.
    parser_sig = "private PackageParser.Package parserApk(String file)"
    parser_body = r'''
        try {
            PackageParser parser = PackageParserCompat.createParser(new File(file));
            PackageParser.Package aPackage =
                    PackageParserCompat.parsePackage(parser, new File(file), 0);
            if (aPackage == null) return null;
            if (new File(file).isDirectory()) {
                Field splitPathsField = aPackage.getClass().getField("splitCodePaths");
                Field splitNamesField = aPackage.getClass().getField("splitNames");
                String[] splitPaths = (String[]) splitPathsField.get(aPackage);
                String[] splitNames = (String[]) splitNamesField.get(aPackage);
                if (splitPaths == null || splitNames == null
                        || splitPaths.length == 0 || splitPaths.length != splitNames.length) {
                    return null;
                }
                aPackage.applicationInfo.splitSourceDirs = splitPaths.clone();
                aPackage.applicationInfo.splitPublicSourceDirs = splitPaths.clone();
                if (Build.VERSION.SDK_INT >= 26) {
                    Field appSplitNames = ApplicationInfo.class.getField("splitNames");
                    appSplitNames.set(aPackage.applicationInfo, splitNames.clone());
                    Field dependencies = ApplicationInfo.class.getField("splitDependencies");
                    Object graph = dependencies.get(aPackage.applicationInfo);
                    if (graph != null && (!(graph instanceof SparseArray)
                            || ((SparseArray<?>) graph).size() > 0)) {
                        return null;
                    }
                }
            }
            // PackageParser's cluster certificate collector visits base + all split APKs
            // and rejects inconsistent signer material before this package can be installed.
            PackageParserCompat.collectCertificates(parser, aPackage, 0);
            return aPackage;
        } catch (Throwable failure) {
            return null;
        }
    '''
    manager = replace_method_body(manager, parser_sig, parser_body)


    # Stage base + every split beside the selected immutable package generation.
    copy = source["copy"]
    copy = add_import(copy, "import android.os.Build;")
    copy = add_import(copy, "import java.io.FileInputStream;")
    copy = add_import(copy, "import java.io.FileOutputStream;")
    copy = add_import(copy, "import java.security.MessageDigest;")
    copy = add_import(copy, "import java.util.ArrayList;")
    copy = add_import(copy, "import java.util.Arrays;")
    copy = add_import(copy, "import java.util.Enumeration;")
    copy = add_import(copy, "import java.util.List;")
    copy = add_import(copy, "import java.util.UUID;")
    copy = add_import(copy, "import java.util.zip.ZipEntry;")
    copy = add_import(copy, "import java.util.zip.ZipFile;")

    copy_sig = "public int exec(BPackageSettings ps, InstallOption option, int userId)"
    copy_body = r'''
        // VEYRAVAULT_SPLIT_APK_INSTALL + VEYRAVAULT_ATOMIC_CODE_GENERATION
        if (!option.isFlag(InstallOption.FLAG_STORAGE)) {
            try {
                if (!option.isFlag(InstallOption.FLAG_SYSTEM)) {
                    NativeUtils.copyNativeLib(new File(ps.pkg.baseCodePath),
                            BEnvironment.getAppLibDir(ps.pkg.packageName));
                }
                return 0;
            } catch (Exception failure) {
                return -1;
            }
        }

        if (ps == null || ps.pkg == null || ps.pkg.applicationInfo == null
                || ps.pendingInstallSourcePath == null
                || ps.pendingCodeStagingDirectory == null
                || ps.pendingCodeGenerationDirectory == null) {
            if (ps != null) ps.discardPendingCodeGeneration();
            return -1;
        }

        File sourceFile = new File(ps.pendingInstallSourcePath);
        File stagingDirectory = ps.pendingCodeStagingDirectory;
        File generationDirectory = ps.pendingCodeGenerationDirectory;
        try {
            if (!sourceFile.isFile() || !sourceFile.canRead()
                    || FileUtils.isSymlink(sourceFile)
                    || FileUtils.isSymlink(stagingDirectory)
                    || FileUtils.isSymlink(generationDirectory)
                    || generationDirectory.exists()
                    || !stagingDirectory.isDirectory()) {
                throw new IOException("Unsafe or missing staged package source");
            }
            long sourceLength = sourceFile.length();
            long sourceModified = sourceFile.lastModified();
            File sourceParent = sourceFile.getCanonicalFile().getParentFile();

            String[] sourceSplits = ps.pkg.applicationInfo.splitSourceDirs;
            int splitCount = sourceSplits == null ? 0 : sourceSplits.length;
            List<File> packageParts = new ArrayList<File>();
            packageParts.add(sourceFile);
            for (String splitPath : sourceSplits == null ? new String[0] : sourceSplits) {
                if (splitPath == null || splitPath.trim().isEmpty()) {
                    throw new IOException("Split APK path is empty");
                }
                File split = new File(splitPath);
                if (!split.isFile() || !split.canRead() || FileUtils.isSymlink(split)
                        || !split.getCanonicalFile().getParentFile().equals(sourceParent)
                        || split.getAbsolutePath().equals(sourceFile.getAbsolutePath())) {
                    throw new IOException("Split APK path escaped the package cluster");
                }
                packageParts.add(split);
            }

            if (!option.isFlag(InstallOption.FLAG_SYSTEM)) {
                File generationLibraryDirectory = new File(stagingDirectory, "lib");
                if (!generationLibraryDirectory.mkdirs()
                        && !generationLibraryDirectory.isDirectory()) {
                    throw new IOException("Could not create generation native-library directory");
                }
                copyPackageNativeLibraries(packageParts, generationLibraryDirectory);
            }

            File stagedBaseApk = new File(stagingDirectory, "base.apk");
            copyPackagePart(sourceFile, stagedBaseApk);
            String[] stagedSplitPaths = new String[splitCount];
            for (int i = 0; i < splitCount; i++) {
                File stagedSplit = new File(stagingDirectory, "split-" + i + ".apk");
                copyPackagePart(packageParts.get(i + 1), stagedSplit);
                stagedSplitPaths[i] = stagedSplit.getAbsolutePath();
            }
            if (sourceFile.length() != sourceLength || sourceFile.lastModified() != sourceModified) {
                throw new IOException("Base APK changed while package generation was staged");
            }

            if (!stagingDirectory.renameTo(generationDirectory)) {
                throw new IOException("Could not atomically publish package-code generation");
            }
            File publishedBase = new File(generationDirectory, "base.apk");
            String[] publishedSplits = new String[stagedSplitPaths.length];
            for (int i = 0; i < stagedSplitPaths.length; i++) {
                publishedSplits[i] = new File(generationDirectory,
                        "split-" + i + ".apk").getAbsolutePath();
            }
            ps.pkg.baseCodePath = publishedBase.getAbsolutePath();
            ps.pkg.applicationInfo.sourceDir = publishedBase.getAbsolutePath();
            ps.pkg.applicationInfo.publicSourceDir = publishedBase.getAbsolutePath();
            ps.pkg.applicationInfo.splitSourceDirs = publishedSplits;
            ps.pkg.applicationInfo.splitPublicSourceDirs = publishedSplits.clone();
            ps.pendingCodeStagingDirectory = null;
            ps.pendingInstallSourcePath = null;
            return 0;
        } catch (Exception failure) {
            ps.discardPendingCodeGeneration();
            return -1;
        }
'''
    copy = replace_method_body(copy, copy_sig, copy_body)
    copy_helpers = r'''
    private void copyPackagePart(File source, File destination) throws IOException {
        if (source == null || destination == null || !source.isFile() || !source.canRead()
                || FileUtils.isSymlink(source)) throw new IOException("Package part is unreadable");
        long length = source.length();
        long modified = source.lastModified();
        FileUtils.copyFile(source, destination);
        if (!destination.isFile() || destination.length() != length
                || source.length() != length || source.lastModified() != modified
                || !destination.setReadOnly()) {
            throw new IOException("Package part copy did not match its source");
        }
    }

    private boolean hasNativeLibraries(List<File> parts, String abi) throws IOException {
        String prefix = "lib/" + abi + "/";
        for (File part : parts) {
            try (ZipFile archive = new ZipFile(part)) {
                Enumeration<? extends ZipEntry> entries = archive.entries();
                while (entries.hasMoreElements()) {
                    ZipEntry entry = entries.nextElement();
                    if (!entry.isDirectory() && entry.getName().startsWith(prefix)
                            && entry.getName().endsWith(".so")) return true;
                }
            }
        }
        return false;
    }

    private boolean hasAnyNativeLibraries(List<File> parts) throws IOException {
        for (File part : parts) {
            try (ZipFile archive = new ZipFile(part)) {
                Enumeration<? extends ZipEntry> entries = archive.entries();
                while (entries.hasMoreElements()) {
                    ZipEntry entry = entries.nextElement();
                    if (!entry.isDirectory() && entry.getName().startsWith("lib/")
                            && entry.getName().endsWith(".so")) return true;
                }
            }
        }
        return false;
    }

    private byte[] digestFile(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (FileInputStream input = new FileInputStream(file)) {
            byte[] buffer = new byte[32768];
            int count;
            while ((count = input.read(buffer)) != -1) digest.update(buffer, 0, count);
        }
        return digest.digest();
    }

    private void copyPackageNativeLibraries(List<File> parts, File destination) throws Exception {
        String primaryAbi = Build.CPU_ABI;
        if (primaryAbi == null || primaryAbi.trim().isEmpty()) {
            throw new IOException("Primary ABI is unavailable");
        }
        String selectedAbi = null;
        if (hasNativeLibraries(parts, primaryAbi)) selectedAbi = primaryAbi;
        else if (!"armeabi".equals(primaryAbi) && hasNativeLibraries(parts, "armeabi")) {
            selectedAbi = "armeabi";
        } else if (hasAnyNativeLibraries(parts)) {
            throw new IOException("No package part contains libraries for the Engine ABI");
        }
        if (selectedAbi == null) return;

        String prefix = "lib/" + selectedAbi + "/";
        for (File part : parts) {
            try (ZipFile archive = new ZipFile(part)) {
                Enumeration<? extends ZipEntry> entries = archive.entries();
                while (entries.hasMoreElements()) {
                    ZipEntry entry = entries.nextElement();
                    if (entry.isDirectory() || !entry.getName().startsWith(prefix)
                            || !entry.getName().endsWith(".so")) continue;
                    String libraryName = entry.getName().substring(prefix.length());
                    if (libraryName.length() <= 3 || libraryName.indexOf('/') >= 0
                            || !libraryName.matches("[A-Za-z0-9._+-]+\\.so")) {
                        throw new IOException("Native library path is invalid");
                    }
                    File target = new File(destination, libraryName);
                    if (!target.getCanonicalFile().getParentFile().equals(destination.getCanonicalFile())
                            || FileUtils.isSymlink(target)) {
                        throw new IOException("Native library destination escaped generation");
                    }
                    File temporary = new File(destination, libraryName + ".tmp-" + UUID.randomUUID());
                    MessageDigest digest = MessageDigest.getInstance("SHA-256");
                    try (java.io.InputStream input = archive.getInputStream(entry);
                         FileOutputStream output = new FileOutputStream(temporary, false)) {
                        byte[] buffer = new byte[32768];
                        int count;
                        while ((count = input.read(buffer)) != -1) {
                            digest.update(buffer, 0, count);
                            output.write(buffer, 0, count);
                        }
                        output.flush();
                        output.getFD().sync();
                    }
                    if (target.exists()) {
                        boolean identical = Arrays.equals(digest.digest(), digestFile(target));
                        temporary.delete();
                        if (!identical) throw new IOException("Conflicting native libraries share a filename");
                    } else if (!temporary.renameTo(target)) {
                        temporary.delete();
                        throw new IOException("Native library could not be published");
                    }
                }
            }
        }
    }

'''
    copy_end = copy.rfind("}")
    if copy_end < 0:
        raise RuntimeError("Pinned CopyExecutor class end is missing")
    copy = copy[:copy_end] + copy_helpers + copy[copy_end:]

    # Resources are loaded from base followed by all selected split asset paths.
    compat = source["compat"]
    compat_sig = "public static Resources getResources(Context context, ApplicationInfo appInfo)"
    compat_body = r'''
        // VEYRAVAULT_SPLIT_APK_INSTALL
        BPackageSettings ps = BPackageManagerService.get().getBPackageSetting(appInfo.packageName);
        if (ps != null) {
            AssetManager assets = BRAssetManager.get()._new();
            if (BRAssetManager.get(assets).addAssetPath(ps.pkg.baseCodePath) == 0) return null;
            String[] splitPaths = appInfo.splitSourceDirs;
            if (splitPaths != null) {
                for (String splitPath : splitPaths) {
                    if (splitPath == null || splitPath.trim().isEmpty()
                            || !new java.io.File(splitPath).isFile()
                            || BRAssetManager.get(assets).addAssetPath(splitPath) == 0) {
                        return null;
                    }
                }
            }
            Resources hostRes = context.getResources();
            return new Resources(assets, hostRes.getDisplayMetrics(), hostRes.getConfiguration());
        }
        return null;
'''
    compat = replace_method_body(compat, compat_sig, compat_body)

    # Every split DEX path participates in the virtual package class loader.
    thread = source["thread"]
    thread_sig = "private ClassLoader getClassLoader(android.content.pm.ApplicationInfo appInfo)"
    thread_body = r'''
        // VEYRAVAULT_SPLIT_APK_INSTALL
        try {
            String sourceDir = appInfo.sourceDir;
            if (sourceDir == null || sourceDir.trim().isEmpty()) {
                return ClassLoader.getSystemClassLoader();
            }
            StringBuilder dexPath = new StringBuilder(sourceDir);
            String[] splitPaths = appInfo.splitSourceDirs;
            if (splitPaths != null) {
                for (String splitPath : splitPaths) {
                    if (splitPath == null || splitPath.trim().isEmpty()
                            || !new File(splitPath).isFile()) {
                        throw new IllegalStateException("Split DEX path is missing");
                    }
                    dexPath.append(File.pathSeparator).append(splitPath);
                }
            }
            return new dalvik.system.PathClassLoader(
                    dexPath.toString(), appInfo.nativeLibraryDir,
                    ClassLoader.getSystemClassLoader());
        } catch (Exception e) {
            Slog.w(TAG, "Error getting split-aware class loader: " + e.getClass().getSimpleName());
            throw new IllegalStateException("Split-aware class loader could not be created", e);
        }
'''
    thread = replace_method_body(thread, thread_sig, thread_body)

    outputs = {"manager": manager, "copy": copy, "compat": compat, "thread": thread}
    combined = "\n".join(outputs.values())
    for token in (
        "validateSplitPackageDirectory",
        "isSplitPackageAbiSupported",
        "splitSourceDirs",
        "splitPublicSourceDirs",
        "copyPackageNativeLibraries",
        "copyPackagePart",
        "VEYRAVAULT_SPLIT_APK_INSTALL",
    ):
        if token not in combined:
            raise RuntimeError("Split APK patch verification failed: " + token)
    if "AbiUtils.isSupport(apkFile)" not in method_body(manager, manager_sig):
        raise RuntimeError("Base APK ABI validation was accidentally removed")
    if "addAssetPath(splitPath)" not in method_body(compat, compat_sig):
        raise RuntimeError("Split resources are not registered")
    if "dexPath.append(File.pathSeparator)" not in method_body(thread, thread_sig):
        raise RuntimeError("Split DEX paths are not included")
    for key, content in outputs.items():
        loaded[key].write_text(content, encoding="utf-8", newline="")
    print("[+] Applied split-aware cluster parsing, immutable APK generation, native extraction, resources and DEX loading.")
