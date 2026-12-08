#!/usr/bin/env python3
"""Contract tests for fail-closed signer identity checks in the disposable APK fixture."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT = ROOT / "scripts/run_dual_apk_provider_fixture_preflight.sh"
WORKFLOW = ROOT / ".github/workflows/provider-caller-security-fixture.yml"


class ProviderFixtureApkSignerContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = PREFLIGHT.read_text(encoding="utf-8")
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")

    def test_both_apks_are_cryptographically_verified(self):
        self.assertIn('"$APKSIGNER" verify --verbose "$HOST_APK"', self.script)
        self.assertIn('"$APKSIGNER" verify --verbose "$CALLER_APK"', self.script)
        self.assertNotIn("--print-certs", self.script)

    def test_each_apk_requires_exactly_one_v1_signature_entry(self):
        self.assertIn("META-INF/[^/]+", self.script)
        self.assertIn("(RSA|DSA|EC)", self.script)
        self.assertIn('entry_count" -eq 1', self.script)
        self.assertIn("exactly one V1 signer entry", self.script)

    def test_pkcs7_certificate_is_extracted_and_hashed_as_der(self):
        self.assertIn('"$OPENSSL" pkcs7 -inform DER', self.script)
        self.assertIn("-print_certs", self.script)
        self.assertIn('certificate_count" -eq 1', self.script)
        self.assertIn('"$OPENSSL" x509 -in "$certificate_pem" -outform DER', self.script)
        self.assertIn("shasum -a 256", self.script)

    def test_apk_certificates_are_matched_to_their_own_keystores(self):
        self.assertIn("host-security-fixture.jks", self.script)
        self.assertIn("caller-security-fixture.jks", self.script)
        self.assertIn("-alias host-fixture", self.script)
        self.assertIn("-alias caller-fixture", self.script)
        self.assertIn('keytool -exportcert', self.script)
        self.assertIn('[ "$HOST_CERT" = "$HOST_KEY_CERT" ]', self.script)
        self.assertIn('[ "$CALLER_CERT" = "$CALLER_KEY_CERT" ]', self.script)

    def test_equal_host_and_caller_fingerprints_fail_closed(self):
        self.assertIn('[ "$HOST_CERT" != "$CALLER_CERT" ]', self.script)
        self.assertIn("unexpectedly share one signer certificate", self.script)

    def test_ephemeral_passwords_are_not_logged_or_exported(self):
        self.assertIn("read_fixture_property securityFixtureHostStorePassword", self.script)
        self.assertIn("read_fixture_property securityFixtureCallerStorePassword", self.script)
        self.assertNotIn('echo "$HOST_STORE_PASSWORD"', self.script)
        self.assertNotIn('echo "$CALLER_STORE_PASSWORD"', self.script)
        self.assertNotIn("export HOST_STORE_PASSWORD", self.script)
        self.assertNotIn("export CALLER_STORE_PASSWORD", self.script)
        self.assertIn('-storepass:file "$SIGNER_TMP/host-storepass"', self.script)
        self.assertIn('-storepass:file "$SIGNER_TMP/caller-storepass"', self.script)
        self.assertIn('unset HOST_STORE_PASSWORD CALLER_STORE_PASSWORD', self.script)
        self.assertIn('chmod 700 "$SIGNER_TMP"', self.script)
        self.assertIn('umask 077', self.script)
        self.assertNotIn('-storepass "$HOST_STORE_PASSWORD"', self.script)
        self.assertNotIn('-storepass "$CALLER_STORE_PASSWORD"', self.script)

    def test_private_temp_directory_is_cleaned_even_on_early_failure(self):
        self.assertIn('SIGNER_TMP=""', self.script)
        self.assertIn('SIGNER_TMP="$(mktemp -d "$OUT_DIR/signer-check.XXXXXX")"', self.script)
        self.assertIn('chmod 700 "$SIGNER_TMP"', self.script)
        self.assertIn('rm -rf "$SIGNER_TMP"', self.script)
        self.assertIn('trap cleanup EXIT', self.script)

    def test_evidence_records_only_fingerprints_and_boolean_matches(self):
        self.assertIn('host_apk_signer_sha256=$HOST_CERT', self.script)
        self.assertIn('caller_apk_signer_sha256=$CALLER_CERT', self.script)
        self.assertIn('host_keystore_match=PASS', self.script)
        self.assertIn('caller_keystore_match=PASS', self.script)
        self.assertIn('distinct_apk_signers=PASS', self.script)

    def test_workflow_runs_signer_contract_before_workspace_preparation(self):
        test_step = self.workflow.index("python3 scripts/test_provider_fixture_apk_signer_contract.py")
        prep_step = self.workflow.index("python3 scripts/prepare_security_fixture_workspace.py")
        self.assertLess(test_step, prep_step)


if __name__ == "__main__":
    unittest.main(verbosity=2)
