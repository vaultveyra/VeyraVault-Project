#!/usr/bin/env python3
"""Verify the standalone ARMv7 companion and embed it into the main APK assets."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

EXPECTED_PACKAGE = "com.veyravault.space.runtime32"
EXPECTED_ASSET = Path("app/src/main/assets/runtime32/companion.apk")
MAX_APK_BYTES = 512 * 1024 * 1024
REQUIRED_LIBRARY = "lib/armeabi-v7a/libblackbox.so"


def sdk_aapt() -> Path:
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if not sdk:
        raise RuntimeError("ANDROID_HOME/ANDROID_SDK_ROOT is not configured")
    build_tools = Path(sdk) / "build-tools"
    candidates = sorted(
        (p / "aapt" for p in build_tools.iterdir() if p.is_dir() and (p / "aapt").is_file()),
        key=lambda p: tuple(int(part) if part.isdigit() else part for part in p.parent.name.split(".")),
    )
    if not candidates:
        raise RuntimeError("Android aapt executable is missing")
    return candidates[-1]


def verify_package(apk: Path) -> str:
    if not apk.is_file() or apk.is_symlink() or apk.stat().st_size <= 0:
        raise RuntimeError("Runtime32 companion APK is missing or unsafe")
    if apk.stat().st_size > MAX_APK_BYTES:
        raise RuntimeError("Runtime32 companion APK exceeds the configured size limit")

    result = subprocess.run(
        [str(sdk_aapt()), "dump", "badging", str(apk)],
        check=True, capture_output=True, text=True,
    )
    package_lines = [line for line in result.stdout.splitlines() if line.startswith("package:")]
    expected_line = "package: name='{}'".format(EXPECTED_PACKAGE)
    if len(package_lines) != 1 or expected_line not in package_lines[0]:
        raise RuntimeError("Runtime32 companion package ID does not match the bridge contract")

    with zipfile.ZipFile(apk, "r") as archive:
        infos = archive.infolist()
        names = {info.filename for info in infos}
        if REQUIRED_LIBRARY not in names:
            raise RuntimeError("ARMv7 companion is missing libblackbox.so")
        native_entries = [info for info in infos if info.filename.startswith("lib/") and info.filename.endswith(".so")]
        if not native_entries:
            raise RuntimeError("Runtime32 companion contains no native libraries")

        for info in native_entries:
            if info.is_dir():
                continue
            if not info.filename.startswith("lib/armeabi-v7a/"):
                raise RuntimeError("Runtime32 companion contains a non-ARMv7 native library: " + info.filename)
            if info.file_size < 20:
                raise RuntimeError("Runtime32 native library is truncated: " + info.filename)
            with archive.open(info, "r") as native:
                header = native.read(20)
            # ELF magic, ELFCLASS32, little-endian, ARM (EM_ARM = 40).
            if header[:4] != b"\x7fELF" or header[4] != 1 or header[5] != 1:
                raise RuntimeError("Runtime32 native library is not a little-endian ELF32 image: " + info.filename)
            if int.from_bytes(header[18:20], "little") != 40:
                raise RuntimeError("Runtime32 native library is not ARM: " + info.filename)

        return hashlib.sha256(apk.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, default=Path("build_workspace"))
    args = parser.parse_args()
    workspace = args.workspace.resolve()
    module_apks = sorted(
        (workspace / "runtime32/build/outputs/apk/release").glob("*.apk")
    )
    if len(module_apks) != 1:
        raise RuntimeError("Expected exactly one Runtime32 release APK, found {}".format(len(module_apks)))

    source = module_apks[0]
    digest = verify_package(source)
    destination = workspace / EXPECTED_ASSET
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.is_symlink():
        raise RuntimeError("Runtime32 asset destination is a symbolic link")
    temporary = destination.with_suffix(".apk.tmp")
    if temporary.exists() and temporary.is_symlink():
        raise RuntimeError("Runtime32 temporary asset is a symbolic link")
    shutil.copyfile(source, temporary)
    if temporary.stat().st_size != source.stat().st_size:
        temporary.unlink(missing_ok=True)
        raise RuntimeError("Runtime32 asset copy is incomplete")
    os.replace(temporary, destination)

    report = (
        "Runtime32 companion packaging audit: PASS\n"
        "Package: {}\n"
        "Source: {}\n"
        "Embedded asset: {}\n"
        "Size bytes: {}\n"
        "SHA-256: {}\n"
        "Native ABI: armeabi-v7a only\n"
    ).format(EXPECTED_PACKAGE, source.relative_to(workspace), EXPECTED_ASSET,
             destination.stat().st_size, digest)
    (workspace / "runtime32_companion_audit_report.txt").write_text(report, encoding="utf-8")
    print(report, end="")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print("Runtime32 companion packaging failed: {}".format(type(error).__name__), file=sys.stderr)
        raise
