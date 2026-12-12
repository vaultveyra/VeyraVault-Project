#!/usr/bin/env python3
"""Fail-fast guards for invalid virtual package bind state and target Application startup."""
from pathlib import Path

RELATIVE = "Bcore/src/main/java/top/niunaijun/blackbox/app/BActivityThread.java"
MARKER = "VEYRAVAULT_BIND_APPLICATION_STATE_GUARDS"


def method_span(source: str, signature: str):
    if source.count(signature) != 1:
        raise RuntimeError("Pinned Engine bind method is missing or ambiguous: " + signature)
    start = source.index(signature)
    opening = source.find("{", start + len(signature))
    if opening < 0:
        raise RuntimeError("Pinned Engine bind method body is missing")
    depth = 0
    quote = None
    escaped = False
    line_comment = False
    block_comment = False
    index = opening
    while index < len(source):
        char = source[index]
        next_char = source[index + 1] if index + 1 < len(source) else ""
        if line_comment:
            if char == "\n":
                line_comment = False
        elif block_comment:
            if char == "*" and next_char == "/":
                block_comment = False
                index += 1
        elif quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char == "/" and next_char == "/":
            line_comment = True
            index += 1
        elif char == "/" and next_char == "*":
            block_comment = True
            index += 1
        elif char in ("'", '"'):
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return start, index + 1, opening, index
        index += 1
    raise RuntimeError("Unbalanced pinned Engine bind method")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if source.count(old) != 1:
        raise RuntimeError("Pinned Engine bind anchor is missing or ambiguous: " + label)
    return source.replace(old, new, 1)


