#!/usr/bin/env python3
"""Add end-to-end split-set staging/loading to the generated immutable Engine workspace."""
from pathlib import Path

MARKER = "VEYRAVAULT_SPLIT_APK_INSTALL"
FILES = {
    "manager": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageManagerService.java",
    "installer_service": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageInstallerService.java",
    "bpackage": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackage.java",
    "native_utils": "Bcore/src/main/java/top/niunaijun/blackbox/utils/NativeUtils.java",
    "copy": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/CopyExecutor.java",
    "compat": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/PackageManagerCompat.java",
    "thread": "Bcore/src/main/java/top/niunaijun/blackbox/app/BActivityThread.java",
    "facade": "Bcore/src/main/java/top/niunaijun/blackbox/fake/frameworks/BPackageManager.java",
    "core": "Bcore/src/main/java/top/niunaijun/blackbox/BlackBoxCore.java",
    "hcallback": "Bcore/src/main/java/top/niunaijun/blackbox/fake/service/HCallbackProxy.java",
    "system_provider": "Bcore/src/main/java/top/niunaijun/blackbox/fake/service/context/providers/SystemProviderStub.java",
    "content_provider": "Bcore/src/main/java/top/niunaijun/blackbox/fake/service/context/providers/ContentProviderStub.java",
    "provider_delegate": "Bcore/src/main/java/top/niunaijun/blackbox/fake/delegate/ContentProviderDelegate.java",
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

    marked = [MARKER in source[key] for key in ("manager", "copy", "compat", "thread")]
    installer_service_marked = "VEYRAVAULT_SPLIT_EXECUTOR_STAGE_DIAGNOSTICS" in source["installer_service"]
    bpackage_marked = "VEYRAVAULT_SPLIT_BASE_CODE_PATH_FROM_APPLICATION_INFO" in source["bpackage"]
    bpackage_signing_compat_marked = "VEYRAVAULT_SIGNING_HISTORY_FIELD_COMPAT" in source["bpackage"]
    facade_marked = "VEYRAVAULT_SPLIT_PM_READY" in source["facade"]
    process_bitness_marked = "VEYRAVAULT_PROCESS_BITNESS" in source["core"]
    split_core_directory_guard_marked = (
        "VEYRAVAULT_SPLIT_CORE_DIRECTORY_GUARD" in source["core"]
    )
    native_utils_marked = (
        "VEYRAVAULT_PROCESS_ABI_NATIVE_EXTRACTION" in source["native_utils"]
    )
    hcallback_marked = "VEYRAVAULT_SAFE_ACTIVITY_HANDLER_MESSAGE_CODES" in source["hcallback"]
    system_provider_marked = "VEYRAVAULT_SYSTEM_PROVIDER_CALLER_IDENTITY" in source["system_provider"]
    content_provider_marked = "VEYRAVAULT_CONTENT_PROVIDER_CALL_IDENTITY_FALLBACK" in source["content_provider"]
    provider_delegate_marked = "VEYRAVAULT_SYSTEM_PROVIDER_WRAPPER_PRESERVATION" in source["provider_delegate"]
    settings_cache_marked = "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_WRAPPED" in source["provider_delegate"]
    if (all(marked) and installer_service_marked and bpackage_marked
            and bpackage_signing_compat_marked and facade_marked
            and process_bitness_marked and split_core_directory_guard_marked
            and native_utils_marked and hcallback_marked and system_provider_marked
            and provider_delegate_marked and content_provider_marked
            and settings_cache_marked):
        required = (
            "validateSplitPackageDirectory",
            "isSplitPackageAbiSupported",
            "copyPackageNativeLibraries",
            "publishNativeLibraryDirectory",
            "nativeLibraryDir",
            "splitSourceDirs",
            "splitPublicSourceDirs",
            "readSplitNameFromApk",
            "parsed.applicationInfo.splitSourceDirs = splitPaths.clone();",
            "parsed.applicationInfo.splitPublicSourceDirs = splitPaths.clone();",
            "VEYRAVAULT_SPLIT_CLUSTER_VALIDATED",
            "manifestAssets.close();",
            "isPackageAbiSupported",
            "getEnginePrimaryAbi",
            "VEYRAVAULT_PROCESS_BITNESS",
            "VEYRAVAULT_SPLIT_CORE_DIRECTORY_GUARD",
            "VEYRAVAULT_SPLIT_APK_INSTALL",
            "VEYRAVAULT_SPLIT_INSTALL_FAILURE",
            "VEYRAVAULT_SPLIT_EXECUTOR_STAGE_DIAGNOSTICS",
            "VEYRAVAULT_SPLIT_EXECUTOR_START",
            "VEYRAVAULT_SPLIT_EXECUTOR_RESULT",
            "VEYRAVAULT_SPLIT_EXECUTOR_FAILURE",
            "VEYRAVAULT_SPLIT_PM_READY",
            "awaitInstallService",
            "VEYRAVAULT_PROCESS_ABI_NATIVE_EXTRACTION",
            "VEYRAVAULT_SPLIT_BASE_CODE_PATH_FROM_APPLICATION_INFO",
            "this.baseCodePath = aPackage.applicationInfo == null ? null : aPackage.applicationInfo.sourceDir;",
            "VEYRAVAULT_SIGNING_HISTORY_FIELD_COMPAT",
            'getDeclaredField("pastSigningCertificates")',
            "return signingDetails.signatures;",
            "VEYRAVAULT_SAFE_ACTIVITY_HANDLER_MESSAGE_CODES",
            "android.app.servertransaction.ClientTransaction",
            "android.app.ActivityThread$CreateServiceData",
            "getHandlerMessageCode",
            "VEYRAVAULT_SYSTEM_PROVIDER_CALLER_IDENTITY",
        "VEYRAVAULT_SYSTEM_PROVIDER_WRAPPER_PRESERVATION",
            "String virtualPackage = BActivityThread.getAppPackageName();",
            "virtualPackage.equals(args[0])",
            "args[0] = hostPackage;",
            "mAppPkg = appPkg;",
            "VEYRAVAULT_SYSTEM_PROVIDER_WRAPPER_PRESERVATION",
            "VEYRAVAULT_CONTENT_PROVIDER_CALL_IDENTITY_FALLBACK",
            "BActivityThread.getAppPackageName()",
            "virtualPackage.equals(args[0])",
            "args[0] = hostPackage;",
            "isSystemProviderAuthority(mNames)",
            "VEYRAVAULT_PROVIDER_WRAPPER_SELECTED",
            "VEYRAVAULT_SYSTEM_PROVIDER_UPDATE_ALREADY_WRAPPED",
            "VEYRAVAULT_SYSTEM_PROVIDER_WRAPPER_INSTALLED",
            "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_WRAPPED",
            "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_FAILURE",
            "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_PRESERVED",
            "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_READBACK_VERIFIED",
            "VEYRAVAULT_SYSTEM_PROVIDER_CALL_INTERCEPTED",
            "isSystemProviderStub",
            'probeName = "__veyra_provider_probe_"',
            "primeAndWrapSettingsCache",
            "Settings.System.getString(resolver, probeName)",
            "Settings.Secure.getString(resolver, probeName)",
            "Settings.Global.getString(resolver, probeName)",
            "new SystemProviderStub().wrapper(provider, BlackBoxCore.getHostPkg())",
            "new SystemProviderStub().wrapper(iInterface, BlackBoxCore.getHostPkg())",
        )
        combined_source = "\n".join(source.values())
        missing_tokens = [token for token in required if token not in combined_source]
        if missing_tokens:
            raise RuntimeError(
                "Partially applied split APK workspace patch; missing generated tokens: "
                + ", ".join(missing_tokens)
            )
        return
    if (any(marked) or bpackage_marked or bpackage_signing_compat_marked
            or facade_marked or process_bitness_marked
            or split_core_directory_guard_marked or native_utils_marked
            or installer_service_marked or hcallback_marked or system_provider_marked
            or provider_delegate_marked or content_provider_marked
            or settings_cache_marked):
        raise RuntimeError("Partially applied split APK workspace patch; refusing to continue")

    # Instrument the actual installer executor boundary. LinkageError (including
    # NoSuchFieldError) is not caught by the upstream CopyExecutor's Exception
    # handler, so capture the exact executor stage before it reaches PackageManager.
    installer_service = source["installer_service"]
    installer_sig = "public int installPackageAsUser(BPackageSettings ps, int userId)"
    installer_body = r'''
        // VEYRAVAULT_SPLIT_EXECUTOR_STAGE_DIAGNOSTICS
        if (ps == null || ps.pkg == null || ps.installOption == null) {
            android.util.Log.e(TAG, "VEYRAVAULT_SPLIT_EXECUTOR_FAILURE: stage=precondition; settings="
                    + (ps != null) + "; package=" + (ps == null || ps.pkg == null
                    ? "missing" : ps.pkg.packageName));
            return -1;
        }
        List<Executor> executors = new ArrayList<>();
        executors.add(new CreateUserExecutor());
        executors.add(new CreatePackageExecutor());
        executors.add(new CopyExecutor());
        InstallOption option = ps.installOption;
        for (Executor executor : executors) {
            String stage = executor.getClass().getSimpleName();
            android.util.Log.i(TAG, "VEYRAVAULT_SPLIT_EXECUTOR_START: package="
                    + ps.pkg.packageName + "; userId=" + userId + "; stage=" + stage);
            try {
                int exec = executor.exec(ps, option, userId);
                android.util.Log.i(TAG, "VEYRAVAULT_SPLIT_EXECUTOR_RESULT: package="
                        + ps.pkg.packageName + "; userId=" + userId + "; stage="
                        + stage + "; result=" + exec);
                if (exec != 0) return exec;
            } catch (Throwable failure) {
                android.util.Log.e(TAG, "VEYRAVAULT_SPLIT_EXECUTOR_FAILURE: package="
                        + ps.pkg.packageName + "; userId=" + userId + "; stage="
                        + stage + "; error=" + failure.getClass().getName(), failure);
                if (failure instanceof Error) throw (Error) failure;
                if (failure instanceof RuntimeException) throw (RuntimeException) failure;
                return -1;
            }
        }
        return 0;
    '''
    installer_service = replace_method_body(installer_service, installer_sig, installer_body)

    # The pinned BPackage constructor referenced PackageParser.Package.baseCodePath,
    # a hidden framework member absent on Android 9. The base path is established
    # from the validated base APK manifest into ApplicationInfo.sourceDir before the
    # constructor is called, so retain that public field instead.
    bpackage = source["bpackage"]
    old_base_path_assignment = "        this.baseCodePath = aPackage.baseCodePath;"
    if bpackage.count(old_base_path_assignment) != 1:
        raise RuntimeError("Pinned BPackage baseCodePath constructor assignment changed")
    bpackage = bpackage.replace(
        old_base_path_assignment,
        "        // VEYRAVAULT_SPLIT_BASE_CODE_PATH_FROM_APPLICATION_INFO\n"
        "        this.baseCodePath = aPackage.applicationInfo == null ? null : aPackage.applicationInfo.sourceDir;",
    )

    # The signing-history field is optional across Android 9 framework variants.
    # A direct DEX field reference can fail linkage with NoSuchFieldError before
    # package installation starts. Use reflection when the field is available;
    # fall back to the parser-verified current signer array when it is absent or
    # restricted. This is restrictive for certificate-rotation history, not a
    # bypass of package signature verification.
    bpackage_signing_sig = "public SigningDetails(PackageParser.SigningDetails signingDetails)"
    bpackage_signing_body = r"""
        // VEYRAVAULT_SIGNING_HISTORY_FIELD_COMPAT
        this.signatures = BPackage.resolveSigningHistoryCompat(signingDetails);
    """
    bpackage = replace_method_body(bpackage, bpackage_signing_sig, bpackage_signing_body)
    signing_helper_anchor = "    public static final class SigningDetails implements Parcelable {"
    if bpackage.count(signing_helper_anchor) != 1:
        raise RuntimeError("Pinned BPackage SigningDetails class anchor changed")
    signing_helper = r"""
    // VEYRAVAULT_SIGNING_HISTORY_FIELD_COMPAT
    private static Signature[] resolveSigningHistoryCompat(
            PackageParser.SigningDetails signingDetails) {
        if (signingDetails == null) return null;
        try {
            java.lang.reflect.Field historyField =
                    signingDetails.getClass().getDeclaredField("pastSigningCertificates");
            historyField.setAccessible(true);
            Object historyValue = historyField.get(signingDetails);
            if (historyValue instanceof Signature[]) {
                Signature[] history = (Signature[]) historyValue;
                if (history.length > 0) return history;
            }
        } catch (Throwable unavailable) {
            // OEM/API implementations may omit or restrict this optional hidden field.
            // Retaining current verified signers is safer than blocking all installs.
            android.util.Log.w("VeyraSigningCompat",
                    "Optional signing history unavailable; using current verified signers: "
                            + unavailable.getClass().getSimpleName());
        }
        return signingDetails.signatures;
    }

"""
    bpackage = bpackage.replace(signing_helper_anchor, signing_helper + signing_helper_anchor, 1)

    # The pinned NativeUtils originally selects Build.CPU_ABI (device-preferred ABI)
    # and falls back only to generic armeabi. That is wrong for a 32-bit Runtime32
    # process on a 64-bit-capable ARM device: select libraries by the actual Engine
    # process bitness, and never fall back from ARM64 to a 32-bit library.
    native_utils = source["native_utils"]
    native_utils = add_import(
        native_utils, "import top.niunaijun.blackbox.BlackBoxCore;"
    )
    native_utils = native_utils.replace("import android.os.Build;", "")
    native_utils_sig = "public static void copyNativeLib(File apk, File nativeLibDir) throws Exception"
    native_utils_body = r'''
        // VEYRAVAULT_PROCESS_ABI_NATIVE_EXTRACTION
        long startTime = System.currentTimeMillis();
        if (nativeLibDir == null) {
            throw new IOException("Native library destination is missing");
        }
        if (!nativeLibDir.exists() && !nativeLibDir.mkdirs() && !nativeLibDir.isDirectory()) {
            throw new IOException("Native library destination could not be created");
        }

        // The helper may be a 32-bit process on a 64-bit-capable Android device.
        // The device-preferred ABI property does not identify the process which
        // will load the extracted .so files.
        boolean process64Bit = BlackBoxCore.is64Bit();
        String processAbi = process64Bit ? "arm64-v8a" : "armeabi-v7a";
        try (ZipFile zipfile = new ZipFile(apk.getAbsolutePath())) {
            boolean copied = findAndCopyNativeLib(zipfile, processAbi, nativeLibDir);
            if (!copied && !process64Bit) {
                // The pinned Engine historically accepts generic armeabi as a
                // compatibility fallback for 32-bit ARM only.
                copied = findAndCopyNativeLib(zipfile, "armeabi", nativeLibDir);
            }
            if (!copied) {
                throw new IOException("No native libraries match the Engine process ABI: " + processAbi);
            }
        } finally {
            Log.d(TAG, "Done! +" + (System.currentTimeMillis() - startTime) + "ms");
        }
    '''
    native_utils = replace_method_body(native_utils, native_utils_sig, native_utils_body)

    # The host-side snapshot supplies a flat directory containing base.apk and
    # every PackageManager-selected split APK. PackageParser's cluster parser is
    # responsible for package/version/split-name and signing-certificate coherence.
    manager = source["manager"]
    manager = add_import(manager, "import android.os.Build;")
    manager = add_import(manager, "import android.content.res.AssetManager;")
    manager = add_import(manager, "import android.content.res.XmlResourceParser;")
    manager = add_import(manager, "import black.android.content.res.BRAssetManager;")
    manager = add_import(manager, "import java.io.IOException;")
    manager = add_import(manager, "import java.util.Collections;")
    manager = add_import(manager, "import java.lang.reflect.Field;")
    manager = add_import(manager, "import java.util.Enumeration;")
    manager = add_import(manager, "import java.util.HashSet;")
    manager = add_import(manager, "import java.util.Set;")
    manager = add_import(manager, "import java.util.TreeMap;")
    manager = add_import(manager, "import java.util.zip.ZipEntry;")
    manager = add_import(manager, "import java.util.zip.ZipFile;")
    manager = add_import(manager, "import org.xmlpull.v1.XmlPullParser;")

    manager_sig = "private InstallResult installPackageAsUserLocked(String file, InstallOption option, int userId)"
    manager_body = method_body(manager, manager_sig)
    stage_anchor = "        long l = System.currentTimeMillis();"
    if manager_body.count(stage_anchor) != 1:
        raise RuntimeError("Pinned Engine install timing anchor changed")
    manager_body = manager_body.replace(
        stage_anchor,
        stage_anchor + "\n        String veyraInstallStage = \"initialize\";",
        1,
    )
    start_anchor = "            PackageInfo packageArchiveInfo = BlackBoxCore.getPackageManager().getPackageArchiveInfo("
    end_anchor = "            if (option.isFlag(InstallOption.FLAG_SYSTEM))"
    if manager_body.count(start_anchor) != 1 or manager_body.count(end_anchor) != 1:
        raise RuntimeError("Pinned PackageManager single-APK install anchors changed")
    start = manager_body.index(start_anchor)
    end = manager_body.index(end_anchor, start)
    install_prefix = r'''
            // VEYRAVAULT_SPLIT_APK_INSTALL
            veyraInstallStage = "parse base and split manifests";
            android.util.Log.i("VeyraSplitInstall", "VEYRAVAULT_SPLIT_MANAGER_STAGE: stage=" + veyraInstallStage);
            PackageInfo packageArchiveInfo = null;
            PackageParser.Package aPackage = parserApk(apkFile.getAbsolutePath());
            if (aPackage == null || aPackage.applicationInfo == null
                    || aPackage.packageName == null || aPackage.packageName.trim().isEmpty()) {
                return result.installError("parser apk or split cluster error.");
            }
            String packageName = aPackage.packageName;
            if (apkFile.isDirectory()) {
                veyraInstallStage = "validate complete split cluster and ABI";
                android.util.Log.i("VeyraSplitInstall", "VEYRAVAULT_SPLIT_MANAGER_STAGE: stage=" + veyraInstallStage);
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
                boolean support = isPackageAbiSupported(Collections.singletonList(apkFile));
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

    # The upstream install method catches Throwable and returns a generic InstallResult.
    # Preserve the complete cause/stack in Android logcat so hidden API linkage failures
    # are diagnosable from the CI artifact instead of collapsing to NoSuchFieldError.
    install_failure_catch = """        } catch (Throwable t) {
            t.printStackTrace();"""
    if manager_body.count(install_failure_catch) != 1:
        raise RuntimeError("Pinned Engine install failure catch changed; refusing to patch diagnostics")
    manager_body = manager_body.replace(
        "            BPackageSettings bPackageSettings = mSettings.getPackageLPw(aPackage.packageName, aPackage, option);",
        """            veyraInstallStage = "register parsed package settings";
            android.util.Log.i("VeyraSplitInstall", "VEYRAVAULT_SPLIT_MANAGER_STAGE: stage=" + veyraInstallStage);
            BPackageSettings bPackageSettings = mSettings.getPackageLPw(aPackage.packageName, aPackage, option);""",
        1,
    )
    manager_body = manager_body.replace(
        "            int i = BPackageInstallerService.get().installPackageAsUser(bPackageSettings, userId);",
        """            veyraInstallStage = "run package installer executors";
            android.util.Log.i("VeyraSplitInstall", "VEYRAVAULT_SPLIT_MANAGER_STAGE: stage=" + veyraInstallStage);
            int i = BPackageInstallerService.get().installPackageAsUser(bPackageSettings, userId);""",
        1,
    )
    manager_body = manager_body.replace(
        install_failure_catch,
        """        } catch (Throwable t) {
            android.util.Log.e("VeyraSplitInstall", "VEYRAVAULT_SPLIT_INSTALL_FAILURE: package="
                    + (result.packageName == null ? "unknown" : result.packageName)
                    + "; userId=" + userId + "; stage=" + veyraInstallStage
                    + "; error=" + t.getClass().getName(), t);
            t.printStackTrace();""",
        1,
    )
    manager = replace_method_body(manager, manager_sig, manager_body)

    helpers = r'''

    private boolean rejectSplitPackage(String reason) {
        android.util.Log.e("VeyraSplitParser",
                "VEYRAVAULT_SPLIT_CLUSTER_REJECTED: reason=" + reason);
        return false;
    }

    // VEYRAVAULT_SPLIT_APK_INSTALL: validate the exact PackageParser cluster before staging.
    private boolean validateSplitPackageDirectory(File directory, PackageParser.Package parsed) {
        AssetManager manifestAssets = null;
        try {
            if (directory == null || parsed == null || parsed.applicationInfo == null
                    || !directory.isDirectory()
                    || !directory.getAbsoluteFile().equals(directory.getCanonicalFile())
                    || FileUtils.isSymlink(directory)) return rejectSplitPackage("DIRECTORY_PRECONDITION_REJECTED");
            // PackageParser's cluster result may omit ApplicationInfo.sourceDir on
            // Android 9. Identify the base APK from its manifest (no split attribute)
            // and then populate the public ApplicationInfo paths explicitly.
            File canonicalDirectory = directory.getCanonicalFile();
            File canonicalBase = null;

            File[] children = directory.listFiles();
            if (children == null || children.length < 2) return rejectSplitPackage("APK_CHILDREN_MISSING");
            Set<String> canonicalPaths = new HashSet<String>();
            TreeMap<String, File> splitFilesByName = new TreeMap<String, File>();
            int baseCount = 0;
            manifestAssets = BRAssetManager.get()._new();
            if (manifestAssets == null) throw new IOException("Could not create APK manifest AssetManager");

            for (File child : children) {
                if (FileUtils.isSymlink(child) || !child.isFile()
                        || !child.getName().toLowerCase(java.util.Locale.US).endsWith(".apk")
                        || !child.canRead()) return rejectSplitPackage("CHILD_APK_INVALID");
                File canonicalChild = child.getCanonicalFile();
                if (canonicalChild.getParentFile() == null
                        || !canonicalChild.getParentFile().equals(canonicalDirectory)
                        || !canonicalPaths.add(canonicalChild.getPath())) return rejectSplitPackage("CHILD_PATH_INVALID");

                String splitName = readSplitNameFromApk(manifestAssets, child, parsed.packageName);
                if (splitName == null) {
                    if (canonicalBase != null) return rejectSplitPackage("BASE_MANIFEST_DUPLICATE");
                    canonicalBase = canonicalChild;
                    baseCount++;
                } else {
                    if (canonicalChild.equals(canonicalBase)
                            || splitName.trim().isEmpty()
                            || splitFilesByName.put(splitName, child) != null) return rejectSplitPackage("SPLIT_NAME_INVALID_OR_DUPLICATE");
                }
            }

            if (baseCount != 1 || canonicalBase == null) return rejectSplitPackage("BASE_MANIFEST_MISSING");
            if (splitFilesByName.isEmpty()
                    || children.length != splitFilesByName.size() + 1) return rejectSplitPackage("CLUSTER_PART_COUNT_MISMATCH");

            parsed.applicationInfo.sourceDir = canonicalBase.getPath();
            parsed.applicationInfo.publicSourceDir = canonicalBase.getPath();

            // Cluster parsing validates package/version consistency and split topology.
            // ApplicationInfo.splitNames is public on API 26+; use it when the runtime
            // exposes it, otherwise use deterministic manifest-name ordering.
            String[] declaredNames = null;
            Field appSplitNamesField = null;
            if (Build.VERSION.SDK_INT >= 26) {
                try {
                    appSplitNamesField = ApplicationInfo.class.getField("splitNames");
                    Object value = appSplitNamesField.get(parsed.applicationInfo);
                    if (value instanceof String[]) {
                        declaredNames = (String[]) value;
                    } else if (value != null) {
                        return rejectSplitPackage("SPLIT_NAMES_FIELD_TYPE_INVALID");
                    }
                } catch (NoSuchFieldException unavailableOnRuntime) {
                    appSplitNamesField = null;
                }
            }

            String[] orderedNames = declaredNames != null
                    ? declaredNames.clone()
                    : splitFilesByName.keySet().toArray(new String[0]);
            if (orderedNames.length != splitFilesByName.size()) return rejectSplitPackage("DECLARED_SPLIT_COUNT_MISMATCH");

            Set<String> uniqueNames = new HashSet<String>();
            String[] splitPaths = new String[orderedNames.length];
            for (int i = 0; i < orderedNames.length; i++) {
                String splitName = orderedNames[i];
                File split = splitFilesByName.get(splitName);
                if (splitName == null || splitName.trim().isEmpty()
                        || !uniqueNames.add(splitName) || split == null) return rejectSplitPackage("SPLIT_NAME_PATH_MAPPING_INVALID");
                splitPaths[i] = split.getCanonicalPath();
            }
            if (uniqueNames.size() != splitFilesByName.size()) return rejectSplitPackage("SPLIT_SET_MISMATCH");

            if (appSplitNamesField != null) {
                appSplitNamesField.set(parsed.applicationInfo, orderedNames.clone());
            }
            parsed.applicationInfo.splitSourceDirs = splitPaths.clone();
            parsed.applicationInfo.splitPublicSourceDirs = splitPaths.clone();

            android.util.Log.i("VeyraSplitParser",
                    "VEYRAVAULT_SPLIT_CLUSTER_VALIDATED: package=" + parsed.packageName
                            + "; base=" + canonicalBase.getPath()
                            + "; splitCount=" + splitPaths.length
                            + "; pathOrder=manifest-split-name");
            return true;
        } catch (Throwable failure) {
            android.util.Log.e("VeyraSplitParser",
                    "VEYRAVAULT_SPLIT_CLUSTER_VALIDATION_FAILURE: sdk=" + Build.VERSION.SDK_INT
                            + "; input=" + (directory == null ? "null" : directory.getAbsolutePath())
                            + "; package=" + (parsed == null ? "null" : parsed.packageName),
                    failure);
            return false;
        } finally {
            if (manifestAssets != null) {
                try { manifestAssets.close(); } catch (Throwable ignored) { }
            }
        }
    }

    // Map each validated splitName to its exact staged APK path without reading
    // hidden PackageParser.Package or PackageLite members.
    private String readSplitNameFromApk(
            AssetManager assets, File apk, String expectedPackageName) throws Exception {
        Integer cookie = BRAssetManager.get(assets).addAssetPath(apk.getAbsolutePath());
        if (cookie == null || cookie.intValue() <= 0) {
            throw new IOException("AssetManager rejected APK path: " + apk.getAbsolutePath());
        }
        XmlResourceParser manifest = null;
        try {
            manifest = assets.openXmlResourceParser(cookie.intValue(), "AndroidManifest.xml");
            int event = manifest.getEventType();
            while (event != XmlPullParser.START_TAG && event != XmlPullParser.END_DOCUMENT) {
                event = manifest.next();
            }
            if (event != XmlPullParser.START_TAG || !"manifest".equals(manifest.getName())) {
                throw new IOException("APK manifest root element is missing: " + apk.getName());
            }
            String packageName = manifest.getAttributeValue(null, "package");
            if (expectedPackageName == null || !expectedPackageName.equals(packageName)) {
                throw new IOException("Split package name mismatch in " + apk.getName());
            }
            String splitName = manifest.getAttributeValue(null, "split");
            return splitName == null || splitName.trim().isEmpty() ? null : splitName;
        } finally {
            if (manifest != null) manifest.close();
        }
    }

    private String getEnginePrimaryAbi() {
        // BlackBoxCore.is64Bit reflects the actual Engine process bitness.
        return BlackBoxCore.is64Bit() ? "arm64-v8a" : "armeabi-v7a";
    }

    private boolean isPackageAbiSupported(List<File> packageParts) throws IOException {
        if (packageParts == null || packageParts.isEmpty()) return false;
        boolean hasNativeLibraries = false;
        boolean allPartsSupportArm64 = true;
        boolean allPartsSupportArm32 = true;
        for (File part : packageParts) {
            Set<String> partAbis = new HashSet<String>();
            scanSplitApkAbis(part, partAbis);
            if (partAbis.isEmpty()) continue; // Java-only APK parts do not constrain ABI.
            hasNativeLibraries = true;
            boolean partSupportsArm64 = partAbis.contains("arm64-v8a");
            boolean partSupportsArm32 = partAbis.contains("armeabi-v7a")
                    || partAbis.contains("armeabi");
            if (!partSupportsArm64 && !partSupportsArm32) return false;
            allPartsSupportArm64 &= partSupportsArm64;
            allPartsSupportArm32 &= partSupportsArm32;
        }
        if (!hasNativeLibraries) return true; // Pure-Java package set.
        String engineAbi = getEnginePrimaryAbi();
        if ("arm64-v8a".equals(engineAbi)) return allPartsSupportArm64;
        if ("armeabi-v7a".equals(engineAbi)) return allPartsSupportArm32;
        return false;
    }

    private boolean isSplitPackageAbiSupported(File directory, PackageParser.Package parsed) {
        try {
            List<File> packageParts = new ArrayList<File>();
            packageParts.add(new File(parsed.applicationInfo.sourceDir));
            String[] splitPaths = parsed.applicationInfo.splitSourceDirs;
            if (splitPaths != null) {
                for (String path : splitPaths) packageParts.add(new File(path));
            }
            return isPackageAbiSupported(packageParts);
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

    # Parse complete clusters through the pinned Engine compatibility bridge.
    # Split paths are mapped from each APK's binary manifest during validation;
    # never access hidden PackageParser.Package or PackageLite fields.
    parser_sig = "private PackageParser.Package parserApk(String file)"
    parser_body = r'''
        String parserStage = "initialize";
        File packageInput = new File(file);
        PackageParser parser = null;
        try {
            parserStage = "create parser";
            parser = PackageParserCompat.createParser(packageInput);
            parserStage = "parse package or split cluster";
            // PackageParserCompat.parsePackage dispatches directory inputs to the
            // framework's cluster parser where supported and retains API fallbacks.
            PackageParser.Package aPackage =
                    PackageParserCompat.parsePackage(parser, packageInput, 0);
            if (aPackage == null || aPackage.applicationInfo == null) return null;

            // Cluster parsing validates package/version/split topology; certificate
            // collection checks signer consistency across the complete package set.
            parserStage = "collect package and split certificates";
            PackageParserCompat.collectCertificates(parser, aPackage, 0);
            return aPackage;
        } catch (Throwable failure) {
            android.util.Log.e("VeyraSplitParser",
                    "VEYRAVAULT_SPLIT_PARSER_FAILURE: stage=" + parserStage
                            + "; sdk=" + Build.VERSION.SDK_INT
                            + "; input=" + packageInput.getAbsolutePath()
                            + "; exists=" + packageInput.exists()
                            + "; directory=" + packageInput.isDirectory()
                            + "; parser=" + (parser == null ? "null" : parser.getClass().getName()),
                    failure);
            failure.printStackTrace();
            return null;
        }
    '''
    manager = replace_method_body(manager, parser_sig, parser_body)


    # Stage base + every split beside the selected immutable package generation.
    copy = source["copy"]
    copy = add_import(copy, "import android.os.Build;")
    copy = add_import(copy, "import top.niunaijun.blackbox.BlackBoxCore;")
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
                android.util.Log.e("VeyraSplitInstall",
                        "Legacy native-library copy failed for "
                                + (ps == null || ps.pkg == null ? "unknown" : ps.pkg.packageName),
                        failure);
                return -1;
            }
        }

        if (ps == null || ps.pkg == null || ps.pkg.applicationInfo == null
                || ps.pendingInstallSourcePath == null
                || ps.pendingCodeStagingDirectory == null
                || ps.pendingCodeGenerationDirectory == null) {
            android.util.Log.e("VeyraSplitInstall",
                    "Split copy transaction precondition failed: "
                            + "settings=" + (ps != null)
                            + ", package=" + (ps == null || ps.pkg == null ? "missing" : ps.pkg.packageName)
                            + ", applicationInfo=" + (ps != null && ps.pkg != null && ps.pkg.applicationInfo != null)
                            + ", source=" + (ps != null && ps.pendingInstallSourcePath != null)
                            + ", staging=" + (ps != null && ps.pendingCodeStagingDirectory != null)
                            + ", generation=" + (ps != null && ps.pendingCodeGenerationDirectory != null));
            if (ps != null) ps.discardPendingCodeGeneration();
            return -1;
        }

        File sourceFile = new File(ps.pendingInstallSourcePath);
        File stagingDirectory = ps.pendingCodeStagingDirectory;
        File generationDirectory = ps.pendingCodeGenerationDirectory;
        String stage = "validate source and split paths";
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
                stage = "extract native libraries from Base and Split APKs";
                copyPackageNativeLibraries(packageParts, generationLibraryDirectory);
            }

            stage = "stage Base APK";
            File stagedBaseApk = new File(stagingDirectory, "base.apk");
            copyPackagePart(sourceFile, stagedBaseApk);
            String[] stagedSplitPaths = new String[splitCount];
            stage = "stage Split APKs";
            for (int i = 0; i < splitCount; i++) {
                File stagedSplit = new File(stagingDirectory, "split-" + i + ".apk");
                copyPackagePart(packageParts.get(i + 1), stagedSplit);
                stagedSplitPaths[i] = stagedSplit.getAbsolutePath();
            }
            if (sourceFile.length() != sourceLength || sourceFile.lastModified() != sourceModified) {
                throw new IOException("Base APK changed while package generation was staged");
            }

            stage = "publish immutable package-code generation";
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
            if (!option.isFlag(InstallOption.FLAG_SYSTEM)) {
                stage = "publish native-library directory";
                File actualLibraryDirectory = BEnvironment.getAppLibDir(ps.pkg.packageName);
                publishNativeLibraryDirectory(
                        new File(generationDirectory, "lib"),
                        actualLibraryDirectory,
                        BEnvironment.getAppDir(ps.pkg.packageName));
                ps.pkg.applicationInfo.nativeLibraryDir =
                        actualLibraryDirectory.getAbsolutePath();
            }
            stage = "commit CopyExecutor result";
            ps.pendingCodeStagingDirectory = null;
            ps.pendingInstallSourcePath = null;
            return 0;
        } catch (Exception failure) {
            android.util.Log.e("VeyraSplitInstall",
                    "CopyExecutor failed at stage '" + stage + "' for package "
                            + (ps.pkg == null ? "unknown" : ps.pkg.packageName),
                    failure);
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
        // Use the ABI of the actual Engine process for native-library extraction.
        String primaryAbi = BlackBoxCore.is64Bit() ? "arm64-v8a" : "armeabi-v7a";
        String selectedAbi = null;
        if (hasNativeLibraries(parts, primaryAbi)) selectedAbi = primaryAbi;
        else if (!BlackBoxCore.is64Bit() && hasNativeLibraries(parts, "armeabi")) {
            selectedAbi = "armeabi";
        } else if (hasAnyNativeLibraries(parts)) {
            throw new IOException("No package part contains libraries for the Engine process ABI");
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

    /**
     * Publishes the complete native-library set at the directory used by
     * ApplicationInfo.nativeLibraryDir and BEnvironment.getAppLibDir().
     *
     * The old directory is moved aside first; the new sibling directory is then
     * renamed into place. Any failed publication attempts restore the old set.
     * Only flat, validated .so files are accepted in either directory.
     */
    private void publishNativeLibraryDirectory(
            File sourceDirectory, File destinationDirectory, File appDirectory) throws Exception {
        if (sourceDirectory == null || destinationDirectory == null || appDirectory == null
                || !sourceDirectory.isDirectory() || FileUtils.isSymlink(sourceDirectory)
                || !appDirectory.isDirectory() || FileUtils.isSymlink(appDirectory)) {
            throw new IOException("Native library publication directories are invalid");
        }

        File canonicalVirtualRoot = BEnvironment.getVirtualRoot().getCanonicalFile();
        File canonicalAppsRoot = new File(canonicalVirtualRoot, "data/app").getCanonicalFile();
        File canonicalApp = appDirectory.getCanonicalFile();
        File canonicalSource = sourceDirectory.getCanonicalFile();
        File canonicalDestination = destinationDirectory.getCanonicalFile();

        // Compare resolved locations, not the original spelling of Android's private
        // data path. Trusted parent aliases may differ lexically while resolving to
        // the same canonical directory; the final package directory must still be
        // the exact child of this Engine's private data/app root.
        File canonicalAppParent = canonicalApp.getParentFile();
        if (canonicalAppParent == null || !canonicalAppsRoot.equals(canonicalAppParent)
                || canonicalApp.getName().trim().isEmpty()) {
            throw new IOException("Native library app directory is outside BlackBox data/app");
        }

        // The source must be exactly:
        // data/app/<package>/code/generation-<id>/lib
        File canonicalCodeRoot = new File(canonicalApp, "code").getCanonicalFile();
        File canonicalGeneration = canonicalSource.getParentFile();
        if (canonicalGeneration == null
                || !"lib".equals(canonicalSource.getName())
                || !canonicalGeneration.getName().startsWith("generation-")
                || canonicalGeneration.getParentFile() == null
                || !canonicalCodeRoot.equals(canonicalGeneration.getParentFile().getCanonicalFile())) {
            throw new IOException("Native library source is outside the active package-code generation");
        }

        // The publication target must be exactly data/app/<package>/lib. Canonical
        // equality detects a destination that resolves through a symlink elsewhere.
        File expectedDestination = new File(canonicalApp, "lib").getCanonicalFile();
        if (!expectedDestination.equals(canonicalDestination)
                || !"lib".equals(destinationDirectory.getName())
                || FileUtils.isSymlink(destinationDirectory)) {
            throw new IOException("Native library destination is not the package's managed lib directory");
        }

        File staging = new File(canonicalApp, ".lib-next-" + UUID.randomUUID());
        File backup = new File(canonicalApp, ".lib-backup-" + UUID.randomUUID());
        if (!staging.mkdir()) {
            throw new IOException("Could not create native library publication staging directory");
        }

        boolean oldDirectoryMoved = false;
        boolean newDirectoryPublished = false;
        try {
            File[] sourceFiles = canonicalSource.listFiles();
            if (sourceFiles == null) throw new IOException("Native library staging cannot be listed");
            for (File source : sourceFiles) {
                if (FileUtils.isSymlink(source) || !source.isFile()
                        || !source.getName().matches("[A-Za-z0-9._+-]+\\.so")) {
                    throw new IOException("Native library staging contains an unsafe entry");
                }
                File target = new File(staging, source.getName());
                MessageDigest digest = MessageDigest.getInstance("SHA-256");
                try (FileInputStream input = new FileInputStream(source);
                     FileOutputStream output = new FileOutputStream(target, false)) {
                    byte[] buffer = new byte[32768];
                    int count;
                    while ((count = input.read(buffer)) != -1) {
                        digest.update(buffer, 0, count);
                        output.write(buffer, 0, count);
                    }
                    output.flush();
                    output.getFD().sync();
                }
                if (!target.isFile() || target.length() != source.length()
                        || !Arrays.equals(digest.digest(), digestFile(target))
                        || !target.setReadable(true, true) || !target.setReadOnly()) {
                    throw new IOException("Native library copy failed integrity or permission checks");
                }
            }

            if (!staging.setReadable(true, true) || !staging.setExecutable(true, true)) {
                throw new IOException("Native library staging permissions could not be set");
            }
            if (destinationDirectory.exists()) {
                if (!destinationDirectory.isDirectory()
                        || !destinationDirectory.getAbsoluteFile().equals(canonicalDestination)
                        || !destinationDirectory.renameTo(backup)) {
                    throw new IOException("Existing native library directory could not be safely backed up");
                }
                oldDirectoryMoved = true;
            }
            if (!staging.renameTo(destinationDirectory)) {
                throw new IOException("New native library directory could not be published");
            }
            newDirectoryPublished = true;

            if (!verifyNativeLibraryDirectory(canonicalSource, destinationDirectory)) {
                throw new IOException("Published native library directory did not match the staged ABI set");
            }
        } catch (Exception failure) {
            if (newDirectoryPublished && destinationDirectory.exists()) {
                File rejected = new File(canonicalApp, ".lib-rejected-" + UUID.randomUUID());
                if (destinationDirectory.renameTo(rejected)) {
                    deleteFlatNativeLibraryDirectory(rejected);
                }
            }
            if (oldDirectoryMoved && backup.exists()
                    && !backup.renameTo(destinationDirectory)) {
                throw new IOException("Native library publication failed and the previous directory could not be restored",
                        failure);
            }
            deleteFlatNativeLibraryDirectory(staging);
            throw failure;
        }

        // Old libraries are no longer active. Cleanup is restricted to regular .so files;
        // a cleanup failure leaves an inert hidden backup and never rolls back the new set.
        if (oldDirectoryMoved) deleteFlatNativeLibraryDirectory(backup);
    }

    private boolean verifyNativeLibraryDirectory(File expected, File actual) throws Exception {
        File[] expectedFiles = expected.listFiles();
        File[] actualFiles = actual.listFiles();
        if (expectedFiles == null || actualFiles == null
                || expectedFiles.length != actualFiles.length) return false;
        for (File source : expectedFiles) {
            if (FileUtils.isSymlink(source) || !source.isFile()
                    || !source.getName().matches("[A-Za-z0-9._+-]+\\.so")) return false;
            File target = new File(actual, source.getName());
            if (FileUtils.isSymlink(target) || !target.isFile()
                    || target.length() != source.length()
                    || !Arrays.equals(digestFile(source), digestFile(target))) return false;
        }
        return true;
    }

    private boolean deleteFlatNativeLibraryDirectory(File directory) {
        try {
            if (directory == null || !directory.exists()) return true;
            if (FileUtils.isSymlink(directory) || !directory.isDirectory()) return false;
            File[] children = directory.listFiles();
            if (children == null) return false;
            for (File child : children) {
                if (FileUtils.isSymlink(child) || !child.isFile()
                        || !child.getName().matches("[A-Za-z0-9._+-]+\\.so")
                        || !child.delete()) return false;
            }
            return directory.delete();
        } catch (IOException cleanupFailure) {
            // Cleanup is best-effort only. A suspicious or unreadable entry is left intact.
            return false;
        }
    }

'''
    copy_end = copy.rfind("}")
    if copy_end < 0:
        raise RuntimeError("Pinned CopyExecutor class end is missing")
    copy = copy[:copy_end] + copy_helpers + copy[copy_end:]

    # Resources are loaded from base followed by all selected split asset paths.
    compat = source["compat"]
    primary_cpu_abi_anchor = "BRApplicationInfoL.get(ai)._set_primaryCpuAbi(Build.CPU_ABI);"
    if compat.count(primary_cpu_abi_anchor) != 1:
        raise RuntimeError("PackageManagerCompat primary CPU ABI anchor changed")
    compat = compat.replace(
        primary_cpu_abi_anchor,
        "BRApplicationInfoL.get(ai)._set_primaryCpuAbi(resolveEnginePrimaryAbi());",
        1,
    )
    compat_helper = r'''
    // VEYRAVAULT_SPLIT_APK_INSTALL: use the actual Engine process ABI.
    private static String resolveEnginePrimaryAbi() {
        return BlackBoxCore.is64Bit() ? "arm64-v8a" : "armeabi-v7a";
    }

'''
    compat_end = compat.rfind("}")
    if compat_end < 0:
        raise RuntimeError("Pinned PackageManagerCompat class end is missing")
    compat = compat[:compat_end] + compat_helper + compat[compat_end:]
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

    # Fail closed when the PackageManager Binder is temporarily unavailable.
    # The upstream facade dereferenced getService() directly, turning a startup race
    # into an opaque NullPointerException. Retry with a hard bound on the Engine worker.
    facade = source["facade"]
    facade = add_import(facade, "import android.os.IBinder;")
    facade = add_import(facade, "import android.os.SystemClock;")
    facade = add_import(facade, "import java.io.File;")
    facade_sig = "public InstallResult installPackageAsUser(String file, InstallOption option, int userId)"
    facade_body = r'''
        // VEYRAVAULT_SPLIT_PM_READY
        if (file == null || file.trim().isEmpty() || option == null || userId < 0) {
            return new InstallResult().installError("PACKAGE_MANAGER_INVALID_INSTALL_ARGUMENTS");
        }

        // A split install source is a directory containing Base + Split APKs.
        // Never feed that directory to the monolithic APK archive parser.
        if (!file.isEmpty() && !new File(file).isDirectory()) {
            try {
                PackageInfo packageInfo = BlackBoxCore.getPackageManager()
                        .getPackageArchiveInfo(file, 0);
                if (packageInfo != null) {
                    String packageName = packageInfo.packageName;
                    String hostPackageName = BlackBoxCore.getHostPkg();
                    if (packageName != null && packageName.equals(hostPackageName)) {
                        Log.w(TAG, "Attempt to install BlackBox app detected and blocked: " + packageName);
                        return new InstallResult().installError(
                                "Cannot clone BlackBox app from within BlackBox. This would create infinite recursion and is not allowed for security reasons.");
                    }
                }
            } catch (Exception metadataFailure) {
                Log.w(TAG, "Could not verify install package metadata: "
                        + metadataFailure.getClass().getSimpleName());
            }
        }

        IBPackageManagerService service = awaitInstallService();
        if (service == null) {
            Log.e(TAG, "PackageManager Binder remained unavailable after bounded install retry");
            return new InstallResult().installError("PACKAGE_MANAGER_SERVICE_UNAVAILABLE");
        }
        try {
            InstallResult result = service.installPackageAsUser(file, option, userId);
            if (result == null) {
                clearServiceCache();
                return new InstallResult().installError("PACKAGE_MANAGER_EMPTY_INSTALL_RESULT");
            }
            return result;
        } catch (RemoteException remoteFailure) {
            clearServiceCache();
            Log.e(TAG, "PackageManager Binder transaction failed during install: "
                    + remoteFailure.getClass().getSimpleName());
            return new InstallResult().installError("PACKAGE_MANAGER_TRANSACTION_FAILED");
        }
    '''

    facade = replace_method_body(facade, facade_sig, facade_body)
    facade_helper = r'''
    // VEYRAVAULT_SPLIT_PM_READY: bounded Binder readiness check for install operations.
    private IBPackageManagerService awaitInstallService() {
        final long deadline = SystemClock.elapsedRealtime() + 30000L;
        int attempts = 0;
        while (SystemClock.elapsedRealtime() < deadline && attempts < 16) {
            attempts++;
            try {
                IBPackageManagerService service = getService();
                if (service != null) {
                    IBinder binder = service.asBinder();
                    if (binder != null && binder.isBinderAlive()) return service;
                }
            } catch (Throwable unavailable) {
                Log.w(TAG, "PackageManager Binder lookup attempt " + attempts + " failed: "
                        + unavailable.getClass().getSimpleName());
            }

            // BlackManager enforces a 2-second retry cooldown after a failed lookup.
            // Wait slightly longer so the next lookup can genuinely retry provider binding.
            try {
                Thread.sleep(2100L);
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                return null;
            }
        }
        return null;
    }

'''
    facade_end = facade.rfind("}")
    if facade_end < 0:
        raise RuntimeError("Pinned BPackageManager facade class end is missing")
    facade = facade[:facade_end] + facade_helper + facade[facade_end:]

    core = source["core"]
    core_sig = "public static boolean is64Bit()"
    core_body = r'''
        // VEYRAVAULT_PROCESS_BITNESS: reflect the actual process ABI on legacy Android.
        if (BuildCompat.isM()) {
            return Process.is64Bit();
        }
        try {
            Class<?> runtimeClass = Class.forName("dalvik.system.VMRuntime");
            java.lang.reflect.Method getRuntime = runtimeClass.getDeclaredMethod("getRuntime");
            getRuntime.setAccessible(true);
            Object runtime = getRuntime.invoke(null);
            java.lang.reflect.Method is64Bit = runtimeClass.getDeclaredMethod("is64Bit");
            is64Bit.setAccessible(true);
            Object value = is64Bit.invoke(runtime);
            if (value instanceof Boolean) return ((Boolean) value).booleanValue();
        } catch (Throwable ignored) {
            // Fall through to the process architecture property.
        }
        String architecture = System.getProperty("os.arch");
        if (architecture != null) {
            String value = architecture.toLowerCase(java.util.Locale.US);
            if ("aarch64".equals(value) || "arm64".equals(value)
                    || "x86_64".equals(value) || "amd64".equals(value)) return true;
            if ("arm".equals(value) || value.startsWith("armv") || "x86".equals(value)
                    || "i386".equals(value) || "i486".equals(value)
                    || "i586".equals(value) || "i686".equals(value)) return false;
        }
        // Unknown process bitness must not be inferred from the device-preferred ABI.
        throw new IllegalStateException("ENGINE_PROCESS_BITNESS_UNKNOWN");
    '''
    core = replace_method_body(core, core_sig, core_body)

    # A split source is a directory containing a complete PackageParser cluster,
    # not a monolithic APK archive. Avoid PackageManager's monolithic archive probe
    # for directories; retain the host-package recursion guard for single APKs.
    core_file_install_sig = "public InstallResult installPackageAsUser(File apk, int userId)"
    core_file_install_body = r'''
        // VEYRAVAULT_SPLIT_CORE_DIRECTORY_GUARD
        if (apk == null) {
            return new InstallResult().installError("APK or Split package source is missing.");
        }
        if (apk.isDirectory()) {
            // BPackageManagerService performs canonical-path, package/split topology,
            // ABI and signing-certificate validation for the complete cluster.
            return getBPackageManager().installPackageAsUser(
                    apk.getAbsolutePath(), InstallOption.installByStorage(), userId);
        }

        try {
            PackageInfo packageInfo = getPackageManager().getPackageArchiveInfo(
                    apk.getAbsolutePath(), 0);
            if (packageInfo != null) {
                String packageName = packageInfo.packageName;
                if (packageName.equals(getHostPkg())) {
                    return new InstallResult().installError(
                            "Cannot clone BlackBox app from within BlackBox. This would create infinite recursion and is not allowed for security reasons.");
                }
            }
        } catch (Exception e) {
            Slog.w(TAG, "Could not verify package info for APK: " + apk.getAbsolutePath());
        }
        return getBPackageManager().installPackageAsUser(
                apk.getAbsolutePath(), InstallOption.installByStorage(), userId);
    '''
    core = replace_method_body(core, core_file_install_sig, core_file_install_body)


    # ActivityThread.H message-code reflection can return null on some Android 9
    # framework builds. The previous primitive bridge call then unboxed null and
    # crashed the app process before a virtual Activity could bind. Guard the
    # bridge lookup and identify the Android framework payload class as a stable
    # fallback for launch transactions and service creation messages.
    hcallback = source["hcallback"]
    hcallback_message_sig = "public boolean handleMessage(@NonNull Message msg)"
    hcallback_message_body = r"""
        // VEYRAVAULT_SAFE_ACTIVITY_HANDLER_MESSAGE_CODES
        if (!mBeing.getAndSet(true)) {
            try {
                if (BuildCompat.isPie()) {
                    if (isHandlerMessage(msg, "EXECUTE_TRANSACTION",
                            "android.app.servertransaction.ClientTransaction")) {
                        if (handleLaunchActivity(msg.obj)) {
                            getH().sendMessageAtFrontOfQueue(Message.obtain(msg));
                            return true;
                        }
                    }
                } else {
                    if (isHandlerMessage(msg, "LAUNCH_ACTIVITY",
                            "android.app.ActivityThread$ActivityClientRecord")) {
                        if (handleLaunchActivity(msg.obj)) {
                            getH().sendMessageAtFrontOfQueue(Message.obtain(msg));
                            return true;
                        }
                    }
                }
                if (isHandlerMessage(msg, "CREATE_SERVICE",
                        "android.app.ActivityThread$CreateServiceData")) {
                    return handleCreateService(msg.obj);
                }
                if (mOtherCallback != null) {
                    return mOtherCallback.handleMessage(msg);
                }
                return false;
            } finally {
                mBeing.set(false);
            }
        }
        return false;
    """
    hcallback = replace_method_body(hcallback, hcallback_message_sig, hcallback_message_body)
    hcallback_helper_anchor = "    private Object getLaunchActivityItem(Object clientTransaction) {"
    if hcallback.count(hcallback_helper_anchor) != 1:
        raise RuntimeError("Pinned HCallbackProxy launch-item helper anchor changed")
    hcallback_helper = r"""
    // VEYRAVAULT_SAFE_ACTIVITY_HANDLER_MESSAGE_CODES
    private boolean isHandlerMessage(Message message, String fieldName, String payloadClassName) {
        if (message == null) return false;
        Integer expectedCode = getHandlerMessageCode(fieldName);
        if (expectedCode != null && message.what == expectedCode.intValue()) return true;
        Object payload = message.obj;
        return payload != null && payloadClassName.equals(payload.getClass().getName());
    }

    private Integer getHandlerMessageCode(String fieldName) {
        try {
            if ("EXECUTE_TRANSACTION".equals(fieldName)) {
                return Integer.valueOf(BRActivityThreadH.get().EXECUTE_TRANSACTION());
            }
            if ("LAUNCH_ACTIVITY".equals(fieldName)) {
                return Integer.valueOf(BRActivityThreadH.get().LAUNCH_ACTIVITY());
            }
            if ("CREATE_SERVICE".equals(fieldName)) {
                return Integer.valueOf(BRActivityThreadH.get().CREATE_SERVICE());
            }
        } catch (Throwable unavailable) {
            if (mMessageCodeFallbackLogged.compareAndSet(false, true)) {
                Log.w(TAG, "ActivityThread.H." + fieldName
                        + " could not be resolved; falling back to framework message payload type: "
                        + unavailable.getClass().getSimpleName());
            }
        }
        return null;
    }

"""
    hcallback = hcallback.replace(
        "    private AtomicBoolean mBeing = new AtomicBoolean(false);\n",
        "    private AtomicBoolean mBeing = new AtomicBoolean(false);\n"
        "    private final AtomicBoolean mMessageCodeFallbackLogged = new AtomicBoolean(false);\n",
        1,
    )
    if "mMessageCodeFallbackLogged" not in hcallback:
        raise RuntimeError("HCallbackProxy fallback diagnostic field was not inserted")
    hcallback = hcallback.replace(
        hcallback_helper_anchor,
        hcallback_helper + hcallback_helper_anchor,
        1,
    )
    # Android 9's IContentProvider.call(String callingPkg, String method,
    # String arg, Bundle extras) carries the virtual app package as arg[0], while
    # Binder reports the real host-process UID to the system SettingsProvider.
    # Bind only that exact active virtual package to the host package identity.
    # Do not bypass AppOps or rewrite unrelated callers.
    system_provider = source["system_provider"]
    system_provider = add_import(
        system_provider, "import top.niunaijun.blackbox.app.BActivityThread;"
    )
    system_provider = system_provider.replace(
        "    private IInterface mBase;\n",
        "    public static final String TAG = \"SystemProviderStub\";\n"
        "    private IInterface mBase;\n"
        "    private String mAppPkg;\n",
        1,
    )
    system_provider_wrapper_sig = "public IInterface wrapper(IInterface contentProviderProxy, String appPkg)"
    system_provider_wrapper_body = r"""
        mBase = contentProviderProxy;
        mAppPkg = appPkg;
        android.util.Log.i(TAG, "VEYRAVAULT_SYSTEM_PROVIDER_WRAPPER_INSTALLED: appPackage="
                + (appPkg == null ? "missing" : appPkg));
        injectHook();
        return (IInterface) getProxyInvocation();
    """
    system_provider = replace_method_body(
        system_provider, system_provider_wrapper_sig, system_provider_wrapper_body
    )
    call_anchor = '        if ("call".equals(methodName)) {'
    if system_provider.count(call_anchor) != 1:
        raise RuntimeError("Pinned SystemProviderStub call-method anchor changed")
    caller_identity = r"""
            // VEYRAVAULT_SYSTEM_PROVIDER_CALLER_IDENTITY
            // Android 9 IContentProvider.call() places callingPkg in the first
            // String parameter. The system provider sees the real host UID from
            // Binder, so the active virtual package must not be sent as that UID's
            // claimed package name.
            String interceptedCaller = args != null && args.length > 0
                    && args[0] instanceof String ? (String) args[0] : "non-string-or-missing";
            String interceptedVirtualPackage = BActivityThread.getAppPackageName();
            android.util.Log.i(TAG, "VEYRAVAULT_SYSTEM_PROVIDER_CALL_INTERCEPTED: caller="
                    + interceptedCaller + ";activeVirtual="
                    + (interceptedVirtualPackage == null ? "missing" : interceptedVirtualPackage)
                    + ";parameterCount=" + method.getParameterTypes().length);
            if (args != null && args.length > 0 && args[0] instanceof String
                    && method.getParameterTypes().length > 0
                    && method.getParameterTypes()[0] == String.class) {
                String virtualPackage = interceptedVirtualPackage;
                String hostPackage = mAppPkg;
                if (hostPackage == null || hostPackage.trim().isEmpty()) {
                    hostPackage = BlackBoxCore.getHostPkg();
                }
                if (virtualPackage != null && !virtualPackage.trim().isEmpty()
                        && virtualPackage.equals(args[0])
                        && hostPackage != null && !hostPackage.trim().isEmpty()) {
                    args[0] = hostPackage;
                    android.util.Log.i(TAG,
                            "VEYRAVAULT_SYSTEM_PROVIDER_CALLER_IDENTITY: active virtual caller mapped to host-process package");
                }
            }
"""
    if system_provider.count(call_anchor) != 1:
        raise RuntimeError("Pinned SystemProviderStub call-method anchor changed")
    system_provider = system_provider.replace(
        call_anchor, call_anchor + "\n" + caller_identity, 1
    )
    # ContentProviderDelegate.init() revisits providers after ActivityThread
    # publishes them. Keep the system-provider wrapper selected by update()
    # instead of replacing it with the generic app-provider wrapper.
    provider_delegate = source["provider_delegate"]
    old_proxy_return = "        if (iInterface instanceof Proxy)\n            return;"
    new_proxy_return = (
        "        if (iInterface instanceof Proxy) {\n"
        "            android.util.Log.i(TAG, \"VEYRAVAULT_SYSTEM_PROVIDER_UPDATE_ALREADY_WRAPPED: authority=\"\n"
        "                    + auth + \"; providerClass=\" + iInterface.getClass().getName());\n"
        "            return;\n"
        "        }"
    )
    if provider_delegate.count(old_proxy_return) != 1:
        raise RuntimeError("Pinned ContentProviderDelegate proxy-return anchor changed")
    provider_delegate = provider_delegate.replace(old_proxy_return, new_proxy_return, 1)
    old_update_switch = "        IInterface bContentProvider;\n        switch (auth) {"
    new_update_switch = (
        "        IInterface bContentProvider;\n"
        "        android.util.Log.i(TAG, \"VEYRAVAULT_SYSTEM_PROVIDER_UPDATE: authority=\" + auth\n"
        "                + \"; providerClass=\" + (iInterface == null ? \"missing\" : iInterface.getClass().getName()));\n"
        "        switch (auth) {"
    )
    if provider_delegate.count(old_update_switch) != 1:
        raise RuntimeError("Pinned ContentProviderDelegate update-switch anchor changed")
    provider_delegate = provider_delegate.replace(old_update_switch, new_update_switch, 1)
    generic_wrapper = (
        "                BRActivityThreadProviderClientRecordP.get(value)._set_mProvider("
        "new ContentProviderStub().wrapper(iInterface, BlackBoxCore.getHostPkg()));"
    )
    system_wrapper = r"""
                // VEYRAVAULT_SYSTEM_PROVIDER_WRAPPER_PRESERVATION
                boolean systemProvider = isSystemProviderAuthority(mNames);
                android.util.Log.i(TAG, "VEYRAVAULT_PROVIDER_WRAPPER_SELECTED: system="
                        + systemProvider + "; authorities=" + java.util.Arrays.toString(mNames));
                if (systemProvider) {
                    BRActivityThreadProviderClientRecordP.get(value)._set_mProvider(
                            new SystemProviderStub().wrapper(iInterface, BlackBoxCore.getHostPkg()));
                } else {
                    BRActivityThreadProviderClientRecordP.get(value)._set_mProvider(
                            new ContentProviderStub().wrapper(iInterface, BlackBoxCore.getHostPkg()));
                }
    """
    if provider_delegate.count(generic_wrapper) != 1:
        raise RuntimeError("Pinned ContentProviderDelegate provider-wrapper anchor changed")
    provider_delegate = provider_delegate.replace(generic_wrapper, system_wrapper.strip("\n"), 1)
    delegate_helper_anchor = "    public static void clearSettingProvider() {"
    delegate_helper = r"""
    private static boolean isSystemProviderAuthority(String[] authorities) {
        // VEYRAVAULT_SYSTEM_PROVIDER_WRAPPER_PRESERVATION
        if (authorities == null) return false;
        for (String authority : authorities) {
            if ("settings".equals(authority) || "media".equals(authority)
                    || "telephony".equals(authority)) {
                return true;
            }
        }
        return false;
    }

"""
    if provider_delegate.count(delegate_helper_anchor) != 1:
        raise RuntimeError("Pinned ContentProviderDelegate helper anchor changed")
    if provider_delegate.count(delegate_helper_anchor) != 1:
        raise RuntimeError("Pinned ContentProviderDelegate helper anchor changed")
    provider_delegate = provider_delegate.replace(
        delegate_helper_anchor, delegate_helper + delegate_helper_anchor, 1
    )
    settings_cache_helper = r"""
    private static boolean isVeyraProviderStub(IInterface provider) {
        if (provider == null || !Proxy.isProxyClass(provider.getClass())) return false;
        Object handler = Proxy.getInvocationHandler(provider);
        return handler instanceof SystemProviderStub || handler instanceof ContentProviderStub;
    }

    private static boolean isSystemProviderStub(IInterface provider) {
        if (provider == null || !Proxy.isProxyClass(provider.getClass())) return false;
        return Proxy.getInvocationHandler(provider) instanceof SystemProviderStub;
    }

    /**
     * Settings.NameValueCache retains its own ContentProviderHolder. Wrapping only
     * ActivityThread.mProviderMap does not prove that the static Settings cache uses
     * that wrapper, so prime each cache with the host resolver and wrap the exact
     * IContentProvider stored in its holder.
     */
    private static void primeAndWrapSettingsCache(String namespace, Object cache, android.content.ContentResolver resolver) {
        if (cache == null || resolver == null) {
            android.util.Log.w(TAG, "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_FAILURE: namespace="
                    + namespace + ";reason=cache_or_resolver_missing");
            return;
        }
        try {
            // A unique key defeats Android 9 NameValueCache value hits after
            // a holder has been cleared or an earlier initialization has completed.
            String probeName = "__veyra_provider_probe_"
                    + android.os.SystemClock.elapsedRealtimeNanos();
            if ("system".equals(namespace)) {
                android.provider.Settings.System.getString(resolver, probeName);
            } else if ("secure".equals(namespace)) {
                android.provider.Settings.Secure.getString(resolver, probeName);
            } else if ("global".equals(namespace)) {
                android.provider.Settings.Global.getString(resolver, probeName);
            } else {
                throw new IllegalArgumentException("Unknown Settings namespace");
            }

            IInterface provider;
            Object holder = null;
            if (BuildCompat.isOreo()) {
                holder = BRSettingsNameValueCacheOreo.get(cache).mProviderHolder();
                if (holder == null) {
                    throw new IllegalStateException("Settings ContentProviderHolder is missing");
                }
                provider = BRSettingsContentProviderHolder.get(holder).mContentProvider();
            } else {
                provider = (IInterface) BRSettingsNameValueCache.get(cache).mContentProvider();
            }
            if (provider == null) {
                throw new IllegalStateException("Settings cache did not retain an IContentProvider");
            }
            if (isVeyraProviderStub(provider)) {
                Object handler = Proxy.getInvocationHandler(provider);
                if (handler instanceof SystemProviderStub) {
                    android.util.Log.i(TAG, "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_WRAPPED: namespace="
                            + namespace + ";alreadyWrapped=true");
                    return;
                }
            }

            IInterface wrapped = new SystemProviderStub().wrapper(
                    provider, BlackBoxCore.getHostPkg());
            if (BuildCompat.isOreo()) {
                BRSettingsContentProviderHolder.get(holder)._set_mContentProvider(wrapped);
                IInterface readBack = BRSettingsContentProviderHolder.get(holder).mContentProvider();
                if (readBack != wrapped) {
                    throw new IllegalStateException("Settings holder did not retain the SystemProviderStub");
                }
            } else {
                BRSettingsNameValueCache.get(cache)._set_mContentProvider(wrapped);
                IInterface readBack = (IInterface) BRSettingsNameValueCache.get(cache).mContentProvider();
                if (readBack != wrapped) {
                    throw new IllegalStateException("Settings cache did not retain the SystemProviderStub");
                }
            }
            android.util.Log.i(TAG, "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_READBACK_VERIFIED: namespace="
                    + namespace + ";sameWrapper=true");
            android.util.Log.i(TAG, "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_WRAPPED: namespace="
                    + namespace + ";providerPresent=true;systemWrapper=true");
        } catch (Throwable failure) {
            android.util.Log.e(TAG, "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_FAILURE: namespace="
                    + namespace + ";error=" + failure.getClass().getName(), failure);
        }
    }

"""
    if provider_delegate.count(delegate_helper_anchor) != 1:
        raise RuntimeError("Pinned ContentProviderDelegate Settings-cache helper anchor changed")
    provider_delegate = provider_delegate.replace(
        delegate_helper_anchor, settings_cache_helper + delegate_helper_anchor, 1
    )

    delegate_init_sig = "public static void init()"
    delegate_init_body = r"""
        // VEYRAVAULT_SYSTEM_PROVIDER_WRAPPER_PRESERVATION
        clearSettingProvider();
        android.content.ContentResolver resolver = BlackBoxCore.getContext().getContentResolver();
        resolver.call(Uri.parse("content://settings"), "", null, null);

        Object activityThread = BlackBoxCore.mainThread();
        ArrayMap<Object, Object> map =
                (ArrayMap<Object, Object>) BRActivityThread.get(activityThread).mProviderMap();
        if (map != null) {
            for (Object value : map.values()) {
                String[] mNames = BRActivityThreadProviderClientRecordP.get(value).mNames();
                if (mNames == null || mNames.length == 0) continue;
                String providerName = mNames[0];
                if (!sInjected.contains(providerName)) {
                    sInjected.add(providerName);
                    IInterface provider =
                            BRActivityThreadProviderClientRecordP.get(value).mProvider();
                    if (provider != null) {
                        boolean systemProvider = isSystemProviderAuthority(mNames);
                        android.util.Log.i(TAG, "VEYRAVAULT_PROVIDER_WRAPPER_SELECTED: system="
                                + systemProvider + "; authorities=" + java.util.Arrays.toString(mNames));
                        if (!isVeyraProviderStub(provider)) {
                            if (systemProvider) {
                                BRActivityThreadProviderClientRecordP.get(value)._set_mProvider(
                                        new SystemProviderStub().wrapper(provider, BlackBoxCore.getHostPkg()));
                            } else {
                                BRActivityThreadProviderClientRecordP.get(value)._set_mProvider(
                                        new ContentProviderStub().wrapper(provider, BlackBoxCore.getHostPkg()));
                            }
                        }
                    }
                    BRActivityThreadProviderClientRecordP.get(value)._set_mNames(
                            new String[]{providerName});
                }
            }
        }

        // Settings.Global is available from API 17; System and Secure exist earlier.
        Object systemCache = BRSettingsSystem.get().sNameValueCache();
        primeAndWrapSettingsCache("system", systemCache, resolver);
        Object secureCache = BRSettingsSecure.get().sNameValueCache();
        primeAndWrapSettingsCache("secure", secureCache, resolver);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.JELLY_BEAN_MR1
                && BRSettingsGlobal.getRealClass() != null) {
            Object globalCache = BRSettingsGlobal.get().sNameValueCache();
            primeAndWrapSettingsCache("global", globalCache, resolver);
        }
    """
    provider_delegate = replace_method_body(
        provider_delegate, delegate_init_sig, delegate_init_body
    )
    # Preserve the Settings.NameValueCache wrapper across re-entrant provider
    # installation; a second init must not expose a raw SettingsProvider Binder.
    provider_delegate = replace_method_body(
        provider_delegate, "private static void clearContentProvider(Object cache)", "        if (cache == null) return;\n        if (BuildCompat.isOreo()) {\n            Object holder = BRSettingsNameValueCacheOreo.get(cache).mProviderHolder();\n            if (holder != null) {\n                IInterface current = BRSettingsContentProviderHolder.get(holder).mContentProvider();\n                if (isSystemProviderStub(current)) {\n                    android.util.Log.i(TAG, \"VEYRAVAULT_SETTINGS_CACHE_PROVIDER_PRESERVED: existingSystemWrapper=true\");\n                    return;\n                }\n                BRSettingsContentProviderHolder.get(holder)._set_mContentProvider(null);\n            }\n        } else {\n            IInterface current = (IInterface) BRSettingsNameValueCache.get(cache).mContentProvider();\n            if (isSystemProviderStub(current)) {\n                android.util.Log.i(TAG, \"VEYRAVAULT_SETTINGS_CACHE_PROVIDER_PRESERVED: existingSystemWrapper=true\");\n                return;\n            }\n            BRSettingsNameValueCache.get(cache)._set_mContentProvider(null);\n        }"
    )
    # Android 9 can route SettingsProvider through ActivityThread's generic
    # ProviderClientRecord wrapper after ContentProviderDelegate.init(). The
    # generic wrapper is therefore a real call path, not merely a fallback.
    # Map only the exact active virtual package to the package owning this UID.
    content_provider = source["content_provider"]
    generic_call_anchor = '        if ("call".equals(methodName)) {'
    if content_provider.count(generic_call_anchor) != 1:
        raise RuntimeError("Pinned ContentProviderStub call-method anchor changed")
    generic_caller_identity = r"""
            // VEYRAVAULT_CONTENT_PROVIDER_CALL_IDENTITY_FALLBACK
            // IContentProvider.call(String callingPkg, ...) carries the package
            // name that SettingsProvider checks against the Binder caller UID.
            // In BlackBox, Binder belongs to the host app while this is the exact
            // active virtual package. Rewrite only that exact identity; preserve
            // all other caller names and every SettingsProvider permission check.
            if (args != null && args.length > 0 && args[0] instanceof String
                    && method.getParameterTypes().length > 0
                    && method.getParameterTypes()[0] == String.class) {
                String virtualPackage = BActivityThread.getAppPackageName();
                String hostPackage = mAppPkg;
                if (hostPackage == null || hostPackage.trim().isEmpty()) {
                    hostPackage = BlackBoxCore.getHostPkg();
                }
                if (virtualPackage != null && !virtualPackage.trim().isEmpty()
                        && virtualPackage.equals(args[0])
                        && hostPackage != null && !hostPackage.trim().isEmpty()) {
                    args[0] = hostPackage;
                    Slog.i(TAG,
                            "VEYRAVAULT_CONTENT_PROVIDER_CALL_IDENTITY_FALLBACK: active virtual package mapped to host package");
                }
            }
"""
    content_provider = content_provider.replace(
        generic_call_anchor, generic_call_anchor + "\n" + generic_caller_identity, 1
    )
    outputs = {"manager": manager, "installer_service": installer_service, "bpackage": bpackage, "native_utils": native_utils, "copy": copy, "compat": compat, "thread": thread, "facade": facade, "core": core, "hcallback": hcallback, "system_provider": system_provider, "provider_delegate": provider_delegate, "content_provider": content_provider}
    combined = "\n".join(outputs.values())
    for token in (
        "validateSplitPackageDirectory",
        "isSplitPackageAbiSupported",
        "splitSourceDirs",
        "splitPublicSourceDirs",
        "copyPackageNativeLibraries",
        "copyPackagePart",
        "VEYRAVAULT_SPLIT_APK_INSTALL",
        "VEYRAVAULT_SPLIT_PM_READY",
        "awaitInstallService",
        "PACKAGE_MANAGER_SERVICE_UNAVAILABLE",
        "VEYRAVAULT_PROCESS_ABI_NATIVE_EXTRACTION",
        "VEYRAVAULT_SAFE_ACTIVITY_HANDLER_MESSAGE_CODES",
        "getHandlerMessageCode",
        "VEYRAVAULT_SYSTEM_PROVIDER_CALLER_IDENTITY",
        "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_WRAPPED",
        "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_FAILURE",
        "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_PRESERVED",
        "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_READBACK_VERIFIED",
        "VEYRAVAULT_SYSTEM_PROVIDER_CALL_INTERCEPTED",
        "isSystemProviderStub",
        'probeName = "__veyra_provider_probe_"',
        "primeAndWrapSettingsCache",
    ):
        if token not in combined:
            raise RuntimeError("Split APK patch verification failed: " + token)
    if "isPackageAbiSupported(Collections.singletonList(apkFile))" not in method_body(manager, manager_sig):
        raise RuntimeError("Base APK process-ABI validation was accidentally removed")
    if "Build.CPU_ABI" in copy or "Build.CPU_ABI" in method_body(
            native_utils, native_utils_sig):
        raise RuntimeError("Native extraction still selects by device-preferred ABI")
    native_utils_method = method_body(native_utils, native_utils_sig)
    if "BlackBoxCore.is64Bit()" not in native_utils_method:
        raise RuntimeError("NativeUtils does not select ABI from the actual Engine process bitness")
    if 'findAndCopyNativeLib(zipfile, "armeabi", nativeLibDir)' not in native_utils_method:
        raise RuntimeError("The 32-bit-only generic armeabi compatibility fallback is missing")
    if "VEYRAVAULT_PROCESS_BITNESS" not in core:
        raise RuntimeError("Engine process-bitness patch is missing")
    core_file_install_body = method_body(
        core, "public InstallResult installPackageAsUser(File apk, int userId)"
    )
    if ("VEYRAVAULT_SPLIT_CORE_DIRECTORY_GUARD" not in core_file_install_body
            or "if (apk.isDirectory())" not in core_file_install_body
            or core_file_install_body.index("if (apk.isDirectory())")
            > core_file_install_body.index("getPackageArchiveInfo")):
        raise RuntimeError("Split directory still reaches the monolithic PackageManager archive parser")
    if "addAssetPath(splitPath)" not in method_body(compat, compat_sig):
        raise RuntimeError("Split resources are not registered")
    if "_set_primaryCpuAbi(resolveEnginePrimaryAbi())" not in compat:
        raise RuntimeError("Virtual ApplicationInfo process ABI was not updated")
    if "dexPath.append(File.pathSeparator)" not in method_body(thread, thread_sig):
        raise RuntimeError("Split DEX paths are not included")
    if "isPackageAbiSupported" not in manager or "getEnginePrimaryAbi" not in manager:
        raise RuntimeError("Process ABI matching was not applied to split validation")
    for key, content in outputs.items():
        loaded[key].write_text(content, encoding="utf-8", newline="")
    print("[+] Applied split-aware cluster parsing, immutable APK generation, native extraction, resources and DEX loading.")
