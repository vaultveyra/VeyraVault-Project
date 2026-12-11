from pathlib import Path

engine = Path("app/src/main/java/com/veyravault/space/core/Engine.java").read_text(encoding="utf-8")
launch = engine[engine.index("public static CloneLaunchResult launchCloneDetailed"):engine.index("public static boolean stopClone")]
assert "VirtualHookManager.syncCloneHooks(ctx, entry)" in launch
assert launch.index("VirtualHookManager.syncCloneHooks(ctx, entry)") < launch.index('getMethod("launchApk"')
assert launch.index('getMethod("launchApk"') < launch.index("CloneStore.recordActiveLaunch(ctx, entry)")
assert "public static boolean launchClone(Context ctx, CloneStore.CloneEntry entry)" in launch

repository = Path("app/src/main/java/com/veyravault/space/core/AsyncCloneLaunchRepository.java").read_text(encoding="utf-8")
assert "EngineOperationQueue.execute" in repository
assert "Executors.newSingleThreadExecutor()" not in repository
assert "CloneStore.readAllStrict(appContext)" in repository
assert "Engine.launchCloneDetailed(appContext, target)" in repository

# Generated pinned Engine must prefer the normal launcher Activity over CATEGORY_INFO.
launcher_patch = Path("scripts/patch_engine_launcher_resolution.py").read_text(encoding="utf-8")
assert "VEYRAVAULT_LAUNCHER_FIRST_RESOLUTION" in launcher_patch
assert launcher_patch.index("intentToResolve.addCategory(Intent.CATEGORY_LAUNCHER);") < launcher_patch.index(
    "intentToResolve.addCategory(Intent.CATEGORY_INFO);"
)
assert "refusing patch" in launcher_patch
assert "EngineOperationQueue.execute" in repository
assert "mainHandler.post(() -> callback.onComplete(outcome))" in repository
assert "CLONE_NOT_FOUND_IN_STRICT_REGISTRY" in repository

main = Path("app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
assert "AsyncCloneLaunchRepository.getInstance(getApplicationContext())" in main
assert "launchRepository.launchClone(pkg, uid" in main
assert "launchRepository.launchClone(item.packageName, item.userId" in main
assert "showCloneLaunchFeedback(outcome" in main
assert "Engine.launchClone(" not in main
assert "VirtualHookManager.syncCloneHooks(" not in main

print("PASS: Dashboard and shortcut launches run on a serialized worker; strict registry lookup and location hook synchronization precede Engine launch, with separate hook outcome feedback.")

# Launch failures preserve a bounded cause chain and stack frames without logging Throwable messages.
trace = Path("app/src/main/java/com/veyravault/space/core/CloneRuntimeTrace.java").read_text(encoding="utf-8")
assert "public static void recordFailure(" in trace
assert "current.getStackTrace()" in trace
assert "current.getMessage()" not in trace
assert "CloneRuntimeTrace.recordFailure(CloneRuntimeTrace.Event.ENGINE_LAUNCH_EXCEPTION" in engine

# Verify the generated immutable Engine workspace actually received the patch,
# not merely that the patch script contains the intended text.
generated_launcher = Path(
    "build_workspace/Bcore/src/main/java/top/niunaijun/blackbox/fake/frameworks/BPackageManager.java"
)
if generated_launcher.is_file():
    generated = generated_launcher.read_text(encoding="utf-8")
    method_start = generated.index("public Intent getLaunchIntentForPackage(String packageName, int userId)")
    method_end = generated.index("\n    }", method_start) + len("\n    }")
    method = generated[method_start:method_end]
    assert "VEYRAVAULT_LAUNCHER_FIRST_RESOLUTION" in method
    assert method.index("intentToResolve.addCategory(Intent.CATEGORY_LAUNCHER);") < method.index(
        "intentToResolve.addCategory(Intent.CATEGORY_INFO);"
    )
    assert "intentToResolve.removeCategory(Intent.CATEGORY_LAUNCHER);" in method
else:
    raise AssertionError("Prepared pinned Engine workspace is missing; launcher patch application was not verified.")
