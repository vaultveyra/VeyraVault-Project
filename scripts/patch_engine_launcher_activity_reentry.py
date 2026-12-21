#!/usr/bin/env python3
"""Install the fail-closed, re-entrant LauncherActivity dispatch patch."""
from __future__ import annotations

import hashlib
from pathlib import Path

RELATIVE = "Bcore/src/main/java/top/niunaijun/blackbox/app/LauncherActivity.java"
MARKER = "VEYRAVAULT_LAUNCHER_ACTIVITY_REENTRY_V1"
EXPECTED_PINNED_BLOB_SHA = "a1956f63fe8fcf0a3d42a211c637194eea34a6aa"
EXPECTED_METHOD_SHA256 = {
    "public static void launch(Intent intent, int userId)":
        "2cf9cd861e0ab3e1b1f9c107e642024009abaec915224344ea705e07ada0ac0b",
    "protected void onCreate(@Nullable Bundle savedInstanceState)":
        "393cff56c168ce7e64e7df08967f6189f6a21b5d37ae7b914a2002702d53f167",
    "private void launchAppAsync(final Intent launchIntent, final int userId)":
        "813270337f42097a4331475b032d0abf9191d5ce036366f0363c2e7bf1880c45",
    "protected void onPause()":
        "d75fce4752cb9828185216250587a52518f81f388d009a94442e1928b75c3a54",
    "protected void onResume()":
        "0fc28ff4af7adbbcdd778c6f75518ad681bac58adcd51bb63104015118ecb579",
}

FIELD_ANCHOR = "    private boolean isRunning = false;"
FIELD_REPLACEMENT = r'''    // VEYRAVAULT_LAUNCHER_ACTIVITY_REENTRY_V1
    private static final String KEY_REQUEST_ID = "launch_request_id";
    private static final String STATE_SUPPRESS_NEXT_RESUME_FINISH =
            "veyra_launcher_suppress_next_resume_finish";
    private static final int REQUEST_QUEUED = 0;
    private static final int REQUEST_DISPATCHING = 1;
    private static final int REQUEST_DISPATCHED = 2;
    private static final int REQUEST_FAILED = 3;
    private static final int REQUEST_COMPLETED = 4;
    private static final int REQUEST_SUPERSEDED = 5;
    private static final Object REQUEST_LOCK = new Object();
    private static final java.util.LinkedHashMap<String, LaunchRequest> REQUESTS =
            new java.util.LinkedHashMap<>();
    private static final java.util.LinkedHashSet<String> CONSUMED_REQUEST_IDS =
            new java.util.LinkedHashSet<>();
    private static final java.util.concurrent.ExecutorService LAUNCH_EXECUTOR =
            java.util.concurrent.Executors.newSingleThreadExecutor(new java.util.concurrent.ThreadFactory() {
                @Override
                public Thread newThread(Runnable task) {
                    Thread thread = new Thread(task, "BlackBox-Launcher-Dispatch");
                    thread.setDaemon(true);
                    return thread;
                }
            });
    private static final android.os.Handler MAIN_HANDLER =
            new android.os.Handler(android.os.Looper.getMainLooper());
    private static volatile java.lang.ref.WeakReference<LauncherActivity> CURRENT_ACTIVITY =
            new java.lang.ref.WeakReference<>(null);
    private static String activeRequestId;
    private static boolean dispatchScheduled;
    private static boolean awaitingTargetReturn;

    private boolean suppressNextResumeFinish = false;

    private static final class LaunchRequest {
        final String requestId;
        final String packageName;
        final int userId;
        final Intent launchIntent;
        volatile int state = REQUEST_QUEUED;
        volatile boolean pausedAfterDispatch = false;

        LaunchRequest(String requestId, String packageName, int userId, Intent launchIntent) {
            this.requestId = requestId;
            this.packageName = packageName;
            this.userId = userId;
            this.launchIntent = new Intent(launchIntent);
        }

        boolean matches(String candidatePackage, int candidateUserId, Intent candidateIntent) {
            return packageName.equals(candidatePackage)
                    && userId == candidateUserId
                    && launchIntent.filterEquals(candidateIntent);
        }
    }'''

