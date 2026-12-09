#!/usr/bin/env python3
"""Boot a disposable ARM64 Android emulator and prove core-service stability.

Diagnostic only. This script does not build/install APKs, launch applications,
call Providers, acquire Binder objects or exercise AIDL/T287.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

AVD_NAME = "provider-caller-arm64-stability"
SERIAL = "emulator-5554"
SYSTEM_IMAGE = "system-images;android-30;google_apis;arm64-v8a"
TARGET_IMAGE = Path("system-images/android-30/google_apis/arm64-v8a")
BOOT_TIMEOUT_SECONDS = 600
ADB_READY_TIMEOUT_SECONDS = 180
COMMAND_TIMEOUT_SECONDS = 8
STABILITY_SAMPLES = 13
STABILITY_INTERVAL_SECONDS = 10
OUTPUT_LIMIT = 4000


def bounded(value: Any, limit: int = OUTPUT_LIMIT) -> str:
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    text = str(value or "").replace("\x00", "")
    return text if len(text) <= limit else "[TRUNCATED]\n" + text[-limit:]


def run_command(arguments: list[str], timeout: int = COMMAND_TIMEOUT_SECONDS,
                input_text: str | None = None) -> dict[str, Any]:
    """Run a fixed argv without a shell and with bounded time/output."""
    try:
        completed = subprocess.run(
            arguments,
            input=input_text,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return {
            "exit_code": completed.returncode,
            "output": bounded(completed.stdout),
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as error:
        return {
            "exit_code": 124,
            "output": bounded(error.stdout) + "\n[diagnostic] command timed out",
            "timed_out": True,
        }
    except OSError as error:
        return {
            "exit_code": 126,
            "output": "executable unavailable: " + type(error).__name__,
            "timed_out": False,
        }


def normalize_arch(value: str) -> str:
    value = value.strip().lower()
    return "arm64" if value in ("arm64", "aarch64", "armv8") else value


def positive_service(result: dict[str, Any], service_name: str) -> bool:
    output = result.get("output", "").strip().lower()
    expected = ":" + " found"
    return (
        result.get("exit_code") == 0
        and not result.get("timed_out", False)
        and output.endswith(expected)
        and service_name.lower() in output
    )


def parse_numeric_user(result: dict[str, Any]) -> str | None:
    if result.get("exit_code") != 0 or result.get("timed_out", False):
        return None
    match = re.fullmatch(r"\s*(\d+)\s*", result.get("output", ""))
    return match.group(1) if match else None


def parse_pid(result: dict[str, Any]) -> str | None:
    if result.get("exit_code") != 0 or result.get("timed_out", False):
        return None
    match = re.search(r"\b(\d+)\b", result.get("output", ""))
    return match.group(1) if match else None


def sample_core_services(adb: Path, serial: str,
                         emulator_process: subprocess.Popen[Any]) -> dict[str, Any]:
    base = [str(adb), "-s", serial, "shell"]

    def probe(label: str, *arguments: str) -> dict[str, Any]:
        return run_command(base + list(arguments))

    result: dict[str, Any] = {
        "emulator_process_alive": emulator_process.poll() is None,
    }
    result["boot_completed"] = probe("boot_completed", "getprop", "sys.boot_completed")
    result["package_service"] = probe("package_service", "service", "check", "package")
    result["package_list"] = probe("package_list", "cmd", "package", "list", "packages")
    result["activity_service"] = probe("activity_service", "service", "check", "activity")
    result["current_user"] = probe("current_user", "am", "get-current-user")

    zygote = run_command(base + ["pidof", "zygote64"])
    if zygote.get("exit_code") != 0 or not parse_pid(zygote):
        zygote = run_command(base + ["pidof", "zygote"])
    result["zygote"] = zygote
    result["system_server"] = probe("system_server", "pidof", "system_server")

    package_records = [
        line for line in result["package_list"].get("output", "").splitlines()
        if line.strip().startswith("package:")
    ]
    user_id = parse_numeric_user(result["current_user"])
    zygote_pid = parse_pid(result["zygote"])
    system_server_pid = parse_pid(result["system_server"])
    boot_ok = (
        result["boot_completed"].get("exit_code") == 0
        and result["boot_completed"].get("output", "").strip() == "1"
        and not result["boot_completed"].get("timed_out", False)
    )
    package_list_ok = (
        result["package_list"].get("exit_code") == 0
        and not result["package_list"].get("timed_out", False)
        and bool(package_records)
    )
    result["parsed"] = {
        "boot_completed": boot_ok,
        "package_service_ready": positive_service(result["package_service"], "package"),
        "package_records": len(package_records),
        "package_list_ready": package_list_ok,
        "activity_service_ready": positive_service(result["activity_service"], "activity"),
        "current_user_id": user_id,
        "zygote_pid": zygote_pid,
        "system_server_pid": system_server_pid,
    }
    result["sample_pass"] = all((
        result["emulator_process_alive"],
        boot_ok,
        result["parsed"]["package_service_ready"],
        package_list_ok,
        result["parsed"]["activity_service_ready"],
        user_id is not None,
        zygote_pid is not None,
        system_server_pid is not None,
    ))
    return result


def gather_diagnostics(adb: Path, serial: str, emulator_log: Path,
                       last_sample: dict[str, Any] | None) -> str:
    base = [str(adb), "-s", serial, "shell"]
    sections: list[str] = []
    if last_sample is not None:
        sections.append("[last_sample]\n" + json.dumps(last_sample, indent=2)[:10000])
    for label, args in (
        ("service_package", ["service", "check", "package"]),
        ("service_activity", ["service", "check", "activity"]),
        ("cmd_package_list", ["cmd", "package", "list", "packages"]),
        ("am_current_user", ["am", "get-current-user"]),
        ("dumpsys_services", ["dumpsys", "-l"]),
        ("ps_processes", ["ps", "-A"]),
    ):
        result = run_command(base + args, timeout=10)
        output = result.get("output", "")
        if label == "cmd_package_list":
            output = "\n".join(line for line in output.splitlines()
                               if line.strip().startswith("package:"))[:2000]
        if label == "ps_processes":
            wanted = ("zygote", "system_server", "servicemanager", "surfaceflinger")
            output = "\n".join(line for line in output.splitlines()
                               if any(token in line.lower() for token in wanted))[-6000:]
        sections.append("[" + label + "] exit=" + str(result["exit_code"]) + "\n" + output[-6000:])

    logcat = run_command(
        base + ["logcat", "-b", "all", "-d", "-t", "2000"],
        timeout=12,
    )
    filters = (
        "init", "zygote", "system_server", "PackageManager", "PackageInstaller",
        "ServiceManager", "Binder", "FATAL EXCEPTION", "Watchdog",
    )
    filtered = [line for line in logcat.get("output", "").splitlines()
                if any(term.lower() in line.lower() for term in filters)]
    sections.append("[filtered_logcat] exit=" + str(logcat["exit_code"]) +
                    "\n" + "\n".join(filtered[-180:]))

    if emulator_log.exists():
        sections.append("[emulator_log_tail]\n" +
                        emulator_log.read_text(encoding="utf-8", errors="replace")[-12000:])
    return "\n\n".join(sections)[-30000:]


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sdk-root", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--boot-timeout-seconds", type=int, default=BOOT_TIMEOUT_SECONDS)
    parser.add_argument("--samples", type=int, default=STABILITY_SAMPLES)
    parser.add_argument("--interval-seconds", type=int, default=STABILITY_INTERVAL_SECONDS)
    args = parser.parse_args()

    sdk_root = Path(args.sdk_root).expanduser().resolve()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    runtime_log = output_dir / "emulator-runtime.txt"
    stability_report = output_dir / "emulator-stability.json"
    diagnostics_report = output_dir / "emulator-diagnostics.txt"
    runtime_log.write_text("", encoding="utf-8")

    emulator = sdk_root / "emulator" / "emulator"
    adb = sdk_root / "platform-tools" / "adb"
    avdmanager = sdk_root / "cmdline-tools" / "latest" / "bin" / "avdmanager"
    avd_home = Path(os.environ.get("ANDROID_AVD_HOME", str(Path.home() / ".android" / "avd")))
    avd_path = avd_home / (AVD_NAME + ".avd")
    image_path = sdk_root / TARGET_IMAGE
    report: dict[str, Any] = {
        "schema": "veyra.provider.arm64-emulator-stability.v1",
        "runner_os": platform.system(),
        "runner_arch": normalize_arch(platform.machine()),
        "runner_cpu_count": os.cpu_count(),
        "runner_memory_bytes": None,
        "emulator_version": None,
        "emulator_arch": None,
        "accelerator": None,
        "api30_arm64_image_available": image_path.is_dir(),
        "boot_completed": False,
        "boot_time_seconds": None,
        "stability_window_seconds": max(0, args.samples - 1) * args.interval_seconds,
        "samples_expected": args.samples,
        "samples_passed": 0,
        "zygote_pid": None,
        "system_server_pid": None,
        "apk_install_attempted": False,
        "provider_call_attempted": False,
        "binder_acquisition_attempted": False,
        "aidl_operation_attempted": False,
        "t287_attempted": False,
        "result": "BLOCKED",
        "failure_reason": None,
    }
    emulator_process: subprocess.Popen[Any] | None = None
    last_sample: dict[str, Any] | None = None
    avd_created = False
    started_at = time.monotonic()

    def block(reason: str) -> int:
        report["failure_reason"] = reason
        report["result"] = "BLOCKED"
        write_json(stability_report, report)
        diagnostics_report.write_text(
            gather_diagnostics(adb, SERIAL, runtime_log, last_sample)
            if adb.is_file() else "[diagnostics unavailable: adb missing]\n",
            encoding="utf-8",
        )
        print("[BLOCKED] " + reason)
        return 1

    try:
        if report["runner_os"] != "Darwin" or report["runner_arch"] != "arm64":
            return block("Requires the Stage 9.75-qualified macos-15 ARM64 runner")
        if not emulator.is_file() or not os.access(emulator, os.X_OK):
            return block("Official Android Emulator executable is missing")
        if not adb.is_file() or not os.access(adb, os.X_OK):
            return block("Android platform-tools adb executable is missing")
        if not avdmanager.is_file() or not os.access(avdmanager, os.X_OK):
            return block("Official Android avdmanager is missing")
        if not image_path.is_dir():
            return block("API-30 Google APIs ARM64 system image is missing")
        if avd_path.exists():
            return block("Refusing to overwrite an existing AVD with the stability fixture name")

        file_result = run_command(["file", str(emulator)], timeout=5)
        file_output = file_result.get("output", "")
        if file_result.get("exit_code") != 0 or "arm64" not in file_output.lower():
            return block("Emulator executable is not proven native ARM64")
        report["emulator_arch"] = "arm64"

        version_result = run_command([str(emulator), "-version"], timeout=10)
        if version_result.get("exit_code") != 0 or version_result.get("timed_out"):
            return block("Official Android Emulator -version check failed: " +
                         version_result.get("output", "")[-1000:])
        report["emulator_version"] = version_result.get("output", "").splitlines()[0]

        acceleration = run_command([str(emulator), "-accel-check"], timeout=15)
        if acceleration.get("exit_code") != 0 or acceleration.get("timed_out"):
            return block("emulator -accel-check failed: " +
                         acceleration.get("output", "")[-1000:])
        if not re.search(r"Hypervisor\.Framework .*Version", acceleration.get("output", "")):
            return block("Hypervisor.Framework was not positively reported by emulator -accel-check")
        report["accelerator"] = "Hypervisor.Framework"
        with runtime_log.open("a", encoding="utf-8") as stream:
            stream.write("[preflight] emulator_version=" + report["emulator_version"] + "\n")
            stream.write("[preflight] emulator_arch=arm64\n")
            stream.write("[preflight] accelerator=Hypervisor.Framework\n")
            stream.write("[preflight] api30_arm64_image=PASS\n")

        avd_home.mkdir(parents=True, exist_ok=True)
        avd_result = run_command(
            [str(avdmanager), "create", "avd", "--force", "-n", AVD_NAME,
             "--package", SYSTEM_IMAGE, "--device", "pixel_2"],
            timeout=60,
            input_text="no\n",
        )
        if avd_result.get("exit_code") != 0 or not avd_path.is_dir():
            return block("Could not create disposable API-30 ARM64 AVD: " +
                         avd_result.get("output", "")[-1500:])
        avd_created = True
        config = avd_path / "config.ini"
        if not config.is_file():
            return block("AVD config.ini was not created")
        with config.open("a", encoding="utf-8") as stream:
            stream.write("\nhw.cpu.ncore=3\n")

        start_server = run_command([str(adb), "start-server"], timeout=20)
        if start_server.get("exit_code") != 0:
            return block("ADB server did not start: " + start_server.get("output", "")[-1000:])

        with runtime_log.open("a", encoding="utf-8") as stream:
            emulator_process = subprocess.Popen(
                [
                    str(emulator), "-port", "5554", "-avd", AVD_NAME,
                    "-accel", "on", "-no-snapshot", "-no-window",
                    "-gpu", "software", "-noaudio", "-no-boot-anim",
                    "-verbose", "-show-kernel",
                ],
                stdout=stream,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                close_fds=True,
            )
            stream.write("\n[runner] emulator_pid=" + str(emulator_process.pid) + "\n")

        device_deadline = time.monotonic() + ADB_READY_TIMEOUT_SECONDS
        device_ready = False
        while time.monotonic() < device_deadline:
            if emulator_process.poll() is not None:
                return block("Emulator process exited before ADB device readiness")
            devices = run_command([str(adb), "devices"], timeout=8)
            if devices.get("exit_code") == 0 and re.search(
                r"(?m)^" + re.escape(SERIAL) + r"\s+device$", devices.get("output", "")
            ):
                device_ready = True
                break
            time.sleep(2)
        if not device_ready:
            return block("ADB device did not become ready within 180 seconds")

        boot_started = time.monotonic()
        boot_deadline = boot_started + max(1, args.boot_timeout_seconds)
        booted = False
        while time.monotonic() < boot_deadline:
            if emulator_process.poll() is not None:
                return block("Emulator process exited before sys.boot_completed")
            boot_result = run_command(
                [str(adb), "-s", SERIAL, "shell", "getprop", "sys.boot_completed"],
                timeout=COMMAND_TIMEOUT_SECONDS,
            )
            if (boot_result.get("exit_code") == 0
                    and boot_result.get("output", "").strip() == "1"
                    and not boot_result.get("timed_out")):
                booted = True
                break
            time.sleep(3)
        if not booted:
            return block("Android API-30 ARM64 emulator did not boot within the bounded 600-second limit")
        report["boot_completed"] = True
        report["boot_time_seconds"] = round(time.monotonic() - boot_started, 2)

        # Require initial core services before starting the fixed observation window.
        last_sample = sample_core_services(adb, SERIAL, emulator_process)
        if not last_sample.get("sample_pass"):
            return block("Core services were not ready immediately after boot")
        initial_zygote = last_sample["parsed"]["zygote_pid"]
        initial_system_server = last_sample["parsed"]["system_server_pid"]
        report["zygote_pid"] = initial_zygote
        report["system_server_pid"] = initial_system_server

        samples: list[dict[str, Any]] = []
        for sample_index in range(args.samples):
            if sample_index:
                time.sleep(args.interval_seconds)
            last_sample = sample_core_services(adb, SERIAL, emulator_process)
            parsed = last_sample["parsed"]
            pid_stable = (
                parsed["zygote_pid"] == initial_zygote
                and parsed["system_server_pid"] == initial_system_server
            )
            sample_pass = bool(last_sample["sample_pass"] and pid_stable)
            samples.append({
                "sample": sample_index + 1,
                "elapsed_seconds": round(sample_index * args.interval_seconds, 1),
                "pass": sample_pass,
                "pid_stable": pid_stable,
                "parsed": parsed,
                "emulator_process_alive": last_sample["emulator_process_alive"],
                "failures": [] if sample_pass else [
                    key for key, value in parsed.items()
                    if (key.endswith("_ready") and value is False)
                    or (key == "boot_completed" and value is False)
                    or (key == "current_user_id" and value is None)
                    or (key in ("zygote_pid", "system_server_pid") and value is None)
                ] + ([] if pid_stable else ["core_process_pid_changed"])
            })
            if not sample_pass:
                report["samples_passed"] = sample_index
                report["samples"] = samples
                return block("Core Android service/process stability failed at sample " +
                             str(sample_index + 1))
            report["samples_passed"] = sample_index + 1

        report["samples"] = samples
        report["result"] = "PASS"
        report["failure_reason"] = None
        report["stability_window_seconds"] = (args.samples - 1) * args.interval_seconds
        report["total_elapsed_seconds"] = round(time.monotonic() - started_at, 2)
        write_json(stability_report, report)
        diagnostics_report.write_text(
            "stability_gate=PASS\n"
            "diagnostics=not_required\n"
            "No APK, Provider, Binder, AIDL or T287 operation was attempted.\n",
            encoding="utf-8",
        )
        print("stability_gate=PASS")
        print("boot_time_seconds=" + str(report["boot_time_seconds"]))
        print("stability_window_seconds=" + str(report["stability_window_seconds"]))
        print("samples_passed=" + str(report["samples_passed"]))
        return 0

    except Exception as error:  # Fail closed, preserve evidence and cleanup.
        return block(type(error).__name__ + ": " + str(error))
    finally:
        if emulator_process is not None:
            try:
                run_command([str(adb), "-s", SERIAL, "emu", "kill"], timeout=8)
            except Exception:
                pass
            try:
                emulator_process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                emulator_process.terminate()
                try:
                    emulator_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    emulator_process.kill()
                    emulator_process.wait(timeout=5)
        if avd_created and avdmanager.is_file():
            run_command([str(avdmanager), "delete", "avd", "-n", AVD_NAME], timeout=30, input_text="yes\n")
        with runtime_log.open("a", encoding="utf-8") as stream:
            stream.write("\n[cleanup] disposable_emulator_stopped=true\n")
            stream.write("[cleanup] disposable_avd_delete_attempted=" +
                         str(avd_created).lower() + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
