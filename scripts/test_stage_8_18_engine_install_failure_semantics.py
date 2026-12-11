#!/usr/bin/env python3
"""Stage 8.18 audit: installed APK generations are non-destructive and persisted fail-closed."""
from pathlib import Path

ROOT = Path("build_workspace")
ENGINE_ROOT = ROOT / "Bcore/src/main/java/top/niunaijun/blackbox"
SETTINGS = ENGINE_ROOT / "core/system/pm/Settings.java"
MANAGER = ENGINE_ROOT / "core/system/pm/BPackageManagerService.java"
PACKAGE_SETTINGS = ENGINE_ROOT / "core/system/pm/BPackageSettings.java"
USER_STATE = ENGINE_ROOT / "core/system/pm/BPackageUserState.java"
CREATE_USER = ENGINE_ROOT / "core/system/pm/installer/CreateUserExecutor.java"
CREATE_PACKAGE = ENGINE_ROOT / "core/system/pm/installer/CreatePackageExecutor.java"
COPY = ENGINE_ROOT / "core/system/pm/installer/CopyExecutor.java"
CORE = ENGINE_ROOT / "BlackBoxCore.java"
INSTALL_RESULT = ENGINE_ROOT / "entity/pm/InstallResult.java"

for path in (SETTINGS, MANAGER, PACKAGE_SETTINGS, USER_STATE, CREATE_USER,
             CREATE_PACKAGE, COPY, CORE, INSTALL_RESULT):
    assert path.is_file(), "Pinned Engine source missing; re-audit required: " + str(path)

settings = SETTINGS.read_text(encoding="utf-8")
manager = MANAGER.read_text(encoding="utf-8")
package_settings = PACKAGE_SETTINGS.read_text(encoding="utf-8")
user_state = USER_STATE.read_text(encoding="utf-8")
create_user = CREATE_USER.read_text(encoding="utf-8")
create_package = CREATE_PACKAGE.read_text(encoding="utf-8")
copy = COPY.read_text(encoding="utf-8")
core = CORE.read_text(encoding="utf-8")
install_result = INSTALL_RESULT.read_text(encoding="utf-8")


def method_body(source, signature):
    assert source.count(signature) == 1, "Method signature changed: " + signature
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[brace + 1:index]
    raise AssertionError("Unclosed method: " + signature)


get_package = method_body(
    settings,
    "BPackageSettings getPackageLPw(String name, PackageParser.Package aPackage, InstallOption installOption)",
)
assert "origSettings.userState = pkgSettings.userState;" in get_package
assert "new HashMap" not in get_package and "cloneUserState" not in get_package
assert "public BPackageUserState(BPackageUserState state)" in user_state
assert "this.installed = state.installed;" in user_state
print("PASS: existing per-user install-state mapping remains compatible.")

save = method_body(package_settings, "public boolean save()")
assert "return true;" in save and "return false;" in save
install = method_body(
    manager,
    "private InstallResult installPackageAsUserLocked(String file, InstallOption option, int userId)",
)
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
assert install.index("mPackages.put(bPackageSettings.pkg.packageName, bPackageSettings);") < install.index("result.success = true;")
assert "public boolean success = true;" in install_result
print("PASS: package settings are saved successfully before candidate package publication; failed saves roll back the new code generation.")

scanner = method_body(settings, "private void updatePackageLP(File app)")
assert "writePackageScanRecoveryRecord(packageName, reason)" in scanner
assert "quarantinePackageAfterScanFailure(packageName)" in scanner
assert "if (!bPackageSettings.save())" in scanner
assert "if (!clearPackageScanRecoveryRecord(packageName))" in scanner
assert "FileUtils.deleteDir(app);" not in scanner
assert "removePackage(packageName);" not in scanner
assert "onPackageUninstalled(packageName, true, BUserHandle.USER_ALL);" not in scanner
print("PASS: package-scan failures now retain APK/data and write an external recovery marker.")

user_exec = method_body(create_user, "public int exec(BPackageSettings ps, InstallOption option, int userId)")
assert "File dataLibraryDirectory = BEnvironment.getDataLibDir(packageName, userId);" in user_exec
assert "FileUtils.deleteDir(dataLibraryDirectory);" in user_exec
assert "if (dataLibraryDirectory.exists())" in user_exec
assert "VEYRAVAULT_VERIFY_CLONE_DATA_RESET" in user_exec
print("PASS: target user's data-library reset remains guarded and post-verified.")

create_exec = method_body(create_package, "public int exec(BPackageSettings ps, InstallOption option, int userId)")
assert "VEYRAVAULT_ATOMIC_CODE_GENERATION" in create_exec
assert "isSafeAppDirectory(root, appDirectory)" in create_exec
assert 'new File(appDirectory, "code")' in create_exec
assert '".staging-" + generationId' in create_exec
assert '"generation-" + generationId' in create_exec
assert "FileUtils.deleteDir(appDirectory)" not in create_exec
assert "FileUtils.deleteDir(BEnvironment.getAppDir" not in create_exec
print("PASS: CreatePackageExecutor no longer deletes the shared active package directory.")

copy_exec = method_body(copy, "public int exec(BPackageSettings ps, InstallOption option, int userId)")
assert "copyPackageNativeLibraries(packageParts, generationLibraryDirectory)" in copy_exec
assert "copyPackagePart(sourceFile, stagedBaseApk)" in copy_exec
assert "stagingDirectory.renameTo(generationDirectory)" in copy_exec
assert 'new File(generationDirectory, "base.apk")' in copy_exec
assert "splitSourceDirs" in copy_exec
assert "splitPublicSourceDirs" in copy_exec
assert "ps.discardPendingCodeGeneration()" in copy_exec
print("PASS: base and split APKs plus selected native libraries are staged in one private immutable generation.")

core_install = method_body(core, "public InstallResult installPackageAsUser(String packageName, int userId)")
assert "InstallOption.installByStorage()" in core_install
assert "InstallOption.installBySystem()" not in core_install
print("PASS: Clone package-name installs use owned storage-backed APK copies, not mutable host source paths.")

print("Stage 8.18 transactional package-code generation audit: PASS")
print("Split APK source, DEX/resource and native staging: generated-workspace source contract is present; device verification is still required.")
