#!/usr/bin/env python3
"""Stage private immutable package-code generations before publishing Engine settings."""
from pathlib import Path
import re

FILES = {
    "settings": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageSettings.java",
    "create": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/CreatePackageExecutor.java",
    "copy": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/CopyExecutor.java",
    "compat": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/PackageManagerCompat.java",
    "manager": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageManagerService.java",
    "core": "Bcore/src/main/java/top/niunaijun/blackbox/BlackBoxCore.java",
}
MARKER = "VEYRAVAULT_ATOMIC_CODE_GENERATION"


def _method_span(source: str, signature: str):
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


def _replace_method_body(source: str, signature: str, body: str) -> str:
    start, end, opening, closing = _method_span(source, signature)
    return source[:opening + 1] + "\n" + body.strip("\n") + "\n    " + source[closing:]


def _add_import(source: str, statement: str) -> str:
    if statement in source:
        return source
    package_end = source.find(";")
    if package_end < 0:
        raise RuntimeError("Java package declaration is missing while adding " + statement)
    return source[:package_end + 1] + "\n\n" + statement + source[package_end + 1:]


def _read(workspace: Path, key: str) -> tuple[Path, str]:
    path = workspace / FILES[key]
    if not path.is_file():
        raise RuntimeError("Pinned Engine source is missing: " + FILES[key])
    return path, path.read_text(encoding="utf-8")


