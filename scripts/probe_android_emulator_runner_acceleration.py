#!/usr/bin/env python3
"""Diagnostic-only probe for an ARM64 Android Emulator runner.

This script never boots an emulator, installs an APK, or contacts a Provider.
It emits bounded host/SDK/acceleration evidence and a fail-closed eligibility
decision for the API-30 ARM64 security-fixture runner.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any


MAX_OUTPUT_CHARS = 4000
ACCEL_TIMEOUT_SECONDS = 15
VERSION_TIMEOUT_SECONDS = 10
FILE_TIMEOUT_SECONDS = 5
TARGET_IMAGE_RELATIVE = Path("system-images/android-30/google_apis/arm64-v8a")


def normalize_arch(value: str | None) -> str:
    value = (value or "").strip().lower()
    if value in {"arm64", "aarch64", "armv8", "armv8l"}:
        return "arm64"
    if value in {"x86_64", "amd64", "x64"}:
        return "x86_64"
    if value in {"i386", "i686", "x86"}:
        return "x86"
    return value or "unknown"


def bounded_text(value: Any, limit: int = MAX_OUTPUT_CHARS) -> str:
    text = value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value or "")
    text = text.replace("\x00", "")
    if len(text) > limit:
        return "[TRUNCATED]\n" + text[-limit:]
    return text


def redact_output(value: Any, redactions: tuple[str, ...] = ()) -> str:
    text = bounded_text(value)
    for value_to_redact in redactions:
        if value_to_redact:
            text = text.replace(value_to_redact, "[REDACTED_PATH]")
    return text


def run_bounded(arguments: list[str], timeout: int,
                redactions: tuple[str, ...] = ()) -> dict[str, Any]:
    """Run one fixed argument vector without a shell and cap returned output."""
    try:
        result = subprocess.run(
            arguments,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return {
            "exit_code": result.returncode,
            "stdout": redact_output(result.stdout, redactions),
            "stderr": redact_output(result.stderr, redactions),
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as error:
        return {
            "exit_code": 124,
            "stdout": bounded_text(error.stdout),
            "stderr": bounded_text(error.stderr) + "\n[diagnostic] command timed out",
            "timed_out": True,
        }
    except OSError as error:
        return {
            "exit_code": 126,
            "stdout": "",
            "stderr": "executable unavailable: " + type(error).__name__,
            "timed_out": False,
        }


def read_linux_memory_bytes() -> int | None:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


def read_memory_bytes(system: str) -> int | None:
    if system == "Linux":
        return read_linux_memory_bytes()
    if system == "Darwin" and shutil.which("sysctl"):
        result = run_bounded(["sysctl", "-n", "hw.memsize"], 3)
        if result["exit_code"] == 0:
            try:
                return int(result["stdout"].strip())
            except ValueError:
                return None
    return None


def parse_accelerator(result: dict[str, Any]) -> str | None:
    if result.get("exit_code") != 0 or result.get("timed_out"):
        return None
    output = (result.get("stdout", "") + "\n" + result.get("stderr", "")).lower()
    if "hypervisor.framework" in output:
        return "Hypervisor.Framework"
    if "kvm" in output and ("usable" in output or "version" in output or "installed" in output):
        return "KVM"
    if "whpx" in output and ("usable" in output or "installed" in output):
        return "WHPX"
    return None


def classify_candidate(
    *,
    host_arch: str,
    emulator_available: bool,
    emulator_native_arch: str | None,
    arm64_system_image_available: bool,
    accelerator: str | None,
    cpu_count: int,
    memory_bytes: int | None,
) -> tuple[str, list[str]]:
    reasons: list[str] = []
    normalized_host = normalize_arch(host_arch)
    normalized_emulator = normalize_arch(emulator_native_arch)

    if normalized_host != "arm64":
        reasons.append("runner host is not ARM64; an x86 emulator cannot validate the pinned ARM64 Host fixture")
    if not emulator_available:
        reasons.append("official Android Emulator executable is missing or not runnable")
    if normalized_emulator != "arm64":
        reasons.append("Android Emulator executable is not proven native ARM64")
    if not arm64_system_image_available:
        reasons.append("API-30 Google APIs ARM64 system image is not installed")
    if accelerator is None:
        reasons.append("emulator -accel-check did not prove a usable hardware hypervisor")
    if cpu_count < 2:
        reasons.append("runner exposes fewer than two CPUs")
    if memory_bytes is None or memory_bytes < 6 * 1024 * 1024 * 1024:
        reasons.append("available host memory is unknown or below 6 GiB")

    if not reasons:
        return "ELIGIBLE_ARM64_ACCELERATED", []
    if normalized_host != "arm64" and accelerator is not None:
        return "ACCELERATED_BUT_ABI_MISMATCH", reasons
    return "BLOCKED", reasons


def locate_sdkmanager(sdk_root: Path) -> Path | None:
    candidate = shutil.which("sdkmanager")
    if candidate:
        return Path(candidate)
    matches = sorted((sdk_root / "cmdline-tools").glob("*/bin/sdkmanager"))
    return matches[-1] if matches else None


def install_official_sdk_packages(sdk_root: Path) -> dict[str, Any]:
    """Best-effort install from Google's SDK repository with a hard timeout."""
    manager = locate_sdkmanager(sdk_root)
    if manager is None or not manager.is_file():
        return {
            "status": "BLOCKED_SDKMANAGER_MISSING",
            "exit_code": 127,
            "stdout": "",
            "stderr": "official sdkmanager executable is missing",
            "timed_out": False,
        }
    redactions = (str(Path.home()), str(sdk_root))
    result = run_bounded(
        [
            str(manager), "--install", "emulator", "platform-tools",
            "system-images;android-30;google_apis;arm64-v8a",
        ],
        timeout=360,
        redactions=redactions,
    )
    result["status"] = "PASS" if result["exit_code"] == 0 and not result["timed_out"] else "BLOCKED"
    return result


