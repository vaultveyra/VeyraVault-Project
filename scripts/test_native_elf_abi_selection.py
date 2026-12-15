#!/usr/bin/env python3
"""Verify ABI-specific auditing for the dual-ABI host and 32-bit Runtime32 companion."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import audit_apk
import audit_native_elf


class MemoryArchive:
    def __init__(self, names):
        self._data = {name: name.encode("ascii") for name in names}

    def namelist(self):
        return list(self._data)

    def read(self, name):
        return self._data[name]


class NativeAbiSelectionTests(unittest.TestCase):
    def setUp(self):
        self.metadata = {
            "lib/armeabi-v7a/libblackbox.so": {
                "elf_class": 1, "machine": 40, "android_api": 21,
                "ndk_version": "NDK r27", "ndk_build": "12077973",
            },
            "lib/arm64-v8a/libblackbox.so": {
                "elf_class": 2, "machine": 183, "android_api": 21,
                "ndk_version": "NDK r27", "ndk_build": "12077973",
            },
            "lib/armeabi-v7a/libveyra_neon_probe.so": {
                "elf_class": 1, "machine": 40, "android_api": 21,
                "ndk_version": "NDK r23", "ndk_build": "8568313",
            },
            "lib/arm64-v8a/libveyra_neon_probe.so": {
                "elf_class": 2, "machine": 183, "android_api": 21,
                "ndk_version": "NDK r23", "ndk_build": "8568313",
            },
        }

    def _inspect(self, data):
        return self.metadata[data.decode("ascii")]

    def test_runtime32_accepts_only_its_declared_armv7_engine_libraries(self):
        archive = MemoryArchive((
            "lib/armeabi-v7a/libblackbox.so",
            "lib/armeabi-v7a/libveyra_neon_probe.so",
        ))
        with mock.patch.object(audit_native_elf, "inspect_android_elf", side_effect=self._inspect):
            result = audit_native_elf.validate_native_libraries(
                archive, 21, expected_abis=("armeabi-v7a",)
            )
        self.assertEqual(
            [item[0] for item in result],
            [
                "lib/armeabi-v7a/libblackbox.so",
                "lib/armeabi-v7a/libveyra_neon_probe.so",
            ],
        )

    def test_default_host_audit_still_requires_both_engine_abis(self):
        archive = MemoryArchive((
            "lib/armeabi-v7a/libblackbox.so",
            "lib/armeabi-v7a/libveyra_neon_probe.so",
        ))
        with mock.patch.object(audit_native_elf, "inspect_android_elf", side_effect=self._inspect):
            with self.assertRaisesRegex(
                audit_native_elf.NativeElfError, "lib/arm64-v8a/libblackbox.so"
            ):
                audit_native_elf.validate_native_libraries(archive, 21)

    def test_runtime32_rejects_an_unexpected_arm64_library(self):
        archive = MemoryArchive((
            "lib/armeabi-v7a/libblackbox.so",
            "lib/armeabi-v7a/libveyra_neon_probe.so",
            "lib/arm64-v8a/libblackbox.so",
        ))
        with mock.patch.object(audit_native_elf, "inspect_android_elf", side_effect=self._inspect):
            with self.assertRaisesRegex(
                audit_native_elf.NativeElfError, "outside the declared package ABI set"
            ):
                audit_native_elf.validate_native_libraries(
                    archive, 21, expected_abis=("armeabi-v7a",)
                )

    def test_runtime32_neon_preflight_needs_only_armv7_probe(self):
        archive = MemoryArchive((
            "lib/armeabi-v7a/libblackbox.so",
            "lib/armeabi-v7a/libveyra_neon_probe.so",
        ))

        def readelf_result(command, **kwargs):
            target = command[-1]
            if target.endswith("engine-armv7.so"):
                output = "Tag_CPU_arch: v7\nTag_Advanced_SIMD_arch: NEON\n"
            else:
                output = "Tag_CPU_arch: v7\nTag_Advanced_SIMD_arch: none\n"
            return SimpleNamespace(returncode=0, stdout=output, stderr="")

        with mock.patch.object(audit_apk.shutil, "which", return_value="/usr/bin/readelf"):
            with mock.patch.object(audit_apk.subprocess, "run", side_effect=readelf_result):
                audit_apk.verify_neon_probe_elf(archive, ("armeabi-v7a",))


if __name__ == "__main__":
    unittest.main(verbosity=2)
