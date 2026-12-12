from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "app/src/main/java/com/veyravault/space"
PROVIDER = (JAVA / "core/ProfileRuntimeProvider.java").read_text(encoding="utf-8")
CLIENT = (JAVA / "core/ProfileRuntimeClient.java").read_text(encoding="utf-8")
LIFECYCLE = (JAVA / "core/CloneProfileLifecycleCallback.java").read_text(encoding="utf-8")
PROCESS = (JAVA / "core/ProcessUtils.java").read_text(encoding="utf-8")
APPLIER_TESTS = (
    ROOT / "app/src/androidTest/java/com/veyravault/space/core/"
    "ProfileRuntimeApplierInstrumentationTest.java"
).read_text(encoding="utf-8")
STATUS_TESTS = (
    ROOT / "app/src/androidTest/java/com/veyravault/space/core/"
    "ProfileRuntimeStatusStoreInstrumentationTest.java"
).read_text(encoding="utf-8")
INSTRUMENTATION = (
    ROOT / "app/src/androidTest/java/com/veyravault/space/core/"
    "ProfileRuntimeConcurrentCloneResolutionInstrumentationTest.java"
).read_text(encoding="utf-8")
MANIFEST = (ROOT / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")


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


# Stage 8.99's full snapshot monitor must remain intact for concurrent Provider callers.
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
)
assert sum(all(token in block for token in required_resolution_tokens)
           for block in resolve_blocks) == 1, (
    "Exact Clone guard, strict reads, bridge merges, resolver and response must share one monitor"
)
locked = next(block for block in resolve_blocks
              if all(token in block for token in required_resolution_tokens))
assert locked.index(required_resolution_tokens[0]) < locked.index(required_resolution_tokens[1])
assert locked.index(required_resolution_tokens[1]) < locked.index(required_resolution_tokens[3])
assert locked.index("ProfileDocumentResolver.resolveAll") < locked.index('response.putBundle("fields", fields)')

# Provider direct resolver continues to be exact-identity guarded for Engine hook callers.
direct = body_after(PROVIDER, "static ProfileResolver.ResolvedProfile resolveMergedProfile(")
direct_blocks = synchronized_blocks(direct, "synchronized (CloneStore.class)")
assert any(all(token in block for token in (
    "CloneStore.requireActiveCloneForProfileWrite(context, packageName, userId)",
    "ProfileStore.readCloneOverrideStrict(context, packageName, userId)",
    "ProfileDocumentStore.readCloneStrict(context, packageName, userId)",
    "ProfileResolver.resolveDocuments(mergedClone, mergedGlobal)",
)) for block in direct_blocks)

# Client requests and returned snapshots retain the complete composite identity and fail closed.
client_resolve = body_after(CLIENT, "public static ResolvedDocument resolveDocument(")
for token in (
    'request.putString("packageName", packageName)',
    'request.putInt("userId", userId)',
    "getContentResolver().call(",
    'response == null || !response.getBoolean("ok", false)',
    "PROFILE_PROVIDER_FAILURE:",
    "new ResolvedDocument(packageName, userId,",
):
    assert token in client_resolve, token

# Worker lifecycle applies isolated defaults through the fail-closed wrapper before Provider resolution.
lifecycle = body_after(LIFECYCLE, "public void beforeCreateApplication(")
worker_gate = "if (!ProcessUtils.isBlackBoxWorkerProcess(hostProcessName, appContext.getPackageName()))"
safe_defaults_call = 'applySafeDefaultsOrFail(packageContext, packageName, userId, "before_profile_resolution")'
provider_resolution = "ProfileRuntimeClient.resolveDocument(appContext, packageName, userId)"
assert worker_gate in lifecycle
assert lifecycle.index(worker_gate) < lifecycle.index(safe_defaults_call)
assert lifecycle.index("packageName.equals(packageContext.getPackageName())") < lifecycle.index(provider_resolution)
assert lifecycle.index(safe_defaults_call) < lifecycle.index(provider_resolution)
catch_block = lifecycle[lifecycle.index("catch (Exception error)"):]
assert 'applySafeDefaultsOrFail(packageContext, packageName, userId, "profile_fallback")' in catch_block
assert provider_resolution in lifecycle
safe_defaults_helper = body_after(LIFECYCLE, "private void applySafeDefaultsOrFail(")
assert "ProfileRuntimeApplier.applySafeDefaults(packageContext)" in safe_defaults_helper
assert "CloneRuntimeTrace.Event.PROFILE_DEFAULTS_APPLY_FAILED" in safe_defaults_helper
assert "VEYRAVAULT_PROFILE_SAFE_DEFAULTS_FAILED" in safe_defaults_helper

