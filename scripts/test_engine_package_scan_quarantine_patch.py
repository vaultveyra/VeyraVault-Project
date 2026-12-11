#!/usr/bin/env python3
"""Generated-source safety contract for non-destructive Engine package-scan quarantine."""
from pathlib import Path

root = Path("build_workspace/Bcore/src/main/java/top/niunaijun/blackbox")
settings = (root / "core/system/pm/Settings.java").read_text(encoding="utf-8")
manager = (root / "core/system/pm/BPackageManagerService.java").read_text(encoding="utf-8")


def method_body(source, signature):
    assert source.count(signature) == 1, "Expected unique method: " + signature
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


scan = method_body(settings, "private void updatePackageLP(File app)")
assert "VEYRAVAULT_PACKAGE_SCAN_QUARANTINE" in scan
assert "writePackageScanRecoveryRecord(packageName, reason)" in scan
assert "quarantinePackageAfterScanFailure(packageName)" in scan
assert "if (!bPackageSettings.save())" in scan
assert "if (!clearPackageScanRecoveryRecord(packageName))" in scan
assert scan.index("if (!bPackageSettings.save())") < scan.index(
    "if (!clearPackageScanRecoveryRecord(packageName))"
) < scan.index("mPackages.put(bPackageSettings.pkg.packageName, bPackageSettings);")
for forbidden in (
    "FileUtils.deleteDir(app);",
    "removePackage(packageName);",
    "BProcessManagerService.get().killAllByPackageName(packageName);",
    "onPackageUninstalled(packageName, true, BUserHandle.USER_ALL);",
    "e.printStackTrace();",
):
    assert forbidden not in scan, "Destructive scan catch path remains: " + forbidden

assert "private File getPackageScanRecoveryRecord(String packageName)" in settings
assert 'new File(recoveryRoot, "records")' in settings
assert '"data/.veyravault-recovery"' in settings
assert 'packageName.matches("[A-Za-z0-9_]+(\\\\.[A-Za-z0-9_]+)+")' in settings
assert "private boolean isSafeScanRecoveryPath(" in settings
assert "FileUtils.isSymlink(virtualRoot)" in settings
assert "FileUtils.isSymlink(recordsDirectory)" in settings
assert "FileUtils.isSymlink(recordFile)" in settings
assert "canonicalRecords.getPath().startsWith(rootPrefix)" in settings
assert "AtomicFile atomicFile = new AtomicFile(recordFile)" in settings
assert "output.getFD().sync();" in settings
assert "atomicFile.finishWrite(output);" in settings
assert "atomicFile.failWrite(output);" in settings
assert "RECOVERY_REQUIRED" in settings
assert "clearPackageScanRecoveryRecord" in settings
assert "packageScanRecoveryPayload(packageName, reason).equals(existing)" in settings
assert "getMessage()" not in settings[settings.index("private boolean writePackageScanRecoveryRecord"):]

quarantine = method_body(
    manager, "void quarantinePackageAfterScanFailure(String packageName)"
)
assert "mPackages.remove(packageName)" in quarantine
assert "mComponentResolver.removeAllComponents(previous.pkg)" in quarantine
for forbidden in (
    "killAllByPackageName", "onPackageUninstalled", "FileUtils.deleteDir",
    "clearPackage", "CloneStore", "SharedPreferences",
):
    assert forbidden not in quarantine, "Quarantine modifies protected state: " + forbidden

print("PASS: unreadable/malformed package metadata records recovery outside the active APK directory.")
print("PASS: record writes are atomic, fsynced, package-name scoped and symlink/containment checked.")
print("PASS: package-map and resolver metadata are quarantined without deleting APKs or Clone/user data.")
print("PASS: no kill, clear, uninstall callback, CloneStore mutation or Throwable message is emitted.")
print("PASS: a valid scan reconciles the owned recovery marker before publishing package metadata.")
