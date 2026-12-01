#!/usr/bin/env python3
"""Stage 8.52: source-only audit of Worker PID-list mutation monitor contexts."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREPARE_PATH = ROOT / "scripts" / "prepare_workspace.py"
SPEC = importlib.util.spec_from_file_location("veyravault_prepare_stage_852", PREPARE_PATH)
assert SPEC is not None and SPEC.loader is not None
prepare = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare)

RELATIVE = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/"
    "BProcessManagerService.java"
)

FIXTURE = """class BProcessManagerService {
    final Object mProcessLock = new Object();
    final java.util.List<ProcessRecord> mPidsSelfLocked = new java.util.ArrayList<>();

    public ProcessRecord startProcessLocked(String packageName, String processName, int userId, int bpid, int callingPid) {
        synchronized (mProcessLock) {
            app.callingBUid = getBUidByPidOrPackageName(callingPid, packageName);
            mPidsSelfLocked.add(app);
            if (!initAppProcessL(app)) {
                mPidsSelfLocked.remove(app);
            }
        }
        return app;
    }

    public void onProcessDie(ProcessRecord record) {
        synchronized (mProcessLock) {
            mPidsSelfLocked.remove(record);
            removeProc(record);
        }
    }

    public void killAllByPackageName(String packageName) {
        synchronized (mProcessLock) {
            synchronized (mPidsSelfLocked) {
                java.util.List<ProcessRecord> tmp = new java.util.ArrayList<>(mPidsSelfLocked);
                for (ProcessRecord processRecord : mPidsSelfLocked) {
                    tmp.remove(processRecord);
                }
                mPidsSelfLocked.clear();
                mPidsSelfLocked.addAll(tmp);
            }
        }
    }

    public void killPackageAsUser(String packageName, int userId) {
        synchronized (mProcessLock) {
            mPidsSelfLocked.remove(value);
        }
    }

    public ProcessRecord findProcessByPid(int pid) {
        synchronized (mPidsSelfLocked) {
            for (ProcessRecord processRecord : mPidsSelfLocked) {
                if (processRecord.pid == pid) return processRecord;
            }
            return null;
        }
    }

    public int getBUidByPidOrPackageName(int pid, String packageName) {
        ProcessRecord callingProcess = findProcessByPid(pid);
        if (callingProcess == null) return 0;
        return callingProcess.buid;
    }
}
"""


class ProcessManagerPidLockAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / RELATIVE
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(FIXTURE, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def audit(self):
        return prepare.audit_process_manager_pid_list_lock_ownership(str(self.root))

    def test_inventory_passes_without_modifying_source(self):
        before = self.path.read_bytes()
        self.audit()
        self.assertEqual(before, self.path.read_bytes())

    def test_start_mutation_moved_outside_process_lock_fails_closed(self):
        original_start_block = """        synchronized (mProcessLock) {
            app.callingBUid = getBUidByPidOrPackageName(callingPid, packageName);
            mPidsSelfLocked.add(app);
            if (!initAppProcessL(app)) {
                mPidsSelfLocked.remove(app);
            }
        }
        return app;"""
        moved_start_block = """        synchronized (mProcessLock) {
            app.callingBUid = getBUidByPidOrPackageName(callingPid, packageName);
        }
        mPidsSelfLocked.add(app);
        if (!initAppProcessL(app)) {
            mPidsSelfLocked.remove(app);
        }
        return app;"""
        self.assertIn(original_start_block, FIXTURE)
        changed = FIXTURE.replace(original_start_block, moved_start_block, 1)
        self.assertNotEqual(changed, FIXTURE, "negative fixture mutation must change the source")
        self.path.write_text(changed, encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.audit()

    def test_bulk_path_missing_list_monitor_fails_closed(self):
        changed = FIXTURE.replace(
            "            synchronized (mPidsSelfLocked) {",
            "            if (true) {",
            1,
        )
        self.path.write_text(changed, encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.audit()

    def test_pid_reader_missing_list_monitor_fails_closed(self):
        changed = FIXTURE.replace(
            "        synchronized (mPidsSelfLocked) {\n            for (ProcessRecord processRecord : mPidsSelfLocked) {",
            "        if (true) {\n            for (ProcessRecord processRecord : mPidsSelfLocked) {",
            1,
        )
        self.path.write_text(changed, encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.audit()

    def test_untracked_new_writer_fails_closed(self):
        changed = FIXTURE.replace(
            "\n}\n",
            "\n    public void unexpectedWriter() { mPidsSelfLocked.clear(); }\n}\n",
            1,
        )
        self.path.write_text(changed, encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "write inventory changed"):
            self.audit()

    def test_method_signature_drift_fails_closed(self):
        changed = FIXTURE.replace(
            "public void onProcessDie(ProcessRecord record)",
            "public void onProcessDie(Object record)",
            1,
        )
        self.path.write_text(changed, encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "signature missing or duplicated"):
            self.audit()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ProcessManagerPidLockAuditTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("Stage 8.52 Process Manager PID-list source audit: PASS")