LAUNCH_REPLACEMENT = r'''public static void launch(Intent intent, int userId) {
        try {
            if (intent == null || userId < 0) {
                Slog.e(TAG, "VEYRAVAULT_LAUNCH_ENVELOPE_REJECTED reason=INVALID_INPUT");
                return;
            }
            String packageName = resolveTargetPackage(intent);
            if (packageName == null || packageName.length() == 0) {
                Slog.e(TAG, "VEYRAVAULT_LAUNCH_ENVELOPE_REJECTED reason=PACKAGE_MISSING");
                return;
            }
            String requestId = java.util.UUID.randomUUID().toString();
            Intent splash = new Intent();
            splash.setClass(BlackBoxCore.getContext(), LauncherActivity.class);
            splash.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            splash.putExtra(LauncherActivity.KEY_INTENT, new Intent(intent));
            splash.putExtra(LauncherActivity.KEY_PKG, packageName);
            splash.putExtra(LauncherActivity.KEY_USER_ID, userId);
            splash.putExtra(LauncherActivity.KEY_REQUEST_ID, requestId);
            BlackBoxCore.getContext().startActivity(splash);
            Slog.d(TAG, "VEYRAVAULT_LAUNCH_ENVELOPE_CREATED package=" + packageName
                    + " userId=" + userId + " requestId=" + requestId);
        } catch (Exception e) {
            Slog.e(TAG, "Error in LauncherActivity.launch()", e);
        }
    }'''

ON_CREATE_REPLACEMENT = r'''protected void onCreate(@Nullable Bundle savedInstanceState) {
        try {
            super.onCreate(savedInstanceState);
            if (savedInstanceState != null) {
                suppressNextResumeFinish = savedInstanceState.getBoolean(
                        STATE_SUPPRESS_NEXT_RESUME_FINISH, false);
            }
            boolean accepted = consumeLaunchEnvelope(getIntent(), true, false);
            if (accepted && savedInstanceState != null) {
                String requestId = getIntent() == null ? null
                        : getIntent().getStringExtra(KEY_REQUEST_ID);
                synchronized (REQUEST_LOCK) {
                    LaunchRequest pending = requestId == null ? null : REQUESTS.get(requestId);
                    suppressNextResumeFinish = pending != null
                            && (pending.state == REQUEST_QUEUED
                                || pending.state == REQUEST_DISPATCHING);
                }
            }
        } catch (Exception e) {
            Slog.e(TAG, "Critical error in LauncherActivity.onCreate()", e);
            finish();
        }
    }'''

