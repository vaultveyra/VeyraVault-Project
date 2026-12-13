#!/usr/bin/env python3
"""Add bounded, local-only diagnostics for swallowed pinned BlackBox bootstrap failures."""
from pathlib import Path
import re

RELATIVE = "Bcore/src/main/java/top/niunaijun/blackbox/BlackBoxCore.java"
MARKER = "VEYRAVAULT_BOOTSTRAP_DIAGNOSTICS"
DEFERRED_HOOK_MARKER = "VEYRAVAULT_DEFER_HOOK_MANAGER_UNTIL_POST_PROVIDER_PUBLISH"


def _extract_method(source: str, signature: str, label: str):
    if source.count(signature) != 1:
        raise RuntimeError("Pinned Engine bootstrap method is missing or ambiguous: " + label)
    start = source.index(signature)
    opening = source.find("{", start + len(signature))
    if opening < 0:
        raise RuntimeError("Pinned Engine bootstrap method body is missing: " + label)
    depth = 0
    closing = -1
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                closing = index
                break
    if closing < 0:
        raise RuntimeError("Pinned Engine bootstrap method braces are unbalanced: " + label)
    return start, closing + 1, source[start:closing + 1]


def _replace_once(method: str, old: str, new: str, label: str) -> str:
    count = method.count(old)
    if count != 1:
        raise RuntimeError("Pinned Engine bootstrap source anchor changed: " + label)
    return method.replace(old, new, 1)


def _patch_method(source: str, signature: str, edits, label: str) -> str:
    start, end, method = _extract_method(source, signature, label)
    for old, new, edit_label in edits:
        method = _replace_once(method, old, new, label + "/" + edit_label)
    return source[:start] + method + source[end:]


def _insert_after_open(method: str, text: str) -> str:
    opening = method.find("{")
    if opening < 0:
        raise RuntimeError("Cannot insert diagnostics into a missing method body")
    return method[:opening + 1] + "\n" + text + method[opening + 1:]


def _wrap_unchecked_failures(method: str, status_field: str, stage_field: str, prefix: str) -> str:
    opening = method.find("{")
    closing = len(method) - 1
    if opening < 0 or closing <= opening or method[closing] != "}":
        raise RuntimeError("Cannot wrap bootstrap method for diagnostic failure capture")
    body = method[opening + 1:closing]
    wrapper = (
        "\n        } catch (RuntimeException failure) {\n"
        + "            " + status_field + " = \"FAILED\";\n"
        + "            " + prefix + "Failure = veyraFailureType(failure);\n"
        + "            recordVeyraBootstrapFailure(\"" + prefix + "_\" + " + stage_field + ", failure);\n"
        + "            throw failure;\n"
        + "        } catch (Error failure) {\n"
        + "            " + status_field + " = \"FAILED\";\n"
        + "            " + prefix + "Failure = veyraFailureType(failure);\n"
        + "            recordVeyraBootstrapFailure(\"" + prefix + "_\" + " + stage_field + ", failure);\n"
        + "            throw failure;\n"
        + "        }\n"
    )
    return method[:opening + 1] + "\n        try {" + body + wrapper + "\n    }"

