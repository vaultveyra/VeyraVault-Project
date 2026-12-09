#!/usr/bin/env python3
"""Fail-closed signer verification for disposable Provider fixture APKs.

Verifies APK signatures with Android apksigner, then compares each APK's single
V1 signer certificate to its matching disposable JKS alias. Test-harness only:
this tool never installs APKs or contacts a ContentProvider.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Iterable

HOST_PROPERTY = "securityFixtureHostStorePassword"
CALLER_PROPERTY = "securityFixtureCallerStorePassword"
SIGNATURE_SUFFIXES = {".RSA", ".DSA", ".EC"}
MAX_SIGNATURE_BYTES = 2 * 1024 * 1024
COMMAND_TIMEOUT_SECONDS = 30


class VerificationError(RuntimeError):
    """Safe-to-display verification failure; never includes secret values."""


def _java_unescape(value: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(value):
        ch = value[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        i += 1
        if i >= len(value):
            raise VerificationError("Malformed trailing escape in properties file")
        esc = value[i]
        i += 1
        mapping = {"t": "\t", "r": "\r", "n": "\n", "f": "\f"}
        if esc in mapping:
            out.append(mapping[esc])
        elif esc == "u":
            if i + 4 > len(value) or not re.fullmatch(r"[0-9a-fA-F]{4}", value[i:i + 4]):
                raise VerificationError("Malformed Unicode escape in properties file")
            out.append(chr(int(value[i:i + 4], 16)))
            i += 4
        else:
            out.append(esc)
    return "".join(out)


def _logical_property_lines(text: str) -> Iterable[str]:
    pending = ""
    for physical in text.splitlines():
        pending += physical.lstrip() if pending else physical
        slash_count = len(pending) - len(pending.rstrip("\\"))
        if slash_count % 2:
            pending = pending[:-1]
            continue
        yield pending
        pending = ""
    if pending:
        yield pending


def read_gradle_property(path: Path, wanted: str) -> str:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise VerificationError("Cannot read disposable Gradle properties file") from exc
    matches: list[str] = []
    for line in _logical_property_lines(raw):
        line = line.lstrip()
        if not line or line.startswith(("#", "!")):
            continue
        escaped = False
        split_at = None
        for index, char in enumerate(line):
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char in "=: \t\f":
                split_at = index
                break
        if split_at is None:
            key_raw, value_raw = line, ""
        else:
            key_raw = line[:split_at]
            cursor = split_at
            while cursor < len(line) and line[cursor] in " \t\f":
                cursor += 1
            if cursor < len(line) and line[cursor] in "=:":
                cursor += 1
            while cursor < len(line) and line[cursor] in " \t\f":
                cursor += 1
            value_raw = line[cursor:]
        if _java_unescape(key_raw) == wanted:
            matches.append(_java_unescape(value_raw))
    if len(matches) != 1 or not matches[0]:
        raise VerificationError(f"Expected exactly one non-empty '{wanted}' entry in disposable Gradle properties")
    return matches[0]


def _run(command: list[str], *, input_bytes: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    try:
        result = subprocess.run(
            command, input=input_bytes, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            check=False, timeout=COMMAND_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VerificationError(
            f"Required verification command failed to start or timed out: {Path(command[0]).name}"
        ) from exc
    if result.returncode:
        raise VerificationError(f"Verification command returned non-zero: {Path(command[0]).name}")
    return result


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _export_jks_certificate(*, keytool: str, keystore: Path, alias: str,
                            password: str, temp_dir: Path, label: str) -> str:
    if not keystore.is_file() or not keystore.stat().st_size:
        raise VerificationError(f"{label} disposable keystore is missing or empty")
    password_file = temp_dir / f"{label.lower()}-storepass.txt"
    certificate_file = temp_dir / f"{label.lower()}-keystore-cert.der"
    password_file.write_text(password + "\n", encoding="utf-8")
    try:
        os.chmod(password_file, 0o600)
        _run([keytool, "-exportcert", "-alias", alias, "-keystore", str(keystore),
              "-storepass:file", str(password_file), "-file", str(certificate_file)])
        if not certificate_file.is_file() or not certificate_file.stat().st_size:
            raise VerificationError(f"{label} JKS alias did not export a certificate")
        return _sha256(certificate_file.read_bytes())
    finally:
        try:
            password_file.unlink(missing_ok=True)
        except OSError:
            pass


def _apk_v1_certificate_fingerprint(*, apk: Path, openssl: str,
                                     temp_dir: Path, label: str) -> str:
    if not apk.is_file() or not apk.stat().st_size:
        raise VerificationError(f"{label} APK is missing or empty")
    try:
        with zipfile.ZipFile(apk, "r") as archive:
            candidates = []
            for info in archive.infolist():
                entry = PurePosixPath(info.filename)
                if entry.parent.as_posix().upper() == "META-INF" and entry.suffix.upper() in SIGNATURE_SUFFIXES:
                    if info.file_size > MAX_SIGNATURE_BYTES:
                        raise VerificationError(f"{label} APK signer entry exceeds size limit")
                    candidates.append(info)
            if len(candidates) != 1:
                raise VerificationError(f"{label} APK must contain exactly one v1 signer entry")
            signature = archive.read(candidates[0])
    except (OSError, zipfile.BadZipFile, KeyError) as exc:
        raise VerificationError(f"{label} APK is not a readable ZIP archive") from exc

    sig_file = temp_dir / f"{label.lower()}-signer.pkcs7.der"
    certs_file = temp_dir / f"{label.lower()}-signer-certs.pem"
    cert_file = temp_dir / f"{label.lower()}-signer-cert.pem"
    der_file = temp_dir / f"{label.lower()}-signer-cert.der"
    sig_file.write_bytes(signature)
    _run([openssl, "pkcs7", "-inform", "DER", "-in", str(sig_file),
          "-print_certs", "-out", str(certs_file)])
    try:
        pem = certs_file.read_text(encoding="ascii")
    except (OSError, UnicodeError) as exc:
        raise VerificationError(f"{label} signer certificate output is unreadable") from exc
    blocks = re.findall(r"-----BEGIN CERTIFICATE-----\s+.*?-----END CERTIFICATE-----",
                        pem, flags=re.DOTALL)
    if len(blocks) != 1:
        raise VerificationError(f"{label} APK signer entry must contain exactly one X.509 certificate")
    cert_file.write_text(blocks[0] + "\n", encoding="ascii")
    _run([openssl, "x509", "-in", str(cert_file), "-outform", "DER", "-out", str(der_file)])
    der = der_file.read_bytes()
    if not der:
        raise VerificationError(f"{label} APK signer certificate is empty")
    return _sha256(der)


def verify_pair(*, host_apk: Path, caller_apk: Path, host_keystore: Path,
                caller_keystore: Path, properties_file: Path, apksigner: str,
                keytool: str = "keytool", openssl: str = "openssl",
                host_alias: str = "host-fixture", caller_alias: str = "caller-fixture",
                temp_parent: Path | None = None) -> dict[str, str]:
    host_password = read_gradle_property(properties_file, HOST_PROPERTY)
    caller_password = read_gradle_property(properties_file, CALLER_PROPERTY)
    _run([apksigner, "verify", "--verbose", str(host_apk)])
    _run([apksigner, "verify", "--verbose", str(caller_apk)])
    with tempfile.TemporaryDirectory(prefix="provider-fixture-signers-", dir=temp_parent) as name:
        temp_dir = Path(name)
        os.chmod(temp_dir, 0o700)
        host_expected = _export_jks_certificate(
            keytool=keytool, keystore=host_keystore, alias=host_alias,
            password=host_password, temp_dir=temp_dir, label="Host")
        caller_expected = _export_jks_certificate(
            keytool=keytool, keystore=caller_keystore, alias=caller_alias,
            password=caller_password, temp_dir=temp_dir, label="Caller")
        host_actual = _apk_v1_certificate_fingerprint(
            apk=host_apk, openssl=openssl, temp_dir=temp_dir, label="Host")
        caller_actual = _apk_v1_certificate_fingerprint(
            apk=caller_apk, openssl=openssl, temp_dir=temp_dir, label="Caller")
    if host_actual != host_expected:
        raise VerificationError("Host APK signer does not match the Host disposable JKS alias")
    if caller_actual != caller_expected:
        raise VerificationError("Caller APK signer does not match the Caller disposable JKS alias")
    if host_actual == caller_actual:
        raise VerificationError("Host and Caller APK signer certificates must be distinct")
    return {
        "host_signer_sha256": host_actual,
        "caller_signer_sha256": caller_actual,
        "signers_distinct": "true",
        "signature_verification": "passed",
    }


def _latest_apksigner(sdk_root: Path) -> str:
    candidates = list((sdk_root / "build-tools").glob("*/apksigner"))
    if not candidates:
        raise VerificationError("Android SDK apksigner is unavailable")
    def version(path: Path) -> tuple[int, ...]:
        numbers = re.findall(r"\d+", path.parent.name)
        return tuple(int(item) for item in numbers) or (0,)
    selected = max(candidates, key=version)
    if not selected.is_file():
        raise VerificationError("Android SDK apksigner is unavailable")
    return str(selected)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host-apk", type=Path, required=True)
    parser.add_argument("--caller-apk", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--android-sdk", type=Path, required=True)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    workspace = args.workspace.resolve()
    try:
        result = verify_pair(
            host_apk=args.host_apk.resolve(), caller_apk=args.caller_apk.resolve(),
            host_keystore=workspace / "security-fixture-keys" / "host-security-fixture.jks",
            caller_keystore=workspace / "security-fixture-keys" / "caller-security-fixture.jks",
            properties_file=workspace / "gradle.properties",
            apksigner=_latest_apksigner(args.android_sdk.resolve()), temp_parent=workspace,
        )
    except VerificationError as exc:
        print(f"[BLOCKED] {exc}", file=sys.stderr)
        return 2
    except Exception:
        print("[BLOCKED] Unexpected signer verification failure", file=sys.stderr)
        return 3
    for key, value in result.items():
        print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