DISPATCH_HELPERS = r'''private static String resolveTargetPackage(Intent launchIntent) {
        if (launchIntent == null) return null;
        android.content.ComponentName component = launchIntent.getComponent();
        if (component != null) return component.getPackageName();
        return launchIntent.getPackage();
    }

    private boolean consumeLaunchEnvelope(Intent envelope, boolean initialCreation,
            boolean fromNewIntent) {
        if (envelope == null) {
            Slog.w(TAG, "VEYRAVAULT_LAUNCH_ENVELOPE_REJECTED reason=INTENT_NULL");
            if (initialCreation) finish();
            return false;
        }
        Intent launchIntent = envelope.getParcelableExtra(KEY_INTENT);
        String packageName = envelope.getStringExtra(KEY_PKG);
        int userId = envelope.getIntExtra(KEY_USER_ID, -1);
        String requestId = envelope.getStringExtra(KEY_REQUEST_ID);
        String resolvedPackage = resolveTargetPackage(launchIntent);
        if (launchIntent == null || packageName == null || packageName.length() == 0
                || userId < 0 || requestId == null || requestId.length() == 0
                || !packageName.equals(resolvedPackage)) {
            Slog.w(TAG, "VEYRAVAULT_LAUNCH_ENVELOPE_REJECTED reason=INVALID_IDENTITY");
            if (initialCreation) finish();
            return false;
        }

        boolean accepted = false;
        synchronized (REQUEST_LOCK) {
            LaunchRequest existing = REQUESTS.get(requestId);
            if (existing != null) {
                if (!existing.matches(packageName, userId, launchIntent)) {
                    Slog.e(TAG, "VEYRAVAULT_LAUNCH_ENVELOPE_REJECTED reason=TOKEN_COLLISION");
                    if (initialCreation) finish();
                    return false;
                }
                Slog.i(TAG, "VEYRAVAULT_LAUNCH_REQUEST_DUPLICATE requestId=" + requestId
                        + " state=" + existing.state);
                accepted = true;
            } else if (CONSUMED_REQUEST_IDS.contains(requestId)) {
                Slog.i(TAG, "VEYRAVAULT_LAUNCH_REQUEST_ALREADY_CONSUMED requestId=" + requestId);
                accepted = true;
            } else {
                if (fromNewIntent && activeRequestId != null) {
                    LaunchRequest previous = REQUESTS.get(activeRequestId);
                    if (previous != null && previous.pausedAfterDispatch) {
                        previous.state = REQUEST_SUPERSEDED;
                        REQUESTS.remove(previous.requestId);
                        activeRequestId = null;
                        awaitingTargetReturn = false;
                    }
                }
                LaunchRequest request = new LaunchRequest(requestId, packageName, userId,
                        launchIntent);
                REQUESTS.put(requestId, request);
                CONSUMED_REQUEST_IDS.add(requestId);
                while (CONSUMED_REQUEST_IDS.size() > 512) {
                    java.util.Iterator<String> iterator = CONSUMED_REQUEST_IDS.iterator();
                    if (!iterator.hasNext()) break;
                    iterator.next();
                    iterator.remove();
                }
                Slog.i(TAG, "VEYRAVAULT_LAUNCH_REQUEST_QUEUED package=" + packageName
                        + " userId=" + userId + " requestId=" + requestId);
                accepted = true;
            }
        }
        if (accepted) renderLauncherUi(packageName, userId);
        return accepted;
    }

    private void renderLauncherUi(String packageName, int userId) {
        PackageInfo packageInfo = getPackageInfoWithFallback(packageName, userId);
        if (packageInfo == null) {
            Slog.w(TAG, "Package info not available for " + packageName
                    + ", but proceeding with launch");
        } else {
            Slog.d(TAG, "Successfully retrieved package info for " + packageName);
        }
        Drawable drawable = null;
        String appName = packageName;
        try {
            if (packageInfo != null && packageInfo.applicationInfo != null) {
                PackageManager pm = getPackageManager();
                drawable = pm.getApplicationIcon(packageInfo.applicationInfo);
                CharSequence label = pm.getApplicationLabel(packageInfo.applicationInfo);
                if (label != null) appName = label.toString();
            }
        } catch (Exception e) {
            Slog.w(TAG, "Failed to load app icon or name for " + packageName + ": "
                    + e.getMessage());
        }
        setContentView(R.layout.activity_launcher);
        ImageView iconView = findViewById(R.id.iv_icon);
        TextView nameView = findViewById(R.id.tv_app_name);
        if (nameView != null) {
            nameView.setText(appName);
            nameView.setAlpha(0f);
            nameView.animate().alpha(1f).setDuration(500).setStartDelay(200).start();
        }
        if (iconView != null && drawable != null) {
            iconView.setImageDrawable(drawable);
            iconView.setScaleX(0.7f);
            iconView.setScaleY(0.7f);
            iconView.setAlpha(0f);
            iconView.animate().scaleX(1.1f).scaleY(1.1f).alpha(1f).setDuration(350)
                    .setInterpolator(new OvershootInterpolator())
                    .withEndAction(() -> iconView.animate().scaleX(1f).scaleY(1f)
                            .setDuration(150)
                            .setInterpolator(new android.view.animation.DecelerateInterpolator())
                            .start())
                    .start();
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        boolean accepted = consumeLaunchEnvelope(intent, false, true);
        String requestId = intent == null ? null : intent.getStringExtra(KEY_REQUEST_ID);
        synchronized (REQUEST_LOCK) {
            // Suppress only the resume belonging to a still-pending valid request.
            // A replay of an already-completed token must not strand the Splash Activity.
            LaunchRequest pending = requestId == null ? null : REQUESTS.get(requestId);
            suppressNextResumeFinish = accepted && pending != null
                    && (pending.state == REQUEST_QUEUED
                        || pending.state == REQUEST_DISPATCHING);
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        outState.putBoolean(STATE_SUPPRESS_NEXT_RESUME_FINISH, suppressNextResumeFinish);
        super.onSaveInstanceState(outState);
    }

    private void dispatchNextIfReady() {
        final LaunchRequest request;
        synchronized (REQUEST_LOCK) {
            if (awaitingTargetReturn || dispatchScheduled) return;
            LaunchRequest next = null;
            for (LaunchRequest candidate : REQUESTS.values()) {
                if (candidate.state == REQUEST_QUEUED) {
                    next = candidate;
                    break;
                }
            }
            if (next == null) return;
            request = next;
            request.state = REQUEST_DISPATCHING;
            activeRequestId = request.requestId;
            awaitingTargetReturn = true;
            dispatchScheduled = true;
        }
        try {
            LAUNCH_EXECUTOR.execute(() -> {
                try {
                    Slog.i(TAG, "VEYRAVAULT_LAUNCH_DISPATCH_BEGIN package=" + request.packageName
                            + " userId=" + request.userId + " requestId=" + request.requestId);
                    BlackBoxCore.getBActivityManager().startActivity(
                            new Intent(request.launchIntent), request.userId);
                    request.state = REQUEST_DISPATCHED;
                    Slog.i(TAG, "VEYRAVAULT_LAUNCH_DISPATCHED package=" + request.packageName
                            + " userId=" + request.userId + " requestId=" + request.requestId);
                } catch (Throwable failure) {
                    request.state = REQUEST_FAILED;
                    Slog.e(TAG, "VEYRAVAULT_LAUNCH_DISPATCH_FAILED package="
                            + request.packageName + " userId=" + request.userId
                            + " requestId=" + request.requestId, failure);
                } finally {
                    synchronized (REQUEST_LOCK) {
                        dispatchScheduled = false;
                    }
                    MAIN_HANDLER.post(() -> {
                        LauncherActivity activity = CURRENT_ACTIVITY.get();
                        if (activity != null && !activity.isFinishing()) {
                            activity.onLaunchDispatchFinished(request);
                        }
                    });
                }
            });
        } catch (java.util.concurrent.RejectedExecutionException rejected) {
            synchronized (REQUEST_LOCK) {
                dispatchScheduled = false;
                request.state = REQUEST_FAILED;
                REQUESTS.remove(request.requestId);
                if (request.requestId.equals(activeRequestId)) {
                    activeRequestId = null;
                    awaitingTargetReturn = false;
                }
            }
            Slog.e(TAG, "VEYRAVAULT_LAUNCH_DISPATCH_REJECTED requestId=" + request.requestId,
                    rejected);
            advanceLauncherState();
        }
    }

    private void onLaunchDispatchFinished(LaunchRequest request) {
        synchronized (REQUEST_LOCK) {
            if (request.state == REQUEST_FAILED && !request.pausedAfterDispatch
                    && REQUESTS.get(request.requestId) == request) {
                REQUESTS.remove(request.requestId);
                if (request.requestId.equals(activeRequestId)) {
                    activeRequestId = null;
                    awaitingTargetReturn = false;
                }
            }
        }
        advanceLauncherState();
    }

    private void advanceLauncherState() {
        if (suppressNextResumeFinish) {
            suppressNextResumeFinish = false;
            dispatchNextIfReady();
            return;
        }
        boolean finishAfterReturn = false;
        synchronized (REQUEST_LOCK) {
            if (awaitingTargetReturn && !dispatchScheduled && activeRequestId != null) {
                LaunchRequest active = REQUESTS.get(activeRequestId);
                if (active != null && active.pausedAfterDispatch
                        && (active.state == REQUEST_DISPATCHED
                            || active.state == REQUEST_FAILED
                            || active.state == REQUEST_DISPATCHING)) {
                    active.state = REQUEST_COMPLETED;
                    REQUESTS.remove(active.requestId);
                    activeRequestId = null;
                    awaitingTargetReturn = false;
                }
            }
            if (awaitingTargetReturn) return;
            finishAfterReturn = REQUESTS.isEmpty();
        }
        if (finishAfterReturn) {
            finish();
        } else {
            dispatchNextIfReady();
        }
    }'''