def apply(workspace: str) -> None:
    path = Path(workspace) / RELATIVE
    if not path.is_file():
        raise RuntimeError("Pinned Engine bind source is missing: " + RELATIVE)
    source = path.read_text(encoding="utf-8")
    signature = "public synchronized void handleBindApplication(String packageName, String processName)"
    start, end, opening, closing = method_span(source, signature)
    method = source[opening + 1:closing]

    if MARKER in method:
        required = (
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
            "VEYRAVAULT_TARGET_APPLICATION_CREATE_FAILED",
        )
        if any(token not in method for token in required):
            raise RuntimeError("Partially applied bind-application guard patch")
        if "private static boolean hasNullPointerCause(Throwable failure)" not in source:
            raise RuntimeError("Partially applied NullPointer-cause guard patch")
        if "private static void logVeyraFailure(" not in source:
            raise RuntimeError("Partially applied safe bind-failure logging patch")
        return

    package_info_old = """        PackageInfo packageInfo = BlackBoxCore.getBPackageManager().getPackageInfo(packageName, PackageManager.GET_PROVIDERS, BActivityThread.getUserId());
        ApplicationInfo applicationInfo = packageInfo.applicationInfo;"""
    package_info_new = """        // VEYRAVAULT_BIND_APPLICATION_STATE_GUARDS
        if (packageName == null || packageName.trim().isEmpty()
                || processName == null || processName.trim().isEmpty()) {
            throw new IllegalArgumentException("VEYRAVAULT_BIND_INVALID_PACKAGE_OR_PROCESS");
        }
        PackageInfo packageInfo = BlackBoxCore.getBPackageManager().getPackageInfo(
                packageName, PackageManager.GET_PROVIDERS, BActivityThread.getUserId());
        if (packageInfo == null) {
            throw new IllegalStateException("VEYRAVAULT_BIND_PACKAGE_INFO_NULL");
        }
        if (packageInfo.packageName == null || !packageName.equals(packageInfo.packageName)) {
            throw new IllegalStateException("VEYRAVAULT_BIND_PACKAGE_IDENTITY_MISMATCH");
        }
        if (packageInfo.applicationInfo == null) {
            throw new IllegalStateException("VEYRAVAULT_BIND_APPLICATION_INFO_NULL");
        }
        ApplicationInfo applicationInfo = packageInfo.applicationInfo;
        if (applicationInfo.packageName == null || !packageName.equals(applicationInfo.packageName)) {
            throw new IllegalStateException("VEYRAVAULT_BIND_PACKAGE_IDENTITY_MISMATCH");
        }
        if (applicationInfo.sourceDir == null || applicationInfo.sourceDir.trim().isEmpty()
                || !new File(applicationInfo.sourceDir).isFile()) {
            throw new IllegalStateException("VEYRAVAULT_BIND_BASE_APK_MISSING");
        }
        String[] splitPaths = applicationInfo.splitSourceDirs;
        String[] splitPublicPaths = applicationInfo.splitPublicSourceDirs;
        if (splitPaths != null && splitPaths.length > 0) {
            if (splitPublicPaths == null || splitPublicPaths.length != splitPaths.length) {
                throw new IllegalStateException("VEYRAVAULT_BIND_SPLIT_METADATA_INVALID");
            }
            File baseDirectory = new File(applicationInfo.sourceDir).getAbsoluteFile().getParentFile();
            for (int splitIndex = 0; splitIndex < splitPaths.length; splitIndex++) {
                String splitPath = splitPaths[splitIndex];
                String splitPublicPath = splitPublicPaths[splitIndex];
                if (splitPath == null || splitPath.trim().isEmpty()
                        || splitPublicPath == null || splitPublicPath.trim().isEmpty()) {
                    throw new IllegalStateException("VEYRAVAULT_BIND_SPLIT_METADATA_INVALID");
                }
                File splitFile = new File(splitPath);
                File splitPublicFile = new File(splitPublicPath);
                if (!splitFile.isFile() || !splitPublicFile.isFile()
                        || baseDirectory == null
                        || !baseDirectory.equals(splitFile.getAbsoluteFile().getParentFile())
                        || !baseDirectory.equals(splitPublicFile.getAbsoluteFile().getParentFile())) {
                    throw new IllegalStateException("VEYRAVAULT_BIND_SPLIT_METADATA_INVALID");
                }
            }
        } else if (splitPublicPaths != null && splitPublicPaths.length > 0) {
            throw new IllegalStateException("VEYRAVAULT_BIND_SPLIT_METADATA_INVALID");
        }"""
    method = replace_once(method, package_info_old, package_info_new, "package info/application info")

    bound_old = """        Object boundApplication = BRActivityThread.get(BlackBoxCore.mainThread()).mBoundApplication();

        Context packageContext = createPackageContext(applicationInfo);
        Object loadedApk = BRContextImpl.get(packageContext).mPackageInfo();
        BRLoadedApk.get(loadedApk)._set_mSecurityViolation(false);"""
    bound_new = """        if (BRActivityThread.get(BlackBoxCore.mainThread()) == null) {
            throw new IllegalStateException("VEYRAVAULT_BIND_ACTIVITY_THREAD_UNAVAILABLE");
        }
        Object boundApplication = BRActivityThread.get(BlackBoxCore.mainThread()).mBoundApplication();
        if (boundApplication == null) {
            throw new IllegalStateException("VEYRAVAULT_BIND_BOUND_APPLICATION_NULL");
        }

        Context packageContext = createPackageContext(applicationInfo);
        if (packageContext == null) {
            throw new IllegalStateException("VEYRAVAULT_BIND_PACKAGE_CONTEXT_NULL");
        }
        if (BRContextImpl.get(packageContext) == null) {
            throw new IllegalStateException("VEYRAVAULT_BIND_CONTEXT_IMPL_NULL");
        }
        Object loadedApk = BRContextImpl.get(packageContext).mPackageInfo();
        if (loadedApk == null || BRLoadedApk.get(loadedApk) == null) {
            throw new IllegalStateException("VEYRAVAULT_BIND_LOADED_APK_NULL");
        }
        BRLoadedApk.get(loadedApk)._set_mSecurityViolation(false);"""
    method = replace_once(method, bound_old, bound_new, "ActivityThread/Context/LoadedApk")

    bind_data_old = """        ActivityThreadAppBindDataContext activityThreadAppBindData = BRActivityThreadAppBindData.get(boundApplication);
        activityThreadAppBindData._set_instrumentationName"""
    bind_data_new = """        ActivityThreadAppBindDataContext activityThreadAppBindData = BRActivityThreadAppBindData.get(boundApplication);
        if (activityThreadAppBindData == null) {
            throw new IllegalStateException("VEYRAVAULT_BIND_APP_BIND_DATA_NULL");
        }
        activityThreadAppBindData._set_instrumentationName"""
    method = replace_once(method, bind_data_old, bind_data_new, "ActivityThread app bind data")

    on_create_old = "            AppInstrumentation.get().callApplicationOnCreate(application);"
    on_create_new = """            try {
                AppInstrumentation.get().callApplicationOnCreate(application);
            } catch (Throwable targetApplicationFailure) {
                logVeyraFailure("VEYRAVAULT_TARGET_APPLICATION_ONCREATE_FAILED",
                        packageName, targetApplicationFailure);
                if (targetApplicationFailure instanceof Exception) {
                    throw (Exception) targetApplicationFailure;
                }
                throw new RuntimeException(
                        "VEYRAVAULT_TARGET_APPLICATION_ONCREATE_FAILED", targetApplicationFailure);
            }"""
    method = replace_once(method, on_create_old, on_create_new, "target Application onCreate")

    make_application_catch_old = """            } catch (Exception makeAppException) {
                Slog.e(TAG, "Failed to makeApplication, trying fallback approach", makeAppException);
                application = null;
            }"""
    make_application_catch_new = """            } catch (Exception makeAppException) {
                if (hasNullPointerCause(makeAppException)) {
                    logVeyraFailure("VEYRAVAULT_TARGET_APPLICATION_CREATE_FAILED",
                            packageName, makeAppException);
                    throw new RuntimeException(
                            "VEYRAVAULT_TARGET_APPLICATION_CREATE_FAILED", makeAppException);
                }
                logVeyraFailure("VEYRAVAULT_MAKE_APPLICATION_FALLBACK",
                        packageName, makeAppException);
                application = null;
            }"""
    method = replace_once(
        method, make_application_catch_old, make_application_catch_new,
        "initial LoadedApk.makeApplication NullPointer handling"
    )

    fallback_application_catch_old = """                } catch (Exception e) {
                    Slog.e(TAG, "Fallback makeApplication also failed", e);
                }"""
    fallback_application_catch_new = """                } catch (Exception e) {
                    if (hasNullPointerCause(e)) {
                        logVeyraFailure("VEYRAVAULT_TARGET_APPLICATION_CREATE_FAILED",
                                packageName, e);
                        throw new RuntimeException(
                                "VEYRAVAULT_TARGET_APPLICATION_CREATE_FAILED", e);
                    }
                    logVeyraFailure("VEYRAVAULT_FALLBACK_MAKE_APPLICATION_FAILED",
                            packageName, e);
                }"""
    method = replace_once(
        method, fallback_application_catch_old, fallback_application_catch_new,
        "fallback LoadedApk.makeApplication NullPointer handling"
    )

    method = replace_once(
        method,
        'Slog.e(TAG, "Critical error in handleBindApplication", e);',
        'logVeyraFailure("VEYRAVAULT_BIND_APPLICATION_FAILED", packageName, e);',
        "bind failure diagnostic",
    )

    updated = source[:opening + 1] + method + source[closing:]
    helper_anchor = "    private void onBeforeCreateApplication(String packageName, String processName, Context context) {"
    helper = """    private static boolean hasNullPointerCause(Throwable failure) {
        Throwable current = failure;
        for (int depth = 0; current != null && depth < 8; depth++) {
            if (current instanceof NullPointerException) return true;
            Throwable next = current.getCause();
            if (next == current) break;
            current = next;
        }
        return false;
    }

    // VEYRAVAULT_SAFE_EXCEPTION_LOGGING: never emit Throwable messages.
    private static String safeVeyraLogToken(String value) {
        if (value == null) return "unknown";
        StringBuilder safe = new StringBuilder();
        for (int i = 0; i < value.length() && safe.length() < 96; i++) {
            char c = value.charAt(i);
            boolean allowed = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
                    || (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '$';
            safe.append(allowed ? c : '_');
        }
        return safe.length() == 0 ? "unknown" : safe.toString();
    }

    private static void logVeyraFailure(String event, String packageName, Throwable failure) {
        Slog.e(TAG, "VEYRAVAULT_RUNTIME_FAILURE event=" + safeVeyraLogToken(event)
                + " package=" + safeVeyraLogToken(packageName));
        Throwable current = failure;
        for (int depth = 0; current != null && depth < 4; depth++) {
            Slog.e(TAG, "VEYRAVAULT_RUNTIME_EXCEPTION depth=" + depth
                    + " type=" + safeVeyraLogToken(current.getClass().getName()));
            StackTraceElement[] frames = current.getStackTrace();
            int limit = Math.min(frames == null ? 0 : frames.length, 8);
            for (int index = 0; index < limit; index++) {
                StackTraceElement frame = frames[index];
                if (frame == null) continue;
                Slog.e(TAG, "VEYRAVAULT_RUNTIME_FRAME depth=" + depth + " index=" + index
                        + " at=" + safeVeyraLogToken(frame.getClassName()) + "."
                        + safeVeyraLogToken(frame.getMethodName()) + ":" + frame.getLineNumber());
            }
            Throwable next = current.getCause();
            if (next == current) break;
            current = next;
        }
    }

"""
    if "private static boolean hasNullPointerCause(" not in updated:
        if updated.count(helper_anchor) != 1:
            raise RuntimeError("Pinned Engine null-cause helper insertion anchor changed")
        updated = updated.replace(helper_anchor, helper + helper_anchor, 1)
    if updated.count(MARKER) != 1:
        raise RuntimeError("Bind-application guard marker verification failed")
    required_order = (
        "VEYRAVAULT_BIND_PACKAGE_INFO_NULL",
        "ApplicationInfo applicationInfo = packageInfo.applicationInfo;",
        "VEYRAVAULT_BIND_BASE_APK_MISSING",
        "VEYRAVAULT_BIND_ACTIVITY_THREAD_UNAVAILABLE",
        "VEYRAVAULT_BIND_PACKAGE_CONTEXT_NULL",
        "VEYRAVAULT_BIND_LOADED_APK_NULL",
        "VEYRAVAULT_BIND_APP_BIND_DATA_NULL",
        "VEYRAVAULT_TARGET_APPLICATION_ONCREATE_FAILED",
    )
    positions = [method.index(token) for token in required_order]
    if positions != sorted(positions):
        raise RuntimeError("Bind-application guards are not ordered before their corresponding dereferences")
    path.write_text(updated, encoding="utf-8", newline="")
    print("[+] Added fail-fast PackageInfo, split-path, Context, LoadedApk and target onCreate guards.")
