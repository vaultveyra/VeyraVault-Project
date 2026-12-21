#!/usr/bin/env python3
import os, re, sys, glob, shutil, stat, subprocess, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.join(ROOT, "build_workspace")
BUNDLED_ENGINE = os.path.join(ROOT, "engine_source")
OUTPUT_DIR = os.path.join(ROOT, "output_artifacts")

# NDK pinned to a stable release that builds BOTH armeabi-v7a and arm64-v8a for legacy C++ code
NDK_VERSION = "27.0.12077973"
ENGINE_COMMIT = "89b59836c66f173756a4ae258cf379a957649820"
ENGINE_REPOSITORY = "https://github.com/ALEX5402/NewBlackbox.git"
NDK_LICENSE_HASH = "24333f8a63b6825ea9c5514f83c2829b004d1fee"


def run(cmd, cwd=None, check=True):
    print(f"[+] Executing: {cmd}")
    subprocess.run(cmd, shell=True, cwd=cwd, check=check)



def _git_output(repository_path, *arguments):
    try:
        result = subprocess.run(
            ["git", "-C", repository_path, *arguments],
            text=True,
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise RuntimeError("Could not verify the bundled/pinned Engine Git checkout") from error
    return result.stdout.strip()


def verify_engine_source(repository_path):
    """Fail closed unless the Engine source is the exact clean pinned upstream checkout."""
    if os.path.islink(repository_path) or not os.path.isdir(repository_path):
        raise RuntimeError("Engine source path is missing or is a symbolic link")
    git_dir = os.path.join(repository_path, ".git")
    if os.path.islink(git_dir) or not os.path.isdir(git_dir):
        raise RuntimeError("Engine source must be a full Git checkout; unverified source bundles are refused")
    if not os.path.isdir(os.path.join(repository_path, "Bcore")):
        raise RuntimeError("Engine source is missing the expected Bcore module")

    head = _git_output(repository_path, "rev-parse", "HEAD")
    if head != ENGINE_COMMIT:
        raise RuntimeError("Engine source HEAD does not match the required immutable pin")

    remote = _git_output(repository_path, "remote", "get-url", "origin")
    if remote != ENGINE_REPOSITORY:
        raise RuntimeError("Engine source origin does not match the approved upstream repository")

    status = _git_output(repository_path, "status", "--porcelain", "--untracked-files=all")
    if status:
        raise RuntimeError("Engine source working tree is not clean; refusing an unverified build")

    ignored = _git_output(repository_path, "ls-files", "--others", "--ignored", "--exclude-standard")
    if ignored:
        raise RuntimeError("Engine source contains ignored untracked files; refusing an unverified build")

    print(f"[+] Verified Engine source: {ENGINE_REPOSITORY}@{ENGINE_COMMIT}")




def _read_engine_source_file(workspace, relative_path):
    path = os.path.join(workspace, *relative_path.split("/"))
    if not os.path.isfile(path):
        raise RuntimeError("Pinned Engine cleanup source is missing: " + relative_path)
    with open(path, "r", encoding="utf-8") as source_file:
        return path, source_file.read()


def _patch_engine_fragment(source, marker, pattern, replacement, required, label):
    if marker in source:
        if any(item not in source for item in required):
            raise RuntimeError("Partially applied or unexpected Engine hardening in " + label)
        return source
    updated, count = re.subn(pattern, replacement, source, count=1, flags=re.S)
    if count != 1:
        raise RuntimeError("Pinned Engine cleanup source no longer matches the audited layout: " + label)
    missing = [item for item in required if item not in updated]
    if missing:
        raise RuntimeError(
            "Engine cleanup patch verification failed in {}: missing required fragment(s): {}".format(
                label, repr(missing)
            )
        )
    return updated


def _add_engine_file_import(source, label):
    if "import java.io.File;" in source:
        return source
    import_line = "import top.niunaijun.blackbox.utils.FileUtils;"
    if source.count(import_line) != 1:
        raise RuntimeError("Pinned Engine import layout changed: " + label)
    return source.replace(import_line, "import java.io.File;\n" + import_line, 1)


def _extract_unique_java_method(source, signature, label):
    """Return one brace-balanced Java method body anchored by its exact signature."""
    if source.count(signature) != 1:
        raise RuntimeError("Pinned Worker caller method signature missing or duplicated: " + label)
    signature_start = source.index(signature)
    opening = source.find("{", signature_start + len(signature))
    if opening < 0:
        raise RuntimeError("Pinned Worker caller method body is missing: " + label)

    depth = 0
    state = "code"
    escaped = False
    index = opening
    while index < len(source):
        char = source[index]
        next_char = source[index + 1] if index + 1 < len(source) else ""
        if state == "line_comment":
            if char == "\n":
                state = "code"
        elif state == "block_comment":
            if char == "*" and next_char == "/":
                state = "code"
                index += 1
        elif state in ("string", "char"):
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif (state == "string" and char == '"') or (state == "char" and char == "'"):
                state = "code"
        else:
            if char == "/" and next_char == "/":
                state = "line_comment"
                index += 1
            elif char == "/" and next_char == "*":
                state = "block_comment"
                index += 1
            elif char == '"':
                state = "string"
            elif char == "'":
                state = "char"
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return source[opening + 1:index]
        index += 1
    raise RuntimeError("Unbalanced Worker caller method body: " + label)


def _require_worker_source_fragments(body, fragments, label):
    missing = [fragment for fragment in fragments if fragment not in body]
    if missing:
        raise RuntimeError(
            "Pinned Worker stale-record source contract changed in {}: missing {}".format(
                label, repr(missing)
            )
        )



def _extract_java_block_after(source, anchor, label):
    """Extract one brace-balanced Java block immediately following a unique anchor."""
    if source.count(anchor) != 1:
        raise RuntimeError("Pinned package-manager lock source anchor missing or duplicated: " + label)
    anchor_index = source.index(anchor)
    opening = source.find("{", anchor_index + len(anchor))
    if opening < 0:
        raise RuntimeError("Pinned package-manager lock block is missing: " + label)
    depth = 0
    state = "code"
    escaped = False
    index = opening
    while index < len(source):
        char = source[index]
        next_char = source[index + 1] if index + 1 < len(source) else ""
        if state == "line_comment":
            if char == "\n":
                state = "code"
        elif state == "block_comment":
            if char == "*" and next_char == "/":
                state = "code"
                index += 1
        elif state in ("string", "char"):
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif (state == "string" and char == '"') or (state == "char" and char == "'"):
                state = "code"
        else:
            if char == "/" and next_char == "/":
                state = "line_comment"
                index += 1
            elif char == "/" and next_char == "*":
                state = "block_comment"
                index += 1
            elif char == '"':
                state = "string"
            elif char == "'":
                state = "char"
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return source[opening + 1:index]
        index += 1
    raise RuntimeError("Unbalanced package-manager lock block: " + label)


def audit_package_manager_lock_order(workspace):
    """Read-only fail-closed audit of the pinned Package Manager lock-order cycle."""
    relative_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/"
        "BPackageManagerService.java"
    )
    _, source = _read_engine_source_file(workspace, relative_path)

    delete_user = _extract_unique_java_method(
        source,
        "public void deleteUser(int userId) throws RemoteException",
        "BPackageManagerService.deleteUser",
    )
    delete_packages_block = _extract_java_block_after(
        delete_user, "synchronized (mPackages)", "deleteUser.mPackages"
    )
    _require_worker_source_fragments(
        delete_packages_block,
        ("uninstallPackageAsUser(ps.pkg.packageName, userId);",),
        "BPackageManagerService.deleteUser lock nesting",
    )

    uninstall = _extract_unique_java_method(
        source,
        "public void uninstallPackageAsUser(String packageName, int userId) throws RemoteException",
        "BPackageManagerService.uninstallPackageAsUser",
    )
    uninstall_install_block = _extract_java_block_after(
        uninstall, "synchronized (mInstallLock)", "uninstallPackageAsUser.mInstallLock"
    )
    uninstall_packages_block = _extract_java_block_after(
        uninstall_install_block, "synchronized (mPackages)",
        "uninstallPackageAsUser.nested mPackages"
    )
    _require_worker_source_fragments(
        uninstall_packages_block,
        ("BPackageSettings ps = mPackages.get(packageName);",),
        "BPackageManagerService.uninstallPackageAsUser lock nesting",
    )

    install = _extract_unique_java_method(
        source,
        "public InstallResult installPackageAsUser(String file, InstallOption option, int userId)",
        "BPackageManagerService.installPackageAsUser",
    )
    install_lock_block = _extract_java_block_after(
        install, "synchronized (mInstallLock)", "installPackageAsUser.mInstallLock"
    )
    _require_worker_source_fragments(
        install_lock_block,
        ("return installPackageAsUserLocked(file, option, userId);",),
        "BPackageManagerService.installPackageAsUser lock nesting",
    )

    install_locked = _extract_unique_java_method(
        source,
        "private InstallResult installPackageAsUserLocked(String file, InstallOption option, int userId)",
        "BPackageManagerService.installPackageAsUserLocked",
    )
    _extract_java_block_after(
        install_locked, "synchronized (mPackages)",
        "installPackageAsUserLocked.mPackages"
    )

    print("[+] Audited pinned Package Manager lock-order cycle (read-only; no runtime claim).")


def audit_process_manager_pid_list_lock_ownership(workspace):
    """Read-only fail-closed inventory of every pinned Worker PID-list mutation."""
    relative_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/"
        "BProcessManagerService.java"
    )
    _, source = _read_engine_source_file(workspace, relative_path)

    methods = {
        "start": _extract_unique_java_method(
            source,
            "public ProcessRecord startProcessLocked(String packageName, String processName, int userId, int bpid, int callingPid)",
            "BProcessManagerService.startProcessLocked",
        ),
        "death": _extract_unique_java_method(
            source,
            "public void onProcessDie(ProcessRecord record)",
            "BProcessManagerService.onProcessDie",
        ),
        "bulk": _extract_unique_java_method(
            source,
            "public void killAllByPackageName(String packageName)",
            "BProcessManagerService.killAllByPackageName",
        ),
        "package": _extract_unique_java_method(
            source,
            "public void killPackageAsUser(String packageName, int userId)",
            "BProcessManagerService.killPackageAsUser",
        ),
        "find": _extract_unique_java_method(
            source,
            "public ProcessRecord findProcessByPid(int pid)",
            "BProcessManagerService.findProcessByPid",
        ),
        "pid_helper": _extract_unique_java_method(
            source,
            "public int getBUidByPidOrPackageName(int pid, String packageName)",
            "BProcessManagerService.getBUidByPidOrPackageName",
        ),
    }

    start_lock = _extract_java_block_after(
        methods["start"], "synchronized (mProcessLock)",
        "startProcessLocked.mProcessLock"
    )
    _require_worker_source_fragments(
        start_lock,
        ("mPidsSelfLocked.add(app);", "mPidsSelfLocked.remove(app);"),
        "startProcessLocked PID-list mutation",
    )
    if "synchronized (mPidsSelfLocked)" in start_lock:
        raise RuntimeError("Unexpected PID-list monitor added to startProcessLocked; review lock policy")

    death_lock = _extract_java_block_after(
        methods["death"], "synchronized (mProcessLock)",
        "onProcessDie.mProcessLock"
    )
    _require_worker_source_fragments(
        death_lock, ("mPidsSelfLocked.remove(record);",),
        "onProcessDie PID-list mutation"
    )
    if "synchronized (mPidsSelfLocked)" in death_lock:
        raise RuntimeError("Unexpected PID-list monitor added to onProcessDie; review lock policy")

    bulk_process_lock = _extract_java_block_after(
        methods["bulk"], "synchronized (mProcessLock)",
        "killAllByPackageName.mProcessLock"
    )
    bulk_pid_lock = _extract_java_block_after(
        bulk_process_lock, "synchronized (mPidsSelfLocked)",
        "killAllByPackageName.mPidsSelfLocked"
    )
    _require_worker_source_fragments(
        bulk_pid_lock,
        ("mPidsSelfLocked.clear();", "mPidsSelfLocked.addAll(tmp);"),
        "killAllByPackageName PID-list mutation",
    )

    package_lock = _extract_java_block_after(
        methods["package"], "synchronized (mProcessLock)",
        "killPackageAsUser.mProcessLock"
    )
    _require_worker_source_fragments(
        package_lock, ("mPidsSelfLocked.remove(value);",),
        "killPackageAsUser PID-list mutation"
    )
    if "synchronized (mPidsSelfLocked)" in package_lock:
        raise RuntimeError("Unexpected PID-list monitor added to killPackageAsUser; review lock policy")

    find_pid_lock = _extract_java_block_after(
        methods["find"], "synchronized (mPidsSelfLocked)",
        "findProcessByPid.mPidsSelfLocked"
    )
    _require_worker_source_fragments(
        start_lock,
        ("getBUidByPidOrPackageName(callingPid, packageName);",),
        "startProcessLocked indirect PID lookup under mProcessLock",
    )
    _require_worker_source_fragments(
        methods["pid_helper"],
        ("findProcessByPid(pid)",),
        "getBUidByPidOrPackageName indirect PID lookup",
    )
    _require_worker_source_fragments(
        find_pid_lock, ("for (ProcessRecord processRecord : mPidsSelfLocked)",),
        "findProcessByPid PID-list read"
    )

    expected_writes = {
        "add": 1,
        "remove": 3,
        "clear": 1,
        "addAll": 1,
    }
    for operation, expected in expected_writes.items():
        actual = len(re.findall(
            r"mPidsSelfLocked\." + operation + r"\s*\(", source
        ))
        if actual != expected:
            raise RuntimeError(
                "Pinned Worker PID-list write inventory changed: {} expected {}, found {}".format(
                    operation, expected, actual
                )
            )

    print(
        "[+] Audited all pinned Worker PID-list mutation sites and monitor contexts "
        "(source inventory only; no runtime safety claim)."
    )


