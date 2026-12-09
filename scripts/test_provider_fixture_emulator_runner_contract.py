#!/usr/bin/env python3
"""Static contract tests for the Stage 9.71 ARM64 emulator runner."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts/run_provider_fixture_arm64_emulator.sh"
WORKFLOW = ROOT / ".github/workflows/provider-caller-security-fixture.yml"


class ProviderFixtureEmulatorRunnerContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = RUNNER.read_text(encoding="utf-8")
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")

    def test_uses_exact_arm64_api30_system_image(self):
        self.assertIn("system-images;android-30;google_apis;arm64-v8a", self.runner)
        self.assertIn('API_LEVEL" == "30"', self.runner)
        self.assertIn('DEVICE_ABI" == "arm64-v8a"', self.runner)
        self.assertIn('ABI_LIST" == *"arm64-v8a"*', self.runner)

    def test_requires_hardware_acceleration_and_forbids_tcg(self):
        self.assertNotIn("ANDROID_I_WANT_MY_TCG=yes", self.runner)
        self.assertNotIn("-accel off", self.runner)
        self.assertNotIn("-feature -HVF", self.runner)
        self.assertIn('"$EMULATOR" -accel-check', self.runner)
        self.assertIn("-accel on", self.runner)
        self.assertIn("KVM", self.runner)
        self.assertIn("Hypervisor\\.Framework", self.runner)
        self.assertIn("software TCG fallback is forbidden", self.runner)
        self.assertIn("-gpu software", self.runner)
        self.assertIn("-no-snapshot", self.runner)
        self.assertIn("-no-boot-anim", self.runner)

    def test_boot_wait_is_bounded_to_1800_seconds(self):
        self.assertIn("seq 1 900", self.runner)
        self.assertIn("sys.boot_completed", self.runner)
        self.assertIn("within 1800 seconds", self.runner)

    def test_waits_for_package_and_activity_manager(self):
        self.assertIn("pm list packages -U", self.runner)
        self.assertIn("am get-current-user", self.runner)
        self.assertIn("seq 1 90", self.runner)

    def test_no_input_key_or_gesture_injection(self):
        forbidden = [
            r"\binput\s+keyevent\b",
            r"\binput\s+tap\b",
            r"\binput\s+swipe\b",
            r"\binput\s+text\b",
        ]
        for pattern in forbidden:
            with self.subTest(pattern=pattern):
                self.assertIsNone(re.search(pattern, self.runner))

    def test_input_service_is_diagnostic_only(self):
        self.assertIn("service check input", self.runner)
        self.assertIn("Diagnostic only", self.runner)
        self.assertIn("no user input will be injected", self.runner)

    def test_calls_existing_dual_apk_preflight_unchanged(self):
        self.assertIn("scripts/run_dual_apk_provider_fixture_preflight.sh", self.runner)

    def test_terminates_only_the_disposable_emulator(self):
        self.assertIn('SERIAL="emulator-5554"', self.runner)
        self.assertIn('if [[ -n "$EMULATOR_PID" ]] && [[ -x "$ADB" ]]; then', self.runner)
        self.assertIn('"$ADB" -s "$SERIAL" emu kill', self.runner)
        self.assertIn("trap cleanup EXIT", self.runner)

    def test_workflow_runs_contract_and_custom_runner(self):
        self.assertIn("python3 scripts/test_provider_fixture_emulator_runner_contract.py", self.workflow)
        self.assertIn("bash scripts/run_provider_fixture_arm64_emulator.sh", self.workflow)
        self.assertNotIn("reactivecircus/android-emulator-runner@v2", self.workflow)


if __name__ == "__main__":
    unittest.main(verbosity=2)
