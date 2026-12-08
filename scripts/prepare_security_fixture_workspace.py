#!/usr/bin/env python3
"""Prepare a disposable Engine-enabled Host + external Caller build workspace."""

from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "build_workspace"
ENGINE_COMMIT = "89b59836c66f173756a4ae258cf379a957649820"

HOST_STORE_PASSWORD = "HostFixtureOnly-2026"
CALLER_STORE_PASSWORD = "CallerFixtureOnly-2026"


def run(arguments, cwd=None):
    return subprocess.run(arguments, cwd=cwd or ROOT, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def assert_tracked_product_inputs_clean():
    guarded = [
        "app/build.gradle",
        "settings.gradle",
        "app/src/main",
        "app/src/debug",
        ".github/workflows/build-and-audit.yml",
    ]
    run(["git", "diff", "--quiet", "HEAD", "--", *guarded])
    run(["git", "diff", "--cached", "--quiet", "--", *guarded])


def create_test_keystore(path, alias, password, distinguished_name):
    if path.exists():
        raise RuntimeError("Refusing to overwrite an existing fixture keystore: " + str(path))
    command = [
        shutil.which("keytool") or "keytool",
        "-genkeypair",
        "-noprompt",
        "-storetype", "JKS",
        "-keystore", str(path),
        "-storepass", password,
        "-keypass", password,
        "-alias", alias,
        "-keyalg", "RSA",
        "-keysize", "2048",
        "-validity", "3650",
        "-dname", distinguished_name,
    ]
    run(command, cwd=WORKSPACE)


def main():
    assert_tracked_product_inputs_clean()

    prepare = ROOT / "scripts" / "prepare_workspace.py"
    if not prepare.is_file():
        raise RuntimeError("Existing pinned Engine workspace preparation script is missing")
    run([sys.executable, str(prepare)])

    engine = WORKSPACE / "Bcore"
    if not engine.is_dir():
        raise RuntimeError("Prepared workspace is missing the pinned Bcore module")
    actual_commit = run(["git", "-C", str(WORKSPACE), "rev-parse", "HEAD"]).stdout.strip()
    if actual_commit != ENGINE_COMMIT:
        raise RuntimeError("Prepared Engine HEAD does not match the immutable Stage 9.44 pin")

    source_caller = ROOT / "security-caller"
    target_caller = WORKSPACE / "security-caller"
    if not source_caller.is_dir() or target_caller.exists():
        raise RuntimeError("Caller fixture source is missing or workspace destination already exists")
    shutil.copytree(source_caller, target_caller)

    settings_file = WORKSPACE / "settings.gradle"
    settings = settings_file.read_text(encoding="utf-8")
    include_line = "include ':security-caller'"
    if include_line in settings:
        raise RuntimeError("security-caller module was already included")
    settings_file.write_text(settings.rstrip() + "\n" + include_line + "\n", encoding="utf-8")

    app_gradle_file = WORKSPACE / "app" / "build.gradle"
    app_gradle = app_gradle_file.read_text(encoding="utf-8")
    build_types_anchor = "    buildTypes {\n"
    if app_gradle.count(build_types_anchor) != 1:
        raise RuntimeError("Generated app Gradle buildTypes anchor is missing or ambiguous")
    if "engineSecurity {" in app_gradle or "engineSecurityImplementation" in app_gradle:
        raise RuntimeError("Generated engineSecurity variant already exists")
    if "    signingConfigs {" in app_gradle:
        raise RuntimeError("Generated app already contains a signingConfigs block")

    signing_block = """    signingConfigs {
        engineSecurity {
            storeFile rootProject.file("security-fixture-keys/host-security-fixture.jks")
            storePassword "HostFixtureOnly-2026"
            keyAlias "host-fixture"
            keyPassword "HostFixtureOnly-2026"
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

    keys = WORKSPACE / "security-fixture-keys"
    if keys.exists():
        raise RuntimeError("Refusing to reuse an existing security fixture key directory")
    keys.mkdir(parents=True)
    create_test_keystore(keys / "host-security-fixture.jks", "host-fixture",
                         HOST_STORE_PASSWORD, "CN=VeyraVault Disposable Host Fixture")
    create_test_keystore(keys / "caller-security-fixture.jks", "caller-fixture",
                         CALLER_STORE_PASSWORD, "CN=VeyraVault Disposable Caller Fixture")

    # The adapter is allowed to modify only build_workspace; tracked production
    # manifests, Gradle and the established workflow must stay untouched.
    assert_tracked_product_inputs_clean()

    print("[PASS] Pinned Engine workspace verified: " + ENGINE_COMMIT)
    print("[PASS] Dedicated engineSecurity variant added only to generated workspace")
    print("[PASS] Independent security-caller module added only to generated workspace")
    print("[PASS] Distinct disposable signing keys created inside build_workspace")
    print("[PASS] Tracked production Gradle, Manifest and workflow inputs unchanged")
    print("[INFO] Build only :app:assembleEngineSecurity and :security-caller:assembleDebug")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("[BLOCKED] " + type(error).__name__ + ": " + str(error), file=sys.stderr)
        raise
