#!/usr/bin/env python3
"""Stage 9.73 contracts for UID proof, install mode and fixture keystore hygiene."""

import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT = (ROOT / "scripts/run_dual_apk_provider_fixture_preflight.sh").read_text()
PREPARE_PATH = ROOT / "scripts/prepare_security_fixture_workspace.py"
SPEC = (ROOT / "docs/STAGE_9_73_ARM64_FIXTURE_PREFLIGHT_HARDENING.md").read_text()


def load_prepare_module():
    spec = importlib.util.spec_from_file_location("stage_973_prepare_fixture", PREPARE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Stage973FixturePreflightTests(unittest.TestCase):
    def test_both_installs_are_non_streaming_and_no_streaming_retry_exists(self):
        self.assertIn('install --no-streaming -t -r "$HOST_APK"', PREFLIGHT)
        self.assertIn('install --no-streaming -r "$CALLER_APK"', PREFLIGHT)
        self.assertNotIn('install -t -r "$HOST_APK"', PREFLIGHT)
        self.assertNotIn('install -r "$CALLER_APK"', PREFLIGHT)
        self.assertIn("install_mode=non-streaming", PREFLIGHT)

    def test_numeric_uid_check_precedes_activity_launch_and_provider_preflight(self):
        uid_check = PREFLIGHT.index("verify_provider_fixture_uids.py")
        host_start = PREFLIGHT.index('am start -W -n "$HOST_ACTIVITY"')
        caller_start = PREFLIGHT.index('am start -W -n "$CALLER_ACTIVITY"')
        self.assertLess(uid_check, host_start)
        self.assertLess(uid_check, caller_start)
        uid_verifier = (ROOT / "scripts/verify_provider_fixture_uids.py").read_text()
        self.assertIn("distinct_uids=true", uid_verifier)
        self.assertIn("No ContentProvider.call", PREFLIGHT)

    def test_uid_parser_accepts_only_one_distinct_numeric_uid_per_package(self):
        from verify_provider_fixture_uids import parse_distinct_package_uids
        sample = (
            "package:com.veyravault.space.securityfixture uid:10123\n"
            "package:com.veyravault.securitycaller uid:10124\n"
            "package:com.android.settings uid:1000\n"
        )
        self.assertEqual(
            parse_distinct_package_uids(
                sample, "com.veyravault.space.securityfixture",
                "com.veyravault.securitycaller"
            ),
            (10123, 10124),
        )

    def test_uid_parser_rejects_equal_uids(self):
        from verify_provider_fixture_uids import parse_distinct_package_uids
        with self.assertRaises(ValueError):
            parse_distinct_package_uids(
                "package:host.pkg uid:10123\npackage:caller.pkg uid:10123\n",
                "host.pkg", "caller.pkg"
            )

    def test_uid_parser_rejects_missing_malformed_duplicate_and_ambiguous_records(self):
        from verify_provider_fixture_uids import parse_distinct_package_uids
        invalid = [
            "package:host.pkg uid:10123\n",
            "package:host.pkg uid:abc\npackage:caller.pkg uid:10124\n",
            "package:host.pkg uid:10123\npackage:host.pkg uid:10125\npackage:caller.pkg uid:10124\n",
            "package:host.pkg uid:10123 extra\npackage:caller.pkg uid:10124\n",
        ]
        for sample in invalid:
            with self.subTest(sample=sample), self.assertRaises(ValueError):
                parse_distinct_package_uids(sample, "host.pkg", "caller.pkg")

    def test_keytool_uses_private_file_passwords_and_cleans_them_after_success(self):
        module = load_prepare_module()
        with tempfile.TemporaryDirectory() as root:
            workspace = Path(root)
            observed = {}
            def fake_run(command, cwd=None, check=True, timeout=None):
                observed["command"] = list(command)
                observed["timeout"] = timeout
                store_index = command.index("-storepass:file") + 1
                key_index = command.index("-keypass:file") + 1
                store_file = Path(command[store_index])
                key_file = Path(command[key_index])
                observed["store_file"] = store_file
                observed["key_file"] = key_file
                observed["store_secret"] = store_file.read_text()
                observed["key_secret"] = key_file.read_text()
                observed["mode"] = store_file.stat().st_mode & 0o777
                observed["directory_mode"] = store_file.parent.stat().st_mode & 0o777
                return subprocess.CompletedProcess(command, 0, "", "")
            module.run = fake_run
            secret = "synthetic-only-password"
            module.create_test_keystore(
                workspace / "fixture.jks", "fixture", secret, "CN=Fixture", workspace
            )
            command = observed["command"]
            self.assertNotIn(secret, command)
            self.assertEqual(observed["store_secret"], secret)
            self.assertEqual(observed["key_secret"], secret)
            self.assertEqual(observed["mode"], 0o600)
            self.assertEqual(observed["directory_mode"], 0o700)
            self.assertEqual(observed["timeout"], 60)
            self.assertFalse(observed["store_file"].exists())
            self.assertFalse(observed["key_file"].exists())

    def test_keytool_password_files_are_cleaned_when_keytool_fails_or_times_out(self):
        module = load_prepare_module()
        with tempfile.TemporaryDirectory() as root:
            workspace = Path(root)
            captured = []
            def failing_run(command, cwd=None, check=True, timeout=None):
                password_file = Path(command[command.index("-storepass:file") + 1])
                captured.append(password_file)
                self.assertEqual(password_file.stat().st_mode & 0o777, 0o600)
                raise subprocess.TimeoutExpired(command, timeout)
            module.run = failing_run
            with self.assertRaises(subprocess.TimeoutExpired):
                module.create_test_keystore(
                    workspace / "fixture.jks", "fixture", "another-synthetic-secret",
                    "CN=Fixture", workspace
                )
            self.assertEqual(len(captured), 1)
            self.assertFalse(captured[0].exists())

    def test_spec_excludes_provider_requests_and_requires_uid_proof(self):
        self.assertIn("No `ContentProvider.call()`", SPEC)
        self.assertIn("Host UID != Caller UID", SPEC)
        self.assertIn("T287", SPEC)


if __name__ == "__main__":
    unittest.main(verbosity=2)