;
            safe.append(allowed ? c : '_');
        }
        return safe.length() == 0 ? "unknown" : safe.toString();
    }

    private static void logVeyraFailure(String event, String packageName, Throwable failure) {
        Slog.e(TAG, "VEYRAVAULT_RUNTIME_FAILURE event=" + safeVeyraLogToken(event)
                + " package=" + safeVeyraLogToken(packageName));
        Throwable current = failure;
        for (int depth = 0; current != null && depth < 4; depth++) {
            Slog.e(TAG, "VEYRAVAULT_RUNTIME_EXCEPTION depth=" + depth
                    + " type=" + safeVeyraLogToken(current.getClass().getName()));
            StackTraceElement[] frames = current.getStackTrace();
            int limit = Math.min(frames == null ? 0 : frames.length, 8);
            for (int index = 0; index < limit; index++) {
                StackTraceElement frame = frames[index];
                if (frame == null) continue;
                Slog.e(TAG, "VEYRAVAULT_RUNTIME_FRAME depth=" + depth + " index=" + index
                        + " at=" + safeVeyraLogToken(frame.getClassName()) + "."
                        + safeVeyraLogToken(frame.getMethodName()) + ":" + frame.getLineNumber());
            }
            Throwable next = current.getCause();
            if (next == current) break;
            current = next;
        }
    }

