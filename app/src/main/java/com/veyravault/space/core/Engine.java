package com.veyravault.space.core;

import android.app.Application;
import android.content.Context;
import android.os.SystemClock;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.TreeSet;
import top.niunaijun.blackbox.core.env.BEnvironment;
import top.niunaijun.blackbox.utils.FileUtils;

public class Engine {

    private static volatile Context hostApplicationContext;

    private static Context getHostApplicationContext() {
        Context context = hostApplicationContext;
        if (context == null) return null;
        Context application = context.getApplicationContext();
        return application == null ? context : application;
    }

    /**
     * Resolves the exact Engine assignment from the authoritative Clone row or its
     * still-pending reservation. Null means the registry/journal could not be trusted;
     * callers must not fall through to the host Engine in that case.
     */
    private static Boolean isRuntime32CloneAssigned(String packageName, int userId) {
        Context context = getHostApplicationContext();
        if (context == null) return null;
        if (Runtime32EngineClient.COMPANION_PACKAGE.equals(context.getPackageName())) return false;
        try {
            String abi = CloneStore.readEngineAbiForIdentityOrReservationStrict(
                    context, packageName, userId);
            return "armeabi-v7a".equals(abi);
        } catch (Exception unreadableRegistryOrReservation) {
            return null;
        }
    }

    public enum CloneInstallState {
        INSTALLED,
        ABSENT,
        UNKNOWN
    }

    static CloneInstallState classifyInstalledQueryResult(Boolean installed) {
        if (installed == null) return CloneInstallState.UNKNOWN;
        return installed ? CloneInstallState.INSTALLED : CloneInstallState.ABSENT;
    }

    private static final String[] CORE_CLASSES = {
        "top.niunaijun.blackbox.BlackBoxCore",
        "com.vcore.BlackBoxCore"
    };

    public static Object getCore() {
        // Fail closed before resolving BlackBoxCore or its native initializers.
        if (!HostCpuCompatibility.isEngineSupported()) return null;
        for (String cn : CORE_CLASSES) {
            try {
                Class<?> cls = Class.forName(cn);
                Method get = cls.getDeclaredMethod("get");
                return get.invoke(null);
            } catch (Throwable ignored) {}
        }
        return null;
    }

    /**
     * Returns the real host :pN Worker identity from the pinned Engine's process state.
     *
     * ActivityManager.getRunningAppProcesses() is deliberately virtualized inside a
     * BlackBox Worker and may report the target package instead of the host :pN process.
     * It must therefore never be used to authorize process-global Clone profile writes.
     * BlackBoxCore's process type and BActivityThread's assigned Worker slot are established
     * before its Application lifecycle callback is invoked and are read without Binder IPC.
     */
    public static String getCurrentHostWorkerProcessName(Context hostContext) {
        if (hostContext == null || !attachInvocationCompleted || !createInvocationCompleted) {
            return null;
        }
        Object core = getCore();
        if (core == null) return null;
        try {
            Object workerProcess = core.getClass().getMethod("isBlackProcess").invoke(core);
            if (!Boolean.TRUE.equals(workerProcess)) return null;

            Object hostPackage = core.getClass().getMethod("getHostPkg").invoke(null);
            if (!(hostPackage instanceof String)
                    || !hostContext.getPackageName().equals(hostPackage)) return null;

            Object slot = core.getClass().getMethod("getAppPid").invoke(null);
            if (!(slot instanceof Integer) || ((Integer) slot).intValue() < 0) return null;
            return hostPackage + ":p" + ((Integer) slot).intValue();
        } catch (Throwable unavailableOrUnexpected) {
            // An unconfirmed Engine identity is not a Worker identity.
            return null;
        }
    }

    /**
     * Read-only inventory of virtual users persisted by the pinned Engine.
     *
     * This returns IDs only. It does not read AccountManager records, credentials, tokens,
     * package data, or app sessions. A failure is explicit; callers must not interpret
     * an unavailable Engine inventory as an empty set when making ID-allocation decisions.
     */
    public static List<Integer> getKnownVirtualUserIds() throws Exception {
        Object core = getCore();
        if (core == null) {
            throw new IllegalStateException("Engine is unavailable; virtual-user inventory is unconfirmed");
        }
        // Call the Binder service directly instead of BlackBoxCore.getUsers(), whose
        // BUserManager wrapper converts service failures into an empty list.
        Class<?> managerClass = Class.forName(
                "top.niunaijun.blackbox.fake.frameworks.BUserManager");
        Object manager = managerClass.getMethod("get").invoke(null);
        if (manager == null) {
            throw new IllegalStateException("Engine UserManager facade is unavailable");
        }
        Object userService = managerClass.getMethod("getService").invoke(manager);
        if (userService == null) {
            throw new IllegalStateException("Engine UserManager Binder service is unavailable");
        }
        Class<?> serviceInterface = Class.forName(
                "top.niunaijun.blackbox.core.system.user.IBUserManagerService");
        if (!serviceInterface.isInstance(userService)) {
            throw new IllegalStateException("Engine UserManager Binder has an unexpected interface");
        }
        Method getUsers = serviceInterface.getMethod("getUsers");
        Object rawUsers = getUsers.invoke(userService);
        if (!(rawUsers instanceof List)) {
            throw new IllegalStateException("Engine returned an invalid virtual-user inventory");
        }

        TreeSet<Integer> ids = new TreeSet<Integer>();
        for (Object user : (List<?>) rawUsers) {
            if (user == null) {
                throw new IllegalStateException("Engine virtual-user inventory contains a null entry");
            }
            Field idField = user.getClass().getField("id");
            Object rawId = idField.get(user);
            if (!(rawId instanceof Integer) || ((Integer) rawId) < 0) {
                throw new IllegalStateException("Engine virtual-user inventory contains an invalid ID");
            }
            if (!ids.add((Integer) rawId)) {
                throw new IllegalStateException("Engine virtual-user inventory contains a duplicate ID");
            }
        }
        return Collections.unmodifiableList(new ArrayList<Integer>(ids));
    }

