#!/usr/bin/env python3
"""Stage 9.74 contracts for API-30 PackageInstaller smoke gating."""
from pathlib import Path
import os
import tempfile
import re
import subprocess
import unittest
from unittest.mock import patch
import importlib.util

ROOT = Path(__file__).resolve().parents[1]
RUNNER = (ROOT / "scripts/run_provider_fixture_arm64_emulator.sh").read_text()
PREFLIGHT = (ROOT / "scripts/run_dual_apk_provider_fixture_preflight.sh").read_text()
WORKFLOW = (ROOT / ".github/workflows/provider-caller-security-fixture.yml").read_text()
SMOKE_BUILDER = (ROOT / "scripts/create_provider_fixture_install_smoke_apk.py").read_text()
SPEC = (ROOT / "docs/STAGE_9_74_ANDROID_11_PACKAGEINSTALLER_REPAIR.md").read_text()
PACKAGE_SERVICE_HELPER = (ROOT / "scripts/wait_for_android_package_service.py").read_text()
PACKAGE_SERVICE_SPEC = importlib.util.spec_from_file_location(
    "package_service_probe", ROOT / "scripts/wait_for_android_package_service.py"
)
PACKAGE_SERVICE_MODULE = importlib.util.module_from_spec(PACKAGE_SERVICE_SPEC)
PACKAGE_SERVICE_SPEC.loader.exec_module(PACKAGE_SERVICE_MODULE)
SMOKE_SPEC = importlib.util.spec_from_file_location(
    "smoke_builder", ROOT / "scripts/create_provider_fixture_install_smoke_apk.py"
)
SMOKE_MODULE = importlib.util.module_from_spec(SMOKE_SPEC)
SMOKE_SPEC.loader.exec_module(SMOKE_MODULE)