def audit_process_manager_call_graph(workspace):
    """Read-only fail-closed inventory of every prepared Bcore Java reference to Process Manager APIs."""
    java_root = os.path.join(workspace, "Bcore", "src", "main", "java")
    if not os.path.isdir(java_root):
        raise RuntimeError("Stage 8.53 Java source root is missing: " + java_root)

    sources = {}
    for root, directories, filenames in os.walk(java_root):
        directories.sort()
        for filename in sorted(filenames):
            if not filename.endswith(".java"):
                continue
            absolute = os.path.join(root, filename)
            relative = os.path.relpath(absolute, workspace).replace(os.sep, "/")
            try:
                with open(absolute, "r", encoding="utf-8") as source_file:
                    sources[relative] = source_file.read()
            except (OSError, UnicodeError) as error:
                raise RuntimeError(
                    "Stage 8.53 cannot read Java source {}: {}".format(relative, error)
                )
    if not sources:
        raise RuntimeError("Stage 8.53 found no Java source files below Bcore/src/main/java")

    process_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/"
        "BProcessManagerService.java"
    )
    package_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/"
        "BPackageManagerService.java"
    )
    process_record_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/ProcessRecord.java"
    )
    settings_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/Settings.java"
    )
    activity_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/am/"
        "BActivityManagerService.java"
    )
    activity_stack_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/am/ActivityStack.java"
    )
    job_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/am/"
        "BJobManagerService.java"
    )
    active_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/am/ActiveServices.java"
    )
    notification_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/notification/"
        "BNotificationManagerService.java"
    )
    account_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/accounts/"
        "BAccountManagerService.java"
    )
    system_provider_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/SystemCallProvider.java"
    )
    required_paths = (
        process_path, package_path, process_record_path, settings_path,
        activity_path, activity_stack_path, job_path, active_path, notification_path, account_path,
        system_provider_path,
    )
    for relative in required_paths:
        if relative not in sources:
            raise RuntimeError("Stage 8.53 required pinned Java source is missing: " + relative)

    process_source = sources[process_path]
    for relative, source in sources.items():
        if relative == process_path:
            continue
        if "mProcessMap" in source:
            raise RuntimeError(
                "Unexpected direct mProcessMap owner/access outside BProcessManagerService: "
                + relative
            )
        if "mPidsSelfLocked" in source:
            raise RuntimeError(
                "Unexpected direct mPidsSelfLocked owner/access outside BProcessManagerService: "
                + relative
            )

    map_reference_count = process_source.count("mProcessMap")
    if map_reference_count != 14:
        raise RuntimeError(
            "Prepared Worker mProcessMap reference inventory changed: expected 14, found {}".format(
                map_reference_count
            )
        )
    expected_map_operations = {"get": 5, "put": 1, "remove": 2}
    for operation, expected in expected_map_operations.items():
        actual = len(re.findall(
            r"\bmProcessMap\s*\.\s*" + operation + r"\s*\(", process_source
        ))
        if actual != expected:
            raise RuntimeError(
                "Prepared Worker mProcessMap.{} inventory changed: expected {}, found {}".format(
                    operation, expected, actual
                )
            )

    def method(signature, label):
        return _extract_unique_java_method(process_source, signature, label)

    methods = {
        "start": method(
            "public ProcessRecord startProcessLocked(String packageName, String processName, int userId, int bpid, int callingPid)",
            "BProcessManagerService.startProcessLocked",
        ),
        "restart": method(
            "public void restartAppProcess(String packageName, String processName, int userId)",
            "BProcessManagerService.restartAppProcess",
        ),
        "death": method(
            "public void onProcessDie(ProcessRecord record)",
            "BProcessManagerService.onProcessDie",
        ),
        "helper": method(
            "private void removeProcessRecordFromMapLocked(ProcessRecord record)",
            "BProcessManagerService.removeProcessRecordFromMapLocked",
        ),
        "find_record": method(
            "public ProcessRecord findProcessRecord(String packageName, String processName, int userId)",
            "BProcessManagerService.findProcessRecord",
        ),
        "bulk": method(
            "public void killAllByPackageName(String packageName)",
            "BProcessManagerService.killAllByPackageName",
        ),
        "package": method(
            "public void killPackageAsUser(String packageName, int userId)",
            "BProcessManagerService.killPackageAsUser",
        ),
        "get_package": method(
            "public List<ProcessRecord> getPackageProcessAsUser(String packageName, int userId)",
            "BProcessManagerService.getPackageProcessAsUser",
        ),
        "find_pid": method(
            "public ProcessRecord findProcessByPid(int pid)",
            "BProcessManagerService.findProcessByPid",
        ),
        "pid_helper": method(
            "public int getBUidByPidOrPackageName(int pid, String packageName)",
            "BProcessManagerService.getBUidByPidOrPackageName",
        ),
        "user_helper": method(
            "public int getUserIdByCallingPid(int callingPid)",
            "BProcessManagerService.getUserIdByCallingPid",
        ),
        "using_pid": method(
            "private int getUsingBPidL()",
            "BProcessManagerService.getUsingBPidL",
        ),
        "init": method(
            "private boolean initAppProcessL(ProcessRecord record)",
            "BProcessManagerService.initAppProcessL",
        ),
        "attach": method(
            "private void attachClientL(final ProcessRecord app, final IBinder appThread)",
            "BProcessManagerService.attachClientL",
        ),
        "process_name": method(
            "private static String getProcessName(Context context, int pid)",
            "BProcessManagerService.getProcessName",
        ),
        "get_pid": method(
            "public static int getPid(Context context, String processName)",
            "BProcessManagerService.getPid",
        ),
        "create_proc": method(
            "private static void createProc(ProcessRecord record)",
            "BProcessManagerService.createProc",
        ),
        "remove_proc": method(
            "private static void removeProc(ProcessRecord record)",
            "BProcessManagerService.removeProc",
        ),
        "proc_guard": method(
            "private static boolean isSafeProcDirectory(File root, File directory)",
            "BProcessManagerService.isSafeProcDirectory",
        ),
        "system_ready": method(
            "public void systemReady()",
            "BProcessManagerService.systemReady",
        ),
    }

    start_lock = _extract_java_block_after(
        methods["start"], "synchronized (mProcessLock)",
        "startProcessLocked.mProcessLock",
    )
    _require_worker_source_fragments(
        start_lock,
        (
            "mProcessMap.get(buid);",
            "getUsingBPidL();",
            "getBUidByPidOrPackageName(callingPid, packageName);",
            "initAppProcessL(app)",
            "mPidsSelfLocked.add(app);",
            "mPidsSelfLocked.remove(app);",
            "getPid(BlackBoxCore.getContext(), ProxyManifest.getProcessName(app.bpid))",
        ),
        "startProcessLocked process-lock and indirect PID/map access",
    )
    start_map_lock = _extract_java_block_after(
        start_lock, "synchronized (mProcessMap)",
        "startProcessLocked.mProcessMap",
    )
    _require_worker_source_fragments(
        start_map_lock, ("mProcessMap.put(buid, bProcess);",),
        "startProcessLocked map insertion monitor",
    )
    if "synchronized (mPidsSelfLocked)" in start_lock:
        raise RuntimeError(
            "Unexpected PID-list monitor added to startProcessLocked; re-review lock order"
        )
    for boundary in (
        "ProviderCall.callSafely(", "linkToDeath(", "getActivityThread(",
        "deletePackageNotification(", "removeProc(record)", "record.kill()",
    ):
        if boundary in start_lock:
            raise RuntimeError(
                "Unexpected external/Binder/process boundary moved directly into "
                "startProcessLocked.mProcessLock: " + boundary
            )

    restart_lock = _extract_java_block_after(
        methods["restart"], "synchronized (mProcessLock)",
        "restartAppProcess.mProcessLock",
    )
    _require_worker_source_fragments(
        restart_lock,
        (
            "findProcessByPid(callingPid);",
            "getProcessName(BlackBoxCore.getContext(), callingPid)",
            "startProcessLocked(packageName, processName, userId, bpid, callingPid);",
        ),
        "restartAppProcess indirect mProcessLock -> PID-list/start path",
    )

    death_lock = _extract_java_block_after(
        methods["death"], "synchronized (mProcessLock)",
        "onProcessDie.mProcessLock",
    )
    _require_worker_source_fragments(
        death_lock,
        (
            "record.kill();",
            "removeProcessRecordFromMapLocked(record);",
            "mPidsSelfLocked.remove(record);",
            "removeProc(record);",
        ),
        "onProcessDie process termination/map/PID/filesystem boundary",
    )
    if "mProcessMap.get(record.buid)" in death_lock or "mProcessMap.remove(record.buid)" in death_lock:
        raise RuntimeError("Legacy appId-only onProcessDie map removal remains after composite-key hardening")

    helper_map_lock = _extract_java_block_after(
        methods["helper"], "synchronized (mProcessMap)",
        "removeProcessRecordFromMapLocked.mProcessMap",
    )
    _require_worker_source_fragments(
        methods["helper"],
        (
            "BUserHandle.getUid(record.userId, record.buid)",
            "process.get(record.processName) == record",
            "process.remove(record.processName);",
            "mProcessMap.remove(processMapKey);",
        ),
        "composite virtual-UID and ProcessRecord-identity guarded map removal",
    )
    _require_worker_source_fragments(
        helper_map_lock, ("mProcessMap.get(processMapKey);",),
        "composite-key map monitor",
    )

    bulk_process_lock = _extract_java_block_after(
        methods["bulk"], "synchronized (mProcessLock)",
        "killAllByPackageName.mProcessLock",
    )
    bulk_pid_lock = _extract_java_block_after(
        bulk_process_lock, "synchronized (mPidsSelfLocked)",
        "killAllByPackageName.mPidsSelfLocked",
    )
    _require_worker_source_fragments(
        bulk_pid_lock,
        ("removeProcessRecordFromMapLocked(processRecord);", "processRecord.kill();"),
        "killAllByPackageName composite-key cleanup and process termination under PID-list monitor",
    )
    if "mProcessMap.remove(processRecord.buid)" in bulk_pid_lock:
        raise RuntimeError("Legacy appId-only bulk process-map removal remains after hardening")

    package_lock = _extract_java_block_after(
        methods["package"], "synchronized (mProcessLock)",
        "killPackageAsUser.mProcessLock",
    )
    _require_worker_source_fragments(
        package_lock,
        (
            "mProcessMap.get(buid);", "value.kill();",
            "mPidsSelfLocked.remove(value);", "mProcessMap.remove(buid);",
        ),
        "killPackageAsUser process-lock/map/PID mutation and process termination inventory",
    )
    if "synchronized (mProcessMap)" in package_lock:
        raise RuntimeError(
            "killPackageAsUser map-monitor regime changed; re-review before accepting"
        )

    find_record_map_lock = _extract_java_block_after(
        methods["find_record"], "synchronized (mProcessMap)",
        "findProcessRecord.mProcessMap",
    )
    _require_worker_source_fragments(
        find_record_map_lock, ("mProcessMap.get(buid);",),
        "findProcessRecord map read monitor",
    )
    get_package_map_lock = _extract_java_block_after(
        methods["get_package"], "synchronized (mProcessMap)",
        "getPackageProcessAsUser.mProcessMap",
    )
    _require_worker_source_fragments(
        get_package_map_lock, ("mProcessMap.get(buid);",),
        "getPackageProcessAsUser map read monitor",
    )
    find_pid_lock = _extract_java_block_after(
        methods["find_pid"], "synchronized (mPidsSelfLocked)",
        "findProcessByPid.mPidsSelfLocked",
    )
    _require_worker_source_fragments(
        find_pid_lock, ("for (ProcessRecord processRecord : mPidsSelfLocked)",),
        "findProcessByPid PID-list read monitor",
    )
    _require_worker_source_fragments(
        methods["pid_helper"], ("findProcessByPid(pid)",),
        "getBUidByPidOrPackageName indirect PID lookup",
    )
    _require_worker_source_fragments(
        methods["user_helper"], ("findProcessByPid(callingPid)",),
        "getUserIdByCallingPid indirect PID lookup",
    )
    _require_worker_source_fragments(
        methods["using_pid"], ("manager.getRunningAppProcesses()",),
        "ActivityManager process enumeration reached under startProcessLocked",
    )
    _require_worker_source_fragments(
        methods["init"],
        ("ProviderCall.callSafely(", "appThread.isBinderAlive()", "attachClientL(record, appThread)", "createProc(record);"),
        "ProviderCall/Binder/process-directory startup boundary",
    )
    _require_worker_source_fragments(
        methods["attach"],
        ("appThread.linkToDeath(", "activityThread.getActivityThread()", "app.kill();"),
        "Binder DeathRecipient, process termination and synchronous ActivityThread boundary",
    )
    _require_worker_source_fragments(
        methods["process_name"], ("am.getRunningAppProcesses()",),
        "ActivityManager process lookup reached from restartAppProcess",
    )
    _require_worker_source_fragments(
        methods["get_pid"], ("manager.getRunningAppProcesses()",),
        "ActivityManager process enumeration reached under startProcessLocked",
    )
    _require_worker_source_fragments(
        methods["create_proc"],
        ("BEnvironment.getProcDir(record.bpid)", "FileUtils.writeToFile(record.processName.getBytes(), cmdline);"),
        "virtual proc-directory creation/write reached under startProcessLocked",
    )
    _require_worker_source_fragments(
        methods["proc_guard"],
        (
            "if (root == null || directory == null) return false;",
            "if (FileUtils.isSymlink(root)) return false;",
            "File canonicalRoot = root.getCanonicalFile();",
            "File canonicalDirectory = directory.getCanonicalFile();",
            "if (!canonicalRoot.isDirectory() || !canonicalRoot.canRead()) return false;",
            "String rootPrefix = canonicalRoot.getPath() + File.separator;",
            "if (!canonicalDirectory.getPath().startsWith(rootPrefix)) return false;",
            "if (FileUtils.isSymlink(directory)) return false;",
            "File ancestor = directory.getParentFile();",
            "while (ancestor != null)",
            "File canonicalAncestor = ancestor.getCanonicalFile();",
            "if (FileUtils.isSymlink(ancestor)) return false;",
            "if (canonicalAncestor.equals(canonicalRoot)) return true;",
            "if (canonicalAncestor.exists()",
            "(!canonicalAncestor.isDirectory() || !canonicalAncestor.canRead())",
            "catch (Exception ignored)",
            "return false;",
        ),
        "virtual proc-directory canonical containment and symlink guard",
    )

    create_guard = _extract_java_block_after(
        methods["create_proc"],
        "if (!isSafeProcDirectory(root, cmdline))",
        "createProc.cmdline path guard",
    )
    _require_worker_source_fragments(
        methods["create_proc"],
        (
            "File root = BEnvironment.getVirtualRoot();",
            "File procDirectory = BEnvironment.getProcDir(record.bpid);",
            'File cmdline = new File(procDirectory, "cmdline");',
            "FileUtils.writeToFile(record.processName.getBytes(), cmdline);",
        ),
        "virtual proc-directory creation/write reached under startProcessLocked",
    )
    _require_worker_source_fragments(
        create_guard, ("return;",), "createProc fail-closed path guard"
    )
    if methods["create_proc"].index("if (!isSafeProcDirectory(root, cmdline))") >= methods["create_proc"].index(
        "FileUtils.writeToFile(record.processName.getBytes(), cmdline);"
    ):
        raise RuntimeError("Worker proc cmdline write occurs before its path safety guard")

    remove_guard = _extract_java_block_after(
        methods["remove_proc"],
        "if (!isSafeProcDirectory(root, procDirectory))",
        "removeProc per-process path guard",
    )
    _require_worker_source_fragments(
        methods["remove_proc"],
        (
            "File root = BEnvironment.getVirtualRoot();",
            "File procDirectory = BEnvironment.getProcDir(record.bpid);",
            "FileUtils.deleteDir(procDirectory);",
            "if (procDirectory.exists())",
        ),
        "virtual proc-directory deletion reached under onProcessDie",
    )
    _require_worker_source_fragments(
        remove_guard, ("return;",), "removeProc fail-closed path guard"
    )
    remove_guard_index = methods["remove_proc"].index(
        "if (!isSafeProcDirectory(root, procDirectory))"
    )
    remove_delete_index = methods["remove_proc"].index("FileUtils.deleteDir(procDirectory);")
    remove_residual_index = methods["remove_proc"].index("if (procDirectory.exists())")
    if not remove_guard_index < remove_delete_index < remove_residual_index:
        raise RuntimeError(
            "Worker per-process proc-directory deletion is not guarded before removal and residual check"
        )

    ready_guard = _extract_java_block_after(
        methods["system_ready"],
        "if (!isSafeProcDirectory(root, procDirectory))",
        "systemReady proc-root path guard",
    )
    _require_worker_source_fragments(
        methods["system_ready"],
        (
            "File root = BEnvironment.getVirtualRoot();",
            "File procDirectory = BEnvironment.getProcDir();",
            "FileUtils.deleteDir(procDirectory);",
            "if (procDirectory.exists())",
        ),
        "systemReady stale proc-root cleanup boundary",
    )
    _require_worker_source_fragments(
        ready_guard, ("return;",), "systemReady fail-closed path guard"
    )
    ready_guard_index = methods["system_ready"].index(
        "if (!isSafeProcDirectory(root, procDirectory))"
    )
    ready_delete_index = methods["system_ready"].index("FileUtils.deleteDir(procDirectory);")
    ready_residual_index = methods["system_ready"].index("if (procDirectory.exists())")
    if not ready_guard_index < ready_delete_index < ready_residual_index:
        raise RuntimeError(
            "Worker stale proc-root deletion is not guarded before removal and residual check"
        )

    process_record_kill = _extract_unique_java_method(
        sources[process_record_path], "public void kill()", "ProcessRecord.kill"
    )
    _require_worker_source_fragments(
        process_record_kill, ("Process.killProcess(pid);",),
        "platform process termination reached under Process Manager monitors",
    )
    delete_package_notification = _extract_unique_java_method(
        sources[notification_path],
        "public void deletePackageNotification(String packageName, int userId)",
        "BNotificationManagerService.deletePackageNotification",
    )
    _require_worker_source_fragments(
        delete_package_notification,
        (
            "mRealNotificationManager.deleteNotificationChannelGroup(blackGroupId);",
            "mRealNotificationManager.deleteNotificationChannel(blackChannelId);",
            "getHostTagPrefix(packageName, userId)",
            "mRealNotificationManager.cancel(item.getTag(), item.getId());",
            "removeNotificationRecord(packageName, userId);",
        ),
        "exact package/user notification and record-removal boundary",
    )
    remove_user_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/"
        "RemoveUserExecutor.java"
    )
    if remove_user_path not in sources:
        raise RuntimeError("Stage 8.53 RemoveUserExecutor source is missing")
    remove_user = _extract_unique_java_method(
        sources[remove_user_path],
        "public int exec(BPackageSettings ps, InstallOption option, int userId)",
        "RemoveUserExecutor.exec",
    )
    _require_worker_source_fragments(
        remove_user,
        (
            "isSafeDirectoryPath(dataRoots[i], directory)",
            "FileUtils.deleteDir(directory);",
            "if (directory.exists())",
            "BNotificationManagerService.get().deletePackageNotification(packageName, userId);",
        ),
        "notification cleanup after exact Clone user-data removal",
    )
    if remove_user.index("BNotificationManagerService.get().deletePackageNotification(packageName, userId);") > remove_user.index("return 0;"):
        raise RuntimeError("Clone notification cleanup must complete before RemoveUserExecutor success")

    process_kill_calls = len(re.findall(r"\b(?:app|record|processRecord|value)\.kill\s*\(\s*\)", process_source))
    if process_kill_calls != 4:
        raise RuntimeError(
            "Prepared Worker ProcessRecord.kill call inventory changed: expected 4, found {}".format(
                process_kill_calls
            )
        )

    get_app_id = _extract_unique_java_method(
        sources[package_path],
        "public int getAppId(String packageName)",
        "BPackageManagerService.getAppId",
    )
    _require_worker_source_fragments(
        get_app_id,
        (
            "BPackageSettings bPackageSettings = mPackages.get(packageName);",
            "return bPackageSettings.appId;",
            "return -1;",
        ),
        "BPackageManagerService.getAppId lock-free direct map read",
    )
    if "synchronized (mPackages)" in get_app_id:
        raise RuntimeError(
            "BPackageManagerService.getAppId gained an mPackages monitor; re-review "
            "Process Manager lock order before accepting"
        )

    app_id_call = "BPackageManagerService.get().getAppId("
    if process_source.count(app_id_call) != 7:
        raise RuntimeError(
            "Process Manager getAppId caller inventory changed: expected 7, found {}".format(
                process_source.count(app_id_call)
            )
        )
    app_id_contexts = {
        "startProcessLocked before mProcessLock": (
            methods["start"].split("synchronized (mProcessLock)", 1)[0], 1
        ),
        "startProcessLocked inside mProcessLock": (start_lock, 1),
        "findProcessRecord inside mProcessMap": (find_record_map_lock, 1),
        "killAllByPackageName inside process/PID locks": (bulk_pid_lock, 1),
        "killPackageAsUser inside mProcessLock": (package_lock, 1),
        "getPackageProcessAsUser inside mProcessMap": (get_package_map_lock, 1),
        "getBUidByPidOrPackageName fallback": (methods["pid_helper"], 1),
    }
    for context_label, (context_source, expected_count) in app_id_contexts.items():
        actual_count = context_source.count(app_id_call)
        if actual_count != expected_count:
            raise RuntimeError(
                "Process Manager getAppId lock-context inventory changed at {}: "
                "expected {}, found {}".format(
                    context_label, expected_count, actual_count
                )
            )

    # Exact repository-wide method-token inventory includes each Process Manager declaration.
    # The package-scan quarantine patch removes the former destructive Settings
    # catch-path kill. Keep the upstream inventory exact when that patch is absent.
    settings_kill_all_expected = (
        1 if "VEYRAVAULT_PACKAGE_SCAN_QUARANTINE" in sources.get(settings_path, "") else 2
    )
    expected_references = {
        "killPackageAsUser": {
            process_path: 1, package_path: 4,
        },
        "killAllByPackageName": {
            process_path: 1, package_path: 1, settings_path: settings_kill_all_expected,
        },
        "findProcessByPid": {
            process_path: 4, package_path: 1, activity_path: 4,
            notification_path: 7, account_path: 1,
            "Bcore/src/main/java/top/niunaijun/blackbox/core/system/SystemCallProvider.java": 1,
        },
        "findProcessRecord": {
            process_path: 1, activity_path: 2, job_path: 1, active_path: 2,
        },
        "getPackageProcessAsUser": {
            process_path: 1, activity_path: 1, activity_stack_path: 1,
        },
    }
    for api_name, expected_by_path in expected_references.items():
        actual_by_path = {}
        token = re.compile(r"\b" + re.escape(api_name) + r"\s*\(")
        for relative, source in sources.items():
            count = len(token.findall(source))
            if count:
                actual_by_path[relative] = count
        if actual_by_path != expected_by_path:
            raise RuntimeError(
                "Pinned Process Manager caller inventory changed for {}: expected {}, found {}".format(
                    api_name, expected_by_path, actual_by_path
                )
            )

    def verify_caller(relative, signature, api_name, expected_count=1):
        if relative not in sources:
            raise RuntimeError("Stage 8.53 caller source is missing: " + relative)
        body = _extract_unique_java_method(
            sources[relative], signature, relative + "." + signature.split("(")[0].split()[-1]
        )
        call = "BProcessManagerService.get()." + api_name + "("
        actual = body.count(call)
        if actual != expected_count:
            raise RuntimeError(
                "Stage 8.53 caller method changed: {} expected {} call(s) to {}, found {}".format(
                    relative, expected_count, api_name, actual
                )
            )
        return body

    pm_uninstall_user = verify_caller(
        package_path,
        "public void uninstallPackageAsUser(String packageName, int userId) throws RemoteException",
        "killPackageAsUser",
    )
    pm_uninstall_user_install_lock = _extract_java_block_after(
        pm_uninstall_user, "synchronized (mInstallLock)",
        "BPackageManagerService.uninstallPackageAsUser.mInstallLock",
    )
    pm_uninstall_user_packages_lock = _extract_java_block_after(
        pm_uninstall_user_install_lock, "synchronized (mPackages)",
        "BPackageManagerService.uninstallPackageAsUser.mPackages",
    )
    _require_worker_source_fragments(
        pm_uninstall_user_packages_lock, ("killPackageAsUser(packageName, userId);",),
        "Package Manager install/package lock -> per-user process kill",
    )

    pm_uninstall = verify_caller(
        package_path, "public void uninstallPackage(String packageName)", "killAllByPackageName"
    )
    pm_uninstall_install_lock = _extract_java_block_after(
        pm_uninstall, "synchronized (mInstallLock)",
        "BPackageManagerService.uninstallPackage.mInstallLock",
    )
    pm_uninstall_packages_lock = _extract_java_block_after(
        pm_uninstall_install_lock, "synchronized (mPackages)",
        "BPackageManagerService.uninstallPackage.mPackages",
    )
    _require_worker_source_fragments(
        pm_uninstall_packages_lock, ("killAllByPackageName(packageName);",),
        "Package Manager install/package lock -> bulk process kill",
    )
    verify_caller(
        package_path, "public void clearPackage(String packageName, int userId)",
        "killPackageAsUser",
    )
    verify_caller(
        package_path, "public void stopPackage(String packageName, int userId)",
        "killPackageAsUser",
    )
    pm_install = verify_caller(
        package_path,
        "private InstallResult installPackageAsUserLocked(String file, InstallOption option, int userId)",
        "killPackageAsUser",
    )
    pm_install_entry = _extract_unique_java_method(
        sources[package_path],
        "public InstallResult installPackageAsUser(String file, InstallOption option, int userId)",
        "BPackageManagerService.installPackageAsUser",
    )
    pm_install_lock = _extract_java_block_after(
        pm_install_entry, "synchronized (mInstallLock)",
        "BPackageManagerService.installPackageAsUser.mInstallLock",
    )
    _require_worker_source_fragments(
        pm_install_lock, ("installPackageAsUserLocked(file, option, userId);",),
        "Package Manager install lock -> process kill call path",
    )
    pm_uid = verify_caller(
        package_path,
        "public String[] getPackagesForUid(int uid, int userId) throws RemoteException",
        "findProcessByPid",
    )
    pm_uid_lock = _extract_java_block_after(
        pm_uid, "synchronized (mPackages)", "BPackageManagerService.getPackagesForUid.mPackages"
    )
    _require_worker_source_fragments(
        pm_uid_lock, ("findProcessByPid(getCallingPid())",),
        "Package Manager package monitor -> PID-list lookup edge",
    )

    settings_scan = _extract_unique_java_method(
        sources[settings_path], "public void scanPackage(String packageName)",
        "Settings.scanPackage",
    )
    settings_scan_lock = _extract_java_block_after(
        settings_scan, "synchronized (mPackages)", "Settings.scanPackage.mPackages"
    )
    _require_worker_source_fragments(
        settings_scan_lock, ("updatePackageLP(BEnvironment.getAppDir(packageName));",),
        "Settings package monitor -> updatePackageLP",
    )
    settings_scan_kill_expected = (
        1 if "VEYRAVAULT_PACKAGE_SCAN_QUARANTINE" in sources.get(settings_path, "") else 2
    )
    verify_caller(
        settings_path, "private void updatePackageLP(File app)",
        "killAllByPackageName", settings_scan_kill_expected,
    )

    verify_caller(
        activity_path,
        "public Intent sendBroadcast(Intent intent, String resolvedType, int userId) throws RemoteException",
        "findProcessRecord",
    )
    verify_caller(
        activity_path,
        "public void scheduleBroadcastReceiver(Intent intent, PendingResultData pendingResultData, int userId) throws RemoteException",
        "findProcessRecord",
    )
    for signature in (
        "public void onActivityCreated(int taskId, IBinder token, IBinder activityRecord) throws RemoteException",
        "public void onActivityResumed(IBinder token) throws RemoteException",
        "public void onActivityDestroyed(IBinder token) throws RemoteException",
        "public void onFinishActivity(IBinder token) throws RemoteException",
    ):
        verify_caller(activity_path, signature, "findProcessByPid")
    verify_caller(
        activity_path,
        "public RunningAppProcessInfo getRunningAppProcesses(String callerPackage, int userId) throws RemoteException",
        "getPackageProcessAsUser",
    )
    verify_caller(
        activity_stack_path,
        "private boolean hasLiveVirtualProcess(TaskRecord taskRecord, int userId, String packageName)",
        "getPackageProcessAsUser",
    )
    am_peek = _extract_unique_java_method(
        sources[activity_path],
        "public IBinder peekService(Intent intent, String resolvedType, int userId) throws RemoteException",
        "BActivityManagerService.peekService",
    )
    am_peek_lock = _extract_java_block_after(
        am_peek, "synchronized (userSpace.mActiveServices)",
        "BActivityManagerService.peekService.mActiveServices",
    )
    _require_worker_source_fragments(
        am_peek_lock, ("userSpace.mActiveServices.peekService(intent, resolvedType, userId);",),
        "Activity Manager per-user ActiveServices monitor edge",
    )
    verify_caller(
        job_path,
        "public JobInfo schedule(JobInfo info, int userId) throws RemoteException",
        "findProcessRecord",
    )
    verify_caller(
        active_path,
        "public RunningServiceInfo getRunningServiceInfo(String callerPackage, int userId)",
        "findProcessRecord",
    )
    verify_caller(
        active_path,
        "public IBinder peekService(Intent intent, String resolvedType, int userId)",
        "findProcessRecord",
    )

    notification_callers = (
        ("public NotificationChannel getNotificationChannel(String channelId, int userId) throws RemoteException", "getNotificationChannel"),
        ("public void createNotificationChannel(NotificationChannel notificationChannel, int userId)", "createNotificationChannel"),
        ("public void deleteNotificationChannel(String channelId, int userId)", "deleteNotificationChannel"),
        ("public void createNotificationChannelGroup(NotificationChannelGroup notificationChannelGroup, int userId)", "createNotificationChannelGroup"),
        ("public void deleteNotificationChannelGroup(String groupId, int userId)", "deleteNotificationChannelGroup"),
        ("public void enqueueNotificationWithTag(int id, String tag, Notification notification, int userId)", "enqueueNotificationWithTag"),
        ("public void cancelNotificationWithTag(int id, String tag, int userId) throws RemoteException", "cancelNotificationWithTag"),
    )
    for signature, label in notification_callers:
        verify_caller(notification_path, signature, "findProcessByPid")

    verify_caller(
        account_path, "private String getCallingPackageName()", "findProcessByPid"
    )

    system_provider_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/SystemCallProvider.java"
    )
    worker_auth = verify_caller(
        system_provider_path,
        "private Bundle validateVeyraWorker(Bundle extras)",
        "findProcessByPid",
    )
    if not worker_auth.index("isDefaultHostProcessCaller(context, hostCallerPid)") < worker_auth.index(
        "BProcessManagerService.get().findProcessByPid(workerPid)"
    ):
        raise RuntimeError("SystemCallProvider Worker PID lookup must follow host-main caller authentication")
    for required in (
        "record.pid != workerPid",
        "record.getPackageName()",
        "record.userId",
        "record.processName",
        'response.putInt("processId", workerPid)',
    ):
        if required not in worker_auth:
            raise RuntimeError("SystemCallProvider Worker identity verification is incomplete: " + required)

    print(
        "[+] Audited {} prepared Bcore Java files: exclusive Worker map/PID ownership, "
        "post-transform map operation counts, exact five-API caller inventory, "
        "caller method signatures/monitor contexts and external-boundary paths "
        "(source inventory only; no runtime safety claim).".format(len(sources))
    )