# Only exact host :p<digits> worker names pass; main/remote/vpn and malformed names reject.
worker_gate = body_after(PROCESS, "public static boolean isBlackBoxWorkerProcess(")
for token in (
    'String slotPrefix = hostPackageName + ":p"',
    "startsWith(slotPrefix)",
    "slot.isEmpty()",
    "value < '0' || value > '9'",
):
    assert token in worker_gate, token

# Existing regression coverage remains: sequential reset and changed-profile invalidation.
assert "nextCloneBindStartsFromSafeDefaultsWithoutHostOrPreviousCloneLeakage" in APPLIER_TESTS
assert "safeFallbackNeverUsesHostLocaleOrTimeZone" in APPLIER_TESTS
assert "cloneReadbacksRemainScopedAndOnlyEffectiveRuntimeChangesInvalidate" in STATUS_TESTS
assert "legacyProfileEditsInvalidateReadbackWithoutTypedRevisionChange" in STATUS_TESTS

# New concurrency instrumentation covers both collision shapes, three distinct profiles,
# synchronized start, exact value/source assertions, and finally restoration of whole maps.
test_method = body_after(
    INSTRUMENTATION,
    "public void concurrentProviderRequestsKeepCompositeCloneProfilesSeparated()",
)
for token in (
    "PACKAGE_ALPHA", "PACKAGE_BETA", "USER_ALPHA_ONE", "USER_ALPHA_TWO", "USER_BETA_ONE",
    "CountDownLatch ready = new CountDownLatch(3)",
    "CountDownLatch start = new CountDownLatch(1)",
    "ready.await(10, TimeUnit.SECONDS)",
    "start.countDown()",
    "executor.submit(",
    'fields("fr-FR", "Europe/Paris")',
    'fields("ja-JP", "Asia/Tokyo")',
    'fields("de-DE", "Europe/Berlin")',
    "restorePreferences(cloneStore, cloneStoreBefore)",
    "restorePreferences(documents, documentsBefore)",
    "restorePreferences(legacyProfiles, legacyBefore)",
    "executor.shutdownNow()",
    "executor.awaitTermination(5, TimeUnit.SECONDS)",
):
    assert token in test_method or token in INSTRUMENTATION, token
assert 'assertEquals(packageName, actual.packageName)' in INSTRUMENTATION
assert 'assertEquals(userId, actual.userId)' in INSTRUMENTATION
assert 'assertEquals(locale, localeField.value)' in INSTRUMENTATION
assert 'assertEquals(timeZone, zoneField.value)' in INSTRUMENTATION
assert 'assertEquals(ProfileDocumentResolver.Source.CLONE, localeField.source)' in INSTRUMENTATION
assert 'assertEquals(ProfileDocumentResolver.Source.CLONE, zoneField.source)' in INSTRUMENTATION

# Provider remains non-exported and in the default host process.
provider_marker = 'android:name="com.veyravault.space.core.ProfileRuntimeProvider"'
assert provider_marker in MANIFEST
provider_entry = MANIFEST[MANIFEST.index(provider_marker):]
provider_entry = provider_entry[:provider_entry.index("/>")]
assert 'android:exported="false"' in provider_entry
assert "android:process=" not in provider_entry

print("Stage 9.00 concurrent Clone profile resolution contract: PASS (source contract only)")