def _sanitize_bootstrap_exception_logs(source: str) -> str:
    replacements = (
        ('Slog.w(TAG, "Could not access WindowManager leak field: " + e.getMessage());',
         'Slog.w(TAG, "VEYRAVAULT_BOOTSTRAP_WINDOW_MANAGER_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.w(TAG, "Failed to set essential properties: " + e.getMessage());',
         'Slog.w(TAG, "VEYRAVAULT_BOOTSTRAP_ESSENTIAL_PROPERTIES_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.w(TAG, "Failed to initialize ServiceManager, continuing with fallback: " + e.getMessage());',
         'Slog.w(TAG, "VEYRAVAULT_BOOTSTRAP_SERVICE_MANAGER_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.e(TAG, "Failed to start DaemonService in server process even as regular service: " + fallbackEx.getMessage(), fallbackEx);',
         'recordVeyraBootstrapFailure("SERVER_DAEMON_SERVICE_FALLBACK", fallbackEx);\n'
         '                                    Slog.e(TAG, "VEYRAVAULT_BOOTSTRAP_SERVER_DAEMON_FALLBACK type=" + veyraFailureType(fallbackEx));'),
        ('Slog.e(TAG, "Security exception starting DaemonService in server process: " + e.getMessage(), e);',
         'recordVeyraBootstrapFailure("SERVER_DAEMON_SECURITY_FAILURE", e);\n'
         '                                Slog.e(TAG, "VEYRAVAULT_BOOTSTRAP_SERVER_DAEMON_SECURITY_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.e(TAG, "Failed to start DaemonService in server process: " + e.getMessage(), e);',
         'recordVeyraBootstrapFailure("SERVER_DAEMON_START_FAILURE", e);\n'
         '                            Slog.e(TAG, "VEYRAVAULT_BOOTSTRAP_SERVER_DAEMON_START_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.e(TAG, "Unexpected error starting DaemonService in server process: " + e.getMessage(), e);',
         'recordVeyraBootstrapFailure("SERVER_DAEMON_UNEXPECTED_FAILURE", e);\n'
         '                    Slog.e(TAG, "VEYRAVAULT_BOOTSTRAP_SERVER_DAEMON_UNEXPECTED_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.w(TAG, "NativeCore initialization failed: " + e.getMessage());',
         'Slog.w(TAG, "VEYRAVAULT_BOOTSTRAP_NATIVE_CORE_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.w(TAG, "ServiceManager initialization failed: " + e.getMessage());',
         'Slog.w(TAG, "VEYRAVAULT_BOOTSTRAP_SERVICE_MANAGER_INIT_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.w(TAG, "BActivityThread hooks initialization failed: " + e.getMessage());',
         'Slog.w(TAG, "VEYRAVAULT_BOOTSTRAP_ACTIVITY_THREAD_HOOK_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.w(TAG, "Reflection.unseal failed: " + t.getMessage());',
         'Slog.w(TAG, "VEYRAVAULT_BOOTSTRAP_REFLECTION_UNSEAL_FAILURE type=" + veyraFailureType(t));'),
        ('Slog.w(TAG, "Failed to call native resource disabling: " + e.getMessage());',
         'Slog.w(TAG, "VEYRAVAULT_BOOTSTRAP_NATIVE_RESOURCE_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.w(TAG, "Could not access ResourcesManager overlay field: " + e.getMessage());',
         'Slog.w(TAG, "VEYRAVAULT_BOOTSTRAP_RESOURCE_MANAGER_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.e(TAG, "BlackBox initialization failed after " + totalTime + "ms", e);',
         'Slog.e(TAG, "VEYRAVAULT_BOOTSTRAP_CREATE_FAILURE elapsedMs=" + totalTime + " type=" + veyraFailureType(e));'),
        ('Slog.e(TAG, "Fallback initialization also failed", fallbackEx);',
         'Slog.e(TAG, "VEYRAVAULT_BOOTSTRAP_FALLBACK_FAILURE type=" + veyraFailureType(fallbackEx));'),
        ('Slog.e(TAG, "Failed to ensure proper initialization order", e);',
         'Slog.e(TAG, "VEYRAVAULT_BOOTSTRAP_ORDER_FAILURE type=" + veyraFailureType(e));'),
        ('Slog.e(TAG, "Failed to install system hooks", e);',
         'Slog.e(TAG, "VEYRAVAULT_BOOTSTRAP_SYSTEM_HOOK_FAILURE type=" + veyraFailureType(e));'),
    )
    for old, new in replacements:
        source = source.replace(old, new)

    # Legacy exception messages remain usable for control-flow classification,
    # but must never become log payloads or be passed to Slog as Throwable objects.
    for signature, label in (
        ("public void doAttachBaseContext(Context context,", "doAttachBaseContext"),
        ("public void doCreate()", "doCreate"),
        ("private static void ensureProperInitialization()", "ensureProperInitialization"),
        ("public static void installSystemHooks()", "installSystemHooks"),
        ("private void setEssentialProperties(Context context, ClientConfiguration clientConfiguration)", "setEssentialProperties"),
    ):
        _, _, method = _extract_method(source, signature, label)
        if re.search(r"Slog\.(?:e|w)\([^;]*getMessage\s*\(", method, re.S):
            raise RuntimeError("Throwable message is still used in a log payload in " + label)
        if re.search(r"Slog\.(?:e|w)\([^;]*,\s*(?:e|t|fallbackEx)\s*\);", method, re.S):
            raise RuntimeError("Raw Throwable logging remains in " + label)
    return source


