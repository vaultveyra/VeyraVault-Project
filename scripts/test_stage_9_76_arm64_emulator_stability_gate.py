#!/usr/bin/env python3
"""Contract tests for the Stage 9.76 emulator stability-only gate."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_provider_fixture_arm64_stability_gate.py"
SPEC = importlib.util.spec_from_file_location("stage976_stability", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Could not load Stage 9.76 stability gate")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


class FakeProcess:
    def poll(self):
        return None


class StabilityGateContractTests(unittest.TestCase):
    def test_requires_exact_positive_service_result(self):
        self.assertTrue(gate.positive_service({
            "exit_code": 0, "output": "Service package: found", "timed_out": False
        }, "package"))
        self.assertFalse(gate.positive_service({
            "exit_code": 0, "output": "Service package: not found", "timed_out": False
        }, "package"))
        self.assertFalse(gate.positive_service({
            "exit_code": 1, "output": "Service package: found", "timed_out": False
        }, "package"))
        self.assertFalse(gate.positive_service({
            "exit_code": 124, "output": "Service package: found", "timed_out": True
        }, "package"))

    def test_current_user_requires_one_numeric_id(self):
        self.assertEqual(gate.parse_numeric_user({
            "exit_code": 0, "output": "0\n", "timed_out": False
        }), "0")
        self.assertIsNone(gate.parse_numeric_user({
            "exit_code": 0, "output": "user 0", "timed_out": False
        }))
        self.assertIsNone(gate.parse_numeric_user({
            "exit_code": 124, "output": "0", "timed_out": True
        }))

    def test_pid_parser_requires_a_numeric_process_id(self):
        self.assertEqual(gate.parse_pid({
            "exit_code": 0, "output": "4312", "timed_out": False
        }), "4312")
        self.assertIsNone(gate.parse_pid({
            "exit_code": 1, "output": "", "timed_out": False
        }))

    def test_sample_passes_only_when_all_core_services_and_processes_exist(self):
        outputs = iter([
            {"exit_code": 0, "output": "1", "timed_out": False},
            {"exit_code": 0, "output": "Service package: found", "timed_out": False},
            {"exit_code": 0, "output": "package:com.android.systemui\npackage:com.android.settings", "timed_out": False},
            {"exit_code": 0, "output": "Service activity: found", "timed_out": False},
            {"exit_code": 0, "output": "0", "timed_out": False},
            {"exit_code": 0, "output": "4312", "timed_out": False},
            {"exit_code": 0, "output": "4420", "timed_out": False},
        ])
        with patch.object(gate, "run_command", side_effect=lambda *a, **k: next(outputs)):
            sample = gate.sample_core_services(Path("/sdk/adb"), "emulator-5554", FakeProcess())
        self.assertTrue(sample["sample_pass"])
        self.assertEqual(sample["parsed"]["package_records"], 2)
        self.assertEqual(sample["parsed"]["zygote_pid"], "4312")
        self.assertEqual(sample["parsed"]["system_server_pid"], "4420")

    def test_sample_fails_closed_when_package_manager_is_missing(self):
        outputs = iter([
            {"exit_code": 0, "output": "1", "timed_out": False},
            {"exit_code": 0, "output": "Service package: not found", "timed_out": False},
            {"exit_code": 0, "output": "package:com.android.systemui", "timed_out": False},
            {"exit_code": 0, "output": "Service activity: found", "timed_out": False},
            {"exit_code": 0, "output": "0", "timed_out": False},
            {"exit_code": 0, "output": "4312", "timed_out": False},
            {"exit_code": 0, "output": "4420", "timed_out": False},
        ])
        with patch.object(gate, "run_command", side_effect=lambda *a, **k: next(outputs)):
            sample = gate.sample_core_services(Path("/sdk/adb"), "emulator-5554", FakeProcess())
        self.assertFalse(sample["sample_pass"])
        self.assertFalse(sample["parsed"]["package_service_ready"])

    def test_script_requires_arm64_and_hypervisor_acceleration(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('normalize_arch(platform.machine())', source)
        self.assertIn('str(emulator), "-accel-check"', source)
        self.assertIn('"-accel", "on"', source)
        self.assertIn('Hypervisor\\.Framework', source)
        self.assertNotIn('"-accel", "off"', source)
        self.assertNotIn("ANDROID_I_WANT_MY_TCG", source)

    def test_boot_and_stability_bounds_are_explicit(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("BOOT_TIMEOUT_SECONDS = 600", source)
        self.assertIn("STABILITY_SAMPLES = 13", source)
        self.assertIn("STABILITY_INTERVAL_SECONDS = 10", source)
        self.assertIn("max(0, args.samples - 1) * args.interval_seconds", source)

    def test_process_pids_must_remain_stable(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('parsed["zygote_pid"] == initial_zygote', source)
        self.assertIn('parsed["system_server_pid"] == initial_system_server', source)
        self.assertIn("core_process_pid_changed", source)

    def test_prohibited_operations_are_absent(self):
        source = SCRIPT.read_text(encoding="utf-8").lower()
        prohibited = (
            "adb install",
            "pm install",
            "provider.call",
            "contentresolver.call",
            "_black_|_init_process_",
        )
        for phrase in prohibited:
            with self.subTest(phrase=phrase):
                self.assertNotIn(phrase, source)
        self.assertIn('"apk_install_attempted": False'.lower(), source)
        self.assertIn('"provider_call_attempted": False'.lower(), source)
        self.assertIn('"binder_acquisition_attempted": False'.lower(), source)

    def test_dedicated_workflow_is_mac_arm64_and_diagnostic_only(self):
        workflow_path = ROOT / ".github" / "workflows" / "provider-arm64-stability-gate.yml"
        workflow = workflow_path.read_text(encoding="utf-8")
        self.assertIn("runs-on: macos-15", workflow)
        self.assertIn("timeout-minutes: 30", workflow)
        self.assertIn("if: always()", workflow)
        self.assertIn("upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02", workflow)
        self.assertIn("scripts/run_provider_fixture_arm64_stability_gate.py", workflow)
        self.assertIn("if: success() && steps.contract-tests.outcome == 'success' && steps.sdk-packages.outcome == 'success'", workflow)
        self.assertNotIn("run_dual_apk_provider_fixture_preflight.sh", workflow)
        self.assertNotIn("adb install", workflow)
        self.assertNotIn("Provider.call", workflow)


if __name__ == "__main__":
    unittest.main(verbosity=2)
