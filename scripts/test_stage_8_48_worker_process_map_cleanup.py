#!/usr/bin/env python3
"""Test the pinned Engine Worker process-map composite-key hardening transformation."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREPARE_PATH = ROOT / "scripts" / "prepare_workspace.py"
SPEC = importlib.util.spec_from_file_location("veyravault_prepare_stage_848", PREPARE_PATH)
assert SPEC is not None and SPEC.loader is not None
prepare = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare)

BASE = Path("Bcore/src/main/java/top/niunaijun/blackbox")
RELATIVE = "core/system/BProcessManagerService.java"
FIXTURE = """package top.niunaijun.blackbox.core.system;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import top.niunaijun.blackbox.core.system.user.BUserHandle;
import top.niunaijun.blackbox.core.env.BEnvironment;
import top.niunaijun.blackbox.utils.FileUtils;
import java.io.File;
import java.io.IOException;

public class BProcessManagerService {
    private final Map<Integer, Map<String, ProcessRecord>> mProcessMap = new HashMap<>();
    private final Object mProcessLock = new Object();
    private final List<ProcessRecord> mPidsSelfLocked = new java.util.ArrayList<>();

    public void onProcessDie(ProcessRecord record) {
        synchronized (mProcessLock) {
            record.kill();
            Map<String, ProcessRecord> process = mProcessMap.get(record.buid);
            if (process != null) {
                process.remove(record.processName);
                if (process.isEmpty()) {
                    mProcessMap.remove(record.buid);
                }
            }
            mPidsSelfLocked.remove(record);
            removeProc(record);
        }
    }

    public void killAllByPackageName(String packageName) {
        synchronized (mProcessLock) {
            synchronized (mPidsSelfLocked) {
                List<ProcessRecord> tmp = new java.util.ArrayList<>(mPidsSelfLocked);
                int appId = getAppId(packageName);
                for (ProcessRecord processRecord : mPidsSelfLocked) {
                    int appId1 = BUserHandle.getAppId(processRecord.buid);
                    if (appId == appId1) {
                        mProcessMap.remove(processRecord.buid);
                        tmp.remove(processRecord);
                        processRecord.kill();
                    }
                }
                mPidsSelfLocked.clear();
                mPidsSelfLocked.addAll(tmp);
            }
        }
    }

    public ProcessRecord findProcessRecord(String packageName, String processName, int userId) {
        synchronized (mProcessMap) {
            int appId = getAppId(packageName);
            int buid = BUserHandle.getUid(userId, appId);
            Map<String, ProcessRecord> processRecordMap = mProcessMap.get(buid);
            if (processRecordMap == null) return null;
            return processRecordMap.get(processName);
        }
    }

    private int getAppId(String packageName) { return 10042; }
    private static void createProc(ProcessRecord record) {
        File cmdline = new File(BEnvironment.getProcDir(record.bpid), "cmdline");
        try {
            FileUtils.writeToFile(record.processName.getBytes(), cmdline);
        } catch (IOException ignored) {
        }
    }

    private static void removeProc(ProcessRecord record) {
        FileUtils.deleteDir(BEnvironment.getProcDir(record.bpid));
    }