def audit_worker_stale_record_call_sites(workspace):
    """Read-only regression audit of four pinned stale-ProcessRecord call paths."""
    base = "Bcore/src/main/java/top/niunaijun/blackbox/core/system/am/"
    paths = {
        "activity_manager": base + "BActivityManagerService.java",
        "active_services": base + "ActiveServices.java",
        "job_manager": base + "BJobManagerService.java",
    }
    sources = {}
    for key, relative_path in paths.items():
        _, sources[key] = _read_engine_source_file(workspace, relative_path)

    send_broadcast = _extract_unique_java_method(
        sources["activity_manager"],
        "public Intent sendBroadcast(Intent intent, String resolvedType, int userId) throws RemoteException",
        "BActivityManagerService.sendBroadcast",
    )
    _require_worker_source_fragments(
        send_broadcast,
        (
            "findProcessRecord(resolve.activityInfo.packageName, resolve.activityInfo.processName, userId)",
            "if (processRecord == null)",
            "continue;",
            "processRecord.bActivityThread.bindApplication();",
            "catch (RemoteException e)",
            "e.printStackTrace();",
        ),
        "BActivityManagerService.sendBroadcast",
    )

    schedule_receiver = _extract_unique_java_method(
        sources["activity_manager"],
        "public void scheduleBroadcastReceiver(Intent intent, PendingResultData pendingResultData, int userId) throws RemoteException",
        "BActivityManagerService.scheduleBroadcastReceiver",
    )
    _require_worker_source_fragments(
        schedule_receiver,
        (
            "findProcessRecord(resolve.activityInfo.packageName, resolve.activityInfo.processName, userId)",
            "if (processRecord != null)",
            "ReceiverData data = new ReceiverData();",
            "data.intent = intent;",
            "processRecord.bActivityThread.scheduleReceiver(data);",
        ),
        "BActivityManagerService.scheduleBroadcastReceiver",
    )
    if "catch (RemoteException" in schedule_receiver:
        raise RuntimeError(
            "Pinned Worker stale-record source contract changed in "
            "BActivityManagerService.scheduleBroadcastReceiver: exception handling requires review"
        )

    peek_service = _extract_unique_java_method(
        sources["active_services"],
        "public IBinder peekService(Intent intent, String resolvedType, int userId)",
        "ActiveServices.peekService",
    )
    _require_worker_source_fragments(
        peek_service,
        (
            "findProcessRecord(resolveInfo.serviceInfo.packageName, resolveInfo.serviceInfo.processName, userId)",
            "if (processRecord == null)",
            "return null;",
            "processRecord.bActivityThread.peekService(intent);",
            "catch (RemoteException e)",
            "e.printStackTrace();",
        ),
        "ActiveServices.peekService",
    )

    schedule_job = _extract_unique_java_method(
        sources["job_manager"],
        "public JobInfo schedule(JobInfo info, int userId) throws RemoteException",
        "BJobManagerService.schedule",
    )
    _require_worker_source_fragments(
        schedule_job,
        (
            "findProcessRecord(serviceInfo.packageName, serviceInfo.processName, userId)",
            "if (processRecord == null)",
            "startProcessLocked(serviceInfo.packageName, serviceInfo.processName, userId, -1, Binder.getCallingPid())",
            "return scheduleJob(processRecord, info, serviceInfo);",
        ),
        "BJobManagerService.schedule",
    )

    for label, body in (
        ("BActivityManagerService.sendBroadcast", send_broadcast),
        ("BActivityManagerService.scheduleBroadcastReceiver", schedule_receiver),
        ("ActiveServices.peekService", peek_service),
        ("BJobManagerService.schedule", schedule_job),
    ):
        if any(token in body for token in ("isBinderAlive(", "pingBinder(", "linkToDeath(")):
            raise RuntimeError(
                "Pinned Worker stale-record source contract changed in {}: "
                "Binder-liveness handling now exists; re-audit before updating this guard".format(label)
            )

    print("[+] Audited four pinned Worker stale-ProcessRecord caller contracts (read-only).")


