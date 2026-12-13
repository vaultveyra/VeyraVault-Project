#!/usr/bin/env python3
"""Verify the generated pinned BlackBox Core exposes internal bootstrap failure stages."""
import argparse
import re
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--workspace", default="build_workspace")
args = parser.parse_args()

core_path = (
    Path(args.workspace)
    / "Bcore/src/main/java/top/niunaijun/blackbox/BlackBoxCore.java"
)
if not core_path.is_file():
    raise SystemExit("FAIL: generated pinned BlackBoxCore.java is missing")
source = core_path.read_text(encoding="utf-8")

required = (
    "VEYRAVAULT_BOOTSTRAP_DIAGNOSTICS",
    "getVeyraBootstrapDiagnostics()",
    "recordVeyraBootstrapFailure",
    "VEYRAVAULT_BOOTSTRAP_DIAGNOSTIC",
    'mVeyraAttachStage = "ESSENTIAL_PROPERTIES"',
    'mVeyraCreateStage = "POST_PROVIDER_HOOK_MANAGER_INIT"',
    "VEYRAVAULT_DEFER_HOOK_MANAGER_UNTIL_POST_PROVIDER_PUBLISH",
    "VEYRAVAULT_POST_PROVIDER_HOOK_INIT_COMPLETE",
    "mVeyraHookInitStatus",
    'mVeyraCreateStage = "ENSURE_BLACK_PROCESS"',
    'mVeyraCreateStatus = "FALLBACK_AFTER_EXCEPTION"',
    'recordVeyraBootstrapFailure("ATTACH_ESSENTIAL_PROPERTIES", e)',
    'recordVeyraBootstrapFailure("DO_CREATE_SERVICE_MANAGER", e)',
    'recordVeyraBootstrapFailure("DO_CREATE_FALLBACK", fallbackEx)',
    'recordVeyraBootstrapFailure("NATIVE_CORE_INIT", e)',
    'recordVeyraBootstrapFailure("PROPER_SERVICE_MANAGER_INIT", e)',
    'recordVeyraBootstrapFailure("ACTIVITY_THREAD_HOOK", e)',
    'recordVeyraBootstrapFailure("SYSTEM_HOOKS", e)',
    'recordVeyraBootstrapFailure("ESSENTIAL_REFLECTION_UNSEAL", t)',
    'recordVeyraBootstrapFailure("ESSENTIAL_NATIVE_RESOURCE_DISABLE", e)',
    "throw failure;",
)
missing = [fragment for fragment in required if fragment not in source]
if missing:
    raise SystemExit("FAIL: generated BlackBox bootstrap diagnostics missing: " + repr(missing))

def extract_java_method(text, signature):
    assert text.count(signature) == 1, "expected exactly one method: " + signature
    start = text.index(signature)
    opening = text.index("{", start + len(signature))
    depth = 0
    for index in range(opening, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    raise AssertionError("unbalanced method braces: " + signature)


record_method = extract_java_method(
    source, "private static synchronized void recordVeyraBootstrapFailure"
)
assert "getMessage()" not in record_method
assert "currentTimeMillis" not in record_method

getter = extract_java_method(source, "public String getVeyraBootstrapDiagnostics()")
assert "getMessage()" not in getter
assert "mVeyraAttachStage" in getter and "mVeyraCreateStage" in getter
assert '";H=" + mVeyraHookInitStatus' in getter

for signature, label in (
    ("public void doAttachBaseContext(Context context,", "doAttachBaseContext"),
    ("public void doCreate()", "doCreate"),
    ("private static void ensureProperInitialization()", "ensureProperInitialization"),
    ("public static void installSystemHooks()", "installSystemHooks"),
    ("private void setEssentialProperties(Context context, ClientConfiguration clientConfiguration)", "setEssentialProperties"),
):
    method = extract_java_method(source, signature)
    assert not re.search(
        r"Slog\.(?:e|w)\([^;]*getMessage\s*\(",
        method, re.S
    ), label + ": Throwable message must not enter log payloads"
    assert not re.search(
        r"Slog\.(?:e|w)\([^;]*,\s*(?:e|t|fallbackEx)\s*\);",
        method, re.S
    ), label + ": raw Throwable logging is forbidden"

assert "VEYRAVAULT_SAFE_EXCEPTION_LOGGING" in source
assert "veyraFailureType(e)" in source and "veyraFailureType(t)" in source

# Legacy daemon recovery classifications remain intact; their messages are not logged.
attach = extract_java_method(source, "public void doAttachBaseContext(Context context,")
assert 'e.getMessage().contains("MissingForegroundServiceTypeException")' in attach
assert 'e.getMessage().contains("process is bad")' in attach
assert "HookManager.get().init()" not in attach

create = extract_java_method(source, "public void doCreate()")
assert "HookManager.get().init()" in create
assert create.index("HookManager.get().init()") < create.index("ensureBlackProcessInitialized()")
assert 'mVeyraHookInitStatus = "COMPLETED"' in create
assert "VEYRAVAULT_POST_PROVIDER_HOOK_INIT" in create

prepare = Path("scripts/prepare_workspace.py").read_text(encoding="utf-8")
assert "from patch_engine_bootstrap_diagnostics import apply as apply_bootstrap_diagnostics" in prepare
assert "apply_bootstrap_diagnostics(WORKSPACE)" in prepare

print("PASS: generated BlackBox bootstrap diagnostics capture swallowed failure stages and exception classes only.")
print("PASS: existing fallback/control flow remains in place; no Throwable messages are added to diagnostics.")