def gather_host_probe() -> dict[str, Any]:
    system = platform.system()
    machine = platform.machine()
    memory_bytes = read_memory_bytes(system)
    result: dict[str, Any] = {
        "os": system,
        "os_release": platform.release(),
        "host_arch": normalize_arch(machine),
        "host_arch_raw": machine,
        "cpu_count": os.cpu_count() or 0,
        "memory_bytes": memory_bytes,
        "kvm": {"present": False, "readable": False, "mode": None, "group": None},
        "hypervisor_framework": {"kern_hv_support": None},
    }

    if system == "Linux":
        kvm = Path("/dev/kvm")
        try:
            info = kvm.stat()
            result["kvm"] = {
                "present": True,
                "readable": os.access(kvm, os.R_OK),
                "writable": os.access(kvm, os.W_OK),
                "mode": oct(stat.S_IMODE(info.st_mode)),
                "group_id": info.st_gid,
            }
        except OSError:
            pass
    elif system == "Darwin" and shutil.which("sysctl"):
        hv = run_bounded(["sysctl", "-n", "kern.hv_support"], 3)
        result["hypervisor_framework"] = {
            "kern_hv_support": bounded_text(hv["stdout"]).strip() if hv["exit_code"] == 0 else None,
            "probe_exit_code": hv["exit_code"],
        }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sdk-root", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--emulator", default=None)
    parser.add_argument("--install-sdk-packages", action="store_true",
                        help="best-effort install official Emulator and API-30 ARM64 image")
    args = parser.parse_args()

    sdk_root = Path(args.sdk_root).expanduser()
    emulator = Path(args.emulator) if args.emulator else sdk_root / "emulator" / "emulator"
    host = gather_host_probe()

    report: dict[str, Any] = {
        "schema": "veyra.runner.acceleration-probe.v1",
        "probe_only": True,
        "emulator_boot_attempted": False,
        "apk_install_attempted": False,
        "provider_call_attempted": False,
        "binder_acquisition_attempted": False,
        "t287_attempted": False,
        "host": host,
        "sdk": {
            "sdk_root_present": sdk_root.is_dir(),
            "emulator_binary_present": emulator.is_file(),
            "arm64_system_image_available": (sdk_root / TARGET_IMAGE_RELATIVE).is_dir(),
        },
        "emulator": {},
    }

    if args.install_sdk_packages:
        report["sdk"]["official_package_install"] = install_official_sdk_packages(sdk_root)

    if emulator.is_file():
        redactions = (str(Path.home()), str(sdk_root))
        report["emulator"]["version"] = run_bounded([str(emulator), "-version"], VERSION_TIMEOUT_SECONDS, redactions)
        report["emulator"]["accel_check"] = run_bounded([str(emulator), "-accel-check"], ACCEL_TIMEOUT_SECONDS, redactions)
        report["emulator"]["file_type"] = (
            run_bounded(["file", str(emulator)], FILE_TIMEOUT_SECONDS, redactions)
            if shutil.which("file")
            else {"exit_code": None, "stdout": "", "stderr": "file utility not available", "timed_out": False}
        )
    else:
        report["emulator"]["version"] = {"exit_code": 127, "stdout": "", "stderr": "emulator executable missing", "timed_out": False}
        report["emulator"]["accel_check"] = {"exit_code": 127, "stdout": "", "stderr": "emulator executable missing", "timed_out": False}
        report["emulator"]["file_type"] = {"exit_code": 127, "stdout": "", "stderr": "emulator executable missing", "timed_out": False}

    file_type = report["emulator"]["file_type"].get("stdout", "").lower()
    native_arch = None
    if "aarch64" in file_type or "arm64" in file_type:
        native_arch = "arm64"
    elif "x86-64" in file_type or "x86_64" in file_type:
        native_arch = "x86_64"
    report["emulator"]["native_arch"] = native_arch
    report["sdk"]["arm64_system_image_available"] = (sdk_root / TARGET_IMAGE_RELATIVE).is_dir()
    report["sdk"]["emulator_binary_present"] = emulator.is_file()

    version = report["emulator"]["version"]
    emulator_available = version.get("exit_code") == 0 and not version.get("timed_out")
    accelerator = parse_accelerator(report["emulator"]["accel_check"])
    report["emulator"]["accelerator"] = accelerator

    status, reasons = classify_candidate(
        host_arch=host["host_arch"],
        emulator_available=emulator_available,
        emulator_native_arch=native_arch,
        arm64_system_image_available=report["sdk"]["arm64_system_image_available"],
        accelerator=accelerator,
        cpu_count=host["cpu_count"],
        memory_bytes=host["memory_bytes"],
    )
    report["eligibility"] = {"status": status, "reasons": reasons}

    output = Path(args.report)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print("runner_acceleration_eligibility=" + status)
    print("runner_host_arch=" + host["host_arch"])
    print("emulator_native_arch=" + (native_arch or "unknown"))
    print("accelerator=" + (accelerator or "unavailable"))
    print("arm64_system_image_available=" + str(report["sdk"]["arm64_system_image_available"]).lower())
    for reason in reasons:
        print("eligibility_reason=" + reason)
    print("probe_report=" + str(output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
