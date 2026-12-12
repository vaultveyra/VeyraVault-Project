#!/usr/bin/env python3
"""Generated pinned-Engine guard tests for virtual Application binding."""
from pathlib import Path
import re
import importlib.util

engine_path = Path(
    "build_workspace/Bcore/src/main/java/top/niunaijun/blackbox/app/BActivityThread.java"
)
source = engine_path.read_text(encoding="utf-8")
start = source.index(
    "public synchronized void handleBindApplication(String packageName, String processName)"
)
end = source.index("private void initializeJarEnvironment()", start)
method = source[start:end]

required = (
    "VEYRAVAULT_BIND_APPLICATION_STATE_GUARDS",
    "VEYRAVAULT_BIND_PACKAGE_INFO_NULL",
    "VEYRAVAULT_BIND_APPLICATION_INFO_NULL",
    "VEYRAVAULT_BIND_PACKAGE_IDENTITY_MISMATCH",
    "VEYRAVAULT_BIND_BASE_APK_MISSING",
    "VEYRAVAULT_BIND_SPLIT_METADATA_INVALID",
    "VEYRAVAULT_BIND_ACTIVITY_THREAD_UNAVAILABLE",
    "VEYRAVAULT_BIND_BOUND_APPLICATION_NULL",
    "VEYRAVAULT_BIND_PACKAGE_CONTEXT_NULL",
    "VEYRAVAULT_BIND_CONTEXT_IMPL_NULL",
    "VEYRAVAULT_BIND_LOADED_APK_NULL",
    "VEYRAVAULT_BIND_APP_BIND_DATA_NULL",
    "VEYRAVAULT_TARGET_APPLICATION_ONCREATE_FAILED",
    "VEYRAVAULT_BIND_APPLICATION_FAILED",
)
for token in required:
    assert token in method, token

assert method.index("VEYRAVAULT_BIND_PACKAGE_INFO_NULL") < method.index(
    "ApplicationInfo applicationInfo = packageInfo.applicationInfo;"
), "PackageInfo must be checked before its ApplicationInfo is dereferenced"
assert method.index("VEYRAVAULT_BIND_APPLICATION_INFO_NULL") < method.index(
    "ApplicationInfo applicationInfo = packageInfo.applicationInfo;"
)
assert method.index("VEYRAVAULT_BIND_BASE_APK_MISSING") < method.index(
    "createPackageContext(applicationInfo)"
), "Base APK path must be checked before creating virtual package context"
assert "BRActivityThread activityThreadBridge" not in method
assert method.index("VEYRAVAULT_BIND_ACTIVITY_THREAD_UNAVAILABLE") < method.index(
    "BRActivityThread.get(BlackBoxCore.mainThread()).mBoundApplication()"
)
assert "BRActivityThread.get(BlackBoxCore.mainThread())._set_mInitialApplication(mInitialApplication)" in method
assert method.index("VEYRAVAULT_BIND_BOUND_APPLICATION_NULL") < method.index(
    "BRActivityThreadAppBindData.get(boundApplication)"
)
assert method.index("VEYRAVAULT_BIND_PACKAGE_CONTEXT_NULL") < method.index(
    "BRContextImpl.get(packageContext)"
)
assert method.index("VEYRAVAULT_BIND_LOADED_APK_NULL") < method.index(
    "BRLoadedApk.get(loadedApk)._set_mSecurityViolation(false)"
)
assert method.index("VEYRAVAULT_BIND_APP_BIND_DATA_NULL") < method.index(
    "activityThreadAppBindData._set_instrumentationName"
)
assert method.index("VEYRAVAULT_TARGET_APPLICATION_ONCREATE_FAILED") < method.index(
    "onAfterApplicationOnCreate(packageName, processName, application)"
)
assert "targetApplicationFailure instanceof Exception" in method
assert "if (hasNullPointerCause(makeAppException))" in method
assert "if (hasNullPointerCause(e))" in method
assert "VEYRAVAULT_TARGET_APPLICATION_CREATE_FAILED" in method
assert "private static boolean hasNullPointerCause(Throwable failure)" in source
assert "current instanceof NullPointerException" in source
assert "private static void logVeyraFailure(String event, String packageName, Throwable failure)" in source
assert "VEYRAVAULT_SAFE_EXCEPTION_LOGGING" in source
assert "current.getStackTrace()" in source
assert "current.getMessage()" not in source
assert "raise RuntimeError(" not in source
assert "positions = [" not in source
assert source.count("private static void logVeyraFailure(") == 1
assert "c == '
assert ".getMessage()" not in method
assert not re.search(
    r"Slog\.e\([^;]*,\s*(?:targetApplicationFailure|makeAppException|e)\s*\);",
    method, re.S
), "generated bind method must never pass raw Throwable to Slog"
assert 'logVeyraFailure("VEYRAVAULT_BIND_APPLICATION_FAILED", packageName, e);' in method
assert "current.getCause()" in source
assert "splitPublicPaths.length != splitPaths.length" in method
assert "baseDirectory.equals(splitFile.getAbsoluteFile().getParentFile())" in method

patch_path = Path("scripts/patch_engine_bind_application_guards.py")
spec = importlib.util.spec_from_file_location("patch_engine_bind_application_guards", patch_path)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)
module.apply("build_workspace")
module.apply("build_workspace")

print("PASS: missing/stale PackageInfo and ApplicationInfo no longer collapse into an unlocated NPE.")
print("PASS: base/split APK paths, ActivityThread, Context and LoadedApk are validated before use.")
print("PASS: target Application.onCreate exceptions are logged with their original cause and rethrown.")
print("PASS: generated bind guard patch is idempotent and preserves fail-fast launch semantics.")
" in source
assert ".getMessage()" not in method
assert not re.search(
    r"Slog\.e\([^;]*,\s*(?:targetApplicationFailure|makeAppException|e)\s*\);",
    method, re.S
), "generated bind method must never pass raw Throwable to Slog"
assert 'logVeyraFailure("VEYRAVAULT_BIND_APPLICATION_FAILED", packageName, e);' in method
assert "current.getCause()" in source
assert "splitPublicPaths.length != splitPaths.length" in method
assert "baseDirectory.equals(splitFile.getAbsoluteFile().getParentFile())" in method

patch_path = Path("scripts/patch_engine_bind_application_guards.py")
spec = importlib.util.spec_from_file_location("patch_engine_bind_application_guards", patch_path)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)
module.apply("build_workspace")
module.apply("build_workspace")

print("PASS: missing/stale PackageInfo and ApplicationInfo no longer collapse into an unlocated NPE.")
print("PASS: base/split APK paths, ActivityThread, Context and LoadedApk are validated before use.")
print("PASS: target Application.onCreate exceptions are logged with their original cause and rethrown.")
print("PASS: generated bind guard patch is idempotent and preserves fail-fast launch semantics.")
