#!/usr/bin/env python3
"""Static contract for Stage 8.10's per-app diagnostic scope and safe launch guard."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
engine = (root / "app/src/main/java/com/veyravault/space/core/Engine.java").read_text(encoding="utf-8")
compatibility = (root / "app/src/main/java/com/veyravault/space/core/CompatibilityManager.java").read_text(encoding="utf-8")
doc = (root / "docs/STAGE_8_10_APP_COMPATIBILITY_DIAGNOSTICS.md").read_text(encoding="utf-8")

launch_start = engine.index("public static CloneLaunchResult launchCloneDetailed(")
launch_brace = engine.index("{", launch_start)
depth = 0
for i in range(launch_brace, len(engine)):
    if engine[i] == "{":
        depth += 1
    elif engine[i] == "}":
        depth -= 1
        if depth == 0:
            launch = engine[launch_brace + 1:i]
            break
else:
    raise AssertionError("Unclosed launchCloneDetailed method")

# The alternate ARMv7 branch is dispatched before host Engine checks. It must not
# enter the 64-bit Engine and must return the helper's exact per-Clone launch result.
alternate_start = launch.index("if (Runtime32EngineClient.isRuntime32Clone(entry)")
alternate_call = launch.index("Runtime32EngineClient.launchClone(ctx, entry)", alternate_start)
alternate_return = launch.index("return new CloneLaunchResult(alternate.launched, alternate.failure,", alternate_call)
host_guard = launch.index(
    "CloneStore.requireCloneOperational(ctx, entry.packageName, entry.userId);",
    alternate_return,
)
host_branch = launch.rfind("        try {", alternate_return, host_guard)
assert host_branch >= alternate_return
assert alternate_start < alternate_call < alternate_return < host_branch < host_guard
assert "Runtime32EngineClient.COMPANION_PACKAGE.equals(ctx.getPackageName())" in launch[alternate_start:host_branch]
assert "if (alternate.launched)" in launch[alternate_call:alternate_return]
assert "CloneStore.recordActiveLaunch(ctx, entry)" in launch[alternate_call:alternate_return]
assert "return new CloneLaunchResult(alternate.launched, alternate.failure," in launch[alternate_return:]
assert "return new CloneLaunchResult(false, \\"CLONE_CLEANUP_IN_PROGRESS\\"" in launch[alternate_start:host_branch]

# The original single-Engine launch contract remains ordered and fail-closed inside
# the host branch; the second Engine route is checked independently above.
host_launch = launch[host_branch:]
unknown = host_launch.index("installState == null || installState == CloneInstallState.UNKNOWN")
absent = host_launch.index("installState == CloneInstallState.ABSENT")
preflight = host_launch.index("NativeAbiPreflight.inspectInstalledPackage(ctx, entry.packageName)")
install = host_launch.index("installPackageAsUser(ctx, entry.packageName, entry.userId, preflight)")
hook = host_launch.index("VirtualHookManager.syncCloneHooks(ctx, entry)")
engine_launch = host_launch.index('getMethod("launchApk", String.class, int.class)')
persist = host_launch.index("CloneStore.recordActiveLaunch(ctx, entry)")

assert unknown < absent < preflight < install < hook < engine_launch < persist
assert 'new CloneLaunchResult(false, "ENGINE_INSTALL_STATE_UNKNOWN", null)' in host_launch
assert "if (!preflight.isAllowed())" in host_launch
assert '"NATIVE_ABI_PREFLIGHT_BLOCKED:" + preflight.getDiagnosticCode()' in host_launch
assert "installPackageAsUser(entry.packageName, entry.userId)" not in host_launch
assert "isInstalledAsUser(" not in host_launch

# The current report's labels must remain explicitly host-scoped.
assert "native libraries detected in the host app directory" in compatibility
assert "Engine core is discoverable" in compatibility or "Virtualization engine core is discoverable" in compatibility
assert "host" in compatibility.lower()
assert "sourceDir" in doc and "splitSourceDirs" in doc
assert "89b59836c66f173756a4ae258cf379a957649820" in doc
assert "Chrome" in doc and "Instagram" in doc and "Soroush" in doc
assert "not proof" in doc.lower()
assert "physical-device reproduction" in doc.lower()

print("Stage 8.10: UNKNOWN install state fails closed without triggering install: PASS")
print("Stage 8.10: explicit ABSENT is the only launch-time install trigger: PASS")
print("Stage 8.10: native ABI preflight precedes launch-time installation: PASS")
print("Stage 8.10: hook, Engine launch and active-launch persistence ordering preserved: PASS")
print("Stage 8.10: host-only compatibility scope and per-app evidence boundary documented: PASS")
