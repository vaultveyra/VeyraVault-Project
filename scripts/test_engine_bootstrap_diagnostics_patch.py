#!/usr/bin/env python3
"""Verify the generated pinned BlackBox Core exposes internal bootstrap failure stages."""
import argparse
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
    'mVeyraAttachStage = "HOOK_MANAGER_INIT"',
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

record_start = source.index("private static synchronized void recordVeyraBootstrapFailure")
record_end = source.index("public String getVeyraBootstrapDiagnostics()", record_start)
record_method = source[record_start:record_end]
assert "getMessage()" not in record_method
assert "currentTimeMillis" not in record_method

getter_start = source.index("public String getVeyraBootstrapDiagnostics()")
getter_end = source.index("public void doAttachBaseContext(Context context,", getter_start)
getter = source[getter_start:getter_end]
assert "getMessage()" not in getter
assert "mVeyraAttachStage" in getter and "mVeyraCreateStage" in getter

prepare = Path("scripts/prepare_workspace.py").read_text(encoding="utf-8")
assert "from patch_engine_bootstrap_diagnostics import apply as apply_bootstrap_diagnostics" in prepare
assert "apply_bootstrap_diagnostics(WORKSPACE)" in prepare

print("PASS: generated BlackBox bootstrap diagnostics capture swallowed failure stages and exception classes only.")
print("PASS: existing fallback/control flow remains in place; no Throwable messages are added to diagnostics.")