def harden_worker_aidl_provider_info_import(workspace):
    """Add the missing framework ProviderInfo import to the pinned Worker AIDL copy."""
    relative_path = "Bcore/src/main/aidl/top/niunaijun/blackbox/core/IBActivityThread.aidl"
    path, source = _read_engine_source_file(workspace, relative_path)
    marker = "VEYRAVAULT_AIDL_PROVIDER_INFO_IMPORT"
    import_line = "import android.content.pm.ProviderInfo;"
    method_signature = "IBinder acquireContentProviderClient(in ProviderInfo providerInfo);"

    if marker in source:
        if source.count(marker) != 1 or source.count(import_line) != 1 or method_signature not in source:
            raise RuntimeError("Partially applied or unexpected Worker AIDL ProviderInfo import patch")
        return

    if source.count(import_line) > 1:
        raise RuntimeError("Duplicate ProviderInfo import found in pinned Worker AIDL")
    if method_signature not in source:
        raise RuntimeError("Pinned Worker AIDL acquireContentProviderClient signature changed")
    anchor = "import android.content.pm.ActivityInfo;\n"
    if source.count(anchor) != 1:
        raise RuntimeError("Pinned Worker AIDL import layout changed; refusing partial patch")
    if import_line in source:
        raise RuntimeError("ProviderInfo import exists without VeyraVault marker; refusing ambiguous source")

    updated = source.replace(
        anchor,
        anchor + "// " + marker + "\n" + import_line + "\n",
        1,
    )
    if updated.count(marker) != 1 or updated.count(import_line) != 1 or method_signature not in updated:
        raise RuntimeError("Worker AIDL ProviderInfo import verification failed")
    with open(path, "w", encoding="utf-8", newline="") as destination:
        destination.write(updated)
    print("[+] Added the missing ProviderInfo import to the prepared Worker AIDL copy.")


def harden_worker_process_map_cleanup(workspace):
    """Use the composite virtual UID consistently when removing Worker process records."""
    relative_path = "Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java"
    path, source = _read_engine_source_file(workspace, relative_path)

    helper_marker = "VEYRAVAULT_PROCESS_MAP_COMPOSITE_KEY_HELPER"
    on_death_marker = "VEYRAVAULT_PROCESS_MAP_COMPOSITE_KEY_ON_DEATH"
    bulk_marker = "VEYRAVAULT_PROCESS_MAP_COMPOSITE_KEY_BULK"
    required = (
        helper_marker,
        on_death_marker,
        bulk_marker,
        "BUserHandle.getUid(record.userId, record.buid)",
        "process.get(record.processName) == record",
        "synchronized (mProcessMap)",
    )
    if helper_marker in source:
        if any(fragment not in source for fragment in required):
            raise RuntimeError("Partially applied or unexpected Worker process-map hardening")
        if "mProcessMap.get(record.buid)" in source or "mProcessMap.remove(processRecord.buid)" in source:
            raise RuntimeError("Legacy appId-only Worker process-map cleanup remains after hardening")
        return

    if source.count("import top.niunaijun.blackbox.core.system.user.BUserHandle;") != 1:
        raise RuntimeError("Pinned Engine BUserHandle import layout changed")
    death_fragment = """            Map<String, ProcessRecord> process = mProcessMap.get(record.buid);
            if (process != null) {
                process.remove(record.processName);
                if (process.isEmpty()) {
                    mProcessMap.remove(record.buid);
                }
            }"""
    bulk_fragment = "                        mProcessMap.remove(processRecord.buid);"
    if source.count(death_fragment) != 1 or source.count(bulk_fragment) != 1:
        raise RuntimeError("Pinned Engine Worker process-map cleanup layout changed; refusing partial patch")
    find_marker = "    public ProcessRecord findProcessRecord("
    if source.count(find_marker) != 1:
        raise RuntimeError("Pinned Engine ProcessRecord insertion point changed")

    helper = """    // VEYRAVAULT_PROCESS_MAP_COMPOSITE_KEY_HELPER
    // ProcessRecord.buid intentionally remains appId; the map key also includes virtual userId.
    // Callers hold mProcessLock. Synchronize the map itself for readers using mProcessMap.
    private void removeProcessRecordFromMapLocked(ProcessRecord record) {
        if (record == null) {
            return;
        }
        int processMapKey = BUserHandle.getUid(record.userId, record.buid);
        synchronized (mProcessMap) {
            Map<String, ProcessRecord> process = mProcessMap.get(processMapKey);
            if (process == null) {
                return;
            }
            if (process.get(record.processName) == record) {
                process.remove(record.processName);
            }
            if (process.isEmpty()) {
                mProcessMap.remove(processMapKey);
            }
        }
    }

"""
    updated = source.replace(death_fragment, "            // " + on_death_marker + "\n            removeProcessRecordFromMapLocked(record);", 1)
    updated = updated.replace(bulk_fragment, "                        // " + bulk_marker + "\n                        removeProcessRecordFromMapLocked(processRecord);", 1)
    updated = updated.replace(find_marker, helper + find_marker, 1)
    if any(fragment not in updated for fragment in required):
        raise RuntimeError("Worker process-map hardening verification failed")
    if "mProcessMap.get(record.buid)" in updated or "mProcessMap.remove(processRecord.buid)" in updated:
        raise RuntimeError("Legacy appId-only Worker process-map cleanup remains")
    with open(path, "w", encoding="utf-8", newline="") as destination:
        destination.write(updated)
    print("[+] Hardened pinned Worker process-map cleanup with composite virtual UID and identity guard.")



def harden_worker_proc_directory_cleanup(workspace):
    """Validate virtual proc paths before deleting per-process or stale proc trees."""
    relative_path = "Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java"
    path, source = _read_engine_source_file(workspace, relative_path)
    marker = "VEYRAVAULT_SAFE_PROC_DIRECTORY_CLEANUP"
    required = (
        marker,
        "isSafeProcDirectory(root, procDirectory)",
        "FileUtils.isSymlink(root)",
        "FileUtils.isSymlink(directory)",
        "FileUtils.isSymlink(ancestor)",
        "canonicalDirectory.getPath().startsWith(rootPrefix)",
        "FileUtils.deleteDir(procDirectory);",
        "VEYRAVAULT_SAFE_PROC_DIRECTORY_CREATE",
        "isSafeProcDirectory(root, cmdline)",
        "FileUtils.writeToFile(record.processName.getBytes(), cmdline);",
    )
    if marker in source:
        if any(fragment not in source for fragment in required):
            raise RuntimeError("Partially applied or unexpected Worker proc-directory cleanup hardening")
        return

    if source.count("import java.io.File;") != 1:
        raise RuntimeError("Pinned Worker File import layout changed")
    remove_fragment = """    private static void removeProc(ProcessRecord record) {
        FileUtils.deleteDir(BEnvironment.getProcDir(record.bpid));
    }"""
    ready_fragment = """    @Override
    public void systemReady() {
        FileUtils.deleteDir(BEnvironment.getProcDir());
    }"""
    if source.count(remove_fragment) != 1 or source.count(ready_fragment) != 1:
        raise RuntimeError("Pinned Worker proc cleanup methods changed; refusing partial patch")

    create_fragment = """    private static void createProc(ProcessRecord record) {
        File cmdline = new File(BEnvironment.getProcDir(record.bpid), "cmdline");
        try {
            FileUtils.writeToFile(record.processName.getBytes(), cmdline);
        } catch (IOException ignored) {
        }
    }"""
    if source.count(create_fragment) != 1:
        raise RuntimeError("Pinned Worker proc creation method changed; refusing partial patch")

    helper = """    // VEYRAVAULT_SAFE_PROC_DIRECTORY_CLEANUP
    // Proc cleanup is confined to the virtual root and rejects redirected path components.
    private static boolean isSafeProcDirectory(File root, File directory) {
        if (root == null || directory == null) return false;
        try {
            if (FileUtils.isSymlink(root)) return false;
            File canonicalRoot = root.getCanonicalFile();
            File canonicalDirectory = directory.getCanonicalFile();
            if (!canonicalRoot.isDirectory() || !canonicalRoot.canRead()) return false;
            String rootPrefix = canonicalRoot.getPath() + File.separator;
            if (!canonicalDirectory.getPath().startsWith(rootPrefix)) return false;
            if (FileUtils.isSymlink(directory)) return false;

            File ancestor = directory.getParentFile();
            while (ancestor != null) {
                File canonicalAncestor = ancestor.getCanonicalFile();
                if (FileUtils.isSymlink(ancestor)) return false;
                if (canonicalAncestor.equals(canonicalRoot)) return true;
                if (canonicalAncestor.exists()
                        && (!canonicalAncestor.isDirectory() || !canonicalAncestor.canRead())) {
                    return false;
                }
                ancestor = ancestor.getParentFile();
            }
        } catch (Exception ignored) {
            return false;
        }
        return false;
    }

    private static void removeProc(ProcessRecord record) {
        File root = BEnvironment.getVirtualRoot();
        File procDirectory = BEnvironment.getProcDir(record.bpid);
        if (!isSafeProcDirectory(root, procDirectory)) {
            return;
        }
        FileUtils.deleteDir(procDirectory);
        if (procDirectory.exists()) {
            return;
        }
    }"""

    guarded_create = """    // VEYRAVAULT_SAFE_PROC_DIRECTORY_CREATE
    private static void createProc(ProcessRecord record) {
        File root = BEnvironment.getVirtualRoot();
        File procDirectory = BEnvironment.getProcDir(record.bpid);
        File cmdline = new File(procDirectory, "cmdline");
        if (!isSafeProcDirectory(root, cmdline)) {
            return;
        }
        try {
            FileUtils.writeToFile(record.processName.getBytes(), cmdline);
        } catch (IOException ignored) {
        }
    }"""

    updated = source.replace(create_fragment, guarded_create, 1)
    updated = updated.replace(remove_fragment, helper, 1)
    updated = updated.replace(
        ready_fragment,
        """    @Override
    public void systemReady() {
        File root = BEnvironment.getVirtualRoot();
        File procDirectory = BEnvironment.getProcDir();
        if (!isSafeProcDirectory(root, procDirectory)) {
            return;
        }
        FileUtils.deleteDir(procDirectory);
        if (procDirectory.exists()) {
            return;
        }
    }""",
        1,
    )
    if any(fragment not in updated for fragment in required):
        raise RuntimeError("Worker proc-directory cleanup verification failed")
    if updated.count("private static boolean isSafeProcDirectory(") != 1:
        raise RuntimeError("Worker proc path helper insertion count is invalid")
    with open(path, "w", encoding="utf-8", newline="") as destination:
        destination.write(updated)
    print("[+] Hardened pinned Worker proc-directory cleanup with canonical containment and symlink rejection.")