class Stage974PackageInstallerRepairTests(unittest.TestCase):
    def test_api30_google_apis_arm64_image_is_explicit(self):
        self.assertIn("system-images;android-30;google_apis;arm64-v8a", RUNNER)
        self.assertIn('API_LEVEL" == "30"', RUNNER)
        self.assertIn('DEVICE_ABI" == "arm64-v8a"', RUNNER)

    def test_smoke_apk_is_code_free_and_signed_with_private_password_file(self):
        self.assertIn('android:hasCode="false"', SMOKE_BUILDER)
        self.assertIn("securityFixtureCallerStorePassword", SMOKE_BUILDER)
        self.assertIn('"--ks-pass", "file:" + str(password_file)', SMOKE_BUILDER)
        self.assertIn('"--key-pass", "file:" + str(password_file)', SMOKE_BUILDER)
        self.assertNotIn('"--ks-pass", "pass:', SMOKE_BUILDER)
        self.assertIn("0o600", SMOKE_BUILDER)
        self.assertIn("write_apksigner_password_file(password_file, password)", SMOKE_BUILDER)
        self.assertIn("smoke_contains_code=false", SMOKE_BUILDER)

    def test_apksigner_password_file_has_two_newline_terminated_entries_and_private_mode(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "passwords.txt"
            secret = "synthetic-fixture-secret"
            SMOKE_MODULE.write_apksigner_password_file(path, secret)
            self.assertEqual(path.read_bytes(), (secret + "\n" + secret + "\n").encode())
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 2)

    def test_package_service_health_gate_runs_after_smoke_build_and_before_install(self):
        build = PREFLIGHT.index("create_provider_fixture_install_smoke_apk.py")
        service_gate = PREFLIGHT.index("wait_for_android_package_service.py")
        smoke_install = PREFLIGHT.index('install --no-streaming "$SMOKE_APK"')
        host_install = PREFLIGHT.index('install --no-streaming -t -r "$HOST_APK"')
        self.assertLess(build, service_gate)
        self.assertLess(service_gate, smoke_install)
        self.assertLess(smoke_install, host_install)
        self.assertIn("Android Package Manager service is unavailable; smoke install is forbidden", PREFLIGHT)
        self.assertIn('base + ["service", "check", "package"]', PACKAGE_SERVICE_HELPER)
        self.assertIn("cmd", PACKAGE_SERVICE_HELPER)
        self.assertIn("system_server_package_logcat", PACKAGE_SERVICE_HELPER)

    def test_package_service_probe_requires_both_binder_and_cmd_responses(self):
        with patch.object(PACKAGE_SERVICE_MODULE, "run_command",
                          side_effect=[(0, "Service package: found"), (0, "package:android")]):
            ready, service, cmd = PACKAGE_SERVICE_MODULE.probe("adb", "emulator-5554")
        self.assertTrue(ready)
        self.assertIn("found", service)
        self.assertIn("package:", cmd)

        with patch.object(PACKAGE_SERVICE_MODULE, "run_command",
                          side_effect=[(0, "Service package: not found"), (0, "package:android")]):
            ready, _, _ = PACKAGE_SERVICE_MODULE.probe("adb", "emulator-5554")
        self.assertFalse(ready)

    def test_signer_failure_surfaces_bounded_stdout_stderr_and_redacts_secret(self):
        failure = subprocess.CalledProcessError(
            2, ["apksigner", "--ks-pass", "file:/private/path"],
            output="stdout diagnostic", stderr="bad keystore password: fixture-secret"
        )
        with patch.object(SMOKE_MODULE.subprocess, "run", side_effect=failure):
            with self.assertRaises(RuntimeError) as caught:
                SMOKE_MODULE.run(["apksigner"], redactions=("fixture-secret",))
        message = str(caught.exception)
        self.assertIn("stdout diagnostic", message)
        self.assertIn("bad keystore password", message)
        self.assertIn("[REDACTED]", message)
        self.assertNotIn("fixture-secret", message)
        self.assertNotIn("/private/path", message)

    def test_signer_failure_diagnostics_are_bounded(self):
        failure = subprocess.CalledProcessError(2, ["apksigner"], stderr="x" * 6000)
        with patch.object(SMOKE_MODULE.subprocess, "run", side_effect=failure):
            with self.assertRaises(RuntimeError) as caught:
                SMOKE_MODULE.run(["apksigner"])
        self.assertLessEqual(len(str(caught.exception)), 4100)

    def test_smoke_install_is_first_and_blocks_host_caller_install_on_failure(self):
        build = PREFLIGHT.index("create_provider_fixture_install_smoke_apk.py")
        smoke_install = PREFLIGHT.index('install --no-streaming "$SMOKE_APK"')
        host_install = PREFLIGHT.index('install --no-streaming -t -r "$HOST_APK"')
        caller_install = PREFLIGHT.index('install --no-streaming -r "$CALLER_APK"')
        self.assertLess(build, smoke_install)
        self.assertLess(smoke_install, host_install)
        self.assertLess(smoke_install, caller_install)
        self.assertIn("Synthetic PackageInstaller smoke install failed; Host/Caller install is forbidden", PREFLIGHT)

    def test_smoke_uid_must_be_one_numeric_record_and_uninstall_must_pass(self):
        self.assertIn("re.fullmatch(r", PREFLIGHT)
        self.assertIn("smoke_uid=", PREFLIGHT)
        self.assertIn("smoke_uninstall=PASS", PREFLIGHT)
        self.assertIn("SMOKE_ATTEMPTED=1", PREFLIGHT)
        self.assertIn('uninstall com.veyravault.securityfixture.installsmoke', PREFLIGHT)

    def test_host_and_caller_install_attempts_are_cleaned_even_on_partial_failure(self):
        host_attempt = PREFLIGHT.index("HOST_INSTALLED=1")
        host_install = PREFLIGHT.index('install --no-streaming -t -r "$HOST_APK"')
        caller_attempt = PREFLIGHT.index("CALLER_INSTALLED=1")
        caller_install = PREFLIGHT.index('install --no-streaming -r "$CALLER_APK"')
        self.assertLess(host_attempt, host_install)
        self.assertLess(caller_attempt, caller_install)

    def test_uid_verification_precedes_activity_launch_and_provider_call_is_forbidden(self):
        uid_check = PREFLIGHT.index("verify_provider_fixture_uids.py")
        host_start = PREFLIGHT.index('am start -W -n "$HOST_ACTIVITY"')
        caller_start = PREFLIGHT.index('am start -W -n "$CALLER_ACTIVITY"')
        self.assertLess(uid_check, host_start)
        self.assertLess(uid_check, caller_start)
        self.assertIn("No ContentProvider.call or _Black_|_init_process_ request was sent", PREFLIGHT)
        self.assertNotRegex(PREFLIGHT, r"\.call\(")

    def test_artifact_upload_includes_smoke_and_uid_evidence(self):
        self.assertIn("if: always()", WORKFLOW)
        self.assertIn("smoke-install.txt", WORKFLOW)
        self.assertIn("packages-with-uids.txt", WORKFLOW)
        self.assertIn("emulator-runtime.txt", WORKFLOW)

    def test_workflow_runs_stage974_contracts_before_fixture_preparation(self):
        contract = WORKFLOW.index("python3 scripts/test_stage_9_74_packageinstaller_repair.py")
        prepare = WORKFLOW.index("python3 scripts/prepare_security_fixture_workspace.py")
        self.assertLess(contract, prepare)

    def test_spec_keeps_t287_blocked_until_all_evidence_passes(self):
        self.assertIn("no T287", SPEC)
        self.assertIn("stdout/stderr", SPEC)
        self.assertIn("PackageInstaller", SPEC)
        self.assertIn("distinct numeric UIDs", SPEC)


if __name__ == "__main__":
    unittest.main(verbosity=2)