"""
    if "private static boolean hasNullPointerCause(" not in updated:
        if updated.count(helper_anchor) != 1:
            raise RuntimeError("Pinned Engine null-cause helper insertion anchor changed")
        updated = updated.replace(helper_anchor, helper + helper_anchor, 1)
    if updated.count(MARKER) != 1:
        raise RuntimeError("Bind-application guard marker verification failed")
    required_order = (
        "VEYRAVAULT_BIND_PACKAGE_INFO_NULL",
        "ApplicationInfo applicationInfo = packageInfo.applicationInfo;",
        "VEYRAVAULT_BIND_BASE_APK_MISSING",
        "VEYRAVAULT_BIND_ACTIVITY_THREAD_UNAVAILABLE",
        "VEYRAVAULT_BIND_PACKAGE_CONTEXT_NULL",
        "VEYRAVAULT_BIND_LOADED_APK_NULL",
        "VEYRAVAULT_BIND_APP_BIND_DATA_NULL",
        "VEYRAVAULT_TARGET_APPLICATION_ONCREATE_FAILED",
    )
    positions = [method.index(token) for token in required_order]
    if positions != sorted(positions):
        raise RuntimeError("Bind-application guards are not ordered before their corresponding dereferences")
    path.write_text(updated, encoding="utf-8", newline="")
    print("[+] Added fail-fast PackageInfo, split-path, Context, LoadedApk and target onCreate guards.")
