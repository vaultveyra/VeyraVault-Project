#!/usr/bin/env python3
"""Fail-closed, bounded Android Package Manager service health probe."""
import argparse
from pathlib import Path
import subprocess
import time


def run_command(command, timeout=8):
    try:
        result = subprocess.run(command, check=False, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=timeout)
        return result.returncode, result.stdout or ""
    except subprocess.TimeoutExpired as error:
        output = error.stdout or ""
        if isinstance(output, bytes):
            output = output.decode("utf-8", "replace")
        return 124, str(output) + "\n[diagnostic] command timed out"


def probe(adb, serial):
    base = [str(adb), "-s", serial, "shell"]
    service_code, service_output = run_command(base + ["service", "check", "package"])
    cmd_code, cmd_output = run_command(base + ["cmd", "package", "list", "packages"])
    service_ok = service_code == 0 and service_output.strip().lower().endswith(": found")
    cmd_ok = cmd_code == 0 and "package:" in cmd_output
    return service_ok and cmd_ok, service_output.strip(), cmd_output.strip()


def diagnostics(adb, serial):
    base = [str(adb), "-s", serial, "shell"]
    sections = []
    for label, args in (
        ("service_check_package", ["service", "check", "package"]),
        ("cmd_package_list_packages", ["cmd", "package", "list", "packages"]),
        ("dumpsys_services", ["dumpsys", "-l"]),
        ("system_server_package_logcat", ["logcat", "-b", "all", "-d", "-t", "1200"]),
    ):
        code, output = run_command(base + args, timeout=10)
        if label == "system_server_package_logcat":
            wanted = ("system_server", "PackageManager", "PackageInstaller",
                      "FATAL EXCEPTION", "Watchdog", "ServiceManager",
                      "Can't find service: package")
            lines = [line for line in output.splitlines()
                     if any(token.lower() in line.lower() for token in wanted)]
            output = "\n".join(lines[-160:])
        sections.append("[" + label + "] exit=" + str(code) + "\n" + output[-12000:])
    return "\n\n".join(sections)[-30000:]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--adb", required=True)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--timeout-seconds", type=int, default=60)
    args = parser.parse_args()
    deadline = time.monotonic() + max(1, args.timeout_seconds)
    last_service = ""
    last_cmd = ""
    while time.monotonic() < deadline:
        ready, last_service, last_cmd = probe(args.adb, args.serial)
        if ready:
            message = ("package_service_check=PASS\n"
                       "cmd_package_list_check=PASS\n"
                       "package_service_ready=PASS\n")
            Path(args.report).open("a", encoding="utf-8").write(message)
            print(message, end="")
            return 0
        time.sleep(2)

    detail = diagnostics(args.adb, args.serial)
    report = (
        "package_service_check=FAIL\n"
        "last_service_check=" + last_service[-2000:] + "\n"
        "last_cmd_package_check=" + last_cmd[-2000:] + "\n"
        + detail + "\n"
    )
    Path(args.report).open("a", encoding="utf-8").write(report)
    print("[BLOCKED] Android Package Manager Binder service did not remain available.")
    print(report[-30000:])
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
