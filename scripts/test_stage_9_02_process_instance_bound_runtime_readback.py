from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "app/src/main/java/com/veyravault/space"
PROVIDER = (JAVA / "core/ProfileRuntimeProvider.java").read_text(encoding="utf-8")
CLIENT = (JAVA / "core/ProfileRuntimeClient.java").read_text(encoding="utf-8")
STATUS_STORE = (JAVA / "core/ProfileRuntimeStatusStore.java").read_text(encoding="utf-8")
REGISTRY = (JAVA / "core/ProfileRuntimeBindingRegistry.java").read_text(encoding="utf-8")
LIFECYCLE = (JAVA / "core/CloneProfileLifecycleCallback.java").read_text(encoding="utf-8")
EDITOR = (ROOT / "app/src/main/java/com/veyravault/space/ui/ProfileDocumentEditorActivity.java").read_text(
    encoding="utf-8"
)
STATUS_TESTS = (
    ROOT / "app/src/androidTest/java/com/veyravault/space/core/"
    "ProfileRuntimeStatusStoreInstrumentationTest.java"
).read_text(encoding="utf-8")
BINDING_TESTS = (
    ROOT / "app/src/androidTest/java/com/veyravault/space/core/"
    "ProfileRuntimeBindingRegistryInstrumentationTest.java"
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


# Binding registry keeps every authenticated PID binding, plus one latest status authority per Clone.
assert "Map<Integer, Binding> ACTIVE_BY_PID" in REGISTRY
assert "Map<String, PidBinding> LATEST_BY_CLONE" in REGISTRY
assert "matchesLatestForClone(" in REGISTRY
begin_registry = body_after(REGISTRY, "public static synchronized boolean begin(")
for token in (
    "processId <= 0",
    "isValidBindingToken(bindingToken)",
    "ACTIVE_BY_PID.put(processId",
):
    assert token in begin_registry, token
match_registry = body_after(REGISTRY, "public static synchronized boolean matches(")
for token in (
    "ACTIVE_BY_PID.get(processId)",
    "binding.matches(packageName, userId, processName, bindingToken)",
):
    assert token in match_registry, token
assert "parsed.toString().equals(bindingToken)" in REGISTRY

# Provider begin-binding request requires real Binder/Engine authentication and exact Clone state.
assert 'METHOD_BEGIN_CLONE_PROFILE_BINDING = "beginCloneProfileRuntimeBinding"' in PROVIDER
call = body_after(PROVIDER, "public Bundle call(")
begin_branch = body_after(call, "if (beginBindingRequest)")
for token in (
    "Binder.getCallingPid()",
    "ProfileRuntimeBindingRegistry.isValidBindingToken(bindingToken)",
    "authorizationFailureCode(",
    "userId, expectedProcessName)",
    "isRegisteredClone(context, packageName, userId)",
    "synchronized (CloneStore.class)",
    "CloneStore.requireActiveCloneForProfileWrite(context, packageName, userId)",
    "ProfileRuntimeBindingRegistry.begin(callingPid, packageName, userId,",
    'response.putInt("processId", callingPid)',
):
    assert token in begin_branch, token
assert "extras.getInt(\"processId\"" not in begin_branch
assert "extras.getInt(\"pid\"" not in begin_branch

# Status write reauthenticates, checks current per-PID token under the cleanup monitor, then persists it.
status_branch = body_after(call, "if (statusRequest)")
for token in (
    "Binder.getCallingPid()",
    "authorizationFailureCode(",
    "userId, expectedProcessName)",
    "ProfileRuntimeBindingRegistry.isValidBindingToken(bindingToken)",
    "synchronized (CloneStore.class)",
    "CloneStore.requireActiveCloneForProfileWrite(context, packageName, userId)",
    "ProfileRuntimeBindingRegistry.matchesLatestForClone(callingPid, packageName, userId,",
    "ProfileRuntimeStatusStore.record(context, packageName, userId,",
    "expectedProcessName, callingPid, bindingToken, statuses",
    'response.putInt("processId", callingPid)',
):
    assert token in status_branch, token
assert status_branch.index("ProfileRuntimeBindingRegistry.matchesLatestForClone(") < status_branch.index(
    "ProfileRuntimeStatusStore.record("
)

# The app Provider sends Binder's actual caller PID to the authoritative :black
# process; the default app process must not reflect a process-local singleton map.
auth = body_after(PROVIDER, "private static String authorizationFailureCode(")
for token in (
    "Binder.getCallingPid()",
    "METHOD_VALIDATE_BLACKBOX_WORKER",
    'request.putInt("workerPid", callingPid)',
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

# Client sends exact token and verifies that the response PID equals its own actual PID.
begin_client = body_after(CLIENT, "public static boolean beginRuntimeBinding(")
for token in (
    'request.putString("processBindingToken", processBindingToken)',
    "METHOD_BEGIN_CLONE_PROFILE_BINDING",
    "Process.myPid()",
    'if (response.getInt("processId", -1) != Process.myPid())',
    'lastRuntimeBindingFailureCode = "PID_MISMATCH"',
    'lastRuntimeBindingFailureCode = "NONE"',
):
    assert token in begin_client, token
assert 'lastRuntimeBindingFailureCode = "NO_RESPONSE"' in begin_client
assert 'lastRuntimeBindingFailureCode = "IPC_SECURITY_EXCEPTION"' in begin_client
assert "safeBindingFailureCode(" in begin_client
assert 'response.getString("error", "PROVIDER_REJECTED")' in begin_client
record_client = body_after(CLIENT, "public static boolean recordRuntimeVerification(")
for token in (
    'request.putString("processBindingToken", processBindingToken)',
    "METHOD_RECORD_CLONE_PROFILE_STATUS",
    'response.getInt("processId", -1) == Process.myPid()',
):
    assert token in record_client, token

# Worker lifecycle: safe defaults -> fresh binding UUID -> Provider registration -> resolve -> apply -> record.
lifecycle = body_after(LIFECYCLE, "public void beforeCreateApplication(")
order = (
    'applySafeDefaultsOrFail(packageContext, packageName, userId, "before_profile_resolution")',
    "UUID.randomUUID().toString()",
    "ProfileRuntimeClient.beginRuntimeBinding(",
    "ProfileRuntimeClient.resolveDocument(appContext, packageName, userId)",
    "ProfileRuntimeApplier.applyAndVerify(packageContext, packageName, resolved)",
    "ProfileRuntimeClient.recordRuntimeVerification(",
)
positions = [lifecycle.index(token) for token in order]
assert positions == sorted(positions)
assert "PROFILE_PROCESS_BINDING_REJECTED" in lifecycle
safe_defaults_helper = body_after(LIFECYCLE, "private void applySafeDefaultsOrFail(")
assert "ProfileRuntimeApplier.applySafeDefaults(packageContext)" in safe_defaults_helper
assert "CloneRuntimeTrace.recordFailure" in safe_defaults_helper
assert "CloneRuntimeTrace.Event.PROFILE_DEFAULTS_APPLY_FAILED" in safe_defaults_helper
assert "VEYRAVAULT_PROFILE_SAFE_DEFAULTS_FAILED" in safe_defaults_helper
catch_block = lifecycle[lifecycle.index("catch (Exception error)"):]
assert 'applySafeDefaultsOrFail(packageContext, packageName, userId, "profile_fallback")' in catch_block

# Persisted status is attributed to the actual Provider-supplied PID and binding token.
record_signature = "public static boolean record("
record_start = STATUS_STORE.index(record_signature)
record_header = STATUS_STORE[record_start:STATUS_STORE.index("{", record_start)]
for token in ("int processId", "String processBindingToken"):
    assert token in record_header, token

record_store = body_after(STATUS_STORE, record_signature)
for token in (
    "processId <= 0",
    "ProfileRuntimeBindingRegistry.isValidBindingToken(processBindingToken)",
    "ProfileRuntimeBindingRegistry.matchesLatestForClone(processId, packageName, userId,",
    'profile.put("processId", processId)',
    'profile.put("processBindingToken", processBindingToken)',
):
    assert token in record_store, token

read_store = body_after(STATUS_STORE, "public static Snapshot read(")
for token in (
    'profile.optInt("processId", -1)',
    'profile.optString("processBindingToken", null)',
    "if (processId <= 0 || !ProfileRuntimeBindingRegistry.isValidBindingToken(processBindingToken))",
    "ProfileRuntimeBindingRegistry.matchesLatestForClone(processId, packageName, userId,",
    "Collections.<String, ProfileFieldRegistry.ApplyStatus>emptyMap()",
):
    assert token in read_store, token

# Old status entries lacking attribution are retained as historical but cannot surface APPLIED.
assert "legacyNameOnlyStatusIsNotCurrentWithoutProcessBindingAttribution" in STATUS_TESTS
assert "newApplicationBindingInvalidatesPriorReadbackUntilFreshVerification" in STATUS_TESTS
assert "afterProviderRegistryLoss" in STATUS_TESTS
assert "ProfileRuntimeBindingRegistry.clearForTest()" in STATUS_TESTS
assert "assertFalse(snapshot.current)" in STATUS_TESTS
assert "assertTrue(snapshot.statuses.isEmpty())" in STATUS_TESTS
assert "assertEquals(-1, snapshot.processId)" in STATUS_TESTS
assert "assertEquals(null, snapshot.processBindingToken)" in STATUS_TESTS

# Tests cover PID reuse, exact identity/token and multiple process PIDs for one Clone.
for token in (
    "reusingWorkerPidForNewBindingInvalidatesPriorTokenAndIdentity",
    "multipleWorkerPidsCanBindSeparateProcessesForTheSameClone",
    "invalidPidIdentityAndNonCanonicalTokensAreRejected",
    "assertFalse(ProfileRuntimeBindingRegistry.matches(",
    "assertTrue(ProfileRuntimeBindingRegistry.matches(",
):
    assert token in BINDING_TESTS, token

# UI exposes PID only as historical attribution; it does not claim process liveness.
assert "Host Worker PID:" in EDITOR
assert "شناسه پردازه میزبان:" in EDITOR
assert "Binding ID:" in EDITOR
assert "شناسه اتصال:" in EDITOR
assert "processBindingToken.substring(0, 8)" in EDITOR
assert "Current process liveness is not proven" in EDITOR
assert "زنده‌بودن فعلی پردازه ثابت نیست" in EDITOR

# Keep earlier stages wired and add Stage 9.02 after 9.01.
assert "python3 scripts/test_stage_9_00_concurrent_clone_profile_resolution.py" in WORKFLOW
assert "python3 scripts/test_stage_9_01_runtime_refresh_truthfulness.py" in WORKFLOW
assert "python3 scripts/test_stage_9_02_process_instance_bound_runtime_readback.py" in WORKFLOW
assert WORKFLOW.index("test_stage_9_01_runtime_refresh_truthfulness.py") < WORKFLOW.index(
    "test_stage_9_02_process_instance_bound_runtime_readback.py"
)

print("Stage 9.02 process-instance-bound Runtime readback contract: PASS (source contract only)")