    /**
     * Read-only inventory of numeric AccountManager user-bucket keys.
     *
     * The Binder API returns IDs only. It does not expose account names, passwords,
     * user data, visibility records or auth tokens. Any service/load/shape error is
     * propagated so callers cannot interpret an incomplete inventory as empty.
     */
    public static List<Integer> getKnownAccountUserIds() throws Exception {
        Object core = getCore();
        if (core == null) {
            throw new IllegalStateException(
                    "Engine is unavailable; AccountManager inventory is unconfirmed");
        }
        Class<?> managerClass = Class.forName(
                "top.niunaijun.blackbox.fake.frameworks.BAccountManager");
        Object manager = managerClass.getMethod("get").invoke(null);
        if (manager == null) {
            throw new IllegalStateException("Engine AccountManager facade is unavailable");
        }
        Object accountService = managerClass.getMethod("getService").invoke(manager);
        if (accountService == null) {
            throw new IllegalStateException("Engine AccountManager Binder service is unavailable");
        }
        Class<?> serviceInterface = Class.forName(
                "top.niunaijun.blackbox.core.system.accounts.IBAccountManagerService");
        if (!serviceInterface.isInstance(accountService)) {
            throw new IllegalStateException(
                    "Engine AccountManager Binder has an unexpected interface");
        }
        Object rawIds = serviceInterface.getMethod("getKnownAccountUserIds")
                .invoke(accountService);
        if (!(rawIds instanceof int[])) {
            throw new IllegalStateException(
                    "Engine returned an invalid AccountManager user-ID inventory");
        }

        TreeSet<Integer> ids = new TreeSet<Integer>();
        for (int id : (int[]) rawIds) {
            if (id < 0 || !ids.add(id)) {
                throw new IllegalStateException(
                        "AccountManager user-ID inventory contains an invalid or duplicate ID");
            }
        }
        return Collections.unmodifiableList(new ArrayList<Integer>(ids));
    }

    /**
     * Bootstrap-only Engine resolver. Unlike getCore(), this preserves the final
     * class-loading/reflection failure as a cause so attach/create diagnostics can
     * report bounded exception metadata without exposing framework messages.
     */
    private static Object resolveCoreForBootstrap() throws Exception {
        if (!HostCpuCompatibility.isEngineSupported()) {
            throw new IllegalStateException("HOST_CPU_UNSUPPORTED");
        }
        Throwable lastFailure = null;
        for (String className : CORE_CLASSES) {
            try {
                Class<?> coreClass = Class.forName(className);
                Method get = coreClass.getDeclaredMethod("get");
                Object core = get.invoke(null);
                if (core != null) return core;
                lastFailure = new IllegalStateException("ENGINE_CORE_GET_RETURNED_NULL");
            } catch (Throwable failure) {
                lastFailure = failure;
            }
        }
        IllegalStateException unavailable =
                new IllegalStateException("ENGINE_CORE_RESOLUTION_FAILED");
        if (lastFailure != null) unavailable.initCause(lastFailure);
        throw unavailable;
    }

    private static volatile boolean attachInvocationCompleted;
    private static volatile boolean createInvocationCompleted;
    private static volatile String bootstrapDiagnostic = "NOT_ATTEMPTED";

    /**
     * Reads only the bounded, message-free diagnostic snapshot exported by the generated
     * pinned BlackBoxCore. Older alternate Core implementations remain compatible.
     */
    private static String readCoreBootstrapDiagnostics(
            Object core, String phase, String packageName) {
        String snapshot;
        try {
            Method getter = core.getClass().getMethod("getVeyraBootstrapDiagnostics");
            Object value = getter.invoke(core);
            if (!(value instanceof String)) {
                snapshot = "READBACK_INVALID";
            } else {
                snapshot = ((String) value).trim();
                if (snapshot.isEmpty()) snapshot = "EMPTY";
            }
        } catch (NoSuchMethodException unavailable) {
            snapshot = "UNAVAILABLE";
        } catch (Throwable failure) {
            Throwable cause = failure.getCause();
            String type = failure.getClass().getSimpleName();
            if (cause != null) type += "_CAUSE_" + cause.getClass().getSimpleName();
            snapshot = "READBACK_FAILED:" + type;
            CloneRuntimeTrace.recordFailure(
                    CloneRuntimeTrace.Event.ENGINE_BOOTSTRAP_FAILED,
                    packageName, -1, failure);
        }

        if (snapshot.length() > 240) snapshot = snapshot.substring(0, 240);
        for (String field : snapshot.split(";")) {
            if (!field.trim().isEmpty()) {
                CloneRuntimeTrace.record(
                        CloneRuntimeTrace.Event.ENGINE_BOOTSTRAP_INTERNAL_DIAGNOSTIC,
                        packageName, null, -1, phase + ":" + field);
            }
        }
        return snapshot;
    }

    private static boolean coreBootstrapPhaseFailed(String snapshot, String phasePrefix) {
        // Older alternative Engines do not expose this optional diagnostic method.
        if ("UNAVAILABLE".equals(snapshot)) return false;
        if (snapshot == null || snapshot.trim().isEmpty()) return true;

        String phaseState = null;
        String failures = null;
        String hookInitState = null;
        for (String token : snapshot.split(";")) {
            String item = token.trim();
            if (item.startsWith(phasePrefix + "=")) {
                phaseState = item.substring((phasePrefix + "=").length());
            } else if (item.startsWith("F=")) {
                failures = item.substring(2);
            } else if (item.startsWith("H=")) {
                hookInitState = item.substring(2);
            }
        }
        if (phaseState == null) return true;
        // New pinned Engine builds publish H= after deferring the full virtual hook
        // set until Application.onCreate, which runs after the host proxy provider is published.
        // Older alternative cores without H= retain their previous compatibility behavior.
        if ("C".equals(phasePrefix) && hookInitState != null
                && !"COMPLETED".equals(hookInitState)) return true;
        String[] state = phaseState.split("/", -1);
        if (state.length != 3 || !"COMPLETED".equals(state[1])
                || !"NONE".equals(state[2])) return true;

        if ("COMPLETED".equals(state[0])) {
            return !"NONE".equals(failures);
        }
        if (!"COMPLETED_WITH_WARNINGS".equals(state[0]) || failures == null) return true;

        // The pinned upstream Engine probes this optional field only for overlay
        // compatibility. It catches NoSuchFieldException locally and continues; on
        // API levels where the private field does not exist, this warning is benign.
        // Every other warning remains fail-closed and must be investigated.
        return !"ESSENTIAL_RESOURCE_MANAGER_FIELD:NoSuchFieldException".equals(failures);
    }

