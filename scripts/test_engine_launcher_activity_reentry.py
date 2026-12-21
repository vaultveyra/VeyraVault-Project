#!/usr/bin/env python3
"""Fail-closed contract for the pinned Engine LauncherActivity re-entry patch."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATCH_PATH = ROOT / "scripts" / "patch_engine_launcher_activity_reentry.py"
PREPARE_PATH = ROOT / "scripts" / "prepare_workspace.py"
BUILD_WORKFLOW = ROOT / ".github" / "workflows" / "build-and-audit.yml"
E2E_WORKFLOW = ROOT / ".github" / "workflows" / "split-apk-engine-e2e.yml"
INSTRUMENTATION = ROOT / "app" / "src" / "androidTest" / "java" / "com" / "veyravault" / "space" / "core" / "SplitApkEngineEndToEndInstrumentationTest.java"

SPEC = importlib.util.spec_from_file_location("launcher_activity_reentry_patch", PATCH_PATH)
assert SPEC is not None and SPEC.loader is not None
patch = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(patch)

PATCHED_FIXTURE = r'''class LauncherActivity extends Activity {
    // VEYRAVAULT_LAUNCHER_ACTIVITY_REENTRY_V1
    private static final String KEY_REQUEST_ID = "launch_request_id";
    private static final java.util.LinkedHashSet<String> CONSUMED_REQUEST_IDS =
            new java.util.LinkedHashSet<>();
    private static final java.util.concurrent.ExecutorService LAUNCH_EXECUTOR =
            java.util.concurrent.Executors.newSingleThreadExecutor();
    private static final Object REQUEST_LOCK = new Object();
    private static final int REQUEST_QUEUED = 0;
    private static final int REQUEST_DISPATCHING = 1;
    private static final java.util.Map<String, LaunchRequest> REQUESTS =
            new java.util.HashMap<>();
    private static final class LaunchRequest { int state; }
    private static boolean dispatchScheduled;
    private boolean suppressNextResumeFinish;
    private volatile boolean pausedAfterDispatch;
    private void restoreRequestState(String requestId) {
        LaunchRequest pending = requestId == null ? null : REQUESTS.get(requestId);
        suppressNextResumeFinish = pending != null
                && (pending.state == REQUEST_QUEUED
                    || pending.state == REQUEST_DISPATCHING);
    }
    private boolean consumeLaunchEnvelope(Intent intent, boolean first, boolean fresh) {
        return true;
    }
    private void dispatchNextIfReady() { }
    private void advanceLauncherState() { }
    protected void onNewIntent(Intent intent) {
        setIntent(intent);
        boolean accepted = consumeLaunchEnvelope(intent, false, true);
        String requestId = intent == null ? null : intent.getStringExtra(KEY_REQUEST_ID);
        synchronized (REQUEST_LOCK) {
            LaunchRequest pending = requestId == null ? null : REQUESTS.get(requestId);
            suppressNextResumeFinish = accepted && pending != null
                    && (pending.state == REQUEST_QUEUED
                        || pending.state == REQUEST_DISPATCHING);
        }
    }
    private void dispatch() {
        Slog.i(TAG, "VEYRAVAULT_LAUNCH_REQUEST_DUPLICATE");
        Slog.i(TAG, "VEYRAVAULT_LAUNCH_DISPATCH_BEGIN");
        Slog.i(TAG, "VEYRAVAULT_LAUNCH_DISPATCHED");
        Slog.e(TAG, "VEYRAVAULT_LAUNCH_DISPATCH_FAILED");
    }
    private java.lang.ref.WeakReference<LauncherActivity> CURRENT_ACTIVITY;
}
'''


class LauncherActivityReentryContractTests(unittest.TestCase):
    def test_pinned_source_identity_and_method_hashes_are_explicit(self):
        self.assertEqual(
            "a1956f63fe8fcf0a3d42a211c637194eea34a6aa",
            patch.EXPECTED_PINNED_BLOB_SHA,
        )
        self.assertEqual(5, len(patch.EXPECTED_METHOD_SHA256))
        self.assertIn("void onNewIntent(Intent intent)", patch.PATCHED_REQUIRED)
        self.assertIn("pending.state == REQUEST_QUEUED", patch.PATCHED_REQUIRED)
        self.assertIn("pending.state == REQUEST_DISPATCHING", patch.PATCHED_REQUIRED)
        self.assertIn("UUID.randomUUID()", patch.LAUNCH_REPLACEMENT)
        self.assertIn("launchIntent.filterEquals(candidateIntent)", patch.FIELD_REPLACEMENT)

    def test_generated_contract_is_accepted_and_idempotent(self):
        patch.validate_patched_source(PATCHED_FIXTURE)
        with tempfile.TemporaryDirectory() as temp:
            source_path = Path(temp) / patch.RELATIVE
            source_path.parent.mkdir(parents=True)
            source_path.write_text(PATCHED_FIXTURE, encoding="utf-8")
            before = source_path.read_bytes()
            patch.apply(temp)
            self.assertEqual(before, source_path.read_bytes())

    def test_completed_token_replay_does_not_suppress_finish(self):
        self.assertIn("suppressNextResumeFinish = accepted && pending != null", patch.ON_CREATE_REPLACEMENT + patch.DISPATCH_HELPERS)
        self.assertIn("pending.state == REQUEST_QUEUED", patch.ON_CREATE_REPLACEMENT + patch.DISPATCH_HELPERS)
        self.assertIn("pending.state == REQUEST_DISPATCHING", patch.ON_CREATE_REPLACEMENT + patch.DISPATCH_HELPERS)
        self.assertIn("CONSUMED_REQUEST_IDS.contains(requestId)", patch.DISPATCH_HELPERS)

    def test_legacy_thread_sleep_or_single_boolean_lifecycle_is_rejected(self):
        invalid = PATCHED_FIXTURE.replace(
            "    private void advanceLauncherState() { }",
            "    private void advanceLauncherState() { }\n    // Thread.sleep(100) is forbidden",
        )
        with self.assertRaisesRegex(RuntimeError, "Legacy race-prone"):
            patch.validate_patched_source(invalid)

    def test_pinned_source_drift_fails_closed_without_writing(self):
        drifted = """class LauncherActivity {\n    private boolean isRunning = false;\n    protected void onCreate(Bundle state) { /* changed upstream */ }\n}\n"""
        with tempfile.TemporaryDirectory() as temp:
            source_path = Path(temp) / patch.RELATIVE
            source_path.parent.mkdir(parents=True)
            source_path.write_text(drifted, encoding="utf-8")
            before = source_path.read_bytes()
            with self.assertRaisesRegex(RuntimeError, "source drift"):
                patch.apply(temp)
            self.assertEqual(before, source_path.read_bytes())

    def test_workspace_patch_order_and_ci_wiring_are_exact(self):
        prepare = PREPARE_PATH.read_text(encoding="utf-8")
        build = BUILD_WORKFLOW.read_text(encoding="utf-8")
        e2e = E2E_WORKFLOW.read_text(encoding="utf-8")
        launcher_resolution = prepare.index("apply_launcher_first_resolution(WORKSPACE)")
        reentry_patch = prepare.index("apply_launcher_activity_reentry(WORKSPACE)")
        bind_guards = prepare.index("apply_bind_application_guards(WORKSPACE)")
        self.assertLess(launcher_resolution, reentry_patch)
        self.assertLess(reentry_patch, bind_guards)
        self.assertIn("from patch_engine_launcher_activity_reentry import apply as apply_launcher_activity_reentry", prepare)
        self.assertIn("python3 scripts/test_engine_launcher_activity_reentry.py", build)
        self.assertGreaterEqual(e2e.count("scripts/patch_engine_launcher_activity_reentry.py"), 2)
        self.assertGreaterEqual(e2e.count("scripts/test_engine_launcher_activity_reentry.py"), 2)

    def test_existing_real_e2e_keeps_count_pid_and_profile_readback_gates(self):
        instrumentation = INSTRUMENTATION.read_text(encoding="utf-8")
        self.assertIn('waitForText(launchCounter, "2", 120);', instrumentation)
        self.assertIn("restartedProfileStatus.processId", instrumentation)
        self.assertIn("assertNotEquals(\"A real Worker restart must receive a new Binder PID\"", instrumentation)
        self.assertIn("waitForProfileRuntimeRebind(context, PACKAGE, cloneUserId", instrumentation)
        self.assertIn('restartedProfileStatus.statuses.get("localeTag")', instrumentation)
        self.assertIn('restartedProfileStatus.statuses.get("timeZoneId")', instrumentation)


    def test_stale_task_process_guard_is_wired_and_fail_closed(self):
        guard_path = ROOT / "scripts" / "patch_engine_stale_task_process_guard.py"
        spec = importlib.util.spec_from_file_location("stale_task_guard", guard_path)
        self.assertIsNotNone(spec)
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        prepare = PREPARE_PATH.read_text(encoding="utf-8")
        self.assertIn("apply_stale_task_process_guard(WORKSPACE)", prepare)
        self.assertIn("hasLiveVirtualProcess(taskRecord, userId, activityInfo.packageName)", guard.GUARD)
        self.assertIn("getPackageProcessAsUser(packageName, userId)", guard.HELPER)
        self.assertIn("live == recorded && live.pid > 0 && live.userId == userId", guard.HELPER)
        fixture = """package test;