def _defer_worker_hook_manager_until_post_provider_publish(source: str) -> str:
    """Keep the P0 host worker's ContentProvider publish path below ActivityManager's startup deadline."""
    if DEFERRED_HOOK_MARKER in source:
        _, _, attach = _extract_method(
            source, "public void doAttachBaseContext(Context context,", "doAttachBaseContext"
        )
        _, _, create = _extract_method(source, "public void doCreate()", "doCreate")
        if "HookManager.get().init()" in attach:
            raise RuntimeError("HookManager.init still runs before worker provider publication")
        if "HookManager.get().init()" not in create:
            raise RuntimeError("Deferred HookManager initialization is missing from doCreate")
        if 'mVeyraHookInitStatus = "COMPLETED"' not in create:
            raise RuntimeError("Deferred HookManager completion state is missing")
        return source

    attach_start, attach_end, attach = _extract_method(
        source, "public void doAttachBaseContext(Context context,", "doAttachBaseContext"
    )
    old_attach_block = """        mVeyraAttachStage = "HOOK_MANAGER_INIT";
        HookManager.get().init();
        mVeyraAttachStage = "COMPLETED";
        mVeyraAttachStatus = "NONE".equals(sVeyraBootstrapFailures)
                ? "COMPLETED" : "COMPLETED_WITH_WARNINGS";"""
    new_attach_block = """        // VEYRAVAULT_DEFER_HOOK_MANAGER_UNTIL_POST_PROVIDER_PUBLISH
        // Android publishes host ContentProviders after attachBaseContext and before
        // Application.onCreate. Keep this phase short so :pN can publish ProxyContentProvider.
        mVeyraAttachStage = "COMPLETED";
        mVeyraAttachStatus = "NONE".equals(sVeyraBootstrapFailures)
                ? "COMPLETED" : "COMPLETED_WITH_WARNINGS";"""
    if attach.count(old_attach_block) != 1:
        raise RuntimeError("Pinned attach HookManager block changed; refusing partial deferral")
    attach = attach.replace(old_attach_block, new_attach_block, 1)
    source = source[:attach_start] + attach + source[attach_end:]

    create_start, create_end, create = _extract_method(
        source, "public void doCreate()", "doCreate"
    )
    create_anchor = """        installSystemHooks();
        mVeyraCreateStage = "ENSURE_BLACK_PROCESS";"""
    create_replacement = """        installSystemHooks();
        // VEYRAVAULT_POST_PROVIDER_HOOK_INIT
        // This runs from Application.onCreate, after Android has published the host
        // ProxyContentProvider. BActivityThread's main-handler bind is queued behind this
        // method, so the complete virtual hook set is ready before target Application binding.
        mVeyraCreateStage = "POST_PROVIDER_HOOK_MANAGER_INIT";
        mVeyraHookInitStatus = "RUNNING";
        try {
            HookManager.get().init();
            mVeyraHookInitStatus = "COMPLETED";
            Slog.i(TAG, "VEYRAVAULT_POST_PROVIDER_HOOK_INIT_COMPLETE");
        } catch (RuntimeException hookFailure) {
            mVeyraHookInitStatus = "FAILED:" + veyraFailureType(hookFailure);
            recordVeyraBootstrapFailure("POST_PROVIDER_HOOK_INIT", hookFailure);
            throw hookFailure;
        } catch (Error hookFailure) {
            mVeyraHookInitStatus = "FAILED:" + veyraFailureType(hookFailure);
            recordVeyraBootstrapFailure("POST_PROVIDER_HOOK_INIT", hookFailure);
            throw hookFailure;
        }
        mVeyraCreateStage = "ENSURE_BLACK_PROCESS";"""
    if create.count(create_anchor) != 1:
        raise RuntimeError("Pinned doCreate hook insertion anchor changed; refusing partial deferral")
    create = create.replace(create_anchor, create_replacement, 1)
    source = source[:create_start] + create + source[create_end:]

    _, _, final_attach = _extract_method(
        source, "public void doAttachBaseContext(Context context,", "doAttachBaseContext"
    )
    _, _, final_create = _extract_method(source, "public void doCreate()", "doCreate")
    if "HookManager.get().init()" in final_attach:
        raise RuntimeError("Deferred HookManager patch left an early attachBaseContext call")
    if "HookManager.get().init()" not in final_create:
        raise RuntimeError("Deferred HookManager patch did not install the post-provider call")
    if source.count(DEFERRED_HOOK_MARKER) != 1:
        raise RuntimeError("Deferred HookManager marker verification failed")
    return source

