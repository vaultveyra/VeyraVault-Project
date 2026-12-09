#!/usr/bin/env python3
"""Fail-closed parser for disposable Host/Caller PackageManager UID metadata."""

import argparse
import re
from pathlib import Path


PACKAGE_UID = re.compile(r"^package:(\S+)\s+uid:(\d+)\s*$")


def parse_distinct_package_uids(output, host_package, caller_package):
    if not host_package or not caller_package or host_package == caller_package:
        raise ValueError("Host and Caller package IDs must be distinct non-empty values")

    found = {host_package: [], caller_package: []}
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line.startswith(("package:" + host_package, "package:" + caller_package)):
            continue
        match = PACKAGE_UID.fullmatch(line)
        if match is None:
            package_prefix = line.split(None, 1)[0].removeprefix("package:")
            if package_prefix in found:
                raise ValueError("Malformed PackageManager UID record for " + package_prefix)
            continue
        package, uid_text = match.groups()
        if package in found:
            found[package].append(int(uid_text, 10))

    for package, values in found.items():
        if len(values) != 1:
            raise ValueError("Expected exactly one numeric UID record for " + package)
    host_uid = found[host_package][0]
    caller_uid = found[caller_package][0]
    if host_uid == caller_uid:
        raise ValueError("Host and Caller unexpectedly share the same OS UID")
    return host_uid, caller_uid


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--packages-file", required=True)
    parser.add_argument("--host-package", required=True)
    parser.add_argument("--caller-package", required=True)
    args = parser.parse_args()
    output = Path(args.packages_file).read_text(encoding="utf-8")
    host_uid, caller_uid = parse_distinct_package_uids(
        output, args.host_package, args.caller_package
    )
    print("host_uid=" + str(host_uid))
    print("caller_uid=" + str(caller_uid))
    print("distinct_uids=true")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("[BLOCKED] " + type(error).__name__ + ": " + str(error))
        raise SystemExit(1)