ON_PAUSE_REPLACEMENT = r'''protected void onPause() {
        super.onPause();
        CURRENT_ACTIVITY = new java.lang.ref.WeakReference<>(null);
        synchronized (REQUEST_LOCK) {
            if (awaitingTargetReturn && activeRequestId != null) {
                LaunchRequest active = REQUESTS.get(activeRequestId);
                if (active != null && (active.state == REQUEST_DISPATCHING
                        || active.state == REQUEST_DISPATCHED)) {
                    active.pausedAfterDispatch = true;
                }
            }
        }
    }'''

ON_RESUME_REPLACEMENT = r'''protected void onResume() {
        super.onResume();
        CURRENT_ACTIVITY = new java.lang.ref.WeakReference<>(this);
        advanceLauncherState();
    }'''

PATCHED_REQUIRED = (
    MARKER,
    "private static final String KEY_REQUEST_ID = \"launch_request_id\";",
    "CONSUMED_REQUEST_IDS",
    "newSingleThreadExecutor",
    "private boolean consumeLaunchEnvelope(",
    "private void dispatchNextIfReady()",
    "VEYRAVAULT_LAUNCH_REQUEST_DUPLICATE",
    "VEYRAVAULT_LAUNCH_DISPATCH_BEGIN",
    "VEYRAVAULT_LAUNCH_DISPATCHED",
    "VEYRAVAULT_LAUNCH_DISPATCH_FAILED",
    "void onNewIntent(Intent intent)",
    "setIntent(intent);",
    "suppressNextResumeFinish = accepted && pending != null",
    "suppressNextResumeFinish = pending != null",
    "pausedAfterDispatch",
    "private void advanceLauncherState()",
    "CURRENT_ACTIVITY",
    "pending.state == REQUEST_QUEUED",
    "pending.state == REQUEST_DISPATCHING",
)