def harden_clone_cleanup_semantics(workspace):
    """Fail closed on incomplete Clone cleanup in the verified, ephemeral Engine build workspace."""
    relative = {
        "remove_user": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/RemoveUserExecutor.java",
        "remove_app": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/RemoveAppExecutor.java",
        "create_package": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/CreatePackageExecutor.java",
        "create_user": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/CreateUserExecutor.java",
        "installer": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageInstallerService.java",
        "manager": "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/BPackageManagerService.java",
    }
    paths = {}
    source = {}
    for key, value in relative.items():
        paths[key], source[key] = _read_engine_source_file(workspace, value)

    remove_user = _add_engine_file_import(source["remove_user"], relative["remove_user"])
    remove_user = _patch_engine_fragment(
        remove_user,
        "VEYRAVAULT_CHECK_CLONE_USER_DATA_REMOVAL",
        r"        String packageName = ps\.pkg\.packageName;\n[\s\S]*?        return 0;\n    }",
        """        String packageName = ps.pkg.packageName;
        // VEYRAVAULT_CHECK_CLONE_USER_DATA_REMOVAL
        File[] dataRoots = new File[] {
                BEnvironment.getVirtualRoot(),
                BEnvironment.getVirtualRoot(),
                BEnvironment.getExternalVirtualRoot(),
                BEnvironment.getExternalVirtualRoot()
        };
        File[] dataDirectories = new File[] {
                BEnvironment.getDataDir(packageName, userId),
                BEnvironment.getDeDataDir(packageName, userId),
                BEnvironment.getExternalDataDir(packageName, userId),
                BEnvironment.getExternalObbDir(packageName, userId)
        };
        for (int i = 0; i < dataDirectories.length; i++) {
            File directory = dataDirectories[i];
            if (!isSafeDirectoryPath(dataRoots[i], directory)) {
                return -1;
            }
            FileUtils.deleteDir(directory);
            if (directory.exists()) {
                return -1;
            }
        }
        return 0;
    }

    /**
     * Refuses to recurse through paths outside the virtual root or through symlinked
     * package/user ancestors. Filesystem inspection errors fail closed.
     */
    private static boolean isSafeDirectoryPath(File root, File directory) {
        if (root == null || directory == null) return false;
        try {
            // Reject a redirected root before using its canonical target as the trust boundary.
            if (FileUtils.isSymlink(root)) return false;
            File canonicalRoot = root.getCanonicalFile();
            File canonicalDirectory = directory.getCanonicalFile();
            if (!canonicalRoot.isDirectory() || !canonicalRoot.canRead()) return false;

            String rootPrefix = canonicalRoot.getPath() + File.separator;
            if (!canonicalDirectory.getPath().startsWith(rootPrefix)) return false;
            if (FileUtils.isSymlink(directory)) return false;

            File ancestor = directory.getParentFile();
            while (ancestor != null) {
                File canonicalAncestor = ancestor.getCanonicalFile();
                if (FileUtils.isSymlink(ancestor)) return false;
                if (canonicalAncestor.equals(canonicalRoot)) return true;
                if (canonicalAncestor.exists()
                        && (!canonicalAncestor.isDirectory() || !canonicalAncestor.canRead())) {
                    return false;
                }
                ancestor = ancestor.getParentFile();
            }
        } catch (Exception ignored) {
            return false;
        }
        return false;
    }""",
        ("File[] dataRoots", "File[] dataDirectories",
         "BEnvironment.getExternalObbDir(packageName, userId)",
         "isSafeDirectoryPath(dataRoots[i], directory)",
         "private static boolean isSafeDirectoryPath(",
         "FileUtils.isSymlink(directory)", "FileUtils.isSymlink(ancestor)",
         "canonicalDirectory.getPath().startsWith(rootPrefix)", "return -1;"),
        relative["remove_user"],
    )

    remove_app = _add_engine_file_import(source["remove_app"], relative["remove_app"])
    remove_app = _patch_engine_fragment(
        remove_app,
        "VEYRAVAULT_CHECK_CLONE_APP_REMOVAL",
        r"        FileUtils\.deleteDir\(BEnvironment\.getAppDir\(ps\.pkg\.packageName\)\);\n        return 0;\n    \}",
        """        // VEYRAVAULT_CHECK_CLONE_APP_REMOVAL
        File root = BEnvironment.getVirtualRoot();
        File appDirectory = BEnvironment.getAppDir(ps.pkg.packageName);
        if (!isSafeDirectoryPath(root, appDirectory)) {
            return -1;
        }
        FileUtils.deleteDir(appDirectory);
        if (appDirectory.exists()) {
            return -1;
        }
        return 0;
    }

    /**
     * Refuses to delete an APK directory outside the virtual root or through
     * symlinked package/app ancestors. Filesystem inspection errors fail closed.
     */
    private static boolean isSafeDirectoryPath(File root, File directory) {
        if (root == null || directory == null) return false;
        try {
            if (FileUtils.isSymlink(root)) return false;
            File canonicalRoot = root.getCanonicalFile();
            File canonicalDirectory = directory.getCanonicalFile();
            if (!canonicalRoot.isDirectory() || !canonicalRoot.canRead()) return false;
            String rootPrefix = canonicalRoot.getPath() + File.separator;
            if (!canonicalDirectory.getPath().startsWith(rootPrefix)) return false;
            if (FileUtils.isSymlink(directory)) return false;

            File ancestor = directory.getParentFile();
            while (ancestor != null) {
                File canonicalAncestor = ancestor.getCanonicalFile();
                if (FileUtils.isSymlink(ancestor)) return false;
                if (canonicalAncestor.equals(canonicalRoot)) return true;
                if (canonicalAncestor.exists()
                        && (!canonicalAncestor.isDirectory() || !canonicalAncestor.canRead())) {
                    return false;
                }
                ancestor = ancestor.getParentFile();
            }
        } catch (Exception ignored) {
            return false;
        }
        return false;
    }""",
        ("File root = BEnvironment.getVirtualRoot();",
         "File appDirectory = BEnvironment.getAppDir(ps.pkg.packageName);",
         "isSafeDirectoryPath(root, appDirectory)",
         "FileUtils.deleteDir(appDirectory)",
         "if (appDirectory.exists())",
         "private static boolean isSafeDirectoryPath(",
         "FileUtils.isSymlink(root)", "FileUtils.isSymlink(directory)",
         "FileUtils.isSymlink(ancestor)",
         "canonicalDirectory.getPath().startsWith(rootPrefix)", "return -1;"),
        relative["remove_app"],
    )

    create_package = _add_engine_file_import(source["create_package"], relative["create_package"])
    create_package = _patch_engine_fragment(
        create_package,
        "VEYRAVAULT_CHECK_CLONE_APP_CREATION_CLEANUP",
        r"        FileUtils\.deleteDir\(BEnvironment\.getAppDir\(ps\.pkg\.packageName\)\);\n[\s\S]*?        return 0;\n    \}\n\}",
        """        // VEYRAVAULT_CHECK_CLONE_APP_CREATION_CLEANUP
        File root = BEnvironment.getVirtualRoot();
        File appDirectory = BEnvironment.getAppDir(ps.pkg.packageName);
        if (!isSafeAppDirectory(root, appDirectory)) {
            return -1;
        }
        FileUtils.deleteDir(appDirectory);
        if (appDirectory.exists()) {
            return -1;
        }

        FileUtils.mkdirs(appDirectory);
        FileUtils.mkdirs(BEnvironment.getAppLibDir(ps.pkg.packageName));
        return 0;
    }

    /**
     * Confines package APK directory cleanup to the canonical virtual root.
     * Symlinked path components and filesystem inspection failures are rejected.
     */
    private static boolean isSafeAppDirectory(File root, File directory) {
        if (root == null || directory == null) return false;
        try {
            if (FileUtils.isSymlink(root)) return false;
            File canonicalRoot = root.getCanonicalFile();
            File canonicalDirectory = directory.getCanonicalFile();
            if (!canonicalRoot.isDirectory() || !canonicalRoot.canRead()) return false;
            String rootPrefix = canonicalRoot.getPath() + File.separator;
            if (!canonicalDirectory.getPath().startsWith(rootPrefix)) return false;
            if (FileUtils.isSymlink(directory)) return false;

            File ancestor = directory.getParentFile();
            while (ancestor != null) {
                File canonicalAncestor = ancestor.getCanonicalFile();
                if (FileUtils.isSymlink(ancestor)) return false;
                if (canonicalAncestor.equals(canonicalRoot)) return true;
                if (canonicalAncestor.exists()
                        && (!canonicalAncestor.isDirectory() || !canonicalAncestor.canRead())) {
                    return false;
                }
                ancestor = ancestor.getParentFile();
            }
        } catch (Exception ignored) {
            return false;
        }
        return false;
    }
}""",
        ("File root = BEnvironment.getVirtualRoot();",
         "File appDirectory = BEnvironment.getAppDir(ps.pkg.packageName);",
         "isSafeAppDirectory(root, appDirectory)",
         "FileUtils.deleteDir(appDirectory)",
         "if (appDirectory.exists())",
         "private static boolean isSafeAppDirectory(",
         "FileUtils.isSymlink(root)", "FileUtils.isSymlink(directory)",
         "FileUtils.isSymlink(ancestor)",
         "canonicalDirectory.getPath().startsWith(rootPrefix)", "return -1;"),
        relative["create_package"],
    )

    create_user = _add_engine_file_import(source["create_user"], relative["create_user"])
    create_user = _patch_engine_fragment(
        create_user,
        "VEYRAVAULT_VERIFY_CLONE_DATA_RESET",
        r"        String packageName = ps\.pkg\.packageName;\n[\s\S]*?        return 0;\n    }",
        """        String packageName = ps.pkg.packageName;
        // VEYRAVAULT_VERIFY_CLONE_DATA_RESET
        File internalRoot = BEnvironment.getVirtualRoot();
        File externalRoot = BEnvironment.getExternalVirtualRoot();
        File dataLibraryDirectory = BEnvironment.getDataLibDir(packageName, userId);
        if (!isSafeDirectoryPath(internalRoot, dataLibraryDirectory)) {
            return -1;
        }
        FileUtils.deleteDir(dataLibraryDirectory);
        if (dataLibraryDirectory.exists()) {
            return -1;
        }

        File[] requiredRoots = new File[] {
                internalRoot,
                internalRoot,
                internalRoot,
                internalRoot,
                internalRoot,
                externalRoot
        };
        File[] requiredDirectories = new File[] {
                BEnvironment.getDataDir(packageName, userId),
                BEnvironment.getDataCacheDir(packageName, userId),
                BEnvironment.getDataFilesDir(packageName, userId),
                BEnvironment.getDataDatabasesDir(packageName, userId),
                BEnvironment.getDeDataDir(packageName, userId),
                BEnvironment.getExternalObbDir(packageName, userId)
        };
        // Validate every target before the first mkdir to avoid following an
        // existing symlink or creating part of the reset tree under a bad root.
        for (int i = 0; i < requiredDirectories.length; i++) {
            if (!isSafeDirectoryPath(requiredRoots[i], requiredDirectories[i])) {
                return -1;
            }
        }
        for (int i = 0; i < requiredDirectories.length; i++) {
            File directory = requiredDirectories[i];
            if (!directory.isDirectory() && !directory.mkdirs() && !directory.isDirectory()) {
                return -1;
            }
        }
        return 0;
    }

    /**
     * Validates reset targets beneath their expected virtual roots. Symlinked roots,
     * final directories, and package/user ancestors are rejected; inspection errors fail closed.
     */
    private static boolean isSafeDirectoryPath(File root, File directory) {
        if (root == null || directory == null) return false;
        try {
            if (FileUtils.isSymlink(root)) return false;
            File canonicalRoot = root.getCanonicalFile();
            File canonicalDirectory = directory.getCanonicalFile();
            if (!canonicalRoot.isDirectory() || !canonicalRoot.canRead()) return false;
            String rootPrefix = canonicalRoot.getPath() + File.separator;
            if (!canonicalDirectory.getPath().startsWith(rootPrefix)) return false;
            if (FileUtils.isSymlink(directory)) return false;

            File ancestor = directory.getParentFile();
            while (ancestor != null) {
                File canonicalAncestor = ancestor.getCanonicalFile();
                if (FileUtils.isSymlink(ancestor)) return false;
                if (canonicalAncestor.equals(canonicalRoot)) return true;
                if (canonicalAncestor.exists()
                        && (!canonicalAncestor.isDirectory() || !canonicalAncestor.canRead())) {
                    return false;
                }
                ancestor = ancestor.getParentFile();
            }
        } catch (Exception ignored) {
            return false;
        }
        return false;
    }""",
        ("File dataLibraryDirectory", "isSafeDirectoryPath(internalRoot, dataLibraryDirectory)",
         "File[] requiredRoots", "File[] requiredDirectories",
         "BEnvironment.getExternalObbDir(packageName, userId)",
         "isSafeDirectoryPath(requiredRoots[i], requiredDirectories[i])",
         "FileUtils.isSymlink(root)", "FileUtils.isSymlink(directory)",
         "FileUtils.isSymlink(ancestor)", "directory.mkdirs()", "return -1;"),
        relative["create_user"],
    )

    installer = _patch_engine_fragment(
        source["installer"],
        "VEYRAVAULT_REMOVE_USER_DATA_BEFORE_APP_BINARY",
        r"        if \(removeApp\) \{\n\s*executors\.add\(new RemoveAppExecutor\(\)\);\n\s*\}\n\s*executors\.add\(new RemoveUserExecutor\(\)\);",
        """        // VEYRAVAULT_REMOVE_USER_DATA_BEFORE_APP_BINARY
        executors.add(new RemoveUserExecutor());
        if (removeApp) {
            executors.add(new RemoveAppExecutor());
        }""",
        ("executors.add(new RemoveUserExecutor());",
         "executors.add(new RemoveAppExecutor());"),
        relative["installer"],
    )

    manager = _patch_engine_fragment(
        source["manager"],
        "VEYRAVAULT_KEEP_CLONE_INSTALLED_ON_UNINSTALL_CLEANUP_FAILURE",
        r"                int i = BPackageInstallerService\.get\(\)\.uninstallPackageAsUser\(ps, removeApp, userId\);\n                if \(i < 0\) \{\s*\}",
        """                // VEYRAVAULT_KEEP_CLONE_INSTALLED_ON_UNINSTALL_CLEANUP_FAILURE
                int cleanupResult = BPackageInstallerService.get().uninstallPackageAsUser(ps, removeApp, userId);
                if (cleanupResult != 0) {
                    return;
                }""",
        ("cleanupResult != 0", "return;"),
        relative["manager"],
    )
    manager = _patch_engine_fragment(
        manager,
        "VEYRAVAULT_KEEP_ALL_CLONE_METADATA_ON_BULK_CLEANUP_FAILURE",
        r"                        int i = BPackageInstallerService\.get\(\)\.uninstallPackageAsUser\(ps, true, userId\);\n                        if \(i < 0\) \{\n                            continue;\n                        \}",
        """                        // VEYRAVAULT_KEEP_ALL_CLONE_METADATA_ON_BULK_CLEANUP_FAILURE
                        int cleanupResult = BPackageInstallerService.get().uninstallPackageAsUser(ps, true, userId);
                        if (cleanupResult != 0) {
                            return;
                        }""",
        ("cleanupResult != 0", "return;"),
        relative["manager"],
    )
    manager = _patch_engine_fragment(
        manager,
        "VEYRAVAULT_PROPAGATE_CLONE_CLEAR_DATA_FAILURE",
        r"        int i = BPackageInstallerService\.get\(\)\.clearPackage\(ps, userId\);",
        """        // VEYRAVAULT_PROPAGATE_CLONE_CLEAR_DATA_FAILURE
        int cleanupResult = BPackageInstallerService.get().clearPackage(ps, userId);
        if (cleanupResult != 0) {
            throw new IllegalStateException(
                    "VeyraVault Clone data reset failed; partial cleanup may have occurred. result="
                            + cleanupResult);
        }""",
        ("cleanupResult != 0", "throw new IllegalStateException("),
        relative["manager"],
    )

    # All source fragments are verified before any file is written.
    transformed = {
        "remove_user": remove_user,
        "remove_app": remove_app,
        "create_package": create_package,
        "create_user": create_user,
        "installer": installer,
        "manager": manager,
    }
    for key, content in transformed.items():
        with open(paths[key], "w", encoding="utf-8") as output_file:
            output_file.write(content)

    print("[+] Pinned Engine Clone cleanup fails closed on residual directories and failed reset-directory recreation.")