    @Override
    public void systemReady() {
        FileUtils.deleteDir(BEnvironment.getProcDir());
    }
}
"""


class WorkerProcessMapCleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / BASE / RELATIVE
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(FIXTURE, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def read(self):
        return self.path.read_text(encoding="utf-8")

    def test_patch_uses_composite_uid_for_binder_death_and_bulk_cleanup(self):
        prepare.harden_worker_process_map_cleanup(str(self.root))
        source = self.read()
        self.assertIn("BUserHandle.getUid(record.userId, record.buid)", source)
        self.assertIn("process.get(record.processName) == record", source)
        self.assertIn("synchronized (mProcessMap)", source)
        self.assertIn("VEYRAVAULT_PROCESS_MAP_COMPOSITE_KEY_ON_DEATH", source)
        self.assertIn("VEYRAVAULT_PROCESS_MAP_COMPOSITE_KEY_BULK", source)
        self.assertEqual(source.count("removeProcessRecordFromMapLocked(record);"), 1)
        self.assertEqual(source.count("removeProcessRecordFromMapLocked(processRecord);"), 1)
        self.assertNotIn("mProcessMap.get(record.buid)", source)
        self.assertNotIn("mProcessMap.remove(processRecord.buid)", source)

    def test_composite_key_differs_for_nonzero_user_without_changing_app_id(self):
        app_id = 10042
        user_zero_key = 0 * 100000 + (app_id % 100000)
        user_seven_key = 7 * 100000 + (app_id % 100000)
        self.assertEqual(user_zero_key, app_id)
        self.assertNotEqual(user_seven_key, app_id)
        self.assertEqual(user_seven_key, 710042)
        prepare.harden_worker_process_map_cleanup(str(self.root))
        source = self.read()
        self.assertIn("ProcessRecord.buid intentionally remains appId", source)
        self.assertIn("BUserHandle.getUid(record.userId, record.buid)", source)

    def test_identity_guard_preserves_replacement_record_with_same_process_name(self):
        prepare.harden_worker_process_map_cleanup(str(self.root))
        source = self.read()
        self.assertIn(
            "if (process.get(record.processName) == record) {\n"
            "                process.remove(record.processName);\n"
            "            }",
            source,
        )

    def test_patch_is_idempotent(self):
        prepare.harden_worker_process_map_cleanup(str(self.root))
        before = self.read()
        prepare.harden_worker_process_map_cleanup(str(self.root))
        self.assertEqual(before, self.read())

    def test_fixture_includes_pinned_proc_creation_anchor(self):
        self.assertEqual(FIXTURE.count("import java.io.IOException;"), 1)
        self.assertEqual(FIXTURE.count("private static void createProc(ProcessRecord record)"), 1)
        self.assertEqual(FIXTURE.count("FileUtils.writeToFile(record.processName.getBytes(), cmdline);"), 1)

    def test_proc_cleanup_validates_root_and_ancestors_before_recursive_delete(self):
        prepare.harden_worker_proc_directory_cleanup(str(self.root))
        source = self.read()
        self.assertIn("VEYRAVAULT_SAFE_PROC_DIRECTORY_CLEANUP", source)
        self.assertIn("File root = BEnvironment.getVirtualRoot();", source)
        self.assertIn("File procDirectory = BEnvironment.getProcDir(record.bpid);", source)
        self.assertIn("isSafeProcDirectory(root, procDirectory)", source)
        self.assertIn("FileUtils.isSymlink(root)", source)
        self.assertIn("FileUtils.isSymlink(directory)", source)
        self.assertIn("FileUtils.isSymlink(ancestor)", source)
        self.assertIn("canonicalDirectory.getPath().startsWith(rootPrefix)", source)
        self.assertLess(
            source.index("if (!isSafeProcDirectory(root, procDirectory))"),
            source.index("FileUtils.deleteDir(procDirectory);")
        )
        self.assertIn("File procDirectory = BEnvironment.getProcDir();", source)
        self.assertIn("VEYRAVAULT_SAFE_PROC_DIRECTORY_CREATE", source)
        self.assertIn("isSafeProcDirectory(root, cmdline)", source)
        self.assertLess(
            source.index("if (!isSafeProcDirectory(root, cmdline))"),
            source.index("FileUtils.writeToFile(record.processName.getBytes(), cmdline);")
        )
        self.assertEqual(source.count("private static boolean isSafeProcDirectory("), 1)

    def test_proc_cleanup_patch_is_idempotent(self):
        prepare.harden_worker_proc_directory_cleanup(str(self.root))
        before = self.read()
        prepare.harden_worker_proc_directory_cleanup(str(self.root))
        self.assertEqual(before, self.read())

    def test_proc_cleanup_source_drift_fails_before_writing(self):
        changed = self.read().replace(
            "FileUtils.deleteDir(BEnvironment.getProcDir(record.bpid));",
            "FileUtils.deleteDir(new File(\"/unexpected\"));"
        )
        self.path.write_text(changed, encoding="utf-8")
        before = self.read()
        with self.assertRaisesRegex(RuntimeError, "methods changed"):
            prepare.harden_worker_proc_directory_cleanup(str(self.root))
        self.assertEqual(before, self.read())

    def test_unexpected_source_fails_closed_without_writing(self):
        self.path.write_text(FIXTURE.replace("mProcessMap.remove(processRecord.buid);", "// changed source"), encoding="utf-8")
        before = self.read()
        with self.assertRaisesRegex(RuntimeError, "layout changed"):
            prepare.harden_worker_process_map_cleanup(str(self.root))
        self.assertEqual(before, self.read())

    def test_partial_marker_fails_closed(self):
        self.path.write_text(FIXTURE + "\n// VEYRAVAULT_PROCESS_MAP_COMPOSITE_KEY_HELPER\n", encoding="utf-8")
        before = self.read()
        with self.assertRaisesRegex(RuntimeError, "Partially applied"):
            prepare.harden_worker_process_map_cleanup(str(self.root))
        self.assertEqual(before, self.read())


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(WorkerProcessMapCleanupTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("Stage 8.48 Worker process-map composite-key cleanup hardening: PASS")
