#!/usr/bin/env python3
"""Contract tests for the diagnostic-only Android runner acceleration probe."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "probe_android_emulator_runner_acceleration.py"
SPEC = importlib.util.spec_from_file_location("runner_probe", MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Could not load runner acceleration probe module")
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


class RunnerAccelerationProbeTests(unittest.TestCase):
    def test_architecture_aliases_are_normalized(self):
        self.assertEqual(probe.normalize_arch("arm64"), "arm64")
        self.assertEqual(probe.normalize_arch("aarch64"), "arm64")
        self.assertEqual(probe.normalize_arch("x86_64"), "x86_64")
        self.assertEqual(probe.normalize_arch("AMD64"), "x86_64")

    def test_accel_check_accepts_kvm_and_hvf_only_on_success(self):
        kvm = {"exit_code": 0, "stdout": "accel:\\n0\\nKVM (version 12) is installed and usable.", "stderr": "", "timed_out": False}
        hvf = {"exit_code": 0, "stdout": "accel:\\n0\\nHypervisor.Framework OS X Version 15.0", "stderr": "", "timed_out": False}
        self.assertEqual(probe.parse_accelerator(kvm), "KVM")
        self.assertEqual(probe.parse_accelerator(hvf), "Hypervisor.Framework")

        failed = dict(kvm, exit_code=1)
        timed_out = dict(hvf, timed_out=True)
        self.assertIsNone(probe.parse_accelerator(failed))
        self.assertIsNone(probe.parse_accelerator(timed_out))
        self.assertIsNone(probe.parse_accelerator({"exit_code": 0, "stdout": "acceleration unavailable", "stderr": "", "timed_out": False}))

    def test_arm64_candidate_requires_every_gate(self):
        status, reasons = probe.classify_candidate(
            host_arch="aarch64",
            emulator_available=True,
            emulator_native_arch="arm64",
            arm64_system_image_available=True,
            accelerator="KVM",
            cpu_count=2,
            memory_bytes=8 * 1024 * 1024 * 1024,
        )
        self.assertEqual(status, "ELIGIBLE_ARM64_ACCELERATED")
        self.assertEqual(reasons, [])

    def test_accelerated_x86_runner_is_not_eligible_for_arm64_fixture(self):
        status, reasons = probe.classify_candidate(
            host_arch="x86_64",
            emulator_available=True,
            emulator_native_arch="x86_64",
            arm64_system_image_available=True,
            accelerator="KVM",
            cpu_count=2,
            memory_bytes=8 * 1024 * 1024 * 1024,
        )
        self.assertEqual(status, "ACCELERATED_BUT_ABI_MISMATCH")
        self.assertTrue(any("host is not ARM64" in reason for reason in reasons))

    def test_unaccelerated_arm64_candidate_fails_closed(self):
        status, reasons = probe.classify_candidate(
            host_arch="arm64",
            emulator_available=True,
            emulator_native_arch="arm64",
            arm64_system_image_available=True,
            accelerator=None,
            cpu_count=3,
            memory_bytes=8 * 1024 * 1024 * 1024,
        )
        self.assertEqual(status, "BLOCKED")
        self.assertTrue(any("hardware hypervisor" in reason for reason in reasons))

    def test_missing_image_or_emulator_blocks_eligibility(self):
        common = dict(
            host_arch="arm64",
            emulator_available=True,
            emulator_native_arch="arm64",
            arm64_system_image_available=True,
            accelerator="Hypervisor.Framework",
            cpu_count=3,
            memory_bytes=8 * 1024 * 1024 * 1024,
        )
        status, reasons = probe.classify_candidate(**dict(common, arm64_system_image_available=False))
        self.assertEqual(status, "BLOCKED")
        self.assertTrue(any("system image" in reason for reason in reasons))

        status, reasons = probe.classify_candidate(**dict(common, emulator_available=False))
        self.assertEqual(status, "BLOCKED")
        self.assertTrue(any("executable is missing" in reason for reason in reasons))

    def test_low_resources_block_eligibility(self):
        status, reasons = probe.classify_candidate(
            host_arch="arm64",
            emulator_available=True,
            emulator_native_arch="arm64",
            arm64_system_image_available=True,
            accelerator="KVM",
            cpu_count=1,
            memory_bytes=4 * 1024 * 1024 * 1024,
        )
        self.assertEqual(status, "BLOCKED")
        self.assertTrue(any("fewer than two CPUs" in reason for reason in reasons))
        self.assertTrue(any("below 6 GiB" in reason for reason in reasons))

    def test_command_timeout_is_bounded_and_reported(self):
        failure = subprocess.TimeoutExpired(["emulator", "-accel-check"], 15, output=b"partial")
        with patch.object(probe.subprocess, "run", side_effect=failure):
            result = probe.run_bounded(["emulator", "-accel-check"], timeout=15)
        self.assertEqual(result["exit_code"], 124)
        self.assertTrue(result["timed_out"])
        self.assertIn("partial", result["stdout"])
        self.assertIn("timed out", result["stderr"])

    def test_output_is_truncated_and_runner_paths_are_redacted(self):
        self.assertLessEqual(len(probe.bounded_text("x" * 8000)), 4020)
        redacted = probe.redact_output("runner path /Users/runner/sdk", ("/Users/runner",))
        self.assertNotIn("/Users/runner", redacted)
        self.assertIn("[REDACTED_PATH]", redacted)

    def test_script_is_diagnostic_only_and_never_boots_or_installs(self):
        source = MODULE_PATH.read_text(encoding="utf-8")
        self.assertIn('"-accel-check"', source)
        self.assertNotIn('"adb"', source)
        self.assertNotIn('".call("', source)
        self.assertNotIn('"install"', source)
        self.assertIn('"emulator_boot_attempted": False', source)
        self.assertIn('"apk_install_attempted": False', source)
        self.assertIn('"provider_call_attempted": False', source)
        self.assertIn('"t287_attempted": False', source)

    def test_probe_workflow_is_diagnostic_only_and_includes_required_runner_matrix(self):
        workflow = (ROOT / ".github" / "workflows" / "provider-runner-acceleration-qualification.yml").read_text(encoding="utf-8")
        for runner in ("ubuntu-24.04", "ubuntu-24.04-arm", "macos-15", "macos-15-intel"):
            self.assertIn(runner, workflow)
        self.assertIn("if: always()", workflow)
        self.assertIn("uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02", workflow)
        self.assertNotIn("adb install", workflow)
        self.assertNotIn("Provider.call", workflow)

    def test_existing_runner_refuses_unaccelerated_tcg(self):
        runner = (ROOT / "scripts" / "run_provider_fixture_arm64_emulator.sh").read_text(encoding="utf-8")
        self.assertIn('"$EMULATOR" -accel-check', runner)
        self.assertIn("-accel on", runner)
        self.assertNotIn("-accel off", runner)
        self.assertNotIn("ANDROID_I_WANT_MY_TCG=yes", runner)
        self.assertIn("hardware_acceleration=PASS", runner)

    def test_legacy_tcg_boot_remains_disabled_until_a_runner_is_qualified(self):
        workflow = (ROOT / ".github" / "workflows" / "provider-caller-security-fixture.yml").read_text(encoding="utf-8")
        step = workflow.split("name: Boot ARM64 emulator without input injection; verify UID and Provider metadata", 1)[1]
        self.assertIn("if: false", step.split("run: bash scripts/run_provider_fixture_arm64_emulator.sh", 1)[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