def harden_account_manager_token_user_scope(workspace):
    """Derive BUserAccounts.userId from its authoritative map key before TokenCache use."""
    relative_path = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/accounts/"
        "BAccountManagerService.java"
    )
    path, source = _read_engine_source_file(workspace, relative_path)

    source = _patch_engine_fragment(
        source,
        "VEYRAVAULT_RESTORE_ACCOUNT_USER_ID_FROM_MAP_KEY",
        r"                for \(Integer key : accountsMap\.keySet\(\)\) \{\n"
        r"                    mUserAccountsMap\.put\(key, accountsMap\.get\(key\)\);\n"
        r"                \}",
        """                for (Integer key : accountsMap.keySet()) {
                    BUserAccounts userAccounts = accountsMap.get(key);
                    if (key != null && userAccounts != null) {
                        // VEYRAVAULT_RESTORE_ACCOUNT_USER_ID_FROM_MAP_KEY
                        // The persisted Map key is authoritative. Older records may carry
                        // the BUserAccounts default userId (0) inside the Parcelable value.
                        userAccounts.userId = key.intValue();
                    }
                    mUserAccountsMap.put(key, userAccounts);
                }""",
        ("VEYRAVAULT_RESTORE_ACCOUNT_USER_ID_FROM_MAP_KEY",
         "userAccounts.userId = key.intValue();"),
        relative_path,
    )

    source = _patch_engine_fragment(
        source,
        "VEYRAVAULT_USE_REQUESTED_USER_ID_FOR_TOKEN_CACHE",
        r"    public BUserAccounts getUserAccounts\(int userId\) \{\n"
        r"        synchronized \(mUserAccountsMap\) \{\n"
        r"            BUserAccounts bUserAccounts = mUserAccountsMap\.get\(userId\);\n"
        r"            if \(bUserAccounts == null\) \{\n"
        r"                bUserAccounts = new BUserAccounts\(\);\n"
        r"                mUserAccountsMap\.put\(userId, bUserAccounts\);\n"
        r"            \}\n"
        r"            return mUserAccountsMap\.get\(userId\);\n"
        r"        \}\n"
        r"    \}",
        """    public BUserAccounts getUserAccounts(int userId) {
        synchronized (mUserAccountsMap) {
            BUserAccounts bUserAccounts = mUserAccountsMap.get(userId);
            if (bUserAccounts == null) {
                bUserAccounts = new BUserAccounts();
                mUserAccountsMap.put(userId, bUserAccounts);
            }
            // VEYRAVAULT_USE_REQUESTED_USER_ID_FOR_TOKEN_CACHE
            // Always repair this derived field from the authoritative map key before
            // any caller can use it to construct or match an in-memory TokenCache entry.
            bUserAccounts.userId = userId;
            return bUserAccounts;
        }
    }""",
        ("VEYRAVAULT_USE_REQUESTED_USER_ID_FOR_TOKEN_CACHE",
         "bUserAccounts.userId = userId;",
         "mUserAccountsMap.get(userId)"),
        relative_path,
    )

    with open(path, "w", encoding="utf-8", newline="") as destination:
        destination.write(source)


def harden_account_manager_id_inventory(workspace):
    """Expose only validated AccountManager map keys; never expose account payloads."""
    aidl_relative = (
        "Bcore/src/main/aidl/top/niunaijun/blackbox/core/system/accounts/"
        "IBAccountManagerService.aidl"
    )
    service_relative = (
        "Bcore/src/main/java/top/niunaijun/blackbox/core/system/accounts/"
        "BAccountManagerService.java"
    )
    aidl_path, aidl_source = _read_engine_source_file(workspace, aidl_relative)
    service_path, service_source = _read_engine_source_file(workspace, service_relative)
    if "VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY" not in service_source:
        expected_stage_837_fragments = (
            "if (!userInfoConf.exists()) {",
            "HashMap<Integer, BUserAccounts> accountsMap = parcel.readHashMap(BUserAccounts.class.getClassLoader());",
            "mUserAccountsMap.clear();",
            "userAccounts.userId = key.intValue();",
            "mUserAccountsMap.put(key, userAccounts);",
        )
        if any(fragment not in service_source for fragment in expected_stage_837_fragments):
            raise RuntimeError(
                "Pinned AccountManager loadAccounts source no longer matches the audited Stage 8.37 layout"
            )

    aidl_source = _patch_engine_fragment(
        aidl_source,
        "VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY_AIDL",
        r"    void unregisterAccountListener\(in String\[\] accountTypes, String opPackageName, int userId\);",
        """    void unregisterAccountListener(in String[] accountTypes, String opPackageName, int userId);

    // VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY_AIDL
    // Returns numeric map keys only; no Account, credential, token or user-data values.
    int[] getKnownAccountUserIds();""",
        ("VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY_AIDL",
         "int[] getKnownAccountUserIds();"),
        aidl_relative,
    )

    service_source = _patch_engine_fragment(
        service_source,
        "VEYRAVAULT_TRACK_ACCOUNT_MANAGER_ID_INVENTORY_LOAD_STATUS",
        r"    private final Map<Integer, BUserAccounts> mUserAccountsMap = new HashMap<>\(\);",
        """    private final Map<Integer, BUserAccounts> mUserAccountsMap = new HashMap<>();
    // VEYRAVAULT_TRACK_ACCOUNT_MANAGER_ID_INVENTORY_LOAD_STATUS
    // True only after the persisted AccountManager map was fully loaded and validated.
    // A missing initial accounts.conf is a valid empty store; parse/I/O/shape failures are not.
    private volatile boolean mAccountsLoadSucceeded;""",
        ("VEYRAVAULT_TRACK_ACCOUNT_MANAGER_ID_INVENTORY_LOAD_STATUS",
         "private volatile boolean mAccountsLoadSucceeded;"),
        service_relative,
    )

    service_source = _patch_engine_fragment(
        service_source,
        "VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY",
        r"    private void loadAccounts\(\) \{\n[\s\S]*?\n    \}\n\n    private void saveAllAccounts\(\) \{",
        """    // VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY
    private void loadAccounts() {
        mAccountsLoadSucceeded = false;
        Parcel parcel = Parcel.obtain();
        InputStream is = null;
        try {
            File userInfoConf = BEnvironment.getAccountsConf();
            if (!userInfoConf.exists()) {
                // No persisted account file at first boot is an explicit empty inventory.
                mAccountsLoadSucceeded = true;
                return;
            }
            if (!userInfoConf.isFile() || !userInfoConf.canRead()) {
                return;
            }
            is = new FileInputStream(userInfoConf);
            byte[] bytes = FileUtils.toByteArray(is);
            parcel.unmarshall(bytes, 0, bytes.length);
            parcel.setDataPosition(0);

            HashMap<?, ?> accountsMap = parcel.readHashMap(BUserAccounts.class.getClassLoader());
            if (accountsMap == null) {
                return;
            }

            // Validate the complete persisted map before replacing the in-memory snapshot.
            // A malformed entry must never turn an incomplete inventory into an empty one.
            HashMap<Integer, BUserAccounts> verifiedAccountsMap = new HashMap<>();
            for (Map.Entry<?, ?> entry : accountsMap.entrySet()) {
                Object rawKey = entry.getKey();
                Object rawValue = entry.getValue();
                if (!(rawKey instanceof Integer)
                        || ((Integer) rawKey).intValue() < 0
                        || !(rawValue instanceof BUserAccounts)) {
                    return;
                }
                Integer key = (Integer) rawKey;
                BUserAccounts userAccounts = (BUserAccounts) rawValue;
                // VEYRAVAULT_RESTORE_ACCOUNT_USER_ID_FROM_MAP_KEY
                // Preserve the Stage 8.37 repair when normalizing the persisted bucket.
                userAccounts.userId = key.intValue();
                verifiedAccountsMap.put(key, userAccounts);
            }

            synchronized (mUserAccountsMap) {
                mUserAccountsMap.clear();
                mUserAccountsMap.putAll(verifiedAccountsMap);
            }
            mAccountsLoadSucceeded = true;
        } catch (Exception e) {
            e.printStackTrace();
        } finally {
            parcel.recycle();
            CloseUtils.close(is);
        }
    }

    @Override
    public int[] getKnownAccountUserIds() throws RemoteException {
        if (!mAccountsLoadSucceeded) {
            throw new RemoteException(
                    "AccountManager user-ID inventory is unavailable or incomplete");
        }
        synchronized (mUserAccountsMap) {
            int[] ids = new int[mUserAccountsMap.size()];
            int index = 0;
            for (Map.Entry<Integer, BUserAccounts> entry : mUserAccountsMap.entrySet()) {
                Integer key = entry.getKey();
                if (key == null || key.intValue() < 0 || entry.getValue() == null) {
                    mAccountsLoadSucceeded = false;
                    throw new RemoteException(
                            "AccountManager user-ID inventory contains an invalid bucket");
                }
                ids[index++] = key.intValue();
            }
            Arrays.sort(ids);
            return ids;
        }
    }

    private void saveAllAccounts() {""",
        ("VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY",
         "mAccountsLoadSucceeded = false;",
         "HashMap<?, ?> accountsMap",
         "VEYRAVAULT_RESTORE_ACCOUNT_USER_ID_FROM_MAP_KEY",
         "userAccounts.userId = key.intValue();",
         "verifiedAccountsMap.put(key, userAccounts);",
         "mUserAccountsMap.putAll(verifiedAccountsMap);",
         "mAccountsLoadSucceeded = true;",
         "public int[] getKnownAccountUserIds() throws RemoteException",
         "throw new RemoteException(",
         "Arrays.sort(ids);",
         "return ids;",
         "private void saveAllAccounts() {"),
        service_relative,
    )

    # Both transformations must succeed before either ephemeral Engine source is written.
    with open(aidl_path, "w", encoding="utf-8", newline="") as output_file:
        output_file.write(aidl_source)
    with open(service_path, "w", encoding="utf-8", newline="") as output_file:
        output_file.write(service_source)

    print("[+] Added fail-closed, read-only AccountManager numeric user-ID inventory (IDs only).")


def accept_android_sdk_licenses():
    print("[*] Accepting Android SDK & NDK licenses...")
    sdk_dirs = []
    for p in [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
              "/usr/local/lib/android/sdk"]:
        if p and os.path.isdir(p) and p not in sdk_dirs:
            sdk_dirs.append(p)

    for sdk in sdk_dirs:
        lic_dir = os.path.join(sdk, "licenses")
        os.makedirs(lic_dir, exist_ok=True)

        sdk_hashes = [
            "8933bad161af4178b1185d1a37fbf41ea5269c55",
            "d56f5187479451eabf01fb78af6dfcb131a6481e",
            NDK_LICENSE_HASH,
            "859f317696f67ef3d7f30a50a5560e7834b43903",
        ]
        with open(os.path.join(lic_dir, "android-sdk-license"), "w", encoding="utf-8") as f:
            f.write("\n" + "\n".join(sdk_hashes) + "\n")

        with open(os.path.join(lic_dir, "android-ndk-license"), "w", encoding="utf-8") as f:
            f.write("\n" + NDK_LICENSE_HASH + "\n")

        preview_hashes = [
            "84831b9409646a918e30573bab4c9c91346d8abd",
            "504667f4c0de7af1a06de9f4b1727b84351f2910",
        ]
        with open(os.path.join(lic_dir, "android-sdk-preview-license"), "w", encoding="utf-8") as f:
            f.write("\n" + "\n".join(preview_hashes) + "\n")

        sdkmgr = os.path.join(sdk, "cmdline-tools", "latest", "bin", "sdkmanager")
        if os.path.exists(sdkmgr):
            run(f"yes | {sdkmgr} --licenses", check=False)


def pin_ndk_version(gradle_file, label):
    if not os.path.exists(gradle_file):
        print(f"[-] {label}: build.gradle not found, NDK pin skipped.")
        return
    with open(gradle_file, "r", encoding="utf-8", errors="ignore") as f:
        txt = f.read()
    ndk_line = f'    ndkVersion "{NDK_VERSION}"'
    if re.search(r'^[ \t]*ndkVersion\b.*$', txt, flags=re.M):
        txt = re.sub(r'^[ \t]*ndkVersion\b.*$', ndk_line, txt, flags=re.M)
        status = "replaced"
    else:
        txt, n = re.subn(r'^([ \t]*android[ \t]*\{[ \t\r]*)$',
                         lambda m: m.group(1) + "\n" + ndk_line,
                         txt, count=1, flags=re.M)
        if n == 0:
            txt, n = re.subn(r'(\bandroid\s*\{)',
                             lambda m: m.group(1) + "\n" + ndk_line,
                             txt, count=1)
        status = "inserted" if n else "NOT FOUND"
    with open(gradle_file, "w", encoding="utf-8") as f:
        f.write(txt)
    print(f"[+] {label}: ndkVersion {NDK_VERSION} -> {status}")



def align_native_application_platform(workspace, min_sdk):
    """Let Gradle externalNativeBuild derive APP_PLATFORM from minSdkVersion."""
    application_mk = os.path.join(
        workspace, "Bcore", "src", "main", "cpp", "Application.mk"
    )
    if not os.path.isfile(application_mk):
        raise RuntimeError("Pinned Engine Application.mk is missing; native API level is unverified")
    with open(application_mk, "r", encoding="utf-8", errors="ignore") as source_file:
        content = source_file.read()
    pattern = r"^[ \t]*APP_PLATFORM[ \t]*:=.*(?:\r?\n|$)"
    updated, count = re.subn(pattern, "", content, flags=re.M)
    if count > 1:
        raise RuntimeError("Application.mk contains multiple APP_PLATFORM overrides")
    if re.search(r"^[ \t]*APP_PLATFORM[ \t]*:=", updated, flags=re.M):
        raise RuntimeError("APP_PLATFORM override remained after normalization")
    if count:
        with open(application_mk, "w", encoding="utf-8") as output_file:
            output_file.write(updated)
        print("[+] Removed stale Application.mk APP_PLATFORM override; Gradle minSdk {} controls externalNativeBuild.".format(min_sdk))
    else:
        print("[+] Application.mk has no APP_PLATFORM override; Gradle minSdk {} controls externalNativeBuild.".format(min_sdk))


