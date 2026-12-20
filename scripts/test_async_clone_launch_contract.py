from pathlib import Path

engine = Path("app/src/main/java/com/veyravault/space/core/Engine.java").read_text(encoding="utf-8")
launch = engine[engine.index("public static CloneLaunchResult launchCloneDetailed"):engine.index("public static boolean stopClone")]
assert "VirtualHookManager.syncCloneHooks(ctx, entry)" in launch
assert launch.index("VirtualHookManager.syncCloneHooks(ctx, entry)") < launch.index('getMethod("launchApk"')
# The ARMv7 companion and host Engine are distinct launch paths. Each may
# persist the active marker only after its own explicit successful launch result.
alternate_start = launch.index("if (Runtime32EngineClient.isRuntime32Clone(entry)")
alternate_call = launch.index("Runtime32EngineClient.launchClone(ctx, entry)", alternate_start)
alternate_guard = launch.index("if (alternate.launched)", alternate_call)
alternate_marker = launch.index("CloneStore.recordActiveLaunch(ctx, entry)", alternate_guard)
alternate_return = launch.index(
    "return new CloneLaunchResult(alternate.launched, alternate.failure,", alternate_marker
)
host_path = launch.index("        try {\n            // Defence in depth", alternate_return)
host_launch_call = launch.index('getMethod("launchApk"', host_path)
host_marker = launch.index("CloneStore.recordActiveLaunch(ctx, entry)", host_launch_call)
assert alternate_start < alternate_call < alternate_guard < alternate_marker < alternate_return < host_path
assert host_launch_call < host_marker
assert "if (!Boolean.TRUE.equals(value))" in launch[host_path:host_marker]
assert "ENGINE_LAUNCH_ACCEPTED" in launch[host_path:host_marker]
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
replacement_start = launcher_patch.index('replacement = """')
replacement_end = launcher_patch.index('"""', replacement_start + len('replacement = """'))
launcher_replacement = launcher_patch[replacement_start:replacement_end]
assert "Refusing host PackageManager fallback for virtual launch" in launcher_replacement
assert "return createFallbackLaunchIntent(packageName);" not in launcher_replacement
assert "return null;" in launcher_replacement
for token in (
    "VEYRAVAULT_LAUNCH_RESOLVE_BEGIN",
    "VEYRAVAULT_LAUNCH_RESOLVE_BLOCKED",
    "VEYRAVAULT_LAUNCH_RESOLVE_MISS",
    "VEYRAVAULT_LAUNCH_RESOLVE_EMPTY",
    "VEYRAVAULT_LAUNCH_RESOLVE_SELECTED",
    "VEYRAVAULT_LAUNCH_RESOLVE_COMPONENT_MISMATCH",
):
    assert token in launcher_replacement, token
assert launcher_replacement.index("packageName.equals(resolvedPackage)") < launcher_replacement.index(
    "intent.setClassName(resolvedPackage, resolvedActivity)"
)
assert launcher_replacement.index("Collections.sort(ris") < launcher_replacement.index("ResolveInfo resolvedInfo = ris.get(0)")
assert launcher_replacement.index("Integer.compare(right.priority, left.priority)") < launcher_replacement.index(
    "Integer.compare(right.preferredOrder, left.preferredOrder)"
) < launcher_replacement.index("right.isDefault != left.isDefault") < launcher_replacement.index(
    "Integer.compare(right.match, left.match)"
)
assert "getExtras()" not in launcher_replacement
assert "getMessage()" not in launcher_replacement
assert "Log.getStackTraceString" not in launcher_replacement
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
assert "CloneRuntimeTrace.Event.ACTIVE_LAUNCH_MARKER_WRITE_FAILED" in engine
assert "CloneStore.recordActiveLaunch(ctx, entry)" in launch
assert "return new CloneLaunchResult(true," in launch
assert launch.index("ENGINE_LAUNCH_ACCEPTED", host_path) < host_marker
assert "ENGINE_INSTALL_FAILED:" in launch and "getLastInstallDiagnostic()" in launch
marker_failure = launch[host_marker:]
assert "ACTIVE_LAUNCH_MARKER_WRITE_FAILED:" in marker_failure
assert "CloneRuntimeTrace.recordFailure" in marker_failure

# Preparation failures also emit bounded stack metadata and never expose Throwable messages.
assert "CloneRuntimeTrace.recordFailure(CloneRuntimeTrace.Event.ENGINE_LAUNCH_EXCEPTION" in repository
assert "failure.getMessage()" not in repository
assert '"CLONE_LAUNCH_PREPARATION_FAILED:"' in repository

# Bootstrap must preserve the final Engine class-resolution failure instead of
# collapsing every Class.forName/get() failure into an indistinguishable null.
resolver_start = engine.index("private static Object resolveCoreForBootstrap()")
resolver_end = engine.index("private static volatile boolean attachInvocationCompleted", resolver_start)
resolver = engine[resolver_start:resolver_end]
assert "HostCpuCompatibility.isEngineSupported()" in resolver
assert "Class.forName(className)" in resolver
assert "get.invoke(null)" in resolver
assert "lastFailure = failure;" in resolver
assert "unavailable.initCause(lastFailure);" in resolver
assert '"ENGINE_CORE_RESOLUTION_FAILED"' in resolver
assert "getMessage()" not in resolver
assert "bootstrapCore = resolveCoreForBootstrap();" in engine[
    engine.index("public static boolean doAttachBaseContext"):
    engine.index("private static Object buildClientConfig")
]
assert "Object core = resolveCoreForBootstrap();" in engine[
    engine.index("public static boolean doOnCreate"):
    engine.index("private static volatile boolean profileLifecycleCallbackRegistered")
]
# Preserve getCore()'s nullable compatibility contract for non-bootstrap callers.
get_core = engine[engine.index("public static Object getCore()"):
                 engine.index("/**", engine.index("public static Object getCore()"))]
