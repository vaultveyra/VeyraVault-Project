#!/usr/bin/env python3
"""Test the read-only pinned Worker stale-ProcessRecord caller source audit."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREPARE_PATH = ROOT / "scripts" / "prepare_workspace.py"
SPEC = importlib.util.spec_from_file_location("veyravault_prepare_stage_850", PREPARE_PATH)
assert SPEC is not None and SPEC.loader is not None
prepare = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare)

BASE = Path("Bcore/src/main/java/top/niunaijun/blackbox/core/system/am")
FIXTURES = {
    "BActivityManagerService.java": """class BActivityManagerService {
    public Intent sendBroadcast(Intent intent, String resolvedType, int userId) throws RemoteException {
        for (ResolveInfo resolve : resolves) {
            ProcessRecord processRecord = BProcessManagerService.get().findProcessRecord(resolve.activityInfo.packageName, resolve.activityInfo.processName, userId);
            if (processRecord == null) {
                continue;
            }
            try {
                processRecord.bActivityThread.bindApplication();
            } catch (RemoteException e) {
                e.printStackTrace();
            }
        }
        return shadow;
    }

    public void scheduleBroadcastReceiver(Intent intent, PendingResultData pendingResultData, int userId) throws RemoteException {
        for (ResolveInfo resolve : resolves) {
            ProcessRecord processRecord = BProcessManagerService.get().findProcessRecord(resolve.activityInfo.packageName, resolve.activityInfo.processName, userId);
            if (processRecord != null) {
                ReceiverData data = new ReceiverData();
                data.intent = intent;
                data.activityInfo = resolve.activityInfo;
                data.data = pendingResultData;
                processRecord.bActivityThread.scheduleReceiver(data);
            }
        }
    }
}
""",
    "ActiveServices.java": """class ActiveServices {
    public IBinder peekService(Intent intent, String resolvedType, int userId) {
        ResolveInfo resolveInfo = resolveService(intent, resolvedType, userId);
        if (resolveInfo == null)
            return null;
        ProcessRecord processRecord = BProcessManagerService.get().findProcessRecord(resolveInfo.serviceInfo.packageName, resolveInfo.serviceInfo.processName, userId);
        if (processRecord == null)
            return null;
        try {
            return processRecord.bActivityThread.peekService(intent);
        } catch (RemoteException e) {
            e.printStackTrace();
        }
        return null;
    }
}
""",
    "BJobManagerService.java": """class BJobManagerService {
    public JobInfo schedule(JobInfo info, int userId) throws RemoteException {
        ComponentName componentName = info.getService();
        ServiceInfo serviceInfo = resolve(componentName, userId);
        ProcessRecord processRecord = BProcessManagerService.get().findProcessRecord(serviceInfo.packageName, serviceInfo.processName, userId);
        if (processRecord == null) {
            processRecord = BProcessManagerService.get().
                    startProcessLocked(serviceInfo.packageName, serviceInfo.processName, userId, -1, Binder.getCallingPid());
            if (processRecord == null) {
                throw new RuntimeException("Unable to create Process " + serviceInfo.processName);
            }
        }
        return scheduleJob(processRecord, info, serviceInfo);
    }
}
""",
}


class WorkerStaleRecordCallerAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.files = {}
        for name, content in FIXTURES.items():
            path = self.root / BASE / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            self.files[name] = path

    def tearDown(self):
        self.temp.cleanup()

    def snapshot(self):
        return {name: path.read_bytes() for name, path in self.files.items()}

    def run_audit(self):
        return prepare.audit_worker_stale_record_call_sites(str(self.root))

    def test_all_four_caller_contracts_are_detected_read_only(self):
        before = self.snapshot()
        self.run_audit()
        self.assertEqual(before, self.snapshot())

    def test_missing_lookup_fails_closed_without_writing(self):
        path = self.files["BActivityManagerService.java"]
        path.write_text(path.read_text(encoding="utf-8").replace(
            "findProcessRecord(resolve.activityInfo.packageName, resolve.activityInfo.processName, userId)",
            "findOtherRecord(resolve.activityInfo.packageName, resolve.activityInfo.processName, userId)", 1
        ), encoding="utf-8")
        before = self.snapshot()
        with self.assertRaisesRegex(RuntimeError, "source contract changed"):
            self.run_audit()
        self.assertEqual(before, self.snapshot())

    def test_missing_null_guard_fails_closed_without_writing(self):
        path = self.files["BActivityManagerService.java"]
        path.write_text(path.read_text(encoding="utf-8").replace(
            "if (processRecord == null) {\n                continue;\n            }",
            "if (processRecord == null) {\n                return shadow;\n            }", 1
        ), encoding="utf-8")
        before = self.snapshot()
        with self.assertRaisesRegex(RuntimeError, "source contract changed"):
            self.run_audit()
        self.assertEqual(before, self.snapshot())

    def test_changed_schedule_receiver_target_fails_closed(self):
        path = self.files["BActivityManagerService.java"]
        path.write_text(path.read_text(encoding="utf-8").replace(
            "processRecord.bActivityThread.scheduleReceiver(data);",
            "processRecord.bActivityThread.stopService(intent);", 1
        ), encoding="utf-8")
        before = self.snapshot()
        with self.assertRaisesRegex(RuntimeError, "source contract changed"):
            self.run_audit()
        self.assertEqual(before, self.snapshot())

    def test_altered_exception_handling_fails_closed(self):
        path = self.files["ActiveServices.java"]
        path.write_text(path.read_text(encoding="utf-8").replace(
            "catch (RemoteException e) {\n            e.printStackTrace();\n        }",
            "catch (RemoteException e) {\n            return null;\n        }", 1
        ), encoding="utf-8")
        before = self.snapshot()
        with self.assertRaisesRegex(RuntimeError, "source contract changed"):
            self.run_audit()
        self.assertEqual(before, self.snapshot())


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(WorkerStaleRecordCallerAuditTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("Stage 8.50 Worker stale-record caller source audit: PASS")
