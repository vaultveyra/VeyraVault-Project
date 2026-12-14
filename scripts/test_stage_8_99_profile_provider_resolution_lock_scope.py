from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "app/src/main/java/com/veyravault/space"
PROVIDER = (JAVA / "core/ProfileRuntimeProvider.java").read_text(encoding="utf-8")
CLIENT = (JAVA / "core/ProfileRuntimeClient.java").read_text(encoding="utf-8")
LIFECYCLE = (JAVA / "core/CloneProfileLifecycleCallback.java").read_text(encoding="utf-8")
MANIFEST = (ROOT / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
INSTRUMENTATION = (
    ROOT / "app/src/androidTest/java/com/veyravault/space/core/"
    "ProfileRuntimeProviderCleanupInstrumentationTest.java"
).read_text(encoding="utf-8")


def matching_brace(source: str, opening: int) -> int:
    assert source[opening] == "{"
    depth = 0
    state = "code"
    escaped = False
    i = opening
    while i < len(source):
        char = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if state == "line_comment":
            if char == "\n":
                state = "code"
        elif state == "block_comment":
            if char == "*" and nxt == "/":
                state = "code"
                i += 1
        elif state == "string":
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                state = "code"
        elif state == "char":
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == "'":
                state = "code"
        else:
            if char == "/" and nxt == "/":
                state = "line_comment"
                i += 1
            elif char == "/" and nxt == "*":
                state = "block_comment"
                i += 1
            elif char == '"':
                state = "string"
            elif char == "'":
                state = "char"
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    raise AssertionError("Unbalanced Java braces")


def body_after(source: str, signature: str) -> str:
    start = source.find(signature)
    assert start >= 0, f"Missing Java method: {signature}"
    opening = source.find("{", start)
    assert opening >= 0
    closing = matching_brace(source, opening)
    return source[opening + 1:closing]


def synchronized_blocks(source: str, token: str):
    cursor = 0
    blocks = []
    while True:
        start = source.find(token, cursor)
        if start < 0:
            return blocks
        opening = source.find("{", start)
        closing = matching_brace(source, opening)
        blocks.append(source[opening + 1:closing])
        cursor = closing + 1


call = body_after(PROVIDER, "public Bundle call(")
resolve_blocks = synchronized_blocks(call, "synchronized (CloneStore.class)")
required_resolution_tokens = (
    "CloneStore.requireActiveCloneForProfileWrite(context, packageName, userId)",
    "ProfileStore.readCloneOverrideStrict(context, packageName, userId)",
    "ProfileStore.readGlobalStrict(context)",
    "ProfileDocumentStore.readCloneStrict(context, packageName, userId)",
    "ProfileDocumentStore.readGlobalStrict(context)",
    "ProfileLegacyEnvironmentBridge.mergeClone(",
    "ProfileLegacyEnvironmentBridge.mergeGlobal(",
    "ProfileDocumentResolver.resolveAll(mergedClone, mergedGlobal)",
    'response.putBundle("fields", fields)',
    'response.putBundle("clone", encode(clone))',
    'response.putBundle("global", encode(global))',
)
full_resolution_lock = [
    block for block in resolve_blocks
    if all(token in block for token in required_resolution_tokens)
]
assert len(full_resolution_lock) == 1, (
    "The exact active-Clone guard, all strict reads/merges, resolver and both response "
    "formats must be enclosed by one CloneStore monitor"
)
locked = full_resolution_lock[0]
assert locked.index(required_resolution_tokens[0]) < locked.index(required_resolution_tokens[1])
assert locked.index(required_resolution_tokens[1]) < locked.index(required_resolution_tokens[3])
assert locked.index("ProfileDocumentResolver.resolveAll") < locked.index('response.putBundle("fields", fields)')

# The direct Engine hook resolver independently preserves its full-read lock.
direct_resolver = body_after(
    PROVIDER,
    "static ProfileResolver.ResolvedProfile resolveMergedProfile(",
)
direct_blocks = synchronized_blocks(direct_resolver, "synchronized (CloneStore.class)")
assert any(
    all(token in block for token in (
        "CloneStore.requireActiveCloneForProfileWrite(context, packageName, userId)",
        "ProfileStore.readCloneOverrideStrict(context, packageName, userId)",
        "ProfileDocumentStore.readCloneStrict(context, packageName, userId)",
        "ProfileResolver.resolveDocuments(mergedClone, mergedGlobal)",
    ))
    for block in direct_blocks
), "Direct Engine hook resolution must remain entirely under the exact identity monitor"

# Provider authorization remains exact for caller UID, PID, package, user and status process.
assert "Binder.getCallingUid() != Process.myUid()" in call
assert "authorizationFailureCode(context, packageName, userId, null)" in call
assert "authorizationFailureCode(" in call
assert "Binder.getCallingPid() != Process.myPid()\n                    && !isRegisteredClone(context, packageName, userId)" in call
auth = body_after(PROVIDER, "private static String authorizationFailureCode(")
for token in (
    "Binder.getCallingPid()",
    "METHOD_VALIDATE_BLACKBOX_WORKER",
    'request.putInt("workerPid", callingPid)',
    'request.putString("packageName", packageName)',
    'request.putInt("userId", userId)',
    'context.getPackageName() + ".blackbox.SystemCallProvider"',
    "context.getContentResolver().call(",
    'response.getInt("processId", -1) != callingPid',
    "WORKER_VALIDATION_NO_RESPONSE",
    "WORKER_VALIDATION_PID_MISMATCH",
    "WORKER_VALIDATION_SECURITY_EXCEPTION",
):
    assert token in auth, token
assert "safeAuthorizationCode(remote)" in PROVIDER
assert "Class.forName(" not in auth
assert "findProcessByPid" not in auth
identity = body_after(PROVIDER, "static boolean matchesCloneIdentity(")
assert "requestedPackage.equals(callerPackage)" in identity
assert "requestedUserId != callerUserId" in identity
assert "expectedProcessName.equals(callerProcessName)" in identity

# ProfileRuntimeClient must fail closed on provider/field/schema errors and never use a host fallback.
resolve_client = body_after(CLIENT, "public static ResolvedDocument resolveDocument(")
for token in (
    "getContentResolver().call(", "response == null || !response.getBoolean(\"ok\", false)",
    "PROFILE_PROVIDER_FAILURE:", "MISSING_FIELDS", "MISSING_FIELD:",
    "INVALID_VALUE:", "FIELD_COUNT_MISMATCH",
):
    assert token in resolve_client, token

# Runtime status writes remain identity-bound and revalidate the exact active Clone under lock.
status_block = next(
    block for block in resolve_blocks
    if "ProfileRuntimeStatusStore.record(" in block
)
assert "CloneStore.requireActiveCloneForProfileWrite(context, packageName, userId)" in status_block
assert "authorizationFailureCode(context, packageName, userId, expectedProcessName)" in call

# Worker lifecycle establishes safe defaults through the fail-closed wrapper before Provider resolution.
lifecycle = body_after(LIFECYCLE, "public void beforeCreateApplication(")
assert lifecycle.index(
    'applySafeDefaultsOrFail(packageContext, packageName, userId, "before_profile_resolution")'
) < lifecycle.index("ProfileRuntimeClient.resolveDocument(appContext, packageName, userId)")
safe_defaults = body_after(LIFECYCLE, "private void applySafeDefaultsOrFail(")
assert "ProfileRuntimeApplier.applySafeDefaults(packageContext)" in safe_defaults
assert "CloneRuntimeTrace.recordFailure" in safe_defaults
assert "CloneRuntimeTrace.Event.PROFILE_DEFAULTS_APPLY_FAILED" in safe_defaults
assert "VEYRAVAULT_PROFILE_SAFE_DEFAULTS_FAILED" in safe_defaults
assert 'applySafeDefaultsOrFail(packageContext, packageName, userId, "profile_fallback")' in lifecycle
assert "ProfileRuntimeClient.resolveDocument(appContext, packageName, userId)" in lifecycle

# Provider is internal/non-exported; no separate process may host the authoritative writer.
provider_marker = 'android:name="com.veyravault.space.core.ProfileRuntimeProvider"'
assert provider_marker in MANIFEST
provider_entry = MANIFEST[MANIFEST.index(provider_marker):]
provider_entry = provider_entry[:provider_entry.index("/>")]
assert 'android:exported="false"' in provider_entry
assert "android:process=" not in provider_entry

# Synthetic instrumentation verifies exact target denial, both sibling forms, and restores prefs.
for token in (
    "TestCloneStoreFixtures.seedClones(",
    "CloneStore.requestCloneCleanup(context, target.packageName, target.userId)",
    "PROFILE_PROVIDER_FAILURE:CLONE_CLEANUP_IN_PROGRESS",
    "assertResolved(samePackageOtherUser)",
    "assertResolved(otherPackageSameUser)",
    "restorePreferences(cloneStore, cloneStoreBefore)",
    "restorePreferences(documents, documentsBefore)",
    "restorePreferences(legacyProfiles, legacyBefore)",
):
    assert token in INSTRUMENTATION, token

print("Stage 8.99 Profile Provider resolution lock-scope contract: PASS (source contract only)")
