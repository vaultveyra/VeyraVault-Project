#!/usr/bin/env python3
"""Stage 8.53: exhaustive read-only Process Manager call-graph source audit fixtures."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREPARE_PATH = ROOT / "scripts" / "prepare_workspace.py"
SPEC = importlib.util.spec_from_file_location("veyravault_prepare_stage_853", PREPARE_PATH)
assert SPEC is not None and SPEC.loader is not None
prepare = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare)

PROCESS_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/"
    "BProcessManagerService.java"
)
PACKAGE_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/"
    "BPackageManagerService.java"
)
SETTINGS_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/Settings.java"
)
ACTIVITY_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/am/"
    "BActivityManagerService.java"
)
ACTIVITY_STACK_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/am/ActivityStack.java"
)
JOB_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/am/"
    "BJobManagerService.java"
)
ACTIVE_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/am/ActiveServices.java"
)
NOTIFICATION_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/notification/"
    "BNotificationManagerService.java"
)
REMOVE_USER_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/"
    "RemoveUserExecutor.java"
)
ACCOUNT_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/accounts/"
    "BAccountManagerService.java"
)
PROCESS_RECORD_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/ProcessRecord.java"
)
SYSTEM_PROVIDER_PATH = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/SystemCallProvider.java"
)

PROCESS_FIXTURE = """class BProcessManagerService {
    private final Map<Integer, Map<String, ProcessRecord>> mProcessMap = new HashMap<>();
    private final List<ProcessRecord> mPidsSelfLocked = new ArrayList<>();
    private final Object mProcessLock = new Object();

    public ProcessRecord startProcessLocked(String packageName, String processName, int userId, int bpid, int callingPid) {
        int buid = BUserHandle.getUid(userId, BPackageManagerService.get().getAppId(packageName));
        synchronized (mProcessLock) {
            Map<String, ProcessRecord> bProcess = mProcessMap.get(buid);
            getUsingBPidL();
            app.buid = BPackageManagerService.get().getAppId(packageName);
            getBUidByPidOrPackageName(callingPid, packageName);
            mPidsSelfLocked.add(app);
            synchronized (mProcessMap) {
                mProcessMap.put(buid, bProcess);
            }
            if (!initAppProcessL(app)) {
                bProcess.remove(processName);
                mPidsSelfLocked.remove(app);
            } else {
                app.pid = getPid(BlackBoxCore.getContext(), ProxyManifest.getProcessName(app.bpid));
            }
        }
        return app;
    }

    public void restartAppProcess(String packageName, String processName, int userId) {
        synchronized (mProcessLock) {
            int callingUid = Binder.getCallingUid();
            int callingPid = Binder.getCallingPid();
            ProcessRecord app = findProcessByPid(callingPid);
            if (app == null) {
                String stubProcessName = getProcessName(BlackBoxCore.getContext(), callingPid);
                int bpid = parseBPid(stubProcessName);
                startProcessLocked(packageName, processName, userId, bpid, callingPid);
            }
        }
    }

    private int getUsingBPidL() {
        return manager.getRunningAppProcesses().size();
    }

    public int getBUidByPidOrPackageName(int pid, String packageName) {
        ProcessRecord callingProcess = findProcessByPid(pid);
        if (callingProcess == null) return BPackageManagerService.get().getAppId(packageName);
        return callingProcess.buid;
    }

    public int getUserIdByCallingPid(int callingPid) {
        ProcessRecord callingProcess = findProcessByPid(callingPid);
        return callingProcess == null ? 0 : callingProcess.userId;
    }

    private boolean initAppProcessL(ProcessRecord record) {
        Bundle init = ProviderCall.callSafely(record.getProviderAuthority(), "_init_", null, null);
        IBinder appThread = BundleCompat.getBinder(init, "_client_");
        if (appThread == null || !appThread.isBinderAlive()) return false;
        attachClientL(record, appThread);
        createProc(record);
        return true;
    }

    private void attachClientL(final ProcessRecord app, final IBinder appThread) {
        IBActivityThread activityThread = IBActivityThread.Stub.asInterface(appThread);
        if (activityThread == null) {
            app.kill();
            return;
        }
        appThread.linkToDeath(new IBinder.DeathRecipient() {
            public void binderDied() { onProcessDie(app); }
        }, 0);
        app.appThread = activityThread.getActivityThread();
    }

    private static String getProcessName(Context context, int pid) {
        ActivityManager am = (ActivityManager) context.getSystemService(Context.ACTIVITY_SERVICE);
        for (ActivityManager.RunningAppProcessInfo info : am.getRunningAppProcesses()) {
            if (info.pid == pid) return info.processName;
        }
        return null;
    }

    public void onProcessDie(ProcessRecord record) {
        synchronized (mProcessLock) {
            record.kill();
            removeProcessRecordFromMapLocked(record);
            mPidsSelfLocked.remove(record);
            removeProc(record);
        }
    }

    // Callers hold mProcessLock. Synchronize the map itself for readers using mProcessMap.
    private void removeProcessRecordFromMapLocked(ProcessRecord record) {
        if (record == null) return;
        int processMapKey = BUserHandle.getUid(record.userId, record.buid);
        synchronized (mProcessMap) {
            Map<String, ProcessRecord> process = mProcessMap.get(processMapKey);
            if (process == null) return;
            if (process.get(record.processName) == record) {
                process.remove(record.processName);
            }
            if (process.isEmpty()) {
                mProcessMap.remove(processMapKey);
            }
        }
    }

    public ProcessRecord findProcessRecord(String packageName, String processName, int userId) {
        synchronized (mProcessMap) {
            int appId = BPackageManagerService.get().getAppId(packageName);
            Map<String, ProcessRecord> processRecordMap = mProcessMap.get(buid);
            if (processRecordMap == null) return null;
            return processRecordMap.get(processName);
        }
    }

    public void killAllByPackageName(String packageName) {
        synchronized (mProcessLock) {
            synchronized (mPidsSelfLocked) {
                int appId = BPackageManagerService.get().getAppId(packageName);
                for (ProcessRecord processRecord : mPidsSelfLocked) {
                    removeProcessRecordFromMapLocked(processRecord);
                    processRecord.kill();
                }
            }
        }
    }

    public void killPackageAsUser(String packageName, int userId) {
        synchronized (mProcessLock) {
            int buid = BUserHandle.getUid(userId, BPackageManagerService.get().getAppId(packageName));
            Map<String, ProcessRecord> process = mProcessMap.get(buid);
            if (process == null) return;
            for (ProcessRecord value : process.values()) {
                value.kill();
                mPidsSelfLocked.remove(value);
            }
            mProcessMap.remove(buid);
        }
    }

    public List<ProcessRecord> getPackageProcessAsUser(String packageName, int userId) {
        synchronized (mProcessMap) {
            int buid = BUserHandle.getUid(userId, BPackageManagerService.get().getAppId(packageName));
            Map<String, ProcessRecord> process = mProcessMap.get(buid);
            if (process == null) return new ArrayList<>();
            return new ArrayList<>(process.values());
        }
    }

    public ProcessRecord findProcessByPid(int pid) {
        synchronized (mPidsSelfLocked) {
            for (ProcessRecord processRecord : mPidsSelfLocked) {
                if (processRecord.pid == pid) return processRecord;
            }
        }
        return null;
    }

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

    private static void createProc(ProcessRecord record) {
        File root = BEnvironment.getVirtualRoot();
        File procDirectory = BEnvironment.getProcDir(record.bpid);
        File cmdline = new File(procDirectory, "cmdline");
        if (!isSafeProcDirectory(root, cmdline)) {
            return;
        }
        FileUtils.writeToFile(record.processName.getBytes(), cmdline);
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
    }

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
    }
    public static int getPid(Context context, String processName) {
        ActivityManager manager = (ActivityManager) context.getSystemService(Context.ACTIVITY_SERVICE);
        return manager.getRunningAppProcesses().size();
    }
}
"""

PACKAGE_FIXTURE = """class BPackageManagerService {
    public void uninstallPackageAsUser(String packageName, int userId) throws RemoteException {
        synchronized (mInstallLock) {
            synchronized (mPackages) {
                BProcessManagerService.get().killPackageAsUser(packageName, userId);
            }
        }
    }
    public void uninstallPackage(String packageName) {
        synchronized (mInstallLock) {
            synchronized (mPackages) {
                BProcessManagerService.get().killAllByPackageName(packageName);
            }
        }
    }
    public void clearPackage(String packageName, int userId) {
        BProcessManagerService.get().killPackageAsUser(packageName, userId);
    }
    public void stopPackage(String packageName, int userId) {
        BProcessManagerService.get().killPackageAsUser(packageName, userId);
    }
    private InstallResult installPackageAsUserLocked(String file, InstallOption option, int userId) {
        BProcessManagerService.get().killPackageAsUser(packageName, userId);
        return result;
    }
    public InstallResult installPackageAsUser(String file, InstallOption option, int userId) {
        synchronized (mInstallLock) {
            return installPackageAsUserLocked(file, option, userId);
        }
    }
    public String[] getPackagesForUid(int uid, int userId) throws RemoteException {
        synchronized (mPackages) {
            BProcessManagerService.get().findProcessByPid(getCallingPid());
            return new String[]{};
        }
    }
    public int getAppId(String packageName) {
        BPackageSettings bPackageSettings = mPackages.get(packageName);
        if (bPackageSettings != null)
            return bPackageSettings.appId;
        return -1;
    }
}
"""

SETTINGS_FIXTURE = """class Settings {
    public void scanPackage(String packageName) {
        synchronized (mPackages) {
            updatePackageLP(BEnvironment.getAppDir(packageName));
        }
    }
    private void updatePackageLP(File app) {
        BProcessManagerService.get().killAllByPackageName(packageName);
        BProcessManagerService.get().killAllByPackageName(packageName);
    }
}
"""

ACTIVITY_STACK_FIXTURE = """class ActivityStack {
    private boolean hasLiveVirtualProcess(TaskRecord taskRecord, int userId, String packageName) {
        List<ProcessRecord> current = BProcessManagerService.get().getPackageProcessAsUser(packageName, userId);
        return current != null;
    }
}
"""

ACTIVITY_FIXTURE = """class BActivityManagerService {
    public Intent sendBroadcast(Intent intent, String resolvedType, int userId) throws RemoteException {
        BProcessManagerService.get().findProcessRecord(packageName, processName, userId);
        return intent;
    }
    public void scheduleBroadcastReceiver(Intent intent, PendingResultData pendingResultData, int userId) throws RemoteException {
        BProcessManagerService.get().findProcessRecord(packageName, processName, userId);
    }
    public void onActivityCreated(int taskId, IBinder token, IBinder activityRecord) throws RemoteException {
        BProcessManagerService.get().findProcessByPid(Binder.getCallingPid());
    }
    public void onActivityResumed(IBinder token) throws RemoteException {
        BProcessManagerService.get().findProcessByPid(Binder.getCallingPid());
    }
    public void onActivityDestroyed(IBinder token) throws RemoteException {
        BProcessManagerService.get().findProcessByPid(Binder.getCallingPid());
    }
    public void onFinishActivity(IBinder token) throws RemoteException {
        BProcessManagerService.get().findProcessByPid(Binder.getCallingPid());
    }
    public RunningAppProcessInfo getRunningAppProcesses(String callerPackage, int userId) throws RemoteException {
        BProcessManagerService.get().getPackageProcessAsUser(callerPackage, userId);
        return result;
    }
    public IBinder peekService(Intent intent, String resolvedType, int userId) throws RemoteException {
        UserSpace userSpace = getOrCreateSpaceLocked(userId);
        synchronized (userSpace.mActiveServices) {
            return userSpace.mActiveServices.peekService(intent, resolvedType, userId);
        }
    }
    public RunningServiceInfo getRunningServices(String callerPackage, int userId) throws RemoteException {
        return userSpace.mActiveServices.getRunningServiceInfo(callerPackage, userId);
    }
}
"""

JOB_FIXTURE = """class BJobManagerService {
    public JobInfo schedule(JobInfo info, int userId) throws RemoteException {
        BProcessManagerService.get().findProcessRecord(packageName, processName, userId);
        return info;
    }
}
"""

ACTIVE_FIXTURE = """class ActiveServices {
    public RunningServiceInfo getRunningServiceInfo(String callerPackage, int userId) {
        BProcessManagerService.get().findProcessRecord(callerPackage, processName, userId);
        return result;
    }
    public IBinder peekService(Intent intent, String resolvedType, int userId) {
        BProcessManagerService.get().findProcessRecord(packageName, processName, userId);
        return null;
    }
}
"""

NOTIFICATION_FIXTURE = """class BNotificationManagerService {
    public void deletePackageNotification(String packageName, int userId) {
        NotificationRecord notificationRecord = getNotificationRecord(packageName, userId);
        mRealNotificationManager.deleteNotificationChannelGroup(blackGroupId);
        mRealNotificationManager.deleteNotificationChannel(blackChannelId);
        String prefix = getHostTagPrefix(packageName, userId);
        for (StatusBarNotification item : active) {
            if (item.getTag() != null && item.getTag().startsWith(prefix)) {
                mRealNotificationManager.cancel(item.getTag(), item.getId());
            }
        }
        removeNotificationRecord(packageName, userId);
    }
    private String getHostTagPrefix(String packageName, int userId) {
        return "vv:" + userId + ":" + packageName + ":";
    }
    public NotificationChannel getNotificationChannel(String channelId, int userId) throws RemoteException {
        return BProcessManagerService.get().findProcessByPid(getCallingPid()).channel;
    }
    public void createNotificationChannel(NotificationChannel notificationChannel, int userId) {
        BProcessManagerService.get().findProcessByPid(getCallingPid());
    }
    public void deleteNotificationChannel(String channelId, int userId) {
        BProcessManagerService.get().findProcessByPid(getCallingPid());
    }
    public void createNotificationChannelGroup(NotificationChannelGroup notificationChannelGroup, int userId) {
        BProcessManagerService.get().findProcessByPid(getCallingPid());
    }
    public void deleteNotificationChannelGroup(String groupId, int userId) {
        BProcessManagerService.get().findProcessByPid(getCallingPid());
    }
    public void enqueueNotificationWithTag(int id, String tag, Notification notification, int userId) {
        BProcessManagerService.get().findProcessByPid(Binder.getCallingPid());
    }
    public void cancelNotificationWithTag(int id, String tag, int userId) throws RemoteException {
        BProcessManagerService.get().findProcessByPid(Binder.getCallingPid());
    }
}
"""

SYSTEM_PROVIDER_FIXTURE = """class SystemCallProvider {
    private Bundle validateVeyraWorker(Bundle extras) {
        if (!isDefaultHostProcessCaller(context, hostCallerPid)) return null;
        int workerPid = extras.getInt("workerPid", -1);
        ProcessRecord record = BProcessManagerService.get().findProcessByPid(workerPid);
        if (record == null || record.pid != workerPid) return null;
        if (!packageName.equals(record.getPackageName()) || userId != record.userId
                || (expectedProcessName != null && !expectedProcessName.equals(record.processName))) return null;
        response.putInt("processId", workerPid);
        return response;
    }
}
"""

REMOVE_USER_FIXTURE = """class RemoveUserExecutor {
    public int exec(BPackageSettings ps, InstallOption option, int userId) {
        if (!isSafeDirectoryPath(dataRoots[i], directory)) return -1;
        FileUtils.deleteDir(directory);
        if (directory.exists()) return -1;
        BNotificationManagerService.get().deletePackageNotification(packageName, userId);
        return 0;
    }
}
"""

PROCESS_RECORD_FIXTURE = """class ProcessRecord {
    int pid;
    public void kill() {
        if (pid > 0) {
            try {
                Process.killProcess(pid);
            } catch (Throwable ignored) {
            }
        }
    }
}
"""

ACCOUNT_FIXTURE = """class BAccountManagerService {
    private String getCallingPackageName() {
        ProcessRecord processByPid = BProcessManagerService.get().findProcessByPid(Binder.getCallingPid());
        return processByPid.getPackageName();
    }
}
"""

FIXTURES = {
    PROCESS_PATH: PROCESS_FIXTURE,
    PACKAGE_PATH: PACKAGE_FIXTURE,
    SETTINGS_PATH: SETTINGS_FIXTURE,
    ACTIVITY_PATH: ACTIVITY_FIXTURE,
    ACTIVITY_STACK_PATH: ACTIVITY_STACK_FIXTURE,
    JOB_PATH: JOB_FIXTURE,
    ACTIVE_PATH: ACTIVE_FIXTURE,
    NOTIFICATION_PATH: NOTIFICATION_FIXTURE,
    REMOVE_USER_PATH: REMOVE_USER_FIXTURE,
    ACCOUNT_PATH: ACCOUNT_FIXTURE,
    PROCESS_RECORD_PATH: PROCESS_RECORD_FIXTURE,
    SYSTEM_PROVIDER_PATH: SYSTEM_PROVIDER_FIXTURE,
}


class ProcessManagerCallGraphAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for relative, content in FIXTURES.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def read(self, relative):
        return (self.root / relative).read_text(encoding="utf-8")

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def audit(self):
        return prepare.audit_process_manager_call_graph(str(self.root))

    def test_inventory_passes_and_all_fixture_sources_remain_byte_identical(self):
        # The only newly approved findProcessByPid caller is the :black worker-auth
        # endpoint, and the audit must validate the host-process guard before lookup.
        source = self.read(SYSTEM_PROVIDER_PATH)
        body = prepare._extract_unique_java_method(
            source,
            "private Bundle validateVeyraWorker(Bundle extras)",
            "SystemCallProvider.validateVeyraWorker",
        )
        self.assertLess(
            body.index("isDefaultHostProcessCaller(context, hostCallerPid)"),
            body.index("BProcessManagerService.get().findProcessByPid(workerPid)"),
        )
        self.assertIn("record.getPackageName()", body)
        self.assertIn("record.userId", body)
        self.assertIn("record.processName", body)
        self.assertIn('response.putInt("processId", workerPid)', body)
        before = {
            relative: (self.root / relative).read_bytes()
            for relative in FIXTURES
        }
        self.audit()
        after = {
            relative: (self.root / relative).read_bytes()
            for relative in FIXTURES
        }
        self.assertEqual(before, after)

    def test_unexpected_direct_process_map_owner_fails_closed(self):
        extra = self.root / "Bcore/src/main/java/unexpected/Unexpected.java"
        extra.parent.mkdir(parents=True, exist_ok=True)
        extra.write_text(
            "class Unexpected { Object value = mProcessMap.get(1); }\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(RuntimeError, "mProcessMap owner/access"):
            self.audit()

    def test_missing_caller_reference_fails_closed(self):
        changed = self.read(PACKAGE_PATH).replace(
            "BProcessManagerService.get().killPackageAsUser(packageName, userId);",
            "return;",
            1,
        )
        self.write(PACKAGE_PATH, changed)
        with self.assertRaisesRegex(RuntimeError, "caller inventory changed"):
            self.audit()

    def test_process_manager_signature_drift_fails_closed(self):
        changed = self.read(PROCESS_PATH).replace(
            "public ProcessRecord findProcessByPid(int pid)",
            "public ProcessRecord findProcessByPid(long pid)",
            1,
        )
        self.write(PROCESS_PATH, changed)
        with self.assertRaisesRegex(RuntimeError, "signature missing or duplicated"):
            self.audit()

    def test_map_reader_monitor_context_change_fails_closed(self):
        changed = self.read(PROCESS_PATH).replace(
            "public ProcessRecord findProcessRecord(String packageName, String processName, int userId) {\n"
            "        synchronized (mProcessMap) {",
            "public ProcessRecord findProcessRecord(String packageName, String processName, int userId) {\n"
            "        if (mProcessMap != null) {",
            1,
        )
        self.write(PROCESS_PATH, changed)
        with self.assertRaisesRegex(RuntimeError, "source anchor missing or duplicated"):
            self.audit()


    def test_get_app_id_lock_boundary_change_fails_closed(self):
        changed = self.read(PACKAGE_PATH).replace(
            "    public int getAppId(String packageName) {\n"
            "        BPackageSettings bPackageSettings = mPackages.get(packageName);",
            "    public int getAppId(String packageName) {\n"
            "        synchronized (mPackages) {\n"
            "            BPackageSettings bPackageSettings = mPackages.get(packageName);",
            1,
        )
        self.write(PACKAGE_PATH, changed)
        with self.assertRaisesRegex(RuntimeError, "getAppId gained an mPackages monitor"):
            self.audit()


    def test_unreviewed_additional_process_kill_call_fails_closed(self):
        changed = self.read(PROCESS_PATH).replace(
            "            int appId = BPackageManagerService.get().getAppId(packageName);",
            "            int appId = BPackageManagerService.get().getAppId(packageName);\n"
            "            record.kill();",
            1,
        )
        self.write(PROCESS_PATH, changed)
        with self.assertRaisesRegex(RuntimeError, "ProcessRecord.kill call inventory changed"):
            self.audit()

    def test_process_record_kill_boundary_signature_drift_fails_closed(self):
        changed = self.read(PROCESS_RECORD_PATH).replace(
            "public void kill()",
            "public void stop()",
            1,
        )
        self.write(PROCESS_RECORD_PATH, changed)
        with self.assertRaisesRegex(RuntimeError, "signature missing or duplicated"):
            self.audit()

    def test_unreviewed_provider_boundary_inside_process_lock_fails_closed(self):
        changed = self.read(PROCESS_PATH).replace(
            "Map<String, ProcessRecord> bProcess = mProcessMap.get(buid);",
            "Map<String, ProcessRecord> bProcess = mProcessMap.get(buid);\n"
            "            ProviderCall.callSafely(\"unexpected\", \"binder\", null, null);",
            1,
        )
        self.write(PROCESS_PATH, changed)
        with self.assertRaisesRegex(RuntimeError, "external/Binder/process boundary"):
            self.audit()


    def test_per_process_proc_delete_cannot_bypass_path_guard(self):
        changed = self.read(PROCESS_PATH).replace(
            "if (!isSafeProcDirectory(root, procDirectory)) {\n"
            "            return;\n"
            "        }",
            "if (true) {\n            return;\n        }",
            1,
        )
        self.assertNotEqual(changed, self.read(PROCESS_PATH))
        self.write(PROCESS_PATH, changed)
        with self.assertRaises(RuntimeError):
            self.audit()

    def test_system_ready_proc_root_delete_requires_path_guard(self):
        source = self.read(PROCESS_PATH)
        old_ready_prefix = (
            "File procDirectory = BEnvironment.getProcDir();\n"
            "        if (!isSafeProcDirectory(root, procDirectory)) {\n"
            "            return;\n"
            "        }"
        )
        new_ready_prefix = (
            "File procDirectory = BEnvironment.getProcDir();\n"
            "        if (true) {\n"
            "            return;\n"
            "        }"
        )
        self.assertEqual(source.count(old_ready_prefix), 1)
        changed = source.replace(old_ready_prefix, new_ready_prefix, 1)
        self.assertNotEqual(changed, source)
        # Keep the per-Clone removeProc guard intact; only systemReady is mutated.
        self.assertIn(
            "File procDirectory = BEnvironment.getProcDir(record.bpid);\n"
            "        if (!isSafeProcDirectory(root, procDirectory)) {",
            changed,
        )
        self.write(PROCESS_PATH, changed)
        with self.assertRaises(RuntimeError):
            self.audit()

    def test_ancestor_symlink_rejection_is_required(self):
        changed = self.read(PROCESS_PATH).replace(
            "if (FileUtils.isSymlink(ancestor)) return false;",
            "if (ancestor == null) return false;",
            1,
        )
        self.assertNotEqual(changed, self.read(PROCESS_PATH))
        self.write(PROCESS_PATH, changed)
        with self.assertRaisesRegex(RuntimeError, "canonical containment and symlink guard"):
            self.audit()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ProcessManagerCallGraphAuditTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("Stage 8.53 Process Manager call-graph source audit: PASS")