def disable_remote_log_upload(workspace):
    """Disable upstream BlackBox log transmission before compiling the engine."""
    config_path = os.path.join(workspace, "Bcore", "src", "main", "java", "top", "niunaijun", "blackbox", "app", "configuration", "ClientConfiguration.java")
    sender_path = os.path.join(workspace, "Bcore", "src", "main", "java", "top", "niunaijun", "blackbox", "utils", "LogSender.java")
    if not os.path.isfile(config_path) or not os.path.isfile(sender_path):
        raise RuntimeError("Pinned engine layout changed; refusing an unverified build")

    with open(config_path, "r", encoding="utf-8") as f:
        config = f.read()
    if "VEYRAVAULT_REMOTE_LOG_UPLOAD_DISABLED" not in config:
        pattern = r'public\s+String\s+getLogSenderChatId\s*\(\s*\)\s*\{[^}]*\}'
        replacement = "/* VEYRAVAULT_REMOTE_LOG_UPLOAD_DISABLED */\n    public String getLogSenderChatId() {\n        return null;\n    }"
        config, count = re.subn(pattern, replacement, config, count=1, flags=re.S)
        if count != 1:
            raise RuntimeError("Could not safely disable upstream log-upload destination")
        with open(config_path, "w", encoding="utf-8") as f:
            f.write(config)

    with open(sender_path, "r", encoding="utf-8") as f:
        sender = f.read()
    if "VEYRAVAULT_REMOTE_LOG_UPLOAD_DISABLED" not in sender:
        if "logs-sender-api.vercel.app" not in sender:
            raise RuntimeError("Unexpected LogSender source; refusing an unverified engine build")
        stub = (
            "package top.niunaijun.blackbox.utils;\n\n"
            "import java.io.File;\n\n"
            "/** VEYRAVAULT_REMOTE_LOG_UPLOAD_DISABLED: remote log transmission is disabled. */\n"
            "public final class LogSender {\n"
            "    private LogSender() { }\n"
            "    public static String send(String chatId, File logFile, String caption) {\n"
            "        return \"Remote log upload disabled by VeyraVault security policy\";\n"
            "    }\n"
            "}\n"
        )
        with open(sender_path, "w", encoding="utf-8") as f:
            f.write(stub)
    print("[+] Upstream BlackBox remote crash/log upload disabled and verified.")



def allow_host_profile_runtime_provider_passthrough(workspace):
    """Allow only VeyraVault's exact host profile Provider through BlackBox's virtual PM."""
    relative_path = "Bcore/src/main/java/top/niunaijun/blackbox/proxy/ProxyManifest.java"
    path = os.path.join(workspace, *relative_path.split("/"))
    if not os.path.isfile(path):
        raise RuntimeError("Pinned Engine ProxyManifest source is missing: " + relative_path)
    with open(path, "r", encoding="utf-8") as source_file:
        source = source_file.read()

    marker = "VEYRAVAULT_PROFILE_RUNTIME_PROVIDER_PASSTHROUGH"
    required = (
        'String hostPackage = BlackBoxCore.getHostPkg();',
        '(hostPackage + ".profile-runtime").equals(msg)',
        "profileRuntimeProvider",
        "return getBindProvider().equals(msg)",
    )
    if marker in source:
        if any(token not in source for token in required):
            raise RuntimeError("Partially applied or unexpected profile Provider passthrough patch")
        return

    signature = "public static boolean isProxy(String msg)"
    if source.count(signature) != 1:
        raise RuntimeError("Pinned Engine ProxyManifest.isProxy method is missing or ambiguous")
    start = source.index(signature)
    opening = source.find("{", start + len(signature))
    if opening < 0:
        raise RuntimeError("Pinned Engine ProxyManifest.isProxy body is missing")
    depth = 0
    closing = -1
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                closing = index
                break
    if closing < 0:
        raise RuntimeError("Pinned Engine ProxyManifest.isProxy braces are unbalanced")

    old_method = source[start:closing + 1]
    expected = """public static boolean isProxy(String msg) {
        return getBindProvider().equals(msg) || msg.contains("proxy_content_provider_");
    }"""
    if old_method != expected:
        raise RuntimeError("Pinned Engine ProxyManifest.isProxy differs from the audited source; refusing patch")

    replacement = """public static boolean isProxy(String msg) {
        // VEYRAVAULT_PROFILE_RUNTIME_PROVIDER_PASSTHROUGH
        // Profile data is served by this exact host-owned Provider in the default
        // VeyraVault process. BlackBox virtualizes every other authority through the
        // Clone PackageManager, where host-only Providers are intentionally invisible.
        // Match the complete host authority; never whitelist arbitrary *.profile-runtime values.
        if (msg == null) return false;
        String hostPackage = BlackBoxCore.getHostPkg();
        boolean profileRuntimeProvider = hostPackage != null
                && (hostPackage + ".profile-runtime").equals(msg);
        return getBindProvider().equals(msg)
                || msg.contains("proxy_content_provider_")
                || profileRuntimeProvider;
    }"""
    updated = source[:start] + replacement + source[closing + 1:]
    if updated.count(marker) != 1 or any(token not in updated for token in required):
        raise RuntimeError("Profile Provider passthrough patch verification failed")
    with open(path, "w", encoding="utf-8", newline="") as output:
        output.write(updated)
    print("[+] Allowed only the exact host-owned .profile-runtime Provider through BlackBox AMS passthrough.")


def patch_system_call_provider_worker_identity(workspace):
    """Authenticate live Worker PID in :black, where BProcessManagerService owns its map."""
    relative_path = "Bcore/src/main/java/top/niunaijun/blackbox/core/system/SystemCallProvider.java"
    path = os.path.join(workspace, *relative_path.split("/"))
    if not os.path.isfile(path):
        raise RuntimeError("Pinned BlackBox SystemCallProvider source is missing")
    with open(path, "r", encoding="utf-8") as source_file:
        source = source_file.read()

    marker = "VEYRAVAULT_AUTHENTICATE_WORKER_PID_IN_BLACKBOX_SERVICE"
    required = (
        "VEYRA_VALIDATE_WORKER",
        "private Bundle validateVeyraWorker(Bundle extras)",
        "private boolean isDefaultHostProcessCaller(Context context, int callingPid)",
        "BProcessManagerService.get().findProcessByPid(workerPid)",
        "record.getPackageName()",
        "record.userId",
        "record.processName",
        'response.putInt("processId", workerPid)',
    )
    if marker in source:
        if any(token not in source for token in required):
            raise RuntimeError("Partially applied or unexpected SystemCallProvider Worker-auth patch")
        return

    imports = (
        "import android.app.ActivityManager;",
        "import android.content.Context;",
        "import android.os.Binder;",
        "import android.os.Process;",
        "import java.util.List;",
    )
    for import_line in imports:
        if import_line not in source:
            package_line = "package top.niunaijun.blackbox.core.system;\n"
            if source.count(package_line) != 1:
                raise RuntimeError("Pinned SystemCallProvider package declaration changed")
            source = source.replace(package_line, package_line + "\n" + import_line, 1)

    tag_line = '    public static final String TAG = "SystemCallProvider";\n'
    if source.count(tag_line) != 1:
        raise RuntimeError("Pinned SystemCallProvider TAG declaration changed")
    source = source.replace(
        tag_line,
        tag_line + '    private static final String VEYRA_VALIDATE_WORKER = "VEYRA_VALIDATE_WORKER";\n',
        1,
    )

    call_anchor = """        try {
            Slog.d(TAG, "call: " + method + ", " + extras);"""
    call_replacement = """        try {
            if (VEYRA_VALIDATE_WORKER.equals(method)) {
                return validateVeyraWorker(extras);
            }
            Slog.d(TAG, "call: " + method + ", " + extras);"""
    if source.count(call_anchor) != 1:
        raise RuntimeError("Pinned SystemCallProvider.call dispatch anchor changed")
    source = source.replace(call_anchor, call_replacement, 1)

    helper_anchor = """    @Nullable
    @Override
    public Cursor query("""
    helper = """    /**
     * Validates a target virtual Worker from the host main process.
     * BProcessManagerService owns the authoritative PID map inside :black, not the
     * default app process which hosts ProfileRuntimeProvider.
     */
    private Bundle validateVeyraWorker(Bundle extras) {
        Bundle response = new Bundle();
        Context context = getContext();
        if (context == null || extras == null) {
            response.putBoolean("ok", false);
            response.putString("error", "INVALID_REQUEST");
            return response;
        }

        int hostCallerPid = Binder.getCallingPid();
        if (Binder.getCallingUid() != Process.myUid()
                || !isDefaultHostProcessCaller(context, hostCallerPid)) {
            response.putBoolean("ok", false);
            response.putString("error", "CALLER_NOT_HOST_MAIN");
            return response;
        }

        int workerPid = extras.getInt("workerPid", -1);
        String packageName = extras.getString("packageName");
        int userId = extras.getInt("userId", -1);
        String expectedProcessName = extras.getString("processName");
        if (workerPid <= 0 || packageName == null || packageName.trim().isEmpty()
                || userId < 0) {
            response.putBoolean("ok", false);
            response.putString("error", "INVALID_WORKER_IDENTITY");
            return response;
        }

        ProcessRecord record = BProcessManagerService.get().findProcessByPid(workerPid);
        if (record == null || record.pid != workerPid) {
            response.putBoolean("ok", false);
            response.putString("error", "WORKER_PID_NOT_REGISTERED");
            return response;
        }
        if (!packageName.equals(record.getPackageName()) || userId != record.userId
                || (expectedProcessName != null
                    && !expectedProcessName.equals(record.processName))) {
            response.putBoolean("ok", false);
            response.putString("error", "CALLER_CLONE_IDENTITY_MISMATCH");
            return response;
        }

        response.putBoolean("ok", true);
        response.putInt("processId", workerPid);
        return response;
    }

    /**
     * Only the default host process may ask :black to validate a virtual Worker PID.
     * Virtual :pN callers share the app UID but are not the host main process.
     */
    private boolean isDefaultHostProcessCaller(Context context, int callingPid) {
        if (context == null || callingPid <= 0) return false;
        ActivityManager manager = (ActivityManager) context.getSystemService(Context.ACTIVITY_SERVICE);
        if (manager == null) return false;
        List<ActivityManager.RunningAppProcessInfo> processes = manager.getRunningAppProcesses();
        if (processes == null) return false;
        String hostPackage = context.getPackageName();
        for (ActivityManager.RunningAppProcessInfo process : processes) {
            if (process != null && process.pid == callingPid) {
                return process.uid == Process.myUid() && hostPackage.equals(process.processName);
            }
        }
        return false;
    }

"""
    if source.count(helper_anchor) != 1:
        raise RuntimeError("Pinned SystemCallProvider helper insertion anchor changed")
    source = source.replace(helper_anchor, helper + helper_anchor, 1)

    # Keep one marker on the dispatch path; method shape and exact PID checks are asserted below.
    source = source.replace(
        "if (VEYRA_VALIDATE_WORKER.equals(method)) {",
        "// VEYRAVAULT_AUTHENTICATE_WORKER_PID_IN_BLACKBOX_SERVICE\n            if (VEYRA_VALIDATE_WORKER.equals(method)) {",
        1,
    )
    if source.count(marker) != 1 or any(token not in source for token in required):
        raise RuntimeError("SystemCallProvider Worker identity patch verification failed")
    if 'request.getInt("workerPid"' in source or 'extras.getInt("pid"' in source:
        raise RuntimeError("SystemCallProvider may not derive the Worker PID from an untrusted alias")
    with open(path, "w", encoding="utf-8", newline="") as output:
        output.write(source)
    print("[+] Added host-main-only Binder PID validation through the authoritative :black ProcessRecord map.")

def post_build():
    print("[*] Collecting APK and running Stage-2 binary audit...")
    if os.path.isdir(OUTPUT_DIR):
        shutil.rmtree(OUTPUT_DIR)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    apks = glob.glob(os.path.join(WORKSPACE, "app", "build", "outputs", "apk", "release", "*.apk"))
    if not apks:
        print("[-] ERROR: No release APK found!")
        sys.exit(1)
    apk_out = os.path.join(OUTPUT_DIR, "VeyraVault-release.apk")
    shutil.copy2(apks[0], apk_out)

    src_rep = os.path.join(ROOT, "source_audit_report.txt")
    if os.path.exists(src_rep):
        shutil.copy2(src_rep, os.path.join(OUTPUT_DIR, "source_audit_report.txt"))

    min_sdk = detect_workspace_min_sdk(WORKSPACE)
    run(
        f'python3 "{os.path.join(ROOT, "scripts", "audit_apk.py")}" '
        f'"{apk_out}" --min-api {min_sdk}'
    )

    apk_rep = os.path.join(ROOT, "apk_audit_report.txt")
    if os.path.exists(apk_rep):
        shutil.copy2(apk_rep, os.path.join(OUTPUT_DIR, "apk_audit_report.txt"))
    print("[+] All release artifacts collected in output_artifacts/!")


def detect_workspace_min_sdk(workspace):
    """Require application and Engine root Gradle minSdk values to agree."""
    candidates = {
        "application": os.path.join(workspace, "app", "build.gradle"),
        "Engine root": os.path.join(workspace, "build.gradle"),
    }
    values = {}
    pattern = r"^[ \t]*minSdk(?:Version)?[ \t]*(?:=[ \t]*)?(\d+)"
    for label, path in candidates.items():
        if not os.path.isfile(path):
            raise RuntimeError("{} Gradle file is missing; cannot verify minSdk".format(label))
        with open(path, "r", encoding="utf-8", errors="ignore") as source_file:
            match = re.search(pattern, source_file.read(), flags=re.M)
        if not match:
            raise RuntimeError("{} minSdk is not a numeric literal".format(label))
        values[label] = int(match.group(1))
    if values["application"] != values["Engine root"]:
        raise RuntimeError("Application minSdk {} differs from Engine minSdk {}".format(
            values["application"], values["Engine root"]
        ))
    return values["application"]


def detect_app_java_version(app_gradle_path):
    """Read Java source compatibility from VeyraVault's app module, not the pinned Engine."""
    if not os.path.isfile(app_gradle_path):
        return "VERSION_1_8"
    with open(app_gradle_path, "r", encoding="utf-8", errors="ignore") as app_gradle:
        content = app_gradle.read()
    match = re.search(r'JavaVersion\.(VERSION_[0-9_]+)', content)
    return match.group(1) if match else "VERSION_1_8"


