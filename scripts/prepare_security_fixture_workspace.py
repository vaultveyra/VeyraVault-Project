#!/usr/bin/env python3
"""Prepare a disposable Engine-enabled Host + external Caller build workspace."""

from pathlib import Path
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_WORKSPACE = ROOT / "build_workspace"
ENGINE_COMMIT = "89b59836c66f173756a4ae258cf379a957649820"

HOST_STORE_PASSWORD = secrets.token_urlsafe(32)
CALLER_STORE_PASSWORD = secrets.token_urlsafe(32)


def run(arguments, cwd=None, check=True, timeout=None):
    return subprocess.run(arguments, cwd=cwd or ROOT, check=check,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          timeout=timeout)


def assert_tracked_product_inputs_clean():
    guarded = [
        "app/build.gradle",
        "settings.gradle",
        "app/src/main",
        "app/src/debug",
        "scripts/build_neon_probe.py",
        ".github/workflows/build-and-audit.yml",
    ]
    run(["git", "diff", "--quiet", "HEAD", "--", *guarded])
    run(["git", "diff", "--cached", "--quiet", "--", *guarded])


def write_fixture_signing_properties(workspace):
    """Persist per-run signing passwords only in the disposable build workspace."""
    path = workspace / "gradle.properties"
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    managed_keys = {
        "securityFixtureHostStorePassword",
        "securityFixtureCallerStorePassword",
    }
    for line in existing.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "!")):
            continue
        key = stripped.split("=", 1)[0].split(":", 1)[0].strip()
        if key in managed_keys:
            raise RuntimeError("Refusing to overwrite an existing ephemeral fixture signing property: " + key)

    prefix = existing
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    additions = (
        "securityFixtureHostStorePassword=" + HOST_STORE_PASSWORD + "\n"
        "securityFixtureCallerStorePassword=" + CALLER_STORE_PASSWORD + "\n"
    )
    path.write_text(prefix + additions, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError as error:
        raise RuntimeError("Could not restrict permissions on ephemeral fixture gradle.properties") from error


def create_test_keystore(path, alias, password, distinguished_name, workspace):
    if path.exists():
        raise RuntimeError("Refusing to overwrite an existing fixture keystore: " + str(path))
    # keytool supports file-backed password options; the secret itself must
    # never appear in argv. The temporary directory and file are private and
    # are removed by TemporaryDirectory on success, error or timeout.
    with tempfile.TemporaryDirectory(prefix="veyra-keytool-", dir=workspace) as temp_dir:
        password_file = Path(temp_dir) / "keytool-password.txt"
        descriptor = os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(password)
        os.chmod(password_file, 0o600)
        command = [
            shutil.which("keytool") or "keytool",
            "-genkeypair",
            "-noprompt",
            "-storetype", "JKS",
            "-keystore", str(path),
            "-storepass:file", str(password_file),
            "-keypass:file", str(password_file),
            "-alias", alias,
            "-keyalg", "RSA",
            "-keysize", "2048",
            "-validity", "3650",
            "-dname", distinguished_name,
        ]
        run(command, cwd=workspace, timeout=60)


def patch_temporary_neon_probe_script(temp_root):
    probe = temp_root / "scripts" / "build_neon_probe.py"
    source = probe.read_text(encoding="utf-8")
    old = (
        '    toolchain = sdk / "ndk" / NDK_VERSION / "toolchains" / "llvm" / '
        '"prebuilt" / "linux-x86_64"\n'
    )
    new = (
        '    prebuilt = sdk / "ndk" / NDK_VERSION / "toolchains" / "llvm" / "prebuilt"\n'
        '    host_tag = next((name for name in ("darwin-arm64", "darwin-x86_64", '
        '"linux-x86_64") if (prebuilt / name).is_dir()), None)\n'
        '    if host_tag is None:\n'
        '        fail("No NDK LLVM host toolchain is installed for this runner")\n'
        '    toolchain = prebuilt / host_tag\n'
    )
    if source.count(old) != 1:
        raise RuntimeError("Temporary NEON probe host-toolchain anchor is missing or ambiguous")
    # This edit exists only in the detached temporary Git worktree. The
    # tracked repository script is asserted clean before and after preparation.
    probe.write_text(source.replace(old, new, 1), encoding="utf-8")



def insert_guard_after_plugins_block(app_gradle, guard):
    """Insert a normal Gradle statement after the mandatory leading plugins block."""
    marker = "def securityFixtureHostStorePassword ="
    if marker in app_gradle:
        raise RuntimeError("Refusing to insert the security fixture guard more than once")

    match = re.match(r"\A[ \t]*plugins[ \t]*\{", app_gradle)
    if match is None:
        raise RuntimeError("Generated Engine app/build.gradle must begin with a plugins {} block")

    depth = 0
    quote = None
    triple_quote = False
    escaped = False
    line_comment = False
    block_comment = False
    index = match.end() - 1

    while index < len(app_gradle):
        char = app_gradle[index]
        next_char = app_gradle[index + 1] if index + 1 < len(app_gradle) else ""

        if line_comment:
            if char == "\n":
                line_comment = False
            index += 1
            continue

        if block_comment:
            if char == "*" and next_char == "/":
                block_comment = False
                index += 2
            else:
                index += 1
            continue

        if quote is not None:
            if triple_quote:
                if app_gradle.startswith(quote * 3, index):
                    quote = None
                    triple_quote = False
                    index += 3
                else:
                    index += 1
                continue
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            index += 1
            continue

        if char == "/" and next_char == "/":
            line_comment = True
            index += 2
            continue
        if char == "/" and next_char == "*":
            block_comment = True
            index += 2
            continue
        if app_gradle.startswith("'''", index) or app_gradle.startswith('"""', index):
            quote = app_gradle[index]
            triple_quote = True
            index += 3
            continue
        if char in ("'", '"'):
            quote = char
            index += 1
            continue

        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                block_end = index + 1
                tail = app_gradle[block_end:]
                if re.match(r"\s*android[ \t]*\{", tail) is None:
                    raise RuntimeError(
                        "Expected android {} immediately after the leading plugins {} block"
                    )
                return (
                    app_gradle[:block_end]
                    + "\n\n"
                    + guard.strip("\r\n")
                    + "\n\n"
                    + tail.lstrip("\r\n")
                )
            if depth < 0:
                break
        index += 1

    raise RuntimeError("Generated Engine plugins {} block is malformed or has unmatched braces")


def augment_generated_workspace(workspace, temp_root):
    engine = workspace / "Bcore"
    if not engine.is_dir():
        raise RuntimeError("Prepared workspace is missing the pinned Bcore module")
    actual_commit = run(["git", "-C", str(workspace), "rev-parse", "HEAD"]).stdout.strip()
    if actual_commit != ENGINE_COMMIT:
        raise RuntimeError("Prepared Engine HEAD does not match the immutable Stage 9.44 pin")

    source_caller = temp_root / "security-caller"
    target_caller = workspace / "security-caller"
    if not source_caller.is_dir() or target_caller.exists():
        raise RuntimeError("Caller fixture source is missing or workspace destination already exists")
    shutil.copytree(source_caller, target_caller)

    settings_file = workspace / "settings.gradle"
    settings = settings_file.read_text(encoding="utf-8")
    include_line = "include ':security-caller'"
    if include_line in settings:
        raise RuntimeError("security-caller module was already included")
    settings_file.write_text(settings.rstrip() + "\n" + include_line + "\n", encoding="utf-8")

    app_gradle_file = workspace / "app" / "build.gradle"
    app_gradle = app_gradle_file.read_text(encoding="utf-8")
    build_types_anchor = "    buildTypes {\n"
    if app_gradle.count(build_types_anchor) != 1:
        raise RuntimeError("Generated app Gradle buildTypes anchor is missing or ambiguous")
    if "engineSecurity {" in app_gradle or "engineSecurityImplementation" in app_gradle:
        raise RuntimeError("Generated engineSecurity variant already exists")
    if "    signingConfigs {" in app_gradle:
        raise RuntimeError("Generated app already contains a signingConfigs block")

    host_password_guard = """def securityFixtureHostStorePassword = rootProject.findProperty("securityFixtureHostStorePassword")
if (!(securityFixtureHostStorePassword instanceof String) || securityFixtureHostStorePassword.trim().isEmpty()) {
    throw new GradleException("Missing ephemeral securityFixtureHostStorePassword")
}

"""
    app_gradle = insert_guard_after_plugins_block(app_gradle, host_password_guard)

    signing_block = """    signingConfigs {
        engineSecurity {
            storeFile rootProject.file("security-fixture-keys/host-security-fixture.jks")
            storePassword securityFixtureHostStorePassword
            keyAlias "host-fixture"
            keyPassword securityFixtureHostStorePassword
        }
    }

"""
    variant_block = """    buildTypes {
        engineSecurity {
            initWith release
            applicationIdSuffix ".securityfixture"
            debuggable false
            signingConfig signingConfigs.engineSecurity
            minifyEnabled false
            shrinkResources false
            matchingFallbacks = ['release']
            ndk {
                abiFilters "arm64-v8a"
            }
        }
"""
    app_gradle = app_gradle.replace(build_types_anchor, signing_block + variant_block, 1)

    release_dependency = "    releaseImplementation project(':Bcore')"
    if app_gradle.count(release_dependency) != 1:
        raise RuntimeError("Generated Release Bcore dependency anchor is missing or ambiguous")
    fixture_dependencies = (
        "    engineSecurityImplementation project(':Bcore')\n"
        "    engineSecurityCompileOnly 'androidx.room:room-runtime:2.6.1'\n"
    )
    app_gradle = app_gradle.replace(release_dependency,
                                    fixture_dependencies + release_dependency, 1)
    if app_gradle.count("engineSecurityImplementation project(':Bcore')") != 1:
        raise RuntimeError("Could not establish exactly one Engine runtime dependency")
    app_gradle_file.write_text(app_gradle, encoding="utf-8")

    write_fixture_signing_properties(workspace)

    keys = workspace / "security-fixture-keys"
    if keys.exists():
        raise RuntimeError("Refusing to reuse an existing security fixture key directory")
    keys.mkdir(parents=True)
    create_test_keystore(keys / "host-security-fixture.jks", "host-fixture",
                         HOST_STORE_PASSWORD, "CN=VeyraVault Disposable Host Fixture",
                         workspace)
    create_test_keystore(keys / "caller-security-fixture.jks", "caller-fixture",
                         CALLER_STORE_PASSWORD, "CN=VeyraVault Disposable Caller Fixture",
                         workspace)


def main():
    assert_tracked_product_inputs_clean()
    if OUTPUT_WORKSPACE.exists():
        raise RuntimeError("Refusing to overwrite existing build_workspace")

    # Prepare in a detached worktree so macOS can select its own NDK host tag
    # without editing the tracked Linux CI probe script.
    runner_temp = os.environ.get("RUNNER_TEMP")
    with tempfile.TemporaryDirectory(prefix="veyra-security-fixture-", dir=runner_temp) as temp:
        temp_root = Path(temp) / "checkout"
        run(["git", "worktree", "add", "--detach", str(temp_root), "HEAD"])
        try:
            patch_temporary_neon_probe_script(temp_root)
            prepare = temp_root / "scripts" / "prepare_workspace.py"
            if not prepare.is_file():
                raise RuntimeError("Pinned Engine workspace preparation script is missing")
            run([sys.executable, str(prepare)], cwd=temp_root)

            workspace = temp_root / "build_workspace"
            if not workspace.is_dir():
                raise RuntimeError("Pinned Engine workspace preparation did not produce build_workspace")
            augment_generated_workspace(workspace, temp_root)
            shutil.copytree(workspace, OUTPUT_WORKSPACE)
        finally:
            run(["git", "worktree", "remove", "--force", str(temp_root)],
                check=False)

    assert_tracked_product_inputs_clean()

    print("[PASS] Pinned Engine workspace verified: " + ENGINE_COMMIT)
    print("[PASS] Dedicated engineSecurity variant added only to generated workspace")
    print("[PASS] Independent security-caller module added only to generated workspace")
    print("[PASS] Distinct disposable signing keys created inside build_workspace")
    print("[PASS] Linux/macOS NDK host selection applied only in detached worktree")
    print("[PASS] Tracked production Gradle, Manifest, NEON probe and workflow unchanged")
    print("[INFO] Build :app:assembleEngineSecurity, :security-caller:assembleDebug and :app:assembleRelease")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("[BLOCKED] " + type(error).__name__ + ": " + str(error), file=sys.stderr)
        raise