    /**
     * Invokes the pinned Engine attach entry point and reports invocation failures.
     * A true result confirms the reflective call returned; it does not certify that
     * the pinned Engine completed every internal initialization step.
     */
    public static boolean doAttachBaseContext(Application app, final Context base) {
        if (base != null) {
            Context application = base.getApplicationContext();
            hostApplicationContext = application == null ? base : application;
        }
        attachInvocationCompleted = false;
        createInvocationCompleted = false;
        bootstrapDiagnostic = "ATTACH_NOT_STARTED";
        if (!HostCpuCompatibility.isEngineSupported()) {
            bootstrapDiagnostic = "HOST_CPU_UNSUPPORTED";
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_BOOTSTRAP_FAILED,
                    base == null ? null : base.getPackageName(), null, -1, bootstrapDiagnostic);
            return false;
        }
        Object bootstrapCore = null;
        try {
            if (base == null) throw new IllegalArgumentException("base_context_required");
            bootstrapCore = resolveCoreForBootstrap();
            if (bootstrapCore == null) throw new IllegalStateException("engine_core_unavailable");
            boolean invoked = false;
            for (Method m : bootstrapCore.getClass().getMethods()) {
                if (!m.getName().equals("doAttachBaseContext")) continue;
                if (m.getParameterTypes().length == 2) {
                    Object clientCfg = buildClientConfig(base);
                    if (clientCfg == null) {
                        throw new IllegalStateException("engine_client_configuration_unavailable");
                    }
                    m.invoke(bootstrapCore, base, clientCfg);
                    String internal = readCoreBootstrapDiagnostics(bootstrapCore, "ATTACH", base.getPackageName());
                    if (coreBootstrapPhaseFailed(internal, "A")) {
                        throw new IllegalStateException("ENGINE_CORE_ATTACH_INTERNAL_FAILED");
                    }
                    invoked = true;
                    break;
                }
                if (m.getParameterTypes().length == 1) {
                    m.invoke(bootstrapCore, base);
                    String internal = readCoreBootstrapDiagnostics(bootstrapCore, "ATTACH", base.getPackageName());
                    if (coreBootstrapPhaseFailed(internal, "A")) {
                        throw new IllegalStateException("ENGINE_CORE_ATTACH_INTERNAL_FAILED");
                    }
                    invoked = true;
                    break;
                }
            }
            if (!invoked) throw new NoSuchMethodException("engine_attach_entrypoint_unavailable");
            attachInvocationCompleted = true;
            bootstrapDiagnostic = "ATTACH_INVOCATION_COMPLETED";
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_BOOTSTRAP_ATTACH_COMPLETED,
                    base.getPackageName(), null, -1, bootstrapDiagnostic);
            return true;
        } catch (Throwable failure) {
            Throwable cause = failure.getCause();
            String type = failure.getClass().getSimpleName();
            if (cause != null) type += "_CAUSE_" + cause.getClass().getSimpleName();
            bootstrapDiagnostic = "ATTACH_FAILED:" + type;
            // The pinned Core's snapshot contains bounded phase/failure-class tokens only.
            // Preserve it in the public diagnostic so callers can distinguish an attach
            // stage failure from a reflective invocation failure without leaking messages.
            if (bootstrapCore != null) {
                String internal = readCoreBootstrapDiagnostics(bootstrapCore, "ATTACH_FAILURE",
                        base == null ? null : base.getPackageName());
                if (internal != null && !"UNAVAILABLE".equals(internal)
                        && !"READBACK_INVALID".equals(internal)) {
                    bootstrapDiagnostic += ":" + internal;
                }
            }
            CloneRuntimeTrace.recordFailure(CloneRuntimeTrace.Event.ENGINE_BOOTSTRAP_FAILED,
                    base == null ? null : base.getPackageName(), -1, failure);
            return false;
        }
    }

    public static boolean isAttachInvocationCompleted() {
        return attachInvocationCompleted;
    }

    public static String getBootstrapDiagnostic() {
        return bootstrapDiagnostic;
    }

    public static boolean isCreateInvocationCompleted() {
        return createInvocationCompleted;
    }

    private static Object buildClientConfig(final Context ctx) {
        try {
            return new top.niunaijun.blackbox.app.configuration.ClientConfiguration() {
                @Override
                public String getHostPackageName() {
                    return ctx.getPackageName();
                }

                // Disable upstream automatic crash-log uploads by leaving no destination configured.
                @Override
                public String getLogSenderChatId() {
                    return null;
                }
            };
        } catch (Throwable t) {
            return null;
        }
    }

    public static boolean doOnCreate(Application app) {
        createInvocationCompleted = false;
        if (!attachInvocationCompleted || !HostCpuCompatibility.isEngineSupported()) {
            bootstrapDiagnostic = "CREATE_BLOCKED:" + bootstrapDiagnostic;
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_BOOTSTRAP_FAILED,
                    app == null ? null : app.getPackageName(), null, -1, bootstrapDiagnostic);
            return false;
        }
        try {
            Object core = resolveCoreForBootstrap();
            if (core == null) throw new IllegalStateException("engine_core_unavailable");
            for (Method m : core.getClass().getMethods()) {
                if ((m.getName().equals("doCreate") || m.getName().equals("onCreate"))
                        && m.getParameterTypes().length == 0) {
                    m.invoke(core);
                    String internal = readCoreBootstrapDiagnostics(core, "CREATE",
                            app == null ? null : app.getPackageName());
                    if (coreBootstrapPhaseFailed(internal, "C")) {
                        throw new IllegalStateException("ENGINE_CORE_CREATE_INTERNAL_FAILED");
                    }
                    createInvocationCompleted = true;
                    bootstrapDiagnostic = "CREATE_INVOCATION_COMPLETED:" + internal;
                    CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_BOOTSTRAP_CREATE_COMPLETED,
                            app == null ? null : app.getPackageName(), null, -1, bootstrapDiagnostic);
                    return true;
                }
            }
            throw new NoSuchMethodException("engine_create_entrypoint_unavailable");
        } catch (Throwable failure) {
            Throwable cause = failure.getCause();
            String type = failure.getClass().getSimpleName();
            if (cause != null) type += "_CAUSE_" + cause.getClass().getSimpleName();
            bootstrapDiagnostic = "CREATE_FAILED:" + type;
            CloneRuntimeTrace.recordFailure(CloneRuntimeTrace.Event.ENGINE_BOOTSTRAP_FAILED,
                    app == null ? null : app.getPackageName(), -1, failure);
            return false;
        }
    }

    private static volatile boolean profileLifecycleCallbackRegistered;
    private static volatile String profileLifecycleDiagnostic = "NOT_REGISTERED";

    /**
     * Register a callback in each BlackBox host process. The pinned engine invokes
     * beforeCreateApplication inside the package/user-scoped virtual process, before
     * the target Application is instantiated.
     */
    private static void recordLifecycleCallbackRegistration(
            Context context, CloneRuntimeTrace.Event event, String outcome) {
        String hostPackage = null;
        String processName = null;
        if (context != null) {
            hostPackage = context.getPackageName();
            try {
                processName = ProcessUtils.currentProcessName(context);
            } catch (Throwable ignored) {
                // Process identity is diagnostic-only; registration must not depend on it.
            }
        }
        CloneRuntimeTrace.record(event, hostPackage, null, -1, processName, outcome);
    }

    public static boolean registerCloneProfileLifecycleCallback(Context context) {
        if (context == null) {
            profileLifecycleDiagnostic = "INVALID_CONTEXT";
            recordLifecycleCallbackRegistration(null,
                    CloneRuntimeTrace.Event.ENGINE_LIFECYCLE_CALLBACK_REGISTRATION_FAILED,
                    "invalid_context");
            return false;
        }
        if (profileLifecycleCallbackRegistered) {
            recordLifecycleCallbackRegistration(context,
                    CloneRuntimeTrace.Event.ENGINE_LIFECYCLE_CALLBACK_REGISTERED,
                    "already_registered");
            return true;
        }
        synchronized (Engine.class) {
            if (profileLifecycleCallbackRegistered) {
                recordLifecycleCallbackRegistration(context,
                        CloneRuntimeTrace.Event.ENGINE_LIFECYCLE_CALLBACK_REGISTERED,
                        "already_registered");
                return true;
            }
            Object core = getCore();
            if (core == null) {
                profileLifecycleDiagnostic = "ENGINE_UNAVAILABLE";
                recordLifecycleCallbackRegistration(context,
                        CloneRuntimeTrace.Event.ENGINE_LIFECYCLE_CALLBACK_REGISTRATION_FAILED,
                        "engine_unavailable");
                return false;
            }
            try {
                Class<?> callbackBase = Class.forName(
                        "top.niunaijun.blackbox.app.configuration.AppLifecycleCallback");
                Class<?> callbackImpl = Class.forName(
                        "com.veyravault.space.core.CloneProfileLifecycleCallback");
                Object callback = callbackImpl.getConstructor(Context.class)
                        .newInstance(context.getApplicationContext());
                Method add = core.getClass().getMethod("addAppLifecycleCallback", callbackBase);
                add.invoke(core, callback);
                profileLifecycleCallbackRegistered = true;
                profileLifecycleDiagnostic = "REGISTERED";
                recordLifecycleCallbackRegistration(context,
                        CloneRuntimeTrace.Event.ENGINE_LIFECYCLE_CALLBACK_REGISTERED,
                        "registered");
                return true;
            } catch (Throwable error) {
                profileLifecycleDiagnostic = "REGISTRATION_FAILED: "
                        + error.getClass().getSimpleName();
                recordLifecycleCallbackRegistration(context,
                        CloneRuntimeTrace.Event.ENGINE_LIFECYCLE_CALLBACK_REGISTRATION_FAILED,
                        error.getClass().getSimpleName());
                return false;
            }
        }
    }

    public static String getProfileLifecycleDiagnostic() {
        return profileLifecycleDiagnostic;
    }

    private static volatile String lastInstallDiagnostic = "No install attempt has been made.";

    /** A bounded, non-sensitive explanation of the most recent install failure. */
    public static String getLastInstallDiagnostic() {
        return lastInstallDiagnostic;
    }

    private static String safeEngineMessage(String message) {
        if (message == null) return "";
        StringBuilder safe = new StringBuilder();
        for (int i = 0; i < message.length() && safe.length() < 180; i++) {
            char c = message.charAt(i);
            if (c >= 32 && c != 127) safe.append(c == '\t' ? ' ' : c);
        }
        return safe.toString().trim();
    }

    /** Returns a bounded root-cause signature without exposing file paths or exception messages. */
    private static String safeFailureSignature(Throwable failure) {
        if (failure == null) return "UNKNOWN";
        Throwable root = failure;
        java.util.Set<Throwable> seen = java.util.Collections.newSetFromMap(
                new java.util.IdentityHashMap<Throwable, Boolean>());
        while (root.getCause() != null && seen.add(root)) root = root.getCause();
        StringBuilder signature = new StringBuilder(root.getClass().getSimpleName());
        StackTraceElement[] frames = root.getStackTrace();
        int count = Math.min(frames == null ? 0 : frames.length, 4);
        for (int i = 0; i < count; i++) {
            StackTraceElement frame = frames[i];
            signature.append("|").append(frame.getClassName())
                    .append("#").append(frame.getMethodName())
                    .append(":").append(frame.getLineNumber());
        }
        return signature.toString();
    }

    public static boolean installPackageAsUser(
            Context context, String pkg, int userId, NativeAbiPreflight.Result preflight) {
        if (context == null || pkg == null || pkg.trim().isEmpty() || userId < 0 || preflight == null) {
            lastInstallDiagnostic = "NATIVE_ABI_PREFLIGHT_INVALID_INPUT";
            return false;
        }
        if (!preflight.isAllowed()) {
            lastInstallDiagnostic = "NATIVE_ABI_PREFLIGHT_BLOCKED:" + preflight.getDiagnosticCode();
            return false;
        }
        if (!preflight.matchesInstalledPackage(context, pkg)) {
            lastInstallDiagnostic = "NATIVE_ABI_PREFLIGHT_PACKAGE_CHANGED";
            return false;
        }

        lastInstallDiagnostic = "INSTALL_STARTED";
        try {
            Object core = getCore();
            if (core == null) {
                lastInstallDiagnostic = "ENGINE_UNAVAILABLE: core could not be resolved";
                return false;
            }
            Object res;
            File splitInput = null;
            try {
                if (preflight.hasSplits()) {
                    splitInput = NativeAbiPreflight.prepareInstallSource(context, pkg, preflight);
                    if (splitInput == null) {
                        lastInstallDiagnostic = "NATIVE_ABI_PREFLIGHT_SPLIT_SNAPSHOT_FAILED:"
                                + NativeAbiPreflight.getLastSnapshotDiagnostic();
                        CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_INSTALL_SOURCE_SNAPSHOT_FAILED,
                                pkg, null, userId, lastInstallDiagnostic);
                        return false;
                    }
                    Method m = core.getClass().getMethod("installPackageAsUser", File.class, int.class);
                    res = m.invoke(core, splitInput, userId);
                } else {
                    Method m = core.getClass().getMethod("installPackageAsUser", String.class, int.class);
                    res = m.invoke(core, pkg, userId);
                }
            } finally {
                if (splitInput != null) NativeAbiPreflight.discardInstallSource(context, splitInput);
            }
            if (res == null) {
                lastInstallDiagnostic = "ENGINE_INVALID_RESULT: install returned null";
                return false;
            }
            Field success = res.getClass().getField("success");
            boolean installed = success.getBoolean(res);
            if (installed) {
                // InstallResult.success is not sufficient: the pinned Engine can return
                // a default-success result after an unchecked settings-save failure.
                // Confirm the exact package/user through the Engine's read-only query
                // before reporting installation success to the Clone workflow.
                Boolean installedState = queryInstalledAsUser(pkg, userId);
                if (!Boolean.TRUE.equals(installedState)) {
                    lastInstallDiagnostic = installedState == null
                            ? "ENGINE_INSTALL_POSTCONDITION_UNKNOWN"
                            : "ENGINE_INSTALL_POSTCONDITION_FAILED";
                    return false;
                }
                lastInstallDiagnostic = "INSTALL_SUCCEEDED_VERIFIED";
                return true;
            }
            String detail = "";
            try {
                Field message = res.getClass().getField("msg");
                Object value = message.get(res);
                if (value instanceof String) detail = safeEngineMessage((String) value);
            } catch (Throwable ignored) {
                // Some engine versions do not expose a diagnostic message.
            }
            lastInstallDiagnostic = detail.isEmpty()
                    ? "ENGINE_REJECTED_INSTALL: engine reported success=false"
                    : "ENGINE_REJECTED_INSTALL: " + detail;
            return false;
        } catch (Throwable error) {
            Throwable cause = error.getCause();
            String type = error.getClass().getSimpleName();
            if (cause != null) type += "_CAUSE_" + cause.getClass().getSimpleName();
            lastInstallDiagnostic = "ENGINE_INSTALL_EXCEPTION:" + type
                    + ":" + safeFailureSignature(error);
            CloneRuntimeTrace.recordFailure(CloneRuntimeTrace.Event.ENGINE_INSTALL_EXCEPTION,
                    pkg, userId, error);
            return false;
        }
    }

    private static Boolean queryInstalledAsUser(String pkg, int userId) {
        try {
            Object core = getCore();
            if (core == null) return null;
            Method m = core.getClass().getMethod("isInstalled", String.class, int.class);
            Object result = m.invoke(core, pkg, userId);
            return result instanceof Boolean ? (Boolean) result : null;
        } catch (Throwable ignored) {
            return null;
        }
    }

    /**
     * Confirms one package/user data directory is absent beneath a readable virtual root.
     * Canonical-path containment prevents traversal or symlink escape from the expected root.
     */
    private static boolean isDirectoryConfirmedAbsent(File root, File directory) {
        if (root == null || directory == null) return false;
        try {
            // Reject a redirected root before using its canonical target as the trust boundary.
            if (FileUtils.isSymlink(root)) return false;
            File canonicalRoot = root.getCanonicalFile();
            File canonicalDirectory = directory.getCanonicalFile();
            if (!canonicalRoot.isDirectory() || !canonicalRoot.canRead()) return false;

            String rootPrefix = canonicalRoot.getPath() + File.separator;
            if (!canonicalDirectory.getPath().startsWith(rootPrefix)) return false;
            if (FileUtils.isSymlink(directory)) return false;

            File ancestor = directory.getParentFile();
            boolean reachedRoot = false;
            while (ancestor != null) {
                File canonicalAncestor = ancestor.getCanonicalFile();
                if (FileUtils.isSymlink(ancestor)) return false;
                if (canonicalAncestor.exists()
                        && (!canonicalAncestor.isDirectory() || !canonicalAncestor.canRead())) {
                    return false;
                }
                if (canonicalAncestor.equals(canonicalRoot)) {
                    reachedRoot = true;
                    break;
                }
                ancestor = ancestor.getParentFile();
            }
            return reachedRoot && !canonicalDirectory.exists();
        } catch (Throwable ignored) {
            // Permission, canonicalization, and storage errors are UNKNOWN, never ABSENT.
            return false;
        }
    }

    /**
     * Checks only package/user-scoped app data. The shared APK directory is excluded because
     * another Clone user for the same package may legitimately retain the package binary.
     */
    private static boolean areCloneDataDirectoriesAbsent(String pkg, int userId) {
        try {
            File internalRoot = BEnvironment.getVirtualRoot();
            File externalRoot = BEnvironment.getExternalVirtualRoot();
            return isDirectoryConfirmedAbsent(internalRoot,
                            BEnvironment.getDataDir(pkg, userId))
                    && isDirectoryConfirmedAbsent(internalRoot,
                            BEnvironment.getDeDataDir(pkg, userId))
                    && isDirectoryConfirmedAbsent(externalRoot,
                            BEnvironment.getExternalDataDir(pkg, userId))
                    && isDirectoryConfirmedAbsent(externalRoot,
                            BEnvironment.getExternalObbDir(pkg, userId));
        } catch (Throwable ignored) {
            return false;
        }
    }

    /** A queried ABSENT result is final only when all scoped data directories are absent. */
    static CloneInstallState classifyInstallStateWithDataCheck(
            CloneInstallState installState, boolean dataDirectoriesAbsent) {
        if (installState == null || installState == CloneInstallState.UNKNOWN)
            return CloneInstallState.UNKNOWN;
        if (installState != CloneInstallState.ABSENT) return installState;
        return dataDirectoriesAbsent ? CloneInstallState.ABSENT : CloneInstallState.UNKNOWN;
    }

    /** Returns UNKNOWN when Engine state or any package/user data path is indeterminate. */
    public static CloneInstallState getCloneInstallState(String pkg, int userId) {
        if (pkg == null || pkg.trim().isEmpty() || userId < 0)
            return CloneInstallState.UNKNOWN;
        Boolean runtime32Route = isRuntime32CloneAssigned(pkg, userId);
        if (runtime32Route == null) return CloneInstallState.UNKNOWN;
        if (runtime32Route.booleanValue()) {
            Context context = getHostApplicationContext();
            return Runtime32EngineClient.getCloneInstallState(context, pkg, userId);
        }
        CloneInstallState state = classifyInstalledQueryResult(queryInstalledAsUser(pkg, userId));
        if (state != CloneInstallState.ABSENT) return state;
        return classifyInstallStateWithDataCheck(
                state, areCloneDataDirectoriesAbsent(pkg, userId));
    }

    /** True only when the engine explicitly reports that this virtual package is absent. */
    public static boolean isCloneConfirmedAbsent(String pkg, int userId) {
        return getCloneInstallState(pkg, userId) == CloneInstallState.ABSENT;
    }

    public static final class CloneLaunchResult {
        public final boolean launched;
        public final String failure;
        public final VirtualHookManager.LocationApplyResult locationResult;

        private CloneLaunchResult(boolean launched, String failure,
                VirtualHookManager.LocationApplyResult locationResult) {
            this.launched = launched;
            this.failure = failure;
            this.locationResult = locationResult;
        }
    }

    /**
     * Performs the complete launch sequence. Call from a worker thread: installation checks,
     * profile/engine hook IPC, launch reflection and active-launch persistence are synchronous.
     * Hook outcome is reported separately and does not change the historical launch policy.
     */
    public static CloneLaunchResult launchCloneDetailed(Context ctx, CloneStore.CloneEntry entry) {
        if (ctx == null || entry == null || entry.packageName == null
                || entry.packageName.trim().isEmpty() || entry.userId < 0) {
            return new CloneLaunchResult(false, "INVALID_CLONE_IDENTITY", null);
        }
        if (Runtime32EngineClient.isRuntime32Clone(entry)
                && !Runtime32EngineClient.COMPANION_PACKAGE.equals(ctx.getPackageName())) {
            try {
                CloneStore.requireCloneOperational(ctx, entry.packageName, entry.userId);
            } catch (Exception cleanupOrRetirement) {
                return new CloneLaunchResult(false, "CLONE_CLEANUP_IN_PROGRESS", null);
            }
            Runtime32EngineClient.LaunchReply alternate =
                    Runtime32EngineClient.launchClone(ctx, entry);
            if (alternate.launched) {
                CloneStore.recordActiveLaunch(ctx, entry);
            }
            return new CloneLaunchResult(alternate.launched, alternate.failure,
                    alternate.locationResult);
        }
        try {
            // Defence in depth for any direct caller that bypasses AsyncCloneLaunchRepository.
            // The complete UI path is additionally serialized with cleanup on EngineOperationQueue.
            CloneStore.requireCloneOperational(ctx, entry.packageName, entry.userId);
        } catch (Exception cleanupOrRetirement) {
            return new CloneLaunchResult(false, "CLONE_CLEANUP_IN_PROGRESS", null);
        }
        if (!attachInvocationCompleted || !createInvocationCompleted) {
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_LAUNCH_REJECTED,
                    entry.packageName, null, entry.userId, "ENGINE_BOOTSTRAP_NOT_READY");
            return new CloneLaunchResult(false,
                    "ENGINE_BOOTSTRAP_NOT_READY:" + bootstrapDiagnostic, null);
        }
        CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_LAUNCH_REQUEST,
                entry.packageName, null, entry.userId, "requested");

        // A failed/indeterminate Engine query is not proof that the package is absent.
        // Never start a second installation attempt unless absence is explicitly confirmed.
        CloneInstallState installState = getCloneInstallState(entry.packageName, entry.userId);
        if (installState == null || installState == CloneInstallState.UNKNOWN) {
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_INSTALL_STATE_UNKNOWN,
                    entry.packageName, null, entry.userId, "query_unknown");
            return new CloneLaunchResult(false, "ENGINE_INSTALL_STATE_UNKNOWN", null);
        }
        if (installState == CloneInstallState.ABSENT) {
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_INSTALL_REQUIRED,
                    entry.packageName, null, entry.userId, "confirmed_absent");
        }
        if (installState == CloneInstallState.ABSENT) {
            NativeAbiPreflight.Result preflight =
                    NativeAbiPreflight.inspectInstalledPackage(ctx, entry.packageName);
            if (!preflight.isAllowed()) {
                CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_INSTALL_FAILED,
                        entry.packageName, null, entry.userId, preflight.getDiagnosticCode());
                return new CloneLaunchResult(false,
                        "NATIVE_ABI_PREFLIGHT_BLOCKED:" + preflight.getDiagnosticCode(), null);
            }
            if (!installPackageAsUser(ctx, entry.packageName, entry.userId, preflight)) {
                String installDiagnostic = getLastInstallDiagnostic();
                CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_INSTALL_FAILED,
                        entry.packageName, null, entry.userId, installDiagnostic);
                return new CloneLaunchResult(false,
                        "ENGINE_INSTALL_FAILED:" + installDiagnostic, null);
            }
        }

        // Preserve hook-before-launch ordering and make hook preparation failures observable.
        CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_HOOK_SYNC_BEGIN,
                entry.packageName, null, entry.userId, "begin");
        final VirtualHookManager.LocationApplyResult hookResult;
        try {
            hookResult = VirtualHookManager.syncCloneHooks(ctx, entry);
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_HOOK_SYNC_COMPLETE,
                    entry.packageName, null, entry.userId, "returned");
        } catch (Throwable failure) {
            String type = failure.getClass().getSimpleName();
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_HOOK_SYNC_FAILED,
                    entry.packageName, null, entry.userId, type);
            return new CloneLaunchResult(false, "ENGINE_HOOK_SYNC_EXCEPTION:" + type, null);
        }

        final Object value;
        try {
            Object core = getCore();
            if (core == null) {
                CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_LAUNCH_REJECTED,
                        entry.packageName, null, entry.userId, "engine_unavailable");
                return new CloneLaunchResult(false, "ENGINE_UNAVAILABLE", hookResult);
            }
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_LAUNCH_CALL,
                    entry.packageName, null, entry.userId, "calling_engine");
            Method method = core.getClass().getMethod("launchApk", String.class, int.class);
            value = method.invoke(core, entry.packageName, entry.userId);
        } catch (Throwable failure) {
            String type = failure.getClass().getSimpleName();
            CloneRuntimeTrace.recordFailure(CloneRuntimeTrace.Event.ENGINE_LAUNCH_EXCEPTION,
                    entry.packageName, entry.userId, failure);
            String detail = type;
            if (failure.getCause() != null) detail += ":" + failure.getCause().getClass().getSimpleName();
            return new CloneLaunchResult(false, "ENGINE_LAUNCH_EXCEPTION:" + detail, hookResult);
        }

        if (!Boolean.TRUE.equals(value)) {
            CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_LAUNCH_REJECTED,
                    entry.packageName, null, entry.userId, "engine_returned_false");
            return new CloneLaunchResult(false, "ENGINE_REJECTED_LAUNCH", hookResult);
        }

        // Engine acceptance confirms only the launch request, not Application startup.
        CloneRuntimeTrace.record(CloneRuntimeTrace.Event.ENGINE_LAUNCH_ACCEPTED,
                entry.packageName, null, entry.userId, "engine_returned_true");
        try {
            CloneStore.recordActiveLaunch(ctx, entry);
            return new CloneLaunchResult(true, null, hookResult);
        } catch (RuntimeException markerFailure) {
            String type = markerFailure.getClass().getSimpleName();
            CloneRuntimeTrace.recordFailure(
                    CloneRuntimeTrace.Event.ACTIVE_LAUNCH_MARKER_WRITE_FAILED,
                    entry.packageName, entry.userId, markerFailure);
            return new CloneLaunchResult(true,
                    "ACTIVE_LAUNCH_MARKER_WRITE_FAILED:" + type, hookResult);
        }
    }

    /** Synchronous compatibility wrapper. UI callers should use AsyncCloneLaunchRepository. */
    public static boolean launchClone(Context ctx, CloneStore.CloneEntry entry) {
        return launchCloneDetailed(ctx, entry).launched;
    }

    /**
     * Stops one exact, currently authenticated Clone Worker and verifies that the same PID
     * no longer runs the bound virtual ProcessRecord name. The stored processName is the
     * Clone's virtual process name (for example, its package name), not the host :pN slot.
     * The returned boolean is a process-termination result, not merely confirmation that an Engine stop request was invoked.
     */
    public static boolean stopClone(String pkg, int userId) {
        if (pkg == null || pkg.trim().isEmpty() || userId < 0) return false;
        Context context = getHostApplicationContext();
        if (context == null) return false;

        ProfileRuntimeStatusStore.Snapshot previous =
                ProfileRuntimeStatusStore.read(context, pkg, userId);
        // ProfileRuntimeStatusStore records the authenticated BlackBox ProcessRecord name:
        // the virtual target process name, not the host application's :pN proxy slot.
        // Require the exact latest PID/package/user/name/token binding before acting on it.
        if (!previous.exists || previous.processId <= 0
                || previous.processName == null || previous.processName.trim().isEmpty()
                || !ProfileRuntimeBindingRegistry.matchesLatestForClone(
                        previous.processId, pkg, userId, previous.processName,
                        previous.processBindingToken)) {
            return false;
        }
        // Pin the exact kernel process instance before requesting stop. PID alone is
        // insufficient because Linux may reuse it immediately after the Worker exits.
        String workerStartTime = readExactWorkerStartTime(
                context, previous.processId, previous.processName);
        if (workerStartTime == null) return false;

        Boolean runtime32Route = isRuntime32CloneAssigned(pkg, userId);
        if (runtime32Route == null) return false;
        boolean requested;
        if (runtime32Route.booleanValue()) {
            requested = Runtime32EngineClient.stopClone(context, pkg, userId);
        } else {
            requested = false;
            try {
                Object core = getCore();
                if (core == null) return false;
                for (Method method : core.getClass().getMethods()) {
                    if ((method.getName().equals("stopPackage")
                            || method.getName().equals("killApplication"))
                            && method.getParameterTypes().length == 2
                            && method.getParameterTypes()[0] == String.class
                            && method.getParameterTypes()[1] == int.class) {
                        method.invoke(core, pkg, userId);
                        requested = true;
                        break;
                    }
                }
            } catch (Throwable ignored) {
                return false;
            }
        }
        return requested && waitForExactWorkerExit(
                context, previous.processId, workerStartTime, 30000L);
    }

    private static final class ProcStatSnapshot {
        final char state;
        final String startTimeTicks;

        ProcStatSnapshot(char state, String startTimeTicks) {
            this.state = state;
            this.startTimeTicks = startTimeTicks;
        }
    }

    /**
     * Reads Linux /proc stat for one PID. The comm field is parenthesized and may itself
     * contain spaces or parentheses, so parse after its final closing parenthesis.
     * starttime is field 22 (index 19 after state/field 3).
     */
    private static ProcStatSnapshot readProcStat(File procDirectory) {
        if (procDirectory == null) return null;
        byte[] buffer = new byte[4096];
        try (FileInputStream input = new FileInputStream(new File(procDirectory, "stat"))) {
            int count = input.read(buffer);
            if (count <= 0 || count == buffer.length) return null;
            String value = new String(buffer, 0, count, StandardCharsets.US_ASCII).trim();
            int closeParen = value.lastIndexOf(')');
            if (closeParen < 0 || closeParen + 1 >= value.length()) return null;
            String[] fields = value.substring(closeParen + 1).trim().split("\\s+");
            if (fields.length <= 19 || fields[0].length() != 1
                    || !fields[19].matches("[0-9]+")) return null;
            return new ProcStatSnapshot(fields[0].charAt(0), fields[19]);
        } catch (IOException unreadableStat) {
            return null;
        }
    }

    /**
     * Authenticates the live Worker using its exact command line, then pins the kernel
     * starttime for this PID instance. The starttime prevents a later PID reuse from
     * being mistaken for the original Clone Worker.
     */
    private static String readExactWorkerStartTime(
            Context context, int processId, String processName) {
        if (context == null || processId <= 0 || processName == null
                || processName.trim().isEmpty()) return null;
        File procDirectory = new File("/proc/" + processId);
        if (!procDirectory.isDirectory()) return null;
        byte[] buffer = new byte[512];
        try (FileInputStream input = new FileInputStream(new File(procDirectory, "cmdline"))) {
            int count = input.read(buffer);
            if (count <= 0) return null;
            int length = 0;
            while (length < count && buffer[length] != 0) length++;
            String actualProcessName =
                    new String(buffer, 0, length, StandardCharsets.UTF_8);
            if (!processName.equals(actualProcessName)) return null;
            ProcStatSnapshot stat = readProcStat(procDirectory);
            if (stat == null || stat.state == 'Z' || stat.state == 'X') return null;
            return stat.startTimeTicks;
        } catch (IOException unreadableProcessIdentity) {
            return null;
        }
    }

    /**
     * Verifies termination of the exact process instance pinned before stop. The original
     * PID disappearing, its starttime changing (PID reuse), or its unchanged starttime
     * entering zombie/dead state proves that the original process can no longer execute.
     * An unreadable or ambiguous procfs state is never treated as success.
     */
    private static boolean waitForExactWorkerExit(
            Context context, int processId, String expectedStartTime, long timeoutMs) {
        if (context == null || processId <= 0 || expectedStartTime == null
                || expectedStartTime.trim().isEmpty()) return false;
        File procDirectory = new File("/proc/" + processId);
        long deadline = SystemClock.elapsedRealtime() + timeoutMs;
        do {
            if (!procDirectory.exists()) return true;
            if (!procDirectory.isDirectory()) return false;
            ProcStatSnapshot stat = readProcStat(procDirectory);
            if (stat != null) {
                if (!expectedStartTime.equals(stat.startTimeTicks)
                        || stat.state == 'Z' || stat.state == 'X') return true;
            }
            SystemClock.sleep(100L);
        } while (SystemClock.elapsedRealtime() < deadline);
        return !procDirectory.exists();
    }

    /**
     * Returns true only when the pinned Engine clearPackage call returns normally.
     * The build workspace hardens the pinned package manager to throw when targeted data
     * directories remain or required reset directories cannot be recreated. A false result
     * may still mean partial deletion occurred; true is not a forensic secure-erasure guarantee.
     */
    public static boolean clearCloneData(String pkg, int userId) {
        if (pkg == null || pkg.trim().isEmpty() || userId < 0) return false;
        Boolean runtime32Route = isRuntime32CloneAssigned(pkg, userId);
        if (runtime32Route == null) return false;
        if (runtime32Route.booleanValue()) return Runtime32EngineClient.clearCloneData(getHostApplicationContext(), pkg, userId);
        try {
            Object core = getCore();
            if (core == null) return false;
            Method method = core.getClass().getMethod("clearPackage", String.class, int.class);
            method.invoke(core, pkg, userId);
            return true;
        } catch (Throwable ignored) {
            return false;
        }
    }

    public static boolean uninstallClone(String pkg, int userId) {
        if (pkg == null || pkg.trim().isEmpty() || userId < 0) return false;
        Boolean runtime32Route = isRuntime32CloneAssigned(pkg, userId);
        if (runtime32Route == null) return false;
        if (runtime32Route.booleanValue()) return Runtime32EngineClient.uninstallClone(getHostApplicationContext(), pkg, userId);
        try {
            Object core = getCore();
            if (core == null) return false;
            Method m = core.getClass().getMethod("uninstallPackageAsUser", String.class, int.class);
            m.invoke(core, pkg, userId);
            // A successful reflection call is not enough: confirm the engine reports
            // the virtual package absent. Unknown/error state is never success.
            return Boolean.FALSE.equals(queryInstalledAsUser(pkg, userId))
                    && areCloneDataDirectoriesAbsent(pkg, userId);
        } catch (Throwable ignored) {
            return false;
        }
    }


    /**
     * Returns [active message entries, other active notifications] for one exact virtual
     * package/user. The Engine reads notification metadata only; message text/content is
     * never returned to the host app. Negative values or IPC errors are treated as unknown.
     */
    public static int[] getCloneNotificationCounts(String packageName, int userId) throws Exception {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0) {
            throw new IllegalArgumentException("Clone notification identity is invalid");
        }
        Object manager = Class.forName(
                "top.niunaijun.blackbox.fake.frameworks.BNotificationManager")
                .getMethod("get").invoke(null);
        if (manager == null) throw new IllegalStateException("Engine notification manager is unavailable");
        Method query = manager.getClass().getMethod(
                "getNotificationCounts", String.class, int.class);
        Object value = query.invoke(manager, packageName, userId);
        if (!(value instanceof int[]) || ((int[]) value).length != 2
                || ((int[]) value)[0] < 0 || ((int[]) value)[1] < 0) {
            throw new IllegalStateException("Engine notification count is unavailable or invalid");
        }
        return (int[]) value;
    }

    public static boolean isGmsInstalled(int userId) {
        return GmsSupportManager.isGmsInstalled(userId);
    }

    public static boolean setGmsEnabled(int userId, boolean enable) {
        return GmsSupportManager.setGmsEnabled(userId, enable);
    }
}