def _method_bounds(source: str, signature: str) -> tuple[int, int]:
    if source.count(signature) != 1:
        raise RuntimeError("Pinned LauncherActivity method is missing or ambiguous: " + signature)
    start = source.index(signature)
    opening = source.find("{", start + len(signature))
    if opening < 0:
        raise RuntimeError("Pinned LauncherActivity method body is missing: " + signature)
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
        raise RuntimeError("Pinned LauncherActivity method braces are unbalanced: " + signature)
    return start, closing + 1


def _method_sha256(source: str, signature: str) -> str:
    start, end = _method_bounds(source, signature)
    return hashlib.sha256(source[start:end].encode("utf-8")).hexdigest()


def validate_patched_source(source: str) -> None:
    if source.count(MARKER) != 1:
        raise RuntimeError("LauncherActivity re-entry marker is missing or duplicated")
    for token in PATCHED_REQUIRED:
        if token not in source:
            raise RuntimeError("Partially applied LauncherActivity re-entry patch: " + token)
    if "Thread.sleep(100)" in source or "isRunning" in source or "launchAppAsync(" in source:
        raise RuntimeError("Legacy race-prone LauncherActivity dispatch/lifecycle remains")
    if source.count("protected void onNewIntent(Intent intent)") != 1:
        raise RuntimeError("LauncherActivity onNewIntent override is missing or ambiguous")
    on_new_intent = source[source.index("protected void onNewIntent(Intent intent)"):]
    if on_new_intent.index("setIntent(intent);") > on_new_intent.index("consumeLaunchEnvelope(intent"):
        raise RuntimeError("LauncherActivity must set the new Intent before consuming it")


def _replace_method(source: str, signature: str, replacement: str) -> str:
    start, end = _method_bounds(source, signature)
    return source[:start] + replacement + source[end:]


def apply(workspace: str) -> None:
    path = Path(workspace) / RELATIVE
    if not path.is_file():
        raise RuntimeError("Pinned Engine LauncherActivity is missing: " + RELATIVE)
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        validate_patched_source(source)
        return
    if any(token in source for token in (
        "KEY_REQUEST_ID", "CONSUMED_REQUEST_IDS", "VEYRAVAULT_LAUNCH_ENVELOPE_CREATED",
        "protected void onNewIntent(Intent intent)",
    )):
        raise RuntimeError("Partial LauncherActivity re-entry patch detected; refusing to continue")

    encoded = source.encode("utf-8")
    git_blob_sha = hashlib.sha1(
        b"blob " + str(len(encoded)).encode("ascii") + b"\0" + encoded
    ).hexdigest()
    if git_blob_sha != EXPECTED_PINNED_BLOB_SHA:
        raise RuntimeError("Pinned LauncherActivity source drift detected; refusing patch")

    for signature, expected_hash in EXPECTED_METHOD_SHA256.items():
        if _method_sha256(source, signature) != expected_hash:
            raise RuntimeError("Pinned LauncherActivity method drift detected: " + signature)
    if source.count(FIELD_ANCHOR) != 1:
        raise RuntimeError("Pinned LauncherActivity lifecycle field anchor is missing or ambiguous")

    updated = source.replace(FIELD_ANCHOR, FIELD_REPLACEMENT, 1)
    updated = _replace_method(updated, "public static void launch(Intent intent, int userId)",
                              LAUNCH_REPLACEMENT)
    updated = _replace_method(updated,
                              "protected void onCreate(@Nullable Bundle savedInstanceState)",
                              ON_CREATE_REPLACEMENT)
    updated = _replace_method(updated,
                              "private void launchAppAsync(final Intent launchIntent, final int userId)",
                              DISPATCH_HELPERS)
    updated = _replace_method(updated, "protected void onPause()", ON_PAUSE_REPLACEMENT)
    updated = _replace_method(updated, "protected void onResume()", ON_RESUME_REPLACEMENT)

    validate_patched_source(updated)
    path.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace")
    args = parser.parse_args()
    apply(args.workspace)
    print("LauncherActivity re-entry patch: PASS")