def main():
    if "--post-build" in sys.argv:
        post_build()
        return

    accept_android_sdk_licenses()

    if os.path.exists(WORKSPACE):
        shutil.rmtree(WORKSPACE)

    if os.path.exists(os.path.join(BUNDLED_ENGINE, "Bcore")):
        print("[+] Verifying bundled Engine before copying...")
        verify_engine_source(BUNDLED_ENGINE)
        print("[+] Copying bundled Bcore engine to build_workspace...")
        shutil.copytree(BUNDLED_ENGINE, WORKSPACE)
    else:
        print("[*] Cloning upstream BlackBox engine into build_workspace...")
        run(f'git clone --no-checkout "{ENGINE_REPOSITORY}" "{WORKSPACE}"')
        run(f'git -C "{WORKSPACE}" fetch --depth 1 origin {ENGINE_COMMIT}')
        run(f'git -C "{WORKSPACE}" checkout --detach FETCH_HEAD')

    verify_engine_source(WORKSPACE)
    audit_worker_stale_record_call_sites(WORKSPACE)
    audit_package_manager_lock_order(WORKSPACE)
    harden_clone_cleanup_semantics(WORKSPACE)
    from patch_engine_atomic_code_generation import apply as apply_atomic_code_generation
    apply_atomic_code_generation(WORKSPACE)
    from patch_engine_split_apk_install import apply as apply_split_apk_install
    apply_split_apk_install(WORKSPACE)
    from patch_engine_package_scan_quarantine import apply as apply_package_scan_quarantine
    apply_package_scan_quarantine(WORKSPACE)
    harden_worker_process_map_cleanup(WORKSPACE)
    from patch_engine_clone_notifications import apply as apply_clone_notification_badges
    apply_clone_notification_badges(WORKSPACE)
    from patch_engine_launcher_resolution import apply as apply_launcher_first_resolution
    apply_launcher_first_resolution(WORKSPACE)
    from patch_engine_launcher_activity_reentry import apply as apply_launcher_activity_reentry
    apply_launcher_activity_reentry(WORKSPACE)
    # Keep stale-task retirement ahead of the Process Manager caller-graph audit.
    from patch_engine_stale_task_process_guard import apply as apply_stale_task_process_guard
    apply_stale_task_process_guard(WORKSPACE)
    from patch_engine_bind_application_guards import apply as apply_bind_application_guards
    apply_bind_application_guards(WORKSPACE)
    from patch_engine_bootstrap_diagnostics import apply as apply_bootstrap_diagnostics
    apply_bootstrap_diagnostics(WORKSPACE)
    allow_host_profile_runtime_provider_passthrough(WORKSPACE)
    patch_system_call_provider_worker_identity(WORKSPACE)
    harden_worker_proc_directory_cleanup(WORKSPACE)
    audit_process_manager_pid_list_lock_ownership(WORKSPACE)
    harden_worker_aidl_provider_info_import(WORKSPACE)
    harden_account_manager_token_user_scope(WORKSPACE)
    harden_account_manager_id_inventory(WORKSPACE)
    disable_remote_log_upload(WORKSPACE)
    audit_process_manager_call_graph(WORKSPACE)

    gradlew_path = os.path.join(WORKSPACE, "gradlew")
    if os.path.exists(gradlew_path):
        st = os.stat(gradlew_path)
        os.chmod(gradlew_path, st.st_mode | stat.S_IEXEC)

    bcore_gradle = os.path.join(WORKSPACE, "Bcore", "build.gradle")
    orig_app_gradle = os.path.join(WORKSPACE, "app", "build.gradle")
    root_gradle = os.path.join(WORKSPACE, "build.gradle")
    toml_path = os.path.join(WORKSPACE, "gradle", "libs.versions.toml")

    compile_sdk = "34"
    min_sdk = "21"
    # Keep VeyraVault app compatibility independent from the pinned Engine module.
    app_java_ver = detect_app_java_version(os.path.join(ROOT, "app", "build.gradle"))

    for gpath in [orig_app_gradle, bcore_gradle, root_gradle, toml_path]:
        if os.path.exists(gpath):
            with open(gpath, "r", encoding="utf-8", errors="ignore") as f:
                txt = f.read()
            m = re.search(r'compileSdk(?:Version)?\s*[=:]?\s*["\']?(\d+)["\']?', txt)
            if m:
                compile_sdk = m.group(1)
            m = re.search(r'minSdk(?:Version)?\s*[=:]?\s*["\']?(\d+)["\']?', txt)
            if m:
                min_sdk = m.group(1)

    print(f"[+] Detected Engine Config -> compileSdk: {compile_sdk}, minSdk: {min_sdk}; app Java: {app_java_ver}")
    align_native_application_platform(WORKSPACE, int(min_sdk))

    bcore_manifest = os.path.join(WORKSPACE, "Bcore", "src", "main", "AndroidManifest.xml")
    if os.path.exists(bcore_manifest):
        with open(bcore_manifest, "r", encoding="utf-8", errors="ignore") as f:
            bm = f.read()
        for attr in ["android:label", "android:icon", "android:roundIcon",
                     "android:allowBackup", "android:supportsRtl", "android:theme"]:
            bm = re.sub(rf'\s+{attr}="[^"]*"', '', bm)
        with open(bcore_manifest, "w", encoding="utf-8") as f:
            f.write(bm)

    # Pin a stable NDK for the native engine (fixes the armeabi-v7a native build failure on NDK 29)
    pin_ndk_version(bcore_gradle, "Bcore")

    ws_app = os.path.join(WORKSPACE, "app")
    if os.path.exists(ws_app):
        shutil.rmtree(ws_app)
    shutil.copytree(os.path.join(ROOT, "app"), ws_app)

    manifest_path = os.path.join(ws_app, "src", "main", "AndroidManifest.xml")
    if os.path.exists(manifest_path):
        with open(manifest_path, "r", encoding="utf-8") as f:
            m_txt = f.read()
        m_txt = re.sub(r'\s+package="com\.veyravault\.space"', '', m_txt)
        with open(manifest_path, "w", encoding="utf-8") as f:
            f.write(m_txt)

    app_gradle_content = f"""plugins {{
    id 'com.android.application'
}}

def veyraSplitE2E = project.hasProperty('veyraSplitE2E')

android {{
    namespace "com.veyravault.space"
    compileSdk {compile_sdk}
    ndkVersion "{NDK_VERSION}"

    defaultConfig {{
        applicationId "com.veyravault.space"
        minSdk {min_sdk}
        javaCompileOptions {{
            annotationProcessorOptions {{
                arguments += ["room.schemaLocation": "$projectDir/schemas".toString()]
            }}
        }}
        targetSdk 28
        testInstrumentationRunner "androidx.test.runner.AndroidJUnitRunner"
        versionCode 200
        versionName "2.0.0-Enterprise"

        ndk {{
            abiFilters "armeabi-v7a", "arm64-v8a"
        }}
    }}

    buildTypes {{
        release {{
            minifyEnabled false
            shrinkResources false
            proguardFiles getDefaultProguardFile('proguard-android-optimize.txt'), 'proguard-rules.pro'
            // Do not embed AGP's VCS metadata in the distributable APK.
            vcsInfo {{
                include = false
            }}
        }}
        // Debug instrumentation exercises Room without starting the virtual engine.
        debug {{
            // Keep instrumentation preferences, files, databases and PackageManager state
            // in a separate package from the user's production VeyraVault installation.
            // This suffix applies only to the temporary CI/debug test APK; Release is unchanged.
            applicationIdSuffix ".instrumentation"
            // Room-only instrumentation stays isolated. The real Split E2E variant
            // must boot the production Application so BlackBox providers/services start.
            manifestPlaceholders = [
                debugApplicationClass: veyraSplitE2E
                        ? 'com.veyravault.space.VaultApp'
                        : 'com.veyravault.space.RoomTestApplication',
                debugLauncherHardwareAcceleration: veyraSplitE2E ? 'false' : 'true'
            ]
            // Normal instrumentation remains x86_64 and does not load the ARM Engine.
            // The isolated Split E2E task opts into the real ARM64 Engine and emulator.
            ndk {{
                if (veyraSplitE2E) {{
                    abiFilters "arm64-v8a"
                }} else {{
                    abiFilters "x86_64"
                }}
            }}
        }}
    }}

    compileOptions {{
        sourceCompatibility JavaVersion.{app_java_ver}
        targetCompatibility JavaVersion.{app_java_ver}
    }}

    buildFeatures {{
        buildConfig true
    }}

    lint {{
        checkReleaseBuilds false
        abortOnError false
    }}

    packaging {{
        jniLibs {{
            pickFirsts += ["lib/armeabi-v7a/*.so", "lib/arm64-v8a/*.so"]
        }}
        resources {{
            // Exclude only known non-runtime metadata. Do not remove META-INF/services.
            excludes += [
                "META-INF/DEPENDENCIES",
                "META-INF/LICENSE",
                "META-INF/NOTICE",
                "META-INF/*.version",
                "META-INF/com/android/build/gradle/app-metadata.properties",
                "META-INF/version-control-info.textproto"
            ]
        }}
    }}
}}

dependencies {{
    // The Room-only debug harness needs Bcore types at compile time, but must not package
    // the ARM-only virtual engine or its native libraries into the x86_64 emulator APK.
    releaseImplementation project(':Bcore')
    debugCompileOnly project(':Bcore')
    // Only the dedicated ARM64 Split E2E build packages the real Engine in Debug.
    // The standard x86_64 instrumentation APK remains isolated from ARM JNI libraries.
    if (veyraSplitE2E) {{
        debugRuntimeOnly project(':Bcore')
    }}
    implementation 'androidx.appcompat:appcompat:1.6.1'
    implementation 'com.google.android.material:material:1.9.0'
    implementation 'androidx.recyclerview:recyclerview:1.3.1'
    implementation 'androidx.cardview:cardview:1.0.0'
    implementation 'org.osmdroid:osmdroid-android:6.1.14'
    // Room is an opt-in migration/test foundation: package it only in Debug.
    // Release keeps compile-time types while CloneStore remains the active runtime store.
    debugImplementation 'androidx.room:room-runtime:2.6.1'
    releaseCompileOnly 'androidx.room:room-runtime:2.6.1'
    debugAnnotationProcessor 'androidx.room:room-compiler:2.6.1'
    androidTestImplementation 'androidx.test:runner:1.5.2'
    androidTestImplementation 'androidx.test:core:1.5.0'
    androidTestImplementation 'androidx.test.ext:junit:1.1.5'
}}
"""
    with open(os.path.join(ws_app, "build.gradle"), "w", encoding="utf-8") as f:
        f.write(app_gradle_content)

    # A separate, non-launcher application package hosts the real 32-bit BlackBox
    # process on ARM64 devices. It reuses the same reviewed application sources and
    # Bcore workspace, but its APK contains only armeabi-v7a native libraries. A
    # 64-bit process must never attempt to load the 32-bit Engine JNI libraries.
    ws_runtime32 = os.path.join(WORKSPACE, "runtime32")
    if os.path.exists(ws_runtime32):
        shutil.rmtree(ws_runtime32)
    shutil.copytree(os.path.join(ROOT, "runtime32"), ws_runtime32)
    runtime32_gradle_content = f"""plugins {{
    id 'com.android.application'
}}

android {{
    namespace "com.veyravault.space"
    compileSdk {compile_sdk}
    ndkVersion "{NDK_VERSION}"

    defaultConfig {{
        applicationId "com.veyravault.space.runtime32"
        minSdk {min_sdk}
        targetSdk 28
        versionCode 200
        versionName "2.0.0-runtime32"
        ndk {{
            abiFilters "armeabi-v7a"
        }}
    }}

    sourceSets {{
        main {{
            java.srcDirs = ["../app/src/main/java"]
            res.srcDirs = ["../app/src/main/res"]
            assets.srcDirs = ["../app/src/main/assets"]
            jniLibs.srcDirs = ["../app/src/main/jniLibs"]
        }}
    }}

    buildTypes {{
        release {{
            minifyEnabled false
            shrinkResources false
            // Match the host APK: do not embed generated VCS metadata in the companion APK.
            vcsInfo {{
                include = false
            }}
        }}
        debug {{
            minifyEnabled false
            applicationIdSuffix ""
        }}
    }}

    compileOptions {{
        sourceCompatibility JavaVersion.{app_java_ver}
        targetCompatibility JavaVersion.{app_java_ver}
    }}

    buildFeatures {{
        buildConfig true
    }}

    lint {{
        checkReleaseBuilds false
        abortOnError false
    }}

    packaging {{
        jniLibs {{
            pickFirsts += ["lib/armeabi-v7a/*.so"]
        }}
        resources {{
            excludes += [
                "META-INF/DEPENDENCIES",
                "META-INF/LICENSE",
                "META-INF/NOTICE",
                "META-INF/*.version",
                "META-INF/com/android/build/gradle/app-metadata.properties",
                "META-INF/version-control-info.textproto"
            ]
        }}
    }}
}}

dependencies {{
    // Runtime32 is an independent Android package and always embeds the ARMv7 Engine.
    implementation project(':Bcore')
    implementation 'androidx.appcompat:appcompat:1.6.1'
    implementation 'com.google.android.material:material:1.9.0'
    implementation 'androidx.recyclerview:recyclerview:1.3.1'
    implementation 'androidx.cardview:cardview:1.0.0'
    implementation 'org.osmdroid:osmdroid-android:6.1.14'
    debugImplementation 'androidx.room:room-runtime:2.6.1'
    releaseCompileOnly 'androidx.room:room-runtime:2.6.1'
    debugAnnotationProcessor 'androidx.room:room-compiler:2.6.1'
}}

"""
    with open(os.path.join(ws_runtime32, "build.gradle"), "w", encoding="utf-8") as f:
        f.write(runtime32_gradle_content)

    settings_gradle = os.path.join(WORKSPACE, "settings.gradle")
    modules = ["':app'", "':Bcore'", "':runtime32'"]
    if os.path.exists(settings_gradle):
        with open(settings_gradle, "r", encoding="utf-8", errors="ignore") as f:
            stxt = f.read()
        for m in re.findall(r"['\"](:[a-zA-Z0-9_\-:]+)['\"]", stxt):
            q = f"'{m}'"
            if q not in modules:
                modules.append(q)

    inc_block = "\n".join([f"include {m}" for m in modules])
    new_settings = f"""pluginManagement {{
    repositories {{
        google()
        mavenCentral()
        gradlePluginPortal()
        maven {{ url 'https://jitpack.io' }}
    }}
}}
dependencyResolutionManagement {{
    repositoriesMode.set(RepositoriesMode.PREFER_SETTINGS)
    repositories {{
        google()
        mavenCentral()
        maven {{ url 'https://jitpack.io' }}
    }}
}}
rootProject.name = "VeyraVault"
{inc_block}
"""
    with open(settings_gradle, "w", encoding="utf-8") as f:
        f.write(new_settings)

    gradle_props = os.path.join(WORKSPACE, "gradle.properties")
    props_content = """org.gradle.jvmargs=-Xmx4096m -Dfile.encoding=UTF-8 --add-opens=jdk.compiler/com.sun.tools.javac.api=ALL-UNNAMED --add-opens=jdk.compiler/com.sun.tools.javac.code=ALL-UNNAMED --add-opens=jdk.compiler/com.sun.tools.javac.comp=ALL-UNNAMED --add-opens=jdk.compiler/com.sun.tools.javac.file=ALL-UNNAMED --add-opens=jdk.compiler/com.sun.tools.javac.jvm=ALL-UNNAMED --add-opens=jdk.compiler/com.sun.tools.javac.main=ALL-UNNAMED --add-opens=jdk.compiler/com.sun.tools.javac.model=ALL-UNNAMED --add-opens=jdk.compiler/com.sun.tools.javac.parser=ALL-UNNAMED --add-opens=jdk.compiler/com.sun.tools.javac.processing=ALL-UNNAMED --add-opens=jdk.compiler/com.sun.tools.javac.tree=ALL-UNNAMED --add-opens=jdk.compiler/com.sun.tools.javac.util=ALL-UNNAMED
android.useAndroidX=true
android.enableJetifier=true
android.nonTransitiveRClass=false
"""
    with open(gradle_props, "w", encoding="utf-8") as f:
        f.write(props_content)

    print("[+] Workspace and NDK pin prepared. Signing is handled in a separate job; this build step never receives signing secrets.")


if __name__ == "__main__":
    main()
