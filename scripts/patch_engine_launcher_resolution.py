#!/usr/bin/env python3
"""Patch the pinned Engine to prefer the normal launcher over CATEGORY_INFO."""
from pathlib import Path

RELATIVE = "Bcore/src/main/java/top/niunaijun/blackbox/fake/frameworks/BPackageManager.java"
MARKER = "VEYRAVAULT_LAUNCHER_FIRST_RESOLUTION"


def apply(workspace: str) -> None:
    path = Path(workspace) / RELATIVE
    if not path.is_file():
        raise RuntimeError("Pinned Engine launcher source is missing: " + RELATIVE)
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        required = (
            "intentToResolve.addCategory(Intent.CATEGORY_LAUNCHER);",
            "intentToResolve.addCategory(Intent.CATEGORY_INFO);",
            "Refusing host PackageManager fallback for virtual launch",
            "VEYRAVAULT_LAUNCH_RESOLVE_BEGIN",
            "VEYRAVAULT_LAUNCH_RESOLVE_BLOCKED",
            "VEYRAVAULT_LAUNCH_RESOLVE_SELECTED",
            "packageName.equals(resolvedPackage)",
            "Collections.sort(ris",
            "Integer.compare(right.priority, left.priority)",
            "Integer.compare(right.preferredOrder, left.preferredOrder)",
            "right.isDefault != left.isDefault",
            "Integer.compare(right.match, left.match)",
            "return null;",
        )
        if any(token not in source for token in required):
            raise RuntimeError("Partially applied launcher-first Engine patch")
        return

    signature = "public Intent getLaunchIntentForPackage(String packageName, int userId)"
    if source.count(signature) != 1:
        raise RuntimeError("Pinned Engine launcher method is missing or ambiguous")
    start = source.index(signature)
    opening = source.find("{", start + len(signature))
    if opening < 0:
        raise RuntimeError("Pinned Engine launcher method body is missing")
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
        raise RuntimeError("Pinned Engine launcher method braces are unbalanced")

    old = source[opening:closing + 1]
    expected = """{
        
        if (shouldUseFallbackMode()) {
            Log.w(TAG, "Using fallback launch intent for " + packageName + " due to service failures");
            return createFallbackLaunchIntent(packageName);
        }
        
        Intent intentToResolve = new Intent(Intent.ACTION_MAIN);
        intentToResolve.addCategory(Intent.CATEGORY_INFO);
        intentToResolve.setPackage(packageName);
        List<ResolveInfo> ris = queryIntentActivities(intentToResolve,
                0,
                intentToResolve.resolveTypeIfNeeded(BlackBoxCore.getContext().getContentResolver()),
                userId);

        
        if (ris == null || ris.size() <= 0) {
            
            intentToResolve.removeCategory(Intent.CATEGORY_INFO);
            intentToResolve.addCategory(Intent.CATEGORY_LAUNCHER);
            intentToResolve.setPackage(packageName);
            ris = queryIntentActivities(intentToResolve,
                    0,
                    intentToResolve.resolveTypeIfNeeded(BlackBoxCore.getContext().getContentResolver()),
                    userId);
        }
        if (ris == null || ris.size() <= 0) {
            return null;
        }
        Intent intent = new Intent(intentToResolve);
        intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        intent.setClassName(ris.get(0).activityInfo.packageName,
                ris.get(0).activityInfo.name);
        return intent;
    }"""
    if old != expected:
        raise RuntimeError("Pinned Engine launcher method no longer matches the audited source; refusing patch")

    replacement = """{
        // VEYRAVAULT_LAUNCHER_FIRST_RESOLUTION
        // Normal app entry points must win over optional CATEGORY_INFO activities.
        if (packageName == null || packageName.length() == 0 || userId < 0) {
            Log.w(TAG, "VEYRAVAULT_LAUNCH_RESOLVE_INVALID package or user identity");
            return null;
        }
        Log.i(TAG, "VEYRAVAULT_LAUNCH_RESOLVE_BEGIN package=" + packageName
                + " userId=" + userId);
        if (shouldUseFallbackMode()) {
            // A host PackageManager result is not scoped to this virtual user.
            // Refuse to launch a host-installed app as a substitute for a Clone.
            Log.w(TAG, "Refusing host PackageManager fallback for virtual launch: " + packageName);
            Log.w(TAG, "VEYRAVAULT_LAUNCH_RESOLVE_BLOCKED package=" + packageName
                    + " userId=" + userId + " reason=SERVICE_FALLBACK");
            return null;
        }

        Intent intentToResolve = new Intent(Intent.ACTION_MAIN);
        intentToResolve.addCategory(Intent.CATEGORY_LAUNCHER);
        intentToResolve.setPackage(packageName);
        List<ResolveInfo> ris = queryIntentActivities(intentToResolve,
                0,
                intentToResolve.resolveTypeIfNeeded(BlackBoxCore.getContext().getContentResolver()),
                userId);

        if (ris == null || ris.size() <= 0) {
            Log.i(TAG, "VEYRAVAULT_LAUNCH_RESOLVE_MISS package=" + packageName
                    + " userId=" + userId + " category=LAUNCHER");
            intentToResolve.removeCategory(Intent.CATEGORY_LAUNCHER);
            intentToResolve.addCategory(Intent.CATEGORY_INFO);
            intentToResolve.setPackage(packageName);
            ris = queryIntentActivities(intentToResolve,
                    0,
                    intentToResolve.resolveTypeIfNeeded(BlackBoxCore.getContext().getContentResolver()),
                    userId);
        }
        if (ris == null || ris.size() <= 0) {
            Log.w(TAG, "VEYRAVAULT_LAUNCH_RESOLVE_EMPTY package=" + packageName
                    + " userId=" + userId + " category=INFO");
            return null;
        }

        // Mirror PackageManager's launcher candidate ordering instead of trusting
        // IntentResolver's registration order (which is not guaranteed to be ranked).
        Collections.sort(ris, new java.util.Comparator<ResolveInfo>() {
            @Override
            public int compare(ResolveInfo left, ResolveInfo right) {
                int order = Integer.compare(right.priority, left.priority);
                if (order != 0) return order;
                order = Integer.compare(right.preferredOrder, left.preferredOrder);
                if (order != 0) return order;
                if (left.isDefault != right.isDefault) return left.isDefault ? -1 : 1;
                return Integer.compare(right.match, left.match);
            }
        });
        ResolveInfo resolvedInfo = ris.get(0);
        if (resolvedInfo == null || resolvedInfo.activityInfo == null) {
            Log.w(TAG, "VEYRAVAULT_LAUNCH_RESOLVE_INVALID_COMPONENT package=" + packageName
                    + " userId=" + userId);
            return null;
        }
        String resolvedPackage = resolvedInfo.activityInfo.packageName;
        String resolvedActivity = resolvedInfo.activityInfo.name;
        if (resolvedPackage == null || !packageName.equals(resolvedPackage)
                || resolvedActivity == null || resolvedActivity.length() == 0) {
            Log.w(TAG, "VEYRAVAULT_LAUNCH_RESOLVE_COMPONENT_MISMATCH package=" + packageName
                    + " userId=" + userId);
            return null;
        }

        String resolvedCategory = intentToResolve.hasCategory(Intent.CATEGORY_LAUNCHER)
                ? "LAUNCHER" : "INFO";
        Log.i(TAG, "VEYRAVAULT_LAUNCH_RESOLVE_SELECTED package=" + packageName
                + " userId=" + userId + " category=" + resolvedCategory
                + " component=" + resolvedPackage + "/" + resolvedActivity);
        Intent intent = new Intent(intentToResolve);
        intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        intent.setClassName(resolvedPackage, resolvedActivity);
        return intent;
    }"""
    updated = source[:opening] + replacement + source[closing + 1:]
    if updated.count(MARKER) != 1:
        raise RuntimeError("Launcher-first patch marker verification failed")
    path.write_text(updated, encoding="utf-8", newline="")
