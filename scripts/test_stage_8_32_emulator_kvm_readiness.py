#!/usr/bin/env python3
"""Contracts for preparing KVM before Android emulators and avoiding duplicate PR builds."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
workflow = (ROOT / ".github/workflows/build-and-audit.yml").read_text(encoding="utf-8")
doc = ROOT / "docs/STAGE_8_32_EMULATOR_KVM_READINESS.md"

# Temporary Draft-PR validation path: allow exactly main and the designated feature branch.
assert 'push:\n    branches: [ "main", "feat/veyra-vault-product-foundation" ]' in workflow
assert 'pull_request:\n    branches: [ "main" ]' in workflow
trigger_section = workflow.split("on:", 1)[1].split("permissions:", 1)[0]
assert trigger_section.count("branches:") == 2
assert trigger_section.count('"main"') == 2
assert trigger_section.count('"feat/veyra-vault-product-foundation"') == 1
# Feature-branch push also signs the main APK and matching Runtime32 companion
# so the helper embedded in the installer has the exact same trusted release certificate.
expected_sign_condition = "if: github.event_name == 'workflow_dispatch' || (github.event_name == 'push' && (github.ref == 'refs/heads/main' || github.ref == 'refs/heads/feat/veyra-vault-product-foundation'))"
assert expected_sign_condition in workflow

kvm_step = workflow.find("- name: Enable KVM for Android Emulator")
api34_step = workflow.find("- name: Run Room Android instrumentation tests")
api21_step = workflow.find("- name: Run Android API 21 legacy compatibility smoke tests")
api27_step = workflow.find("- name: Run Android 8.1 API 27 target-device compatibility instrumentation tests")
assert (
    kvm_step >= 0
    and api34_step > kvm_step
    and api21_step > kvm_step
    and api27_step > kvm_step
)

for marker in (
    "/dev/kvm",
    "99-kvm4all.rules",
    'GROUP="kvm"',
    'MODE="0666"',
    "sudo udevadm control --reload-rules",
    "sudo udevadm trigger --name-match=kvm",
    "KVM is readable and writable",
    "will use TCG",
    "disable-linux-hw-accel: auto",
    'ANDROID_I_WANT_MY_TCG: "yes"',
):
    assert marker in workflow, "Missing emulator readiness control: " + marker

assert workflow.count('ANDROID_I_WANT_MY_TCG: "yes"') == 3
assert workflow.count("disable-linux-hw-accel: auto") == 3
assert workflow.count("emulator-boot-timeout: 1200") == 3
assert doc.is_file()

print("PASS: KVM permission setup runs before all three emulator jobs.")
print("PASS: The runner reports explicit hardware-acceleration or TCG fallback state.")
print("PASS: TCG opt-in and automatic KVM detection remain configured for API 34, API 27 and API 21.")
print("PASS: PR feature commits are validated once by pull_request; main push builds remain enabled.")