def apply(workspace: str) -> None:
    root = Path(workspace)
    loaded = {key: _read(root, key) for key in FILES}
    source = {key: value[1] for key, value in loaded.items()}

    if all(MARKER in source[key] for key in ("settings", "create", "copy", "manager", "core", "compat")):
        required = (
            "discardPendingCodeGeneration",
            "commitPendingCodeGeneration",
            "pendingInstallSourcePath",
            "pendingCodeStagingDirectory",
            "pendingCodeGenerationDirectory",
            "stagingDirectory.renameTo(generationDirectory)",
            "result.success = true;",
        )
        aggregate = "\n".join(source.values())
        if any(token not in aggregate for token in required):
            raise RuntimeError("Partially applied atomic code-generation patch")
        return

    # BPackageSettings carries only in-memory install transaction handles. They are
    # intentionally excluded from Parcelable serialization and package.conf.
    settings = _add_import(source["settings"], "import java.io.File;")
    fields_anchor = "    static final BPackageUserState DEFAULT_USER_STATE = new BPackageUserState();"
    if settings.count(fields_anchor) != 1:
        raise RuntimeError("BPackageSettings field anchor changed")
    fields = """
    // VEYRAVAULT_ATOMIC_CODE_GENERATION: transaction-only paths; never serialized.
    public transient String pendingInstallSourcePath;
    public transient File pendingCodeStagingDirectory;
    public transient File pendingCodeGenerationDirectory;
"""
    settings = settings.replace(fields_anchor, fields_anchor + "\n" + fields, 1)
    save_anchor = "    public boolean save() {"
    if settings.count(save_anchor) != 1:
        raise RuntimeError("BPackageSettings save method anchor changed")
    methods = """
    /**
     * Deletes only the private staging/generation directories created by this
     * install transaction. The active package path and other generations are never
     * selected by this rollback helper.
     */
    private void deletePendingCodeDirectory(File candidate, String requiredPrefix) {
        if (candidate == null || pkg == null || pkg.packageName == null) return;
        try {
            File codeRoot = new File(BEnvironment.getAppDir(pkg.packageName), "code");
            if (FileUtils.isSymlink(codeRoot) || FileUtils.isSymlink(candidate)) return;
            File canonicalRoot = codeRoot.getCanonicalFile();
            File canonicalCandidate = candidate.getCanonicalFile();
            File parent = canonicalCandidate.getParentFile();
            if (parent == null || !parent.equals(canonicalRoot)) return;
            if (!candidate.getName().startsWith(requiredPrefix)) return;
            FileUtils.deleteDir(candidate);
        } catch (Exception ignored) {
            // Preserve files when path safety cannot be established.
        }
    }

    public void discardPendingCodeGeneration() {
        deletePendingCodeDirectory(pendingCodeStagingDirectory, ".staging-");
        deletePendingCodeDirectory(pendingCodeGenerationDirectory, "generation-");
        pendingInstallSourcePath = null;
        pendingCodeStagingDirectory = null;
        pendingCodeGenerationDirectory = null;
    }

    public void commitPendingCodeGeneration() {
        pendingInstallSourcePath = null;
        pendingCodeStagingDirectory = null;
        pendingCodeGenerationDirectory = null;
    }

"""
    settings = settings.replace(save_anchor, methods + save_anchor, 1)

    # Replace the destructive app-directory reset with a unique, private staging area.
    create = _add_import(source["create"], "import java.io.File;")
    create = _add_import(create, "import java.util.UUID;")
    create_signature = "public int exec(BPackageSettings ps, InstallOption option, int userId)"
    create_body = """
        // VEYRAVAULT_ATOMIC_CODE_GENERATION
        // VEYRAVAULT_CHECK_CLONE_APP_CREATION_CLEANUP: retain canonical path guard.
        if (!option.isFlag(InstallOption.FLAG_STORAGE)
                || option.isFlag(InstallOption.FLAG_SYSTEM)) {
            return 0;
        }
        if (ps == null || ps.pkg == null || ps.pkg.packageName == null
                || ps.pkg.baseCodePath == null) {
            return -1;
        }
        File sourceFile = new File(ps.pkg.baseCodePath);
        File root = BEnvironment.getVirtualRoot();
        File appDirectory = BEnvironment.getAppDir(ps.pkg.packageName);
        if (!isSafeAppDirectory(root, appDirectory)
                || sourceFile.isDirectory() || !sourceFile.isFile()
                || !sourceFile.canRead()) {
            return -1;
        }
        try {
            if (!appDirectory.isDirectory() && !appDirectory.mkdirs()
                    && !appDirectory.isDirectory()) {
                return -1;
            }
            if (FileUtils.isSymlink(appDirectory)) return -1;
            File codeRoot = new File(appDirectory, "code");
            if (FileUtils.isSymlink(codeRoot)) return -1;
            if (!codeRoot.isDirectory() && !codeRoot.mkdirs()
                    && !codeRoot.isDirectory()) {
                return -1;
            }
            if (FileUtils.isSymlink(codeRoot)) return -1;
            String generationId = UUID.randomUUID().toString();
            File staging = new File(codeRoot, ".staging-" + generationId);
            File generation = new File(codeRoot, "generation-" + generationId);
            if (generation.exists() || !staging.mkdir()) {
                return -1;
            }
            if (FileUtils.isSymlink(staging)) {
                FileUtils.deleteDir(staging);
                return -1;
            }
            ps.pendingInstallSourcePath = sourceFile.getAbsolutePath();
            ps.pendingCodeStagingDirectory = staging;
            ps.pendingCodeGenerationDirectory = generation;
            return 0;
        } catch (Exception failure) {
            ps.discardPendingCodeGeneration();
            return -1;
        }
"""
    create = _replace_method_body(create, create_signature, create_body)
    if "VEYRAVAULT_CHECK_CLONE_APP_CREATION_CLEANUP" not in create:
        raise RuntimeError("Existing safe package-directory guard was lost")
    if "private static boolean isSafeAppDirectory(" not in create:
        raise RuntimeError("Existing package-directory containment guard was lost")

    # Copy only into the new generation, then atomically publish its directory name.
    copy = source["copy"]
    copy_signature = "public int exec(BPackageSettings ps, InstallOption option, int userId)"
    copy_body = """
        // VEYRAVAULT_ATOMIC_CODE_GENERATION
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

        if (ps == null || ps.pkg == null || ps.pendingInstallSourcePath == null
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

            if (!option.isFlag(InstallOption.FLAG_SYSTEM)) {
                File generationLibraryDirectory = new File(stagingDirectory, "lib");
                if (!generationLibraryDirectory.mkdirs()
                        && !generationLibraryDirectory.isDirectory()) {
                    throw new IOException("Could not create generation native-library directory");
                }
                NativeUtils.copyNativeLib(sourceFile, generationLibraryDirectory);
            }

            File stagedBaseApk = new File(stagingDirectory, "base.apk");
            FileUtils.copyFile(sourceFile, stagedBaseApk);
            if (!stagedBaseApk.isFile() || stagedBaseApk.length() != sourceLength
                    || sourceFile.length() != sourceLength
                    || sourceFile.lastModified() != sourceModified) {
                throw new IOException("Staged base APK did not match its stable source");
            }
            if (!stagedBaseApk.setReadOnly()) {
                throw new IOException("Could not mark staged base APK read-only");
            }
            if (!stagingDirectory.renameTo(generationDirectory)) {
                throw new IOException("Could not atomically publish package-code generation");
            }

            ps.pkg.baseCodePath = new File(generationDirectory, "base.apk").getAbsolutePath();
            ps.pendingCodeStagingDirectory = null;
            ps.pendingInstallSourcePath = null;
            return 0;
        } catch (Exception failure) {
            ps.discardPendingCodeGeneration();
            return -1;
        }
"""
    copy = _replace_method_body(copy, copy_signature, copy_body)

    # Runtime metadata must point to the library directory beside the selected generation.
    compat = _add_import(source["compat"], "import java.io.File;")
    old_native_dir = "            ai.nativeLibraryDir = BEnvironment.getAppLibDir(ai.packageName).getAbsolutePath();"
    new_native_dir = """            // VEYRAVAULT_ATOMIC_CODE_GENERATION
            File codeDirectory = new File(sourceDir).getParentFile();
            ai.nativeLibraryDir = codeDirectory == null
                    ? BEnvironment.getAppLibDir(ai.packageName).getAbsolutePath()
                    : new File(codeDirectory, "lib").getAbsolutePath();"""
    if compat.count(old_native_dir) != 1:
        raise RuntimeError("PackageManagerCompat nativeLibraryDir anchor changed")
    compat = compat.replace(old_native_dir, new_native_dir, 1)

    # Use a private storage generation for package-name installs; do not bind Clones
    # directly to the host PackageManager's mutable installed APK path.
    core = source["core"]
    core_signature = "public InstallResult installPackageAsUser(String packageName, int userId)"
    core_start, core_end, _, _ = _method_span(core, core_signature)
    core_method = core[core_start:core_end]
    old_install_mode = "InstallOption.installBySystem()"
    if core_method.count(old_install_mode) != 1:
        raise RuntimeError("BlackBoxCore package-name install mode anchor changed")
    core_method = core_method.replace(old_install_mode, "InstallOption.installByStorage()", 1)
    old_core_return = "            return getBPackageManager().installPackageAsUser(packageInfo.applicationInfo.sourceDir, InstallOption.installByStorage(), userId);"
    if core_method.count(old_core_return) != 1:
        raise RuntimeError("BlackBoxCore storage-backed package install call anchor changed")
    core_method = core_method.replace(
        old_core_return,
        "            // VEYRAVAULT_ATOMIC_CODE_GENERATION\\n" + old_core_return,
        1,
    )
    core = core[:core_start] + core_method + core[core_end:]

    # Do not publish a candidate package in memory until its package.conf is durably saved.
    manager = source["manager"]
    manager_signature = "private InstallResult installPackageAsUserLocked(String file, InstallOption option, int userId)"
    _, _, _, _ = _method_span(manager, manager_signature)
    manager_start, manager_end, _, _ = _method_span(manager, manager_signature)
    manager_method = manager[manager_start:manager_end]

    old_result = "        InstallResult result = new InstallResult();"
    if manager_method.count(old_result) != 1:
        raise RuntimeError("InstallResult initialization anchor changed")
    manager_method = manager_method.replace(
        old_result,
        "        InstallResult result = new InstallResult();\n        result.success = false;",
        1,
    )
    old_save_block = """            synchronized (mPackages) {
                bPackageSettings.setInstalled(true, userId);
                bPackageSettings.save();
            }
            mComponentResolver.removeAllComponents(bPackageSettings.pkg);
            mComponentResolver.addAllComponents(bPackageSettings.pkg);
            mSettings.scanPackage(aPackage.packageName);
            onPackageInstalled(bPackageSettings.pkg.packageName, userId);
            return result;"""
    new_save_block = """            // VEYRAVAULT_ATOMIC_CODE_GENERATION
            synchronized (mPackages) {
                bPackageSettings.setInstalled(true, userId);
                bPackageSettings.pkg.applicationInfo = PackageManagerCompat.generateApplicationInfo(
                        bPackageSettings.pkg, 0, bPackageSettings.readUserState(userId), userId);
                if (bPackageSettings.pkg.applicationInfo == null) {
                    bPackageSettings.discardPendingCodeGeneration();
                    return result.installError("Could not create virtual ApplicationInfo for installed package.");
                }
                if (!bPackageSettings.save()) {
                    bPackageSettings.discardPendingCodeGeneration();
                    return result.installError("Could not persist installed package settings.");
                }
                bPackageSettings.commitPendingCodeGeneration();
                mPackages.put(bPackageSettings.pkg.packageName, bPackageSettings);
            }
            mComponentResolver.removeAllComponents(bPackageSettings.pkg);
            mComponentResolver.addAllComponents(bPackageSettings.pkg);
            onPackageInstalled(bPackageSettings.pkg.packageName, userId);
            result.success = true;
            return result;"""
    if manager_method.count(old_save_block) != 1:
        raise RuntimeError("Package Manager install publication block changed")
    manager_method = manager_method.replace(old_save_block, new_save_block, 1)
    old_install_failure = """            int i = BPackageInstallerService.get().installPackageAsUser(bPackageSettings, userId);
            if (i < 0) {
                return result.installError("install apk error.");
            }"""
    new_install_failure = """            int i = BPackageInstallerService.get().installPackageAsUser(bPackageSettings, userId);
            if (i < 0) {
                bPackageSettings.discardPendingCodeGeneration();
                return result.installError("install apk error.");
            }"""
    if manager_method.count(old_install_failure) != 1:
        raise RuntimeError("Package Manager installer-result anchor changed")
    manager_method = manager_method.replace(old_install_failure, new_install_failure, 1)

    old_catch = """        } catch (Throwable t) {
            t.printStackTrace();
        } finally {"""
    new_catch = """        } catch (Throwable t) {
            t.printStackTrace();
            result.success = false;
            result.msg = "Engine installation failed: " + t.getClass().getSimpleName();
        } finally {"""
    if manager_method.count(old_catch) != 1:
        raise RuntimeError("Package Manager install catch anchor changed")
    manager_method = manager_method.replace(old_catch, new_catch, 1)
    manager = manager[:manager_start] + manager_method + manager[manager_end:]

    outputs = {
        "settings": settings,
        "create": create,
        "copy": copy,
        "compat": compat,
        "manager": manager,
        "core": core,
    }
    # Verify all generated code before writing any file.
    combined = "\n".join(outputs.values())
    for token in (
        "pendingInstallSourcePath",
        "pendingCodeStagingDirectory",
        "pendingCodeGenerationDirectory",
        "discardPendingCodeGeneration",
        "commitPendingCodeGeneration",
        "VEYRAVAULT_ATOMIC_CODE_GENERATION",
        "stagingDirectory.renameTo(generationDirectory)",
        "InstallOption.installByStorage()",
        "if (!bPackageSettings.save())",
        "mPackages.put(bPackageSettings.pkg.packageName, bPackageSettings);",
    ):
        if token not in combined:
            raise RuntimeError("Atomic code-generation patch verification failed: " + token)
    if "FileUtils.deleteDir(BEnvironment.getAppDir(ps.pkg.packageName))" in create:
        raise RuntimeError("Atomic code-generation patch still deletes active package directory")
    if "mSettings.scanPackage(aPackage.packageName);" in manager_method:
        raise RuntimeError("Install publication still invokes destructive package scan")

    for key, content in outputs.items():
        path, _ = loaded[key]
        path.write_text(content, encoding="utf-8", newline="")
    print("[+] Applied private, rollback-safe package-code generation to the generated Engine workspace.")
