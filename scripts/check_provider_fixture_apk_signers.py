#!/usr/bin/env python3
"""Verify disposable Host/Caller APK signatures against their exact JKS aliases."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile


def unique_v1_signature_entry(entries: list[str]) -> str:
    candidates = [
        name for name in entries
        if name.upper().startswith("META-INF/")
        and "/" not in name[len("META-INF/"):]
        and name.upper().endswith((".RSA", ".DSA", ".EC"))
    ]
    if len(candidates) != 1:
        raise ValueError(f"Expected exactly one V1 signature entry; found {len(candidates)}")
    return candidates[0]


def read_unique_gradle_property(path: Path, wanted: str) -> str:
    values: list[str] = []
    with path.open("r", encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith(("#", "!")):
                continue
            key, separator, value = line.partition("=")
            if separator and key.strip() == wanted:
                values.append(value.strip())
    if len(values) != 1 or not values[0]:
        raise ValueError(f"Required disposable property is missing or duplicated: {wanted}")
    return values[0]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require_matching_distinct_signers(
    host_apk_cert: str,
    caller_apk_cert: str,
    host_keystore_cert: str,
    caller_keystore_cert: str,
) -> None:
    if host_apk_cert != host_keystore_cert:
        raise ValueError("Host APK signer does not match the Host fixture keystore")
    if caller_apk_cert != caller_keystore_cert:
        raise ValueError("Caller APK signer does not match the Caller fixture keystore")
    if host_apk_cert == caller_apk_cert:
        raise ValueError("Host and Caller fixture keys unexpectedly share one signer certificate")


def checked(command: list[str], *, input_bytes: bytes | None = None) -> bytes:
    try:
        result = subprocess.run(
            command,
            input=input_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise RuntimeError("Required Android signing verification command failed") from error
    return result.stdout


def apk_v1_certificate_sha256(apk: Path, openssl: str) -> str:
    try:
        with zipfile.ZipFile(apk, "r") as archive:
            entry = unique_v1_signature_entry(archive.namelist())
            signature = archive.read(entry)
    except (OSError, zipfile.BadZipFile, KeyError) as error:
        raise RuntimeError("Could not read the APK V1 signature entry") from error

    pem_chain = checked(
        [openssl, "pkcs7", "-inform", "DER", "-print_certs"],
        input_bytes=signature,
    )
    cert_count = pem_chain.count(b"-----BEGIN CERTIFICATE-----")
    if cert_count != 1:
        raise ValueError(f"Expected exactly one signer certificate; found {cert_count}")
    der_cert = checked(
        [openssl, "x509", "-inform", "PEM", "-outform", "DER"],
        input_bytes=pem_chain,
    )
    return sha256(der_cert)


def keystore_certificate_sha256(
    keytool: str,
    keystore: Path,
    alias: str,
    password: str,
    password_file: Path,
) -> str:
    password_file.write_text(password, encoding="utf-8")
    password_file.chmod(0o600)
    certificate = checked([
        keytool,
        "-exportcert",
        "-keystore", str(keystore),
        "-storetype", "JKS",
        "-storepass:file", str(password_file),
        "-alias", alias,
    ])
    return sha256(certificate)


def verify_apk(apksigner: str, apk: Path) -> None:
    checked([apksigner, "verify", "--verbose", str(apk)])


def inspect(args: argparse.Namespace) -> dict[str, str]:
    workspace = args.workspace.resolve()
    sdk_root = args.android_sdk.resolve()
    properties = workspace / "gradle.properties"
    host_keystore = workspace / "security-fixture-keys" / "host-security-fixture.jks"
    caller_keystore = workspace / "security-fixture-keys" / "caller-security-fixture.jks"
    for required in (properties, host_keystore, caller_keystore, args.host_apk, args.caller_apk):
        if not required.is_file():
            raise ValueError(f"Required disposable fixture file is missing: {required}")

    apksigner_candidates = sorted((sdk_root / "build-tools").glob("*/apksigner"))
    if not apksigner_candidates:
        raise ValueError("Android apksigner is unavailable")
    apksigner = str(apksigner_candidates[-1])
    keytool = shutil.which("keytool")
    openssl = shutil.which("openssl")
    if not keytool or not openssl:
        raise ValueError("keytool or OpenSSL is unavailable")

    host_password = read_unique_gradle_property(properties, "securityFixtureHostStorePassword")
    caller_password = read_unique_gradle_property(properties, "securityFixtureCallerStorePassword")

    with tempfile.TemporaryDirectory(prefix="provider-fixture-signer-") as temp:
        private_temp = Path(temp)
        host_key_cert = keystore_certificate_sha256(
            keytool, host_keystore, "host-fixture", host_password,
            private_temp / "host-storepass",
        )
        caller_key_cert = keystore_certificate_sha256(
            keytool, caller_keystore, "caller-fixture", caller_password,
            private_temp / "caller-storepass",
        )
        verify_apk(apksigner, args.host_apk)
        verify_apk(apksigner, args.caller_apk)
        host_apk_cert = apk_v1_certificate_sha256(args.host_apk, openssl)
        caller_apk_cert = apk_v1_certificate_sha256(args.caller_apk, openssl)

    require_matching_distinct_signers(
        host_apk_cert, caller_apk_cert, host_key_cert, caller_key_cert
    )
    return {
        "host_apksigner_verify": "PASS",
        "caller_apksigner_verify": "PASS",
        "host_apk_signer_sha256": host_apk_cert,
        "caller_apk_signer_sha256": caller_apk_cert,
        "host_keystore_match": "PASS",
        "caller_keystore_match": "PASS",
        "distinct_apk_signers": "PASS",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host-apk", type=Path, required=True)
    parser.add_argument("--caller-apk", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--android-sdk", type=Path, required=True)
    args = parser.parse_args()
    try:
        results = inspect(args)
    except Exception as error:
        print(f"[BLOCKED] {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    for key, value in results.items():
        print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
