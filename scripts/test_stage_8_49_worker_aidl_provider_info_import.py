#!/usr/bin/env python3
"""Test the pinned Worker AIDL ProviderInfo import preparation transform."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREPARE_PATH = ROOT / "scripts" / "prepare_workspace.py"
SPEC = importlib.util.spec_from_file_location("veyravault_prepare_stage_849", PREPARE_PATH)
assert SPEC is not None and SPEC.loader is not None
prepare = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare)

BASE = Path("Bcore/src/main/aidl/top/niunaijun/blackbox/core")
RELATIVE = "IBActivityThread.aidl"
FIXTURE = """// IBActivityThread.aidl
package top.niunaijun.blackbox.core;

import android.os.IBinder;
import android.content.ComponentName;
import android.content.Intent;
import java.util.List;
import android.content.pm.ResolveInfo;
import android.content.pm.ActivityInfo;
import top.niunaijun.blackbox.entity.am.ReceiverData;

interface IBActivityThread {
    IBinder getActivityThread();
    void bindApplication();
    void restartJobService(String selfId);
    IBinder acquireContentProviderClient(in ProviderInfo providerInfo);
    IBinder peekService(in Intent intent);
    void stopService(in Intent componentName);
    void finishActivity(IBinder token);
    void handleNewIntent(IBinder token, in Intent intent);
    void scheduleReceiver(in ReceiverData data);
}
"""


class WorkerAidlProviderInfoImportTests(unittest.TestCase):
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

    def test_adds_framework_import_and_preserves_aidl_contract(self):
        prepare.harden_worker_aidl_provider_info_import(str(self.root))
        source = self.read()
        self.assertEqual(source.count("import android.content.pm.ProviderInfo;"), 1)
        self.assertEqual(source.count("VEYRAVAULT_AIDL_PROVIDER_INFO_IMPORT"), 1)
        self.assertIn("IBinder acquireContentProviderClient(in ProviderInfo providerInfo);", source)
        self.assertIn("void scheduleReceiver(in ReceiverData data);", source)

    def test_patch_is_idempotent(self):
        prepare.harden_worker_aidl_provider_info_import(str(self.root))
        before = self.read()
        prepare.harden_worker_aidl_provider_info_import(str(self.root))
        self.assertEqual(before, self.read())

    def test_unexpected_import_layout_fails_closed_without_writing(self):
        changed = FIXTURE.replace(
            "import android.content.pm.ActivityInfo;\n",
            "import android.content.pm.ActivityInfo; // unexpected\n",
        )
        self.path.write_text(changed, encoding="utf-8")
        before = self.read()
        with self.assertRaisesRegex(RuntimeError, "import layout changed"):
            prepare.harden_worker_aidl_provider_info_import(str(self.root))
        self.assertEqual(before, self.read())

    def test_changed_method_signature_fails_closed_without_writing(self):
        changed = FIXTURE.replace(
            "IBinder acquireContentProviderClient(in ProviderInfo providerInfo);",
            "IBinder acquireContentProviderClient(in Intent providerInfo);",
        )
        self.path.write_text(changed, encoding="utf-8")
        before = self.read()
        with self.assertRaisesRegex(RuntimeError, "signature changed"):
            prepare.harden_worker_aidl_provider_info_import(str(self.root))
        self.assertEqual(before, self.read())

    def test_partial_marker_fails_closed_without_writing(self):
        self.path.write_text(FIXTURE + "\n// VEYRAVAULT_AIDL_PROVIDER_INFO_IMPORT\n", encoding="utf-8")
        before = self.read()
        with self.assertRaisesRegex(RuntimeError, "Partially applied"):
            prepare.harden_worker_aidl_provider_info_import(str(self.root))
        self.assertEqual(before, self.read())

    def test_preexisting_unmarked_import_fails_closed(self):
        changed = FIXTURE.replace(
            "import android.content.pm.ActivityInfo;\n",
            "import android.content.pm.ActivityInfo;\nimport android.content.pm.ProviderInfo;\n",
        )
        self.path.write_text(changed, encoding="utf-8")
        before = self.read()
        with self.assertRaisesRegex(RuntimeError, "without VeyraVault marker"):
            prepare.harden_worker_aidl_provider_info_import(str(self.root))
        self.assertEqual(before, self.read())


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(WorkerAidlProviderInfoImportTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("Stage 8.49 Worker AIDL ProviderInfo import preparation: PASS")
