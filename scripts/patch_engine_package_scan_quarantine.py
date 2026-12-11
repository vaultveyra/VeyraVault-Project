#!/usr/bin/env python3
"""Wire non-destructive package-scan quarantine into the exact pinned Engine workspace."""
from pathlib import Path

FILES = {
    "settings": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/Settings.java",
    "manager": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageManagerService.java",
}
MARKER = "VEYRAVAULT_PACKAGE_SCAN_QUARANTINE"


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


def _add_import(source: str, statement: str) -> str:
    if statement in source:
        return source
    package_end = source.find(";")
    if package_end < 0:
        raise RuntimeError("Java package declaration is missing while adding " + statement)
    return source[:package_end + 1] + "\n\n" + statement + source[package_end + 1:]


def _method_body(source: str, signature: str) -> str:
    start, end, opening, closing = _method_span(source, signature)
    return source[opening + 1:closing]


def apply(workspace: str) -> None:
    root = Path(workspace)
    loaded = {}
    source = {}
    for key, relative in FILES.items():
        path = root / relative
        if not path.is_file():
            raise RuntimeError("Pinned Engine source is missing: " + relative)
        loaded[key] = path
        source[key] = path.read_text(encoding="utf-8")

    if all(MARKER in source[key] for key in ("settings", "manager")):
        required = (
            "writePackageScanRecoveryRecord",
            "clearPackageScanRecoveryRecord",
            "quarantinePackageAfterScanFailure",
            "AtomicFile",
            "RECOVERY_REQUIRED",
            "isSafeScanRecoveryPath",
        )
        aggregate = "\n".join(source.values())
        if any(token not in aggregate for token in required):
            raise RuntimeError("Partially applied package-scan quarantine patch")
        return

    settings = _add_import(source["settings"], "import java.io.IOException;")
    update_signature = "private void updatePackageLP(File app)"
    start, end, opening, closing = _method_span(
        settings, update_signature
    )
    update = settings[start:end]

    if "VEYRAVAULT_ATOMIC_CODE_GENERATION" in update:
        # The installed-code persistence guard and scan quarantine are independent.
        pass

    old_save_publish = """            bPackageSettings.save();
            mPackages.put(bPackageSettings.pkg.packageName, bPackageSettings);
            Slog.d(TAG, "loaded Package: " + packageName);"""
    new_save_publish = """            if (!bPackageSettings.save()) {
                throw new IOException("Package settings persistence failed");
            }
            if (!clearPackageScanRecoveryRecord(packageName)) {
                throw new IOException("Package scan recovery record could not be reconciled");
            }
            mPackages.put(bPackageSettings.pkg.packageName, bPackageSettings);
            Slog.d(TAG, "loaded Package: " + packageName);"""
    if update.count(old_save_publish) != 1:
        raise RuntimeError("Settings package-scan publication anchor changed")
    update = update.replace(old_save_publish, new_save_publish, 1)

    old_catch = """        } catch (Throwable e) {
            e.printStackTrace();
            
            FileUtils.deleteDir(app);
            removePackage(packageName);
            BProcessManagerService.get().killAllByPackageName(packageName);
            BPackageManagerService.get().onPackageUninstalled(packageName, true, BUserHandle.USER_ALL);
            Slog.d(TAG, "bad Package: " + packageName);
        } finally {"""
    new_catch = """        } catch (Throwable failure) {
            // VEYRAVAULT_PACKAGE_SCAN_QUARANTINE
            String reason = failure instanceof IOException
                    ? "METADATA_UNREADABLE" : "PACKAGE_SCAN_FAILED";
            boolean recoveryRecordWritten = writePackageScanRecoveryRecord(packageName, reason);
            BPackageManagerService.get().quarantinePackageAfterScanFailure(packageName);
            // Do not emit exception messages, uninstall notifications, or mutate package/user data.
            Slog.w(TAG, "Package scan quarantined; files and user data preserved"
                    + " package=" + packageName
                    + " reason=" + reason
                    + " recordWritten=" + recoveryRecordWritten
                    + " failureType=" + failure.getClass().getSimpleName());
        } finally {"""
    if update.count(old_catch) != 1:
        raise RuntimeError("Settings destructive package-scan catch anchor changed")
    update = update.replace(old_catch, new_catch, 1)

    helpers = r'''
    // VEYRAVAULT_PACKAGE_SCAN_QUARANTINE: durable marker stored outside data/app.
    private File getPackageScanRecoveryRecord(String packageName) {
        if (packageName == null
                || !packageName.matches("[A-Za-z0-9_]+(\\.[A-Za-z0-9_]+)+")) {
            return null;
        }
        File recoveryRoot = new File(BEnvironment.getVirtualRoot(),
                "data/.veyravault-recovery");
        File recordsDirectory = new File(recoveryRoot, "records");
        return new File(recordsDirectory, packageName + ".json");
    }

    private boolean isSafeScanRecoveryPath(
            File virtualRoot, File recordsDirectory, File recordFile) {
        if (virtualRoot == null || recordsDirectory == null || recordFile == null) return false;
        try {
            if (FileUtils.isSymlink(virtualRoot)
                    || FileUtils.isSymlink(recordsDirectory)
                    || FileUtils.isSymlink(recordFile)) {
                return false;
            }
            File canonicalRoot = virtualRoot.getCanonicalFile();
            File canonicalRecords = recordsDirectory.getCanonicalFile();
            if (!canonicalRoot.isDirectory() || !canonicalRoot.canRead()) return false;
            String rootPrefix = canonicalRoot.getPath() + File.separator;
            if (!canonicalRecords.getPath().startsWith(rootPrefix)) return false;
            if (!canonicalRecords.equals(recordFile.getCanonicalFile().getParentFile())) {
                return false;
            }

            File ancestor = recordsDirectory;
            while (ancestor != null) {
                if (FileUtils.isSymlink(ancestor)) return false;
                File canonicalAncestor = ancestor.getCanonicalFile();
                if (canonicalAncestor.equals(canonicalRoot)) return true;
                ancestor = ancestor.getParentFile();
            }
        } catch (Exception ignored) {
            return false;
        }
        return false;
    }

    private String packageScanRecoveryPayload(String packageName, String reason) {
        return "{\"schemaVersion\":1,\"packageName\":\"" + packageName
                + "\",\"status\":\"RECOVERY_REQUIRED\",\"reason\":\"" + reason
                + "\",\"phase\":\"PACKAGE_SCAN\"}";
    }

    private boolean writePackageScanRecoveryRecord(String packageName, String reason) {
        if (!"METADATA_UNREADABLE".equals(reason)
                && !"METADATA_MALFORMED".equals(reason)
                && !"METADATA_SCHEMA_INVALID".equals(reason)
                && !"PACKAGE_SCAN_FAILED".equals(reason)) {
            return false;
        }
        File virtualRoot = BEnvironment.getVirtualRoot();
        File recordFile = getPackageScanRecoveryRecord(packageName);
        if (recordFile == null) return false;
        File recordsDirectory = recordFile.getParentFile();

        try {
            if (!isSafeScanRecoveryPath(virtualRoot, recordsDirectory, recordFile)) return false;
            if (!recordsDirectory.isDirectory()
                    && !recordsDirectory.mkdirs()
                    && !recordsDirectory.isDirectory()) {
                return false;
            }
            if (!isSafeScanRecoveryPath(virtualRoot, recordsDirectory, recordFile)) return false;

            AtomicFile atomicFile = new AtomicFile(recordFile);
            FileOutputStream output = null;
            try {
                output = atomicFile.startWrite();
                output.write(packageScanRecoveryPayload(packageName, reason).getBytes("UTF-8"));
                output.flush();
                output.getFD().sync();
                atomicFile.finishWrite(output);
                output = null;
                return true;
            } catch (Exception failure) {
                atomicFile.failWrite(output);
                return false;
            } finally {
                FileUtils.closeQuietly(output);
            }
        } catch (Exception ignored) {
            return false;
        }
    }

    private boolean clearPackageScanRecoveryRecord(String packageName) {
        File virtualRoot = BEnvironment.getVirtualRoot();
        File recordFile = getPackageScanRecoveryRecord(packageName);
        if (recordFile == null) return false;
        File recordsDirectory = recordFile.getParentFile();
        try {
            if (!isSafeScanRecoveryPath(virtualRoot, recordsDirectory, recordFile)) return false;
            if (!recordFile.exists()) return true;
            if (!recordFile.isFile() || FileUtils.isSymlink(recordFile)) return false;

            String existing = new String(FileUtils.toByteArray(recordFile), "UTF-8");
            boolean ownedRecord = false;
            for (String reason : new String[] {
                    "METADATA_UNREADABLE", "METADATA_MALFORMED",
                    "METADATA_SCHEMA_INVALID", "PACKAGE_SCAN_FAILED"
            }) {
                if (packageScanRecoveryPayload(packageName, reason).equals(existing)) {
                    ownedRecord = true;
                    break;
                }
            }
            if (!ownedRecord) return false;
            return recordFile.delete() && !recordFile.exists();
        } catch (Exception ignored) {
            return false;
        }
    }

'''
    if update.count("private void updatePackageLP(File app)") != 1:
        raise RuntimeError("Settings updatePackageLP method became ambiguous")
    settings = settings[:start] + update + settings[end:]
    insertion_anchor = "    private BPackageSettings reInstallBySystem("
    if settings.count(insertion_anchor) != 1:
        raise RuntimeError("Settings recovery-helper insertion anchor changed")
    settings = settings.replace(insertion_anchor, helpers + insertion_anchor, 1)

    manager = source["manager"]
    manager_marker = "    void quarantinePackageAfterScanFailure(String packageName) {"
    manager_method = r'''
    // VEYRAVAULT_PACKAGE_SCAN_QUARANTINE
    void quarantinePackageAfterScanFailure(String packageName) {
        if (packageName == null || packageName.trim().isEmpty()) return;
        synchronized (mPackages) {
            BPackageSettings previous = mPackages.remove(packageName);
            if (previous != null && previous.pkg != null) {
                mComponentResolver.removeAllComponents(previous.pkg);
            }
        }
        // Existing processes and all package/user data are left untouched.
    }

'''
    if manager.count(manager_marker) > 0:
        raise RuntimeError("Package scan quarantine manager method already exists without full marker")
    insertion_anchor = "    void onPackageUninstalled(String packageName, boolean isRemove, int userId) {"
    if manager.count(insertion_anchor) != 1:
        raise RuntimeError("Package Manager quarantine insertion anchor changed")
    manager = manager.replace(insertion_anchor, manager_method + insertion_anchor, 1)

    # All transformations are checked before either workspace file is written.
    method_start, method_end, _, _ = _method_span(
        settings, update_signature
    )
    transformed_update = settings[method_start:method_end]
    required_settings = (
        "VEYRAVAULT_PACKAGE_SCAN_QUARANTINE",
        "writePackageScanRecoveryRecord(packageName, reason)",
        "clearPackageScanRecoveryRecord(packageName)",
        "AtomicFile atomicFile = new AtomicFile(recordFile)",
        "atomicFile.finishWrite(output)",
        "atomicFile.failWrite(output)",
        "isSafeScanRecoveryPath",
        "quarantinePackageAfterScanFailure(packageName)",
    )
    for token in required_settings:
        if token not in settings:
            raise RuntimeError("Generated package-scan quarantine source missing: " + token)
    for forbidden in (
        "FileUtils.deleteDir(app);",
        "removePackage(packageName);",
        "BProcessManagerService.get().killAllByPackageName(packageName);",
        "onPackageUninstalled(packageName, true, BUserHandle.USER_ALL);",
        "e.printStackTrace();",
    ):
        if forbidden in transformed_update:
            raise RuntimeError("Generated scan catch still contains destructive action: " + forbidden)

    quarantine_start, quarantine_end, _, _ = _method_span(
        manager, "void quarantinePackageAfterScanFailure(String packageName)"
    )
    quarantine_body = manager[quarantine_start:quarantine_end]
    if "mPackages.remove(packageName)" not in quarantine_body:
        raise RuntimeError("Package scan quarantine does not remove stale package-map metadata")
    if "mComponentResolver.removeAllComponents(previous.pkg)" not in quarantine_body:
        raise RuntimeError("Package scan quarantine does not remove stale resolver components")
    for forbidden in (
        "killAllByPackageName",
        "onPackageUninstalled",
        "FileUtils.deleteDir",
        "clearPackage",
    ):
        if forbidden in quarantine_body:
            raise RuntimeError("Package scan quarantine changes user/process state: " + forbidden)

    loaded["settings"].write_text(settings, encoding="utf-8", newline="")
    loaded["manager"].write_text(manager, encoding="utf-8", newline="")
    print("[+] Wired durable, non-destructive package-scan quarantine into the generated Engine workspace.")
