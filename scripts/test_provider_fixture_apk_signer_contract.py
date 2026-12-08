#!/usr/bin/env python3
"""Unit and wiring tests for disposable Provider fixture APK signer checks."""
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from check_provider_fixture_apk_signers import (  # noqa: E402
    keystore_certificate_sha256,
    read_unique_gradle_property,
    require_matching_distinct_signers,
    sha256,
    unique_v1_signature_entry,
    verify_apk,
)


class ProviderFixtureApkSignerContractTest(unittest.TestCase):
    def test_requires_exactly_one_v1_signature_entry(self):
        self.assertEqual(
            unique_v1_signature_entry([
                "classes.dex",
                "META-INF/MANIFEST.MF",
                "META-INF/CERT.RSA",
            ]),
            "META-INF/CERT.RSA",
        )

    def test_accepts_supported_v1_signature_suffixes(self):
        for suffix in ("RSA", "DSA", "EC"):
            with self.subTest(suffix=suffix):
                entry = f"META-INF/SIGNER.{suffix.lower()}"
                self.assertEqual(unique_v1_signature_entry([entry]), entry)

    def test_missing_v1_signature_entry_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "found 0"):
            unique_v1_signature_entry(["classes.dex", "META-INF/MANIFEST.MF"])

    def test_multiple_v1_signature_entries_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "found 2"):
            unique_v1_signature_entry([
                "META-INF/HOST.RSA",
                "META-INF/CALLER.RSA",
            ])

    def test_property_reader_requires_one_nonempty_value(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "gradle.properties"
            path.write_text(
                "# comment\nsecurityFixtureHostStorePassword=secret-value\n",
                encoding="utf-8",
            )
            self.assertEqual(
                read_unique_gradle_property(path, "securityFixtureHostStorePassword"),
                "secret-value",
            )

    def test_duplicate_or_missing_property_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "gradle.properties"
            path.write_text(
                "securityFixtureHostStorePassword=one\n"
                "securityFixtureHostStorePassword=two\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "missing or duplicated"):
                read_unique_gradle_property(path, "securityFixtureHostStorePassword")
            with self.assertRaisesRegex(ValueError, "missing or duplicated"):
                read_unique_gradle_property(path, "securityFixtureCallerStorePassword")

    def test_keytool_receives_password_file_not_password_argument(self):
        with tempfile.TemporaryDirectory() as temp:
            password_file = Path(temp) / "keystore.password"
            with mock.patch(
                "check_provider_fixture_apk_signers.checked",
                return_value=b"synthetic-certificate",
            ) as checked:
                digest = keystore_certificate_sha256(
                    "keytool",
                    Path(temp) / "fixture.jks",
                    "fixture-alias",
                    "ephemeral-secret",
                    password_file,
                )
            args = checked.call_args.args[0]
            self.assertIn("-storepass:file", args)
            self.assertIn(str(password_file), args)
            self.assertNotIn("ephemeral-secret", args)
            self.assertEqual(password_file.read_text(encoding="utf-8"), "ephemeral-secret")
            self.assertEqual(password_file.stat().st_mode & 0o777, 0o600)
            self.assertEqual(digest, sha256(b"synthetic-certificate"))

    def test_host_and_caller_must_match_their_own_keystores(self):
        require_matching_distinct_signers("host-fp", "caller-fp", "host-fp", "caller-fp")
        with self.assertRaisesRegex(ValueError, "Host APK signer"):
            require_matching_distinct_signers("wrong-host", "caller-fp", "host-fp", "caller-fp")
        with self.assertRaisesRegex(ValueError, "Caller APK signer"):
            require_matching_distinct_signers("host-fp", "wrong-caller", "host-fp", "caller-fp")

    def test_equal_host_and_caller_certificates_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "share one signer certificate"):
            require_matching_distinct_signers("same", "same", "same", "same")

    def test_apksigner_verification_is_required_for_each_apk(self):
        with mock.patch(
            "check_provider_fixture_apk_signers.checked",
            return_value=b"",
        ) as checked:
            verify_apk("/sdk/build-tools/37.0.0/apksigner", Path("/fixture/host.apk"))
        checked.assert_called_once_with([
            "/sdk/build-tools/37.0.0/apksigner",
            "verify",
            "--verbose",
            "/fixture/host.apk",
        ])

    def test_shell_preflight_invokes_helper_and_workflow_runs_tests_before_prep(self):
        preflight = (ROOT / "scripts/run_dual_apk_provider_fixture_preflight.sh").read_text(encoding="utf-8")
        workflow = (ROOT / ".github/workflows/provider-caller-security-fixture.yml").read_text(encoding="utf-8")
        self.assertIn("scripts/check_provider_fixture_apk_signers.py", preflight)
        self.assertNotIn("HOST_CERT", preflight)
        self.assertIn("bash -n scripts/run_dual_apk_provider_fixture_preflight.sh", workflow)
        self.assertIn("python3 scripts/test_provider_fixture_apk_signer_contract.py", workflow)
        self.assertLess(
            workflow.index("python3 scripts/test_provider_fixture_apk_signer_contract.py"),
            workflow.index("python3 scripts/prepare_security_fixture_workspace.py"),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
