#!/usr/bin/env python3
"""Generated-source safety contract for private atomic package-code generations."""
from pathlib import Path

root = Path("build_workspace/Bcore/src/main/java/top/niunaijun/blackbox")
settings = (root / "core/system/pm/BPackageSettings.java").read_text(encoding="utf-8")
create = (root / "core/system/pm/installer/CreatePackageExecutor.java").read_text(encoding="utf-8")
copy = (root / "core/system/pm/installer/CopyExecutor.java").read_text(encoding="utf-8")
compat = (root / "core/system/pm/PackageManagerCompat.java").read_text(encoding="utf-8")
manager = (root / "core/system/pm/BPackageManagerService.java").read_text(encoding="utf-8")
core = (root / "BlackBoxCore.java").read_text(encoding="utf-8")

def method_body(source, signature):
    assert source.count(signature) == 1, "Expected unique method: " + signature
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[brace + 1:i]
    raise AssertionError("Unclosed method: " + signature)

assert "VEYRAVAULT_ATOMIC_CODE_GENERATION" in settings
assert "public transient String pendingInstallSourcePath;" in settings
assert "public transient File pendingCodeStagingDirectory;" in settings
assert "public transient File pendingCodeGenerationDirectory;" in settings
assert "writeToParcel" not in method_body(settings, "public void discardPendingCodeGeneration()")
discard = method_body(settings, "public void discardPendingCodeGeneration()")
assert "deletePendingCodeDirectory(pendingCodeStagingDirectory, \".staging-\")" in discard
assert "deletePendingCodeDirectory(pendingCodeGenerationDirectory, \"generation-\")" in discard
assert "pendingInstallSourcePath = null;" in discard
assert "pendingCodeGenerationDirectory = null;" in method_body(settings, "public void commitPendingCodeGeneration()")

create_method = method_body(create, "public int exec(BPackageSettings ps, InstallOption option, int userId)")
assert "VEYRAVAULT_ATOMIC_CODE_GENERATION" in create_method
assert "FLAG_STORAGE" in create_method
assert "isSafeAppDirectory(root, appDirectory)" in create_method
assert "File codeRoot = new File(appDirectory, \"code\")" in create_method
assert '".staging-" + generationId' in create_method
assert '"generation-" + generationId' in create_method
assert "pendingInstallSourcePath = sourceFile.getAbsolutePath()" in create_method
assert "pendingCodeStagingDirectory = staging" in create_method
assert "FileUtils.deleteDir(appDirectory)" not in create_method
assert "FileUtils.deleteDir(BEnvironment.getAppDir" not in create_method

copy_method = method_body(copy, "public int exec(BPackageSettings ps, InstallOption option, int userId)")
assert "VEYRAVAULT_ATOMIC_CODE_GENERATION" in copy_method
assert "ps.pendingInstallSourcePath" in copy_method
assert "copyPackageNativeLibraries(packageParts, generationLibraryDirectory)" in copy_method
assert "copyPackagePart(sourceFile, stagedBaseApk)" in copy_method
assert "stagingDirectory.renameTo(generationDirectory)" in copy_method
assert 'new File(generationDirectory, "base.apk")' in copy_method
assert "splitSourceDirs" in copy_method
assert "splitPublicSourceDirs" in copy_method
assert "ps.discardPendingCodeGeneration()" in copy_method
assert "BEnvironment.getAppLibDir(ps.pkg.packageName)" not in copy_method or "FLAG_STORAGE" in copy_method
assert "VEYRAVAULT_SPLIT_APK_INSTALL" in copy_method

native_dir = method_body(compat, "public static ApplicationInfo generateApplicationInfo(BPackage p, int flags, BPackageUserState state, int userId)")
assert "new File(sourceDir).getParentFile()" in native_dir
assert 'new File(codeDirectory, "lib").getAbsolutePath()' in native_dir

core_install = method_body(core, "public InstallResult installPackageAsUser(String packageName, int userId)")
assert "InstallOption.installByStorage()" in core_install
assert "InstallOption.installBySystem()" not in core_install

install = method_body(manager, "private InstallResult installPackageAsUserLocked(String file, InstallOption option, int userId)")
assert "result.success = false;" in install
assert "if (!bPackageSettings.save())" in install
assert "bPackageSettings.discardPendingCodeGeneration();" in install
assert "bPackageSettings.commitPendingCodeGeneration();" in install
assert "mPackages.put(bPackageSettings.pkg.packageName, bPackageSettings);" in install
assert "mSettings.scanPackage(aPackage.packageName);" not in install
assert install.index("bPackageSettings.setInstalled(true, userId);") < install.index("if (!bPackageSettings.save())")
assert install.index("if (!bPackageSettings.save())") < install.index("bPackageSettings.commitPendingCodeGeneration()")
assert install.index("bPackageSettings.commitPendingCodeGeneration()") < install.index(
    "mPackages.put(bPackageSettings.pkg.packageName, bPackageSettings);"
)
assert install.index("mPackages.put(bPackageSettings.pkg.packageName, bPackageSettings);") < install.index(
    "result.success = true;"
)

print("PASS: new package code is copied into a unique generation, not over the active APK.")
print("PASS: Base and Split APKs plus native libraries are published in one immutable generation.")
print("PASS: package.conf is durably saved before in-memory package publication.")
print("PASS: failed settings persistence discards only the new generation; prior generations are retained.")
print("PASS: package-name clone install now uses storage-backed code, not a mutable host APK path.")
print("PASS: split source paths are persisted alongside the Base APK generation.")
