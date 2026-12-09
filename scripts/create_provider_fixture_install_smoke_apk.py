#!/usr/bin/env python3
"""Build a tiny signed, code-free APK for PackageInstaller smoke testing."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def run(args, timeout=30, redactions=()):
    try:
        return subprocess.run(args, check=True, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, timeout=timeout)
    except subprocess.CalledProcessError as error:
        # Keep diagnostics useful without echoing argv (which may contain secret-file paths)
        # or any explicitly supplied sensitive values.
        diagnostic = "\n".join(
            part for part in (error.stdout or "", error.stderr or "") if part
        )
        for secret in redactions:
            if secret:
                diagnostic = diagnostic.replace(secret, "[REDACTED]")
        diagnostic = diagnostic[-4000:] if diagnostic else "No stdout/stderr was produced"
        raise RuntimeError(
            "Android build tool failed with exit code "
            + str(error.returncode) + ":\n" + diagnostic
        ) from error


def read_property(path, wanted):
    values = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "!")):
            continue
        key, sep, value = stripped.partition("=")
        if sep and key.strip() == wanted:
            values.append(value.strip())
    if len(values) != 1 or not values[0]:
        raise RuntimeError("Expected exactly one non-empty " + wanted + " property")
    return values[0]


def write_apksigner_password_file(path, password):
    """Provide one private password-file line for each apksigner password read."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\\n") as stream:
        stream.write(password + "\\n" + password + "\\n")
    os.chmod(path, 0o600)


def create_smoke_apk(workspace, android_sdk, output):
    workspace = Path(workspace).resolve()
    sdk = Path(android_sdk).resolve()
    output = Path(output).resolve()
    build_tools = sorted((sdk / "build-tools").glob("*"))
    aapt = next((p / "aapt" for p in reversed(build_tools) if (p / "aapt").is_file()), None)
    apksigner = next((p / "apksigner" for p in reversed(build_tools) if (p / "apksigner").is_file()), None)
    android_jar = sdk / "platforms" / "android-30" / "android.jar"
    keystore = workspace / "security-fixture-keys" / "caller-security-fixture.jks"
    props = workspace / "gradle.properties"
    if not aapt or not apksigner or not android_jar.is_file() or not keystore.is_file():
        raise RuntimeError("Required Android build tools, API-30 android.jar, or disposable Caller key is missing")
    password = read_property(props, "securityFixtureCallerStorePassword")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="veyra-smoke-") as temp:
        temp = Path(temp)
        manifest = temp / "AndroidManifest.xml"
        unsigned = temp / "smoke-unsigned.apk"
        password_file = temp / "keystore-password.txt"
        manifest.write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android" '
            'package="com.veyravault.securityfixture.installsmoke" '
            'android:versionCode="1" android:versionName="1.0">'
            '<uses-sdk android:minSdkVersion="21" android:targetSdkVersion="30"/>'
            '<application android:hasCode="false" android:label="Fixture Install Smoke"/>'
            '</manifest>',
            encoding="utf-8",
        )
        write_apksigner_password_file(password_file, password)
        run([str(aapt), "package", "-f", "-M", str(manifest), "-I", str(android_jar),
             "-F", str(unsigned)], timeout=30)
        run([str(apksigner), "sign", "--ks", str(keystore), "--ks-key-alias", "caller-fixture",
             "--ks-pass", "file:" + str(password_file), "--key-pass", "file:" + str(password_file),
             "--out", str(output), str(unsigned)], timeout=30, redactions=(password,))
        run([str(apksigner), "verify", "--verbose", str(output)], timeout=30)
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--android-sdk", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    path = create_smoke_apk(args.workspace, args.android_sdk, args.output)
    print("smoke_apk=" + str(path))
    print("smoke_package=com.veyravault.securityfixture.installsmoke")
    print("smoke_contains_code=false")
    print("smoke_signature=verified")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("[BLOCKED] " + type(error).__name__ + ": " + str(error))
        raise SystemExit(1)
