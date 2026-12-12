from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "app/src/main/java/com/veyravault/space"
EDITOR = (ROOT / "app/src/main/java/com/veyravault/space/ui/ProfileDocumentEditorActivity.java").read_text(
    encoding="utf-8"
)
STATUS_STORE = (JAVA / "core/ProfileRuntimeStatusStore.java").read_text(encoding="utf-8")
LIFECYCLE = (JAVA / "core/CloneProfileLifecycleCallback.java").read_text(encoding="utf-8")
ENGINE = (JAVA / "core/Engine.java").read_text(encoding="utf-8")
MAIN_ACTIVITY = (ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(
    encoding="utf-8"
)
STATUS_TESTS = (
    ROOT / "app/src/androidTest/java/com/veyravault/space/core/"
    "ProfileRuntimeStatusStoreInstrumentationTest.java"
).read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github/workflows/build-and-audit.yml").read_text(encoding="utf-8")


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
    assert start >= 0, f"Missing method: {signature}"
    opening = source.find("{", start)
    assert opening >= 0
    closing = matching_brace(source, opening)
    return source[opening + 1:closing]


# User-facing wording must explain that profile storage is not a live runtime refresh.
limitation = body_after(EDITOR, "private String runtimeRefreshLimitation(")
for phrase in (
    "ذخیره پروفایل",
    "زنده به برنامه‌ای که در حال اجراست منتقل نمی‌کند",
    "پردازه فعلی ممکن است مقادیر قبلی را نگه دارد",
    "بازخوانی تازه در چرخه ایجاد Application مقصد",
    "درخواست Stop موتور نیز پایان واقعی پردازه را ثابت نمی‌کند",
    "Saving a profile does not hot-apply Locale/Time Zone",
    "already-running app",
    "current process may keep the previous values",
    "fresh readback during target Application creation",
    "An Engine Stop request does not prove process termination",
):
    assert phrase in limitation, phrase

field_result = body_after(EDITOR, "private String observedRuntimeResultSummary(")
for token in (
    "STALE / NOT_TESTED",
    "NOT_TESTED",
    "runtimeRefreshLimitation()",
    "UNAVAILABLE; APPLIED is not claimed.",
    "زنده‌بودن فعلی پردازه ثابت نیست",
):
    assert token in field_result, token

summary = body_after(EDITOR, "private TextView runtimeStatusSummary(")
for token in (
    "runtimeStatusUnavailable",
    "runtimeStatus == null || !runtimeStatus.exists",
    "!runtimeStatus.current",
    "runtimeRefreshLimitation()",
    "Last verified readback:",
    "This is historical evidence, not proof that the process is still alive.",
):
    assert token in summary, token

# Successful writes re-read the documents and runtime status; they do not call Engine stop.
mutation = body_after(EDITOR, "private void performMutation(View card, Mutation mutation, boolean reconcileGlobalLocationHooks)")
assert "showLoading();" in mutation
assert "loadDocuments();" in mutation
assert "Engine.stopClone(" not in mutation
assert "Engine.stopClone(" not in EDITOR

# Stored verification is current only when exact effective runtime fingerprint still matches.
record = body_after(STATUS_STORE, "public static boolean record(")
assert "synchronized (CloneStore.class)" in record
for token in (
    "currentRevision != profileRevision",
    "currentRuntimeFingerprint(context, packageName, userId)",
    "ProfileRuntimeFingerprint.matches(profileFingerprint, currentFingerprint)",
):
    assert token in record, token

read = body_after(STATUS_STORE, "public static Snapshot read(")
assert "synchronized (CloneStore.class)" in read
for token in (
    "currentRuntimeFingerprint(context, packageName, userId)",
    "!ProfileRuntimeFingerprint.matches(storedFingerprint, currentFingerprint)",
    "new Snapshot(true, false, revision, updatedAt, processName,",
    "Collections.<String, ProfileFieldRegistry.ApplyStatus>emptyMap()",
):
    assert token in read, token

# The existing regression test already proves Clone/Global changes invalidate stale evidence.
for token in (
    "cloneReadbacksRemainScopedAndOnlyEffectiveRuntimeChangesInvalidate",
    "assertFalse(staleA.current)",
    "assertTrue(staleA.statuses.isEmpty())",
    "staleAfterGlobalRuntimeEditA",
    "staleAfterGlobalRuntimeEditB",
    "assertFalse(ProfileRuntimeStatusStore.record(",
):
    assert token in STATUS_TESTS, token

# A new Application lifecycle is the sole current process-scoped apply/readback path.
lifecycle = body_after(LIFECYCLE, "public void beforeCreateApplication(")
order = (
    'applySafeDefaultsOrFail(packageContext, packageName, userId, "before_profile_resolution")',
    "ProfileRuntimeClient.resolveDocument(appContext, packageName, userId)",
    "ProfileRuntimeApplier.applyAndVerify(packageContext, packageName, resolved)",
    "ProfileRuntimeClient.recordRuntimeVerification(",
)
positions = [lifecycle.index(token) for token in order]
assert positions == sorted(positions)
safe_defaults_helper = body_after(LIFECYCLE, "private void applySafeDefaultsOrFail(")
assert "ProfileRuntimeApplier.applySafeDefaults(packageContext)" in safe_defaults_helper
assert "CloneRuntimeTrace.recordFailure" in safe_defaults_helper
assert "CloneRuntimeTrace.Event.PROFILE_DEFAULTS_APPLY_FAILED" in safe_defaults_helper
catch_block = lifecycle[lifecycle.index("catch (Exception error)"):]
assert 'applySafeDefaultsOrFail(packageContext, packageName, userId, "profile_fallback")' in catch_block

# Engine Stop is explicitly best-effort; do not make a restart guarantee.
stop = body_after(ENGINE, "public static boolean stopClone(")
assert "stopPackage" in stop or "killApplication" in stop
assert "process-termination result" in ENGINE
assert "process termination is not verified" in MAIN_ACTIVITY
assert "Engine.stopClone(" not in EDITOR

# Contract is wired after Stage 9.00 on the same feature branch workflow.
assert "python3 scripts/test_stage_9_00_concurrent_clone_profile_resolution.py" in WORKFLOW
assert "python3 scripts/test_stage_9_01_runtime_refresh_truthfulness.py" in WORKFLOW
assert WORKFLOW.index("test_stage_9_00_concurrent_clone_profile_resolution.py") < WORKFLOW.index(
    "test_stage_9_01_runtime_refresh_truthfulness.py"
)

print("Stage 9.01 Runtime refresh truthfulness contract: PASS (source contract only)")
