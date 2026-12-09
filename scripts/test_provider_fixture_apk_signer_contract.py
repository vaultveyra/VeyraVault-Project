#!/usr/bin/env python3
"""Synthetic contract tests for disposable Provider fixture APK signer checks."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
from check_provider_fixture_apk_signers import (  # noqa: E402
    VerificationError, _export_jks_certificate, _run, read_gradle_property, verify_pair,
)


class ProviderFixtureSignerContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for tool in ("keytool", "openssl"):
            if shutil.which(tool) is None:
                raise unittest.SkipTest(f"required local test tool missing: {tool}")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="provider-signer-test-")
        self.root = Path(self.temp.name)
        self.host_jks = self.root / "host.jks"
        self.caller_jks = self.root / "caller.jks"
        self.properties = self.root / "gradle.properties"
        self.properties.write_text(
            "securityFixtureHostStorePassword=HostOnly!234\n"
            "securityFixtureCallerStorePassword=CallerOnly!567\n", encoding="utf-8")
        self.host_pem = self.root / "host.pem"
        self.caller_pem = self.root / "caller.pem"
        self._make_keystore(self.host_jks, "host-fixture", "HostOnly!234", "CN=Fixture Host")
        self._make_keystore(self.caller_jks, "caller-fixture", "CallerOnly!567", "CN=Fixture Caller")
        self._export_pem(self.host_jks, "host-fixture", "HostOnly!234", self.host_pem)
        self._export_pem(self.caller_jks, "caller-fixture", "CallerOnly!567", self.caller_pem)
        self.wrong_host_jks = self.root / "wrong-host.jks"
        self.shared_signer_jks = self.root / "shared-signer.jks"
        self._make_trusted_cert_keystore(self.wrong_host_jks, "host-fixture", "HostOnly!234", self.caller_pem)
        self._make_trusted_cert_keystore(self.shared_signer_jks, "caller-fixture", "CallerOnly!567", self.host_pem)
        self.host_apk = self.root / "host.apk"
        self.caller_apk = self.root / "caller.apk"
        self._make_apk(self.host_apk, self.host_pem)
        self._make_apk(self.caller_apk, self.caller_pem)
        self.apksigner = self.root / "apksigner-mock"
        self.apksigner.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(self.apksigner, 0o700)

    def tearDown(self):
        self.temp.cleanup()

    def _make_keystore(self, path, alias, password, dname):
        subprocess.run(["keytool", "-genkeypair", "-noprompt", "-keystore", str(path),
                        "-storetype", "JKS", "-alias", alias, "-keyalg", "RSA",
                        "-keysize", "2048", "-dname", dname, "-validity", "3",
                        "-storepass", password, "-keypass", password],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)

    def _make_trusted_cert_keystore(self, path, alias, password, cert_pem):
        subprocess.run(["keytool", "-importcert", "-noprompt", "-keystore", str(path),
                        "-storetype", "JKS", "-alias", alias, "-file", str(cert_pem),
                        "-storepass", password],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)

    def _export_pem(self, jks, alias, password, output):
        subprocess.run(["keytool", "-exportcert", "-rfc", "-alias", alias,
                        "-keystore", str(jks), "-storepass", password, "-file", str(output)],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)

    def _make_apk(self, apk, cert_pem, extra_signers=None):
        p7 = self.root / f"{apk.stem}.pkcs7.der"
        subprocess.run(["openssl", "crl2pkcs7", "-nocrl", "-certfile", str(cert_pem),
                        "-outform", "DER", "-out", str(p7)],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        with zipfile.ZipFile(apk, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("AndroidManifest.xml", b"synthetic-test-only")
            zf.write(p7, "META-INF/CERT.RSA")
            for index, extra in enumerate(extra_signers or [], start=1):
                zf.write(extra, f"META-INF/EXTRA{index}.RSA")

    def _verify(self, **overrides):
        args = dict(host_apk=self.host_apk, caller_apk=self.caller_apk,
                    host_keystore=self.host_jks, caller_keystore=self.caller_jks,
                    properties_file=self.properties, apksigner=str(self.apksigner),
                    temp_parent=self.root)
        args.update(overrides)
        return verify_pair(**args)

    def test_matching_jks_certificates_and_distinct_signers_pass(self):
        result = self._verify()
        self.assertEqual(result["signature_verification"], "passed")
        self.assertEqual(result["signers_distinct"], "true")
        self.assertNotEqual(result["host_signer_sha256"], result["caller_signer_sha256"])

    def test_missing_v1_signer_entry_fails_closed(self):
        with zipfile.ZipFile(self.host_apk, "w") as zf:
            zf.writestr("AndroidManifest.xml", b"synthetic")
        with self.assertRaisesRegex(VerificationError, "exactly one v1 signer"):
            self._verify()

    def test_multiple_v1_signer_entries_fail_closed(self):
        extra = self.root / "extra.RSA"
        shutil.copyfile(self.root / "host.pkcs7.der", extra)
        self._make_apk(self.host_apk, self.host_pem, extra_signers=[extra])
        with self.assertRaisesRegex(VerificationError, "exactly one v1 signer"):
            self._verify()

    def test_jks_alias_mismatch_fails_closed(self):
        with self.assertRaisesRegex(VerificationError, "does not match"):
            self._verify(host_keystore=self.wrong_host_jks)

    def test_identical_signer_certificates_fail_closed(self):
        self._make_apk(self.caller_apk, self.host_pem)
        with self.assertRaisesRegex(VerificationError, "must be distinct"):
            self._verify(caller_keystore=self.shared_signer_jks)

    def test_apksigner_failure_blocks_before_installation(self):
        self.apksigner.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        os.chmod(self.apksigner, 0o700)
        with self.assertRaisesRegex(VerificationError, "non-zero"):
            self._verify()

    def test_multiple_certificates_inside_pkcs7_fail_closed(self):
        p7 = self.root / "host.pkcs7.der"
        subprocess.run(["openssl", "crl2pkcs7", "-nocrl", "-certfile", str(self.host_pem),
                        "-certfile", str(self.caller_pem), "-outform", "DER", "-out", str(p7)],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        with zipfile.ZipFile(self.host_apk, "w") as zf:
            zf.write(p7, "META-INF/CERT.RSA")
        with self.assertRaisesRegex(VerificationError, "exactly one X.509"):
            self._verify()

    def test_duplicate_password_properties_fail_closed(self):
        self.properties.write_text(
            "securityFixtureHostStorePassword=one\n"
            "securityFixtureHostStorePassword=two\n"
            "securityFixtureCallerStorePassword=CallerOnly!567\n", encoding="utf-8")
        with self.assertRaisesRegex(VerificationError, "exactly one"):
            self._verify()

    def test_gradle_properties_support_escaped_characters(self):
        special = self.root / "special.properties"
        special.write_text("special=ab\\=cd\\:ef\\!gh\n", encoding="utf-8")
        self.assertEqual(read_gradle_property(special, "special"), "ab=cd:ef!gh")

    def test_passwords_are_not_emitted_to_output_or_process_arguments(self):
        real_run = subprocess.run
        captured = []
        def spy(command, *args, **kwargs):
            captured.append([str(value) for value in command])
            return real_run(command, *args, **kwargs)
        with mock.patch("check_provider_fixture_apk_signers.subprocess.run", side_effect=spy):
            self._verify()
        joined = "\n".join(" ".join(command) for command in captured)
        self.assertNotIn("HostOnly!234", joined)
        self.assertNotIn("CallerOnly!567", joined)
        self.assertIn("-storepass:file", joined)

    def test_temporary_password_files_are_removed(self):
        self._verify()
        self.assertEqual(list(self.root.glob("provider-fixture-signers-*")), [])

    def test_password_file_is_removed_when_keytool_fails(self):
        keystore = self.root / "synthetic.jks"
        keystore.write_bytes(b"synthetic")
        with mock.patch("check_provider_fixture_apk_signers._run",
                        side_effect=VerificationError("synthetic keytool failure")):
            with self.assertRaises(VerificationError):
                _export_jks_certificate(keytool="keytool", keystore=keystore, alias="fixture",
                                        password="temporary-secret", temp_dir=self.root, label="Host")
        self.assertFalse((self.root / "host-storepass.txt").exists())

    def test_external_command_timeout_fails_closed(self):
        with mock.patch("check_provider_fixture_apk_signers.subprocess.run",
                        side_effect=subprocess.TimeoutExpired(cmd="apksigner", timeout=30)):
            with self.assertRaisesRegex(VerificationError, "timed out"):
                _run(["apksigner", "verify", "fixture.apk"])

    def test_existing_preflight_and_workflow_contract_remains_compatible(self):
        preflight = (ROOT / "scripts/run_dual_apk_provider_fixture_preflight.sh").read_text(encoding="utf-8")
        workflow = (ROOT / ".github/workflows/provider-caller-security-fixture.yml").read_text(encoding="utf-8")
        self.assertIn("scripts/check_provider_fixture_apk_signers.py", preflight)
        self.assertIn("--workspace", preflight)
        self.assertIn("--android-sdk", preflight)
        test_step = "python3 scripts/test_provider_fixture_apk_signer_contract.py"
        self.assertIn(test_step, workflow)
        self.assertLess(workflow.index(test_step),
                        workflow.index("python3 scripts/prepare_security_fixture_workspace.py"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