assert "catch (Throwable ignored)" in get_core
assert "return null;" in get_core

# Engine bootstrap failures must be observable and must gate later initialization.
attach = engine[engine.index("public static boolean doAttachBaseContext"):engine.index("private static Object buildClientConfig")]
create = engine[engine.index("public static boolean doOnCreate"):engine.index("private static volatile boolean profileLifecycleCallbackRegistered")]
assert "return false;" in attach and "CloneRuntimeTrace.recordFailure" in attach
assert "ENGINE_BOOTSTRAP_ATTACH_COMPLETED" in attach
assert "catch (Throwable ignored)" not in attach
assert "attachInvocationCompleted" in create
assert "CloneRuntimeTrace.recordFailure" in create
assert "ENGINE_BOOTSTRAP_CREATE_COMPLETED" in create
assert "catch (Throwable ignored)" not in create
assert "getMessage()" not in attach and "getMessage()" not in create

vault_app = Path("app/src/main/java/com/veyravault/space/VaultApp.java").read_text(encoding="utf-8")
assert "engineAttachInvocationCompleted = Engine.doAttachBaseContext(this, localized);" in vault_app
assert "engineCreateInvocationCompleted = engineAttachInvocationCompleted && Engine.doOnCreate(this);" in vault_app
assert "if (engineCreateInvocationCompleted)" in vault_app
assert "Engine.registerCloneProfileLifecycleCallback(this)" in vault_app
assert "Engine.getBootstrapDiagnostic()" in vault_app

trace_events = trace[trace.index("public enum Event"):trace.index("private CloneRuntimeTrace")]
for event in ("ENGINE_BOOTSTRAP_ATTACH_COMPLETED", "ENGINE_BOOTSTRAP_CREATE_COMPLETED", "ENGINE_BOOTSTRAP_FAILED"):
    assert event in trace_events

print("PASS: Engine bootstrap invocation failures are bounded/local, and create/lifecycle setup is gated on attach completion.")

# An Engine InstallResult.success flag is not accepted without a positive
# package/user readback from the same Engine before Clone launch can proceed.
install_start = engine.index("public static boolean installPackageAsUser(")
install_end = engine.index("private static Boolean queryInstalledAsUser(", install_start)
install_method = engine[install_start:install_end]
assert "Boolean installedState = queryInstalledAsUser(pkg, userId);" in install_method
assert "Boolean.TRUE.equals(installedState)" in install_method
assert '"ENGINE_INSTALL_POSTCONDITION_UNKNOWN"' in install_method
assert '"ENGINE_INSTALL_POSTCONDITION_FAILED"' in install_method
assert '"INSTALL_SUCCEEDED_VERIFIED"' in install_method
assert install_method.index("if (installed)") < install_method.index(
    "Boolean installedState = queryInstalledAsUser(pkg, userId);"
) < install_method.index('"INSTALL_SUCCEEDED_VERIFIED"')


# The lifecycle callback must be reachable only behind the successful Engine create gate.
callback_gate = vault_app.index("if (engineCreateInvocationCompleted)")
callback_call = vault_app.index("Engine.registerCloneProfileLifecycleCallback(this)")
assert callback_gate < callback_call
assert "Clone lifecycle callback registration skipped because Engine bootstrap did not complete" in vault_app
assert "public static boolean isAttachInvocationCompleted()" in engine
assert "public static String getBootstrapDiagnostic()" in engine
assert "public static boolean isCreateInvocationCompleted()" in engine
assert "getVeyraBootstrapDiagnostics" in engine
assert 'readCoreBootstrapDiagnostics(bootstrapCore, "ATTACH"' in engine
assert 'readCoreBootstrapDiagnostics(core, "CREATE"' in engine
assert 'coreBootstrapPhaseFailed(internal, "A")' in engine
assert 'coreBootstrapPhaseFailed(internal, "C")' in engine
assert "ENGINE_BOOTSTRAP_INTERNAL_DIAGNOSTIC" in trace
assert "ENGINE_BOOTSTRAP_NOT_READY" in engine
phase_guard_start = engine.index("private static boolean coreBootstrapPhaseFailed")
phase_guard_end = engine.index("/**", phase_guard_start)
phase_guard = engine[phase_guard_start:phase_guard_end]
assert 'if ("UNAVAILABLE".equals(snapshot)) return false;' in phase_guard
assert "snapshot == null || snapshot.trim().isEmpty()" in phase_guard
assert "for (String token : snapshot.split" in phase_guard
assert 'item.startsWith(phasePrefix + "=")' in phase_guard
assert "state.length != 3" in phase_guard
assert '"COMPLETED".equals(state[1])' in phase_guard
assert '"NONE".equals(state[2])' in phase_guard
assert '"COMPLETED_WITH_WARNINGS".equals(state[0])' in phase_guard
assert '"ESSENTIAL_RESOURCE_MANAGER_FIELD:NoSuchFieldException"' in phase_guard
assert 'if (!"COMPLETED_WITH_WARNINGS".equals(state[0]) || failures == null) return true;' in phase_guard
assert 'return !"ESSENTIAL_RESOURCE_MANAGER_FIELD:NoSuchFieldException".equals(failures);' in phase_guard
assert 'FALLBACK_AFTER_EXCEPTION' not in phase_guard
launch_guard = launch[launch.index("CloneStore.requireCloneOperational"):launch.index("CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_LAUNCH_REQUEST")]
assert "attachInvocationCompleted" in launch_guard
assert "createInvocationCompleted" in launch_guard
assert "bootstrapDiagnostic" in launch_guard