def apply(workspace: str) -> None:
    path = Path(workspace) / RELATIVE
    if not path.is_file():
        raise RuntimeError("Pinned Engine bootstrap source is missing: " + RELATIVE)
    source = path.read_text(encoding="utf-8")

    if MARKER in source:
        required = (
            "getVeyraBootstrapDiagnostics()",
            DEFERRED_HOOK_MARKER,
            "mVeyraHookInitStatus",
            "recordVeyraBootstrapFailure",
            "VEYRAVAULT_BOOTSTRAP_DIAGNOSTIC",
            "VEYRAVAULT_SAFE_EXCEPTION_LOGGING",
            "ATTACH_ESSENTIAL_PROPERTIES",
            "DO_CREATE",
            "NATIVE_CORE_INIT",
            "ACTIVITY_THREAD_HOOK",
        )
        if any(token not in source for token in required):
            raise RuntimeError("Partially applied or unexpected BlackBox bootstrap diagnostics patch")
        return

    fields_anchor = "    private final int mHostUserId = BRUserHandle.get().myUserId();"
    if source.count(fields_anchor) != 1:
        raise RuntimeError("Pinned Engine bootstrap fields anchor changed")
    fields = r'''
    // VEYRAVAULT_BOOTSTRAP_DIAGNOSTICS: local, bounded and message-free.
    // VEYRAVAULT_SAFE_EXCEPTION_LOGGING: exception class/stage only.
    private volatile String mVeyraAttachStatus = "NOT_ATTEMPTED";
    private volatile String mVeyraAttachStage = "NOT_ATTEMPTED";
    private volatile String mVeyraAttachFailure = "NONE";
    private volatile String mVeyraCreateStatus = "NOT_ATTEMPTED";
    private volatile String mVeyraCreateStage = "NOT_ATTEMPTED";
    private volatile String mVeyraCreateFailure = "NONE";
    private volatile String mVeyraHookInitStatus = "NOT_ATTEMPTED";
    private static volatile String sVeyraBootstrapFailures = "NONE";

    private static String veyraFailureType(Throwable failure) {
        if (failure == null) return "UNKNOWN";
        String type = failure.getClass().getSimpleName();
        if (type == null || type.isEmpty()) return "UNKNOWN";
        return type.length() > 48 ? type.substring(0, 48) : type;
    }

    private static synchronized void recordVeyraBootstrapFailure(String stage, Throwable failure) {
        String diagnostic = stage + ":" + veyraFailureType(failure);
        if ("NONE".equals(sVeyraBootstrapFailures)) {
            sVeyraBootstrapFailures = diagnostic;
        } else if (sVeyraBootstrapFailures.length() < 220) {
            sVeyraBootstrapFailures = sVeyraBootstrapFailures + "," + diagnostic;
        }
        Slog.w(TAG, "VEYRAVAULT_BOOTSTRAP_DIAGNOSTIC " + diagnostic);
    }

    public String getVeyraBootstrapDiagnostics() {
        String diagnostic = "A=" + mVeyraAttachStatus + "/" + mVeyraAttachStage
                + "/" + mVeyraAttachFailure + ";C=" + mVeyraCreateStatus
                + "/" + mVeyraCreateStage + "/" + mVeyraCreateFailure
                + ";H=" + mVeyraHookInitStatus + ";F=" + sVeyraBootstrapFailures;
        return diagnostic.length() > 240 ? diagnostic.substring(0, 240) : diagnostic;
    }
'''
    source = source.replace(fields_anchor, fields_anchor + "\n" + fields, 1)

    attach_signature = "public void doAttachBaseContext(Context context,"
    start, end, attach = _extract_method(source, attach_signature, "doAttachBaseContext")
    attach = _insert_after_open(attach, r'''
        mVeyraAttachStatus = "RUNNING";
        mVeyraAttachStage = "ESSENTIAL_PROPERTIES";
        mVeyraAttachFailure = "NONE";
        sVeyraBootstrapFailures = "NONE";
''')
    attach = _replace_once(
        attach,
        '''        } catch (Exception e) {
            Slog.w(TAG, "Failed to set essential properties: " + e.getMessage());
        }''',
        '''        } catch (Exception e) {
            mVeyraAttachStatus = "DEGRADED";
            mVeyraAttachFailure = veyraFailureType(e);
            recordVeyraBootstrapFailure("ATTACH_ESSENTIAL_PROPERTIES", e);
            Slog.w(TAG, "Failed to set essential properties: " + e.getMessage());
        }''',
        "attach essential-properties catch",
    )
    attach_edits = (
        ("        sContext = context;", "        mVeyraAttachStage = \"CONTEXT_BINDING\";\n        sContext = context;", "context binding stage"),
        ("        installSystemHooks();", "        mVeyraAttachStage = \"SYSTEM_HOOKS\";\n        installSystemHooks();", "system hooks stage"),
        ("        initNotificationManager();", "        mVeyraAttachStage = \"NOTIFICATION_MANAGER\";\n        initNotificationManager();", "notification stage"),
        ("        String processName = getProcessName(getContext());", "        mVeyraAttachStage = \"PROCESS_TYPE\";\n        String processName = getProcessName(getContext());", "process type stage"),
        ("            BEnvironment.load();", "            mVeyraAttachStage = \"ENVIRONMENT_LOAD\";\n            BEnvironment.load();", "environment load stage"),
        ("        initVpnService();", "        mVeyraAttachStage = \"VPN_SERVICE_INIT\";\n        initVpnService();", "VPN stage"),
        ("        HookManager.get().init();", "        mVeyraAttachStage = \"HOOK_MANAGER_INIT\";\n        HookManager.get().init();\n        mVeyraAttachStage = \"COMPLETED\";\n        mVeyraAttachStatus = \"NONE\".equals(sVeyraBootstrapFailures)\n                ? \"COMPLETED\" : \"COMPLETED_WITH_WARNINGS\";", "hook manager completion stage"),
    )
    for old, new, label in attach_edits:
        attach = _replace_once(attach, old, new, label)
    attach = _wrap_unchecked_failures(
        attach, "mVeyraAttachStatus", "mVeyraAttachStage", "mVeyraAttach"
    )
    source = source[:start] + attach + source[end:]

    create_signature = "public void doCreate()"
    start, end, create = _extract_method(source, create_signature, "doCreate")
    create = _insert_after_open(create, r'''
        mVeyraCreateStatus = "RUNNING";
        mVeyraCreateStage = "SYSTEM_HOOKS";
        mVeyraCreateFailure = "NONE";
''')
    create_edits = (
        ("        installSystemHooks();", "        installSystemHooks();\n        mVeyraCreateStage = \"ENSURE_BLACK_PROCESS\";", "system hook stage"),
        ("        ensureBlackProcessInitialized();", "        ensureBlackProcessInitialized();\n        mVeyraCreateStage = \"ENSURE_PROPER_INITIALIZATION\";", "black process stage"),
        ("            ensureProperInitialization();", "            ensureProperInitialization();\n            mVeyraCreateStage = \"CONTENT_PROVIDER_DELEGATE\";", "proper initialization stage"),
        ("                try {\n                    ServiceManager.initBlackManager();", "                try {\n                    mVeyraCreateStage = \"SERVICE_MANAGER_INIT\";\n                    ServiceManager.initBlackManager();", "service manager stage"),
        ('''                } catch (Exception e) {
                    Slog.w(TAG, "Failed to initialize ServiceManager, continuing with fallback: " + e.getMessage());
                }''',
         '''                } catch (Exception e) {
                    mVeyraCreateFailure = veyraFailureType(e);
                    recordVeyraBootstrapFailure("DO_CREATE_SERVICE_MANAGER", e);
                    Slog.w(TAG, "Failed to initialize ServiceManager, continuing with fallback: " + e.getMessage());
                }''', "service manager failure capture"),
        ("            Slog.d(TAG, \"BlackBox initialization completed in \" + totalTime + \"ms\");",
         "            mVeyraCreateStage = \"COMPLETED\";\n            mVeyraCreateStatus = (\"NONE\".equals(mVeyraCreateFailure)\n                    && \"NONE\".equals(sVeyraBootstrapFailures))\n                    ? \"COMPLETED\" : \"COMPLETED_WITH_WARNINGS\";\n            Slog.d(TAG, \"BlackBox initialization completed in \" + totalTime + \"ms\");",
         "create completion state"),
        ('''        } catch (Exception e) {
            long totalTime = System.currentTimeMillis() - startTime;
            Slog.e(TAG, "BlackBox initialization failed after " + totalTime + "ms", e);''',
         '''        } catch (Exception e) {
            mVeyraCreateStatus = "FALLBACK_AFTER_EXCEPTION";
            mVeyraCreateFailure = veyraFailureType(e);
            recordVeyraBootstrapFailure("DO_CREATE", e);
            long totalTime = System.currentTimeMillis() - startTime;
            Slog.e(TAG, "BlackBox initialization failed after " + totalTime + "ms", e);''',
         "outer create failure capture"),
        ('''            } catch (Exception fallbackEx) {
                Slog.e(TAG, "Fallback initialization also failed", fallbackEx);
            }''',
         '''            } catch (Exception fallbackEx) {
                mVeyraCreateStatus = "FAILED";
                mVeyraCreateFailure = veyraFailureType(fallbackEx);
                recordVeyraBootstrapFailure("DO_CREATE_FALLBACK", fallbackEx);
                Slog.e(TAG, "Fallback initialization also failed", fallbackEx);
            }''', "create fallback failure capture"),
    )
    for old, new, label in create_edits:
        create = _replace_once(create, old, new, label)
    create = _wrap_unchecked_failures(
        create, "mVeyraCreateStatus", "mVeyraCreateStage", "mVeyraCreate"
    )
    source = source[:start] + create + source[end:]

    source = _patch_method(
        source,
        "private static void ensureProperInitialization()",
        (
            ('''            } catch (Exception e) {
                Slog.w(TAG, "NativeCore initialization failed: " + e.getMessage());
            }''',
             '''            } catch (Exception e) {
                recordVeyraBootstrapFailure("NATIVE_CORE_INIT", e);
                Slog.w(TAG, "NativeCore initialization failed: " + e.getMessage());
            }''', "NativeCore failure"),
            ('''            } catch (Exception e) {
                Slog.w(TAG, "ServiceManager initialization failed: " + e.getMessage());
            }''',
             '''            } catch (Exception e) {
                recordVeyraBootstrapFailure("PROPER_SERVICE_MANAGER_INIT", e);
                Slog.w(TAG, "ServiceManager initialization failed: " + e.getMessage());
            }''', "ServiceManager failure"),
            ('''            } catch (Exception e) {
                Slog.w(TAG, "BActivityThread hooks initialization failed: " + e.getMessage());
            }''',
             '''            } catch (Exception e) {
                recordVeyraBootstrapFailure("ACTIVITY_THREAD_HOOK", e);
                Slog.w(TAG, "BActivityThread hooks initialization failed: " + e.getMessage());
            }''', "ActivityThread failure"),
            ('''        } catch (Exception e) {
            Slog.e(TAG, "Failed to ensure proper initialization order", e);
        }''',
             '''        } catch (Exception e) {
            recordVeyraBootstrapFailure("ENSURE_PROPER_INITIALIZATION", e);
            Slog.e(TAG, "Failed to ensure proper initialization order", e);
        }''', "outer proper-init failure"),
        ),
        "ensureProperInitialization",
    )

    source = _patch_method(
        source,
        "public static void installSystemHooks()",
        (
            ('''        } catch (Exception e) {
            Slog.e(TAG, "Failed to install system hooks", e);
        }''',
             '''        } catch (Exception e) {
            recordVeyraBootstrapFailure("SYSTEM_HOOKS", e);
            Slog.e(TAG, "Failed to install system hooks", e);
        }''', "system hook failure"),
        ),
        "installSystemHooks",
    )

    source = _patch_method(
        source,
        "private void setEssentialProperties(Context context, ClientConfiguration clientConfiguration)",
        (
            ('''            } catch (Throwable t) {
                Slog.w(TAG, "Reflection.unseal failed: " + t.getMessage());
            }''',
             '''            } catch (Throwable t) {
                recordVeyraBootstrapFailure("ESSENTIAL_REFLECTION_UNSEAL", t);
                Slog.w(TAG, "Reflection.unseal failed: " + t.getMessage());
            }''', "hidden API reflection failure"),
            ('''        } catch (Exception e) {
            Slog.w(TAG, "Failed to call native resource disabling: " + e.getMessage());
        }''',
             '''        } catch (Exception e) {
            recordVeyraBootstrapFailure("ESSENTIAL_NATIVE_RESOURCE_DISABLE", e);
            Slog.w(TAG, "Failed to call native resource disabling: " + e.getMessage());
        }''', "native resource failure"),
            ('''            } catch (Exception e) {
                Slog.w(TAG, "Could not access ResourcesManager overlay field: " + e.getMessage());
            }''',
             '''            } catch (Exception e) {
                recordVeyraBootstrapFailure("ESSENTIAL_RESOURCE_MANAGER_FIELD", e);
                Slog.w(TAG, "Could not access ResourcesManager overlay field: " + e.getMessage());
            }''', "resource manager failure"),
            ('''        } catch (Exception e) {
            Slog.w(TAG, "Failed to set essential properties: " + e.getMessage());
        }''',
             '''        } catch (Exception e) {
            recordVeyraBootstrapFailure("ESSENTIAL_SYSTEM_PROPERTIES", e);
            Slog.w(TAG, "Failed to set essential properties: " + e.getMessage());
        }''', "system properties failure"),
        ),
        "setEssentialProperties",
    )

    source = _sanitize_bootstrap_exception_logs(source)
    source = _defer_worker_hook_manager_until_post_provider_publish(source)

    if MARKER not in source or any(token not in source for token in (
        "getVeyraBootstrapDiagnostics()",
        "ATTACH_ESSENTIAL_PROPERTIES",
        "DO_CREATE_SERVICE_MANAGER",
        "DO_CREATE_FALLBACK",
        "NATIVE_CORE_INIT",
        "ACTIVITY_THREAD_HOOK",
        "ESSENTIAL_NATIVE_RESOURCE_DISABLE",
        "VEYRAVAULT_BOOTSTRAP_DIAGNOSTIC",
        DEFERRED_HOOK_MARKER,
        'mVeyraCreateStage = "POST_PROVIDER_HOOK_MANAGER_INIT"',
        "VEYRAVAULT_POST_PROVIDER_HOOK_INIT_COMPLETE",
    )):
        raise RuntimeError("BlackBox bootstrap diagnostics patch verification failed")

    path.write_text(source, encoding="utf-8", newline="")
    print("[+] Applied bounded BlackBox bootstrap diagnostics to the verified pinned workspace.")