import java.util.List;
class ProcessRecord { int pid; int userId; }
class ActivityRecord { boolean finished; int userId; ProcessRecord processRecord; Info info; }
class Info { String packageName; }
class TaskRecord { List<ActivityRecord> activities; }
class BProcessManagerService {
    static BProcessManagerService get() { return null; }
    List<ProcessRecord> getPackageProcessAsUser(String packageName, int userId) { return null; }
}
class ActivityInfo { String packageName; }
class ActivityStack {
    private void selectTask(TaskRecord taskRecord, int userId, ActivityInfo activityInfo) {
""" + guard.GUARD + """        if (taskRecord == null || taskRecord.needNewTask()) { }
    }
""" + guard.HELPER + """    private void finishAllActivity(int userId) { }
}
"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / guard.RELATIVE
            path.parent.mkdir(parents=True)
            path.write_text(fixture, encoding="utf-8")
            guard.apply(temp)
            once = path.read_bytes()
            guard.apply(temp)
            self.assertEqual(once, path.read_bytes())
            generated = path.read_text(encoding="utf-8")
            self.assertEqual(1, generated.count(guard.MARKER))
            self.assertEqual(1, generated.count("private boolean hasLiveVirtualProcess("))
            self.assertNotIn("\\n                        ||", generated)
            self.assertIn("activityInfo.packageName.equals(stale.info.packageName)", generated)
            self.assertIn("if (staleTargetActivityFound) {\\n                taskRecord = null;", generated)
            self.assertIn("stale != null && stale.userId == userId", generated)

    def test_stale_task_process_guard_rejects_upstream_drift(self):
        guard_path = ROOT / "scripts" / "patch_engine_stale_task_process_guard.py"
        spec = importlib.util.spec_from_file_location("stale_task_guard_drift", guard_path)
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / guard.RELATIVE
            path.parent.mkdir(parents=True)
            path.write_text("class ActivityStack { void changed() {} }", encoding="utf-8")
            before = path.read_bytes()
            with self.assertRaisesRegex(RuntimeError, "anchor drifted"):
                guard.apply(temp)
            self.assertEqual(before, path.read_bytes())

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(LauncherActivityReentryContractTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("LauncherActivity re-entry and CI contract: PASS")