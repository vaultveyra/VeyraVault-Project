from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "app/src/main/java/com/veyravault/space/core"
REGISTRY = (JAVA / "ProfileRuntimeBindingRegistry.java").read_text(encoding="utf-8")
PROVIDER = (JAVA / "ProfileRuntimeProvider.java").read_text(encoding="utf-8")
STATUS_STORE = (JAVA / "ProfileRuntimeStatusStore.java").read_text(encoding="utf-8")
REGISTRY_TESTS = (
    ROOT / "app/src/androidTest/java/com/veyravault/space/core/"
    "ProfileRuntimeBindingRegistryInstrumentationTest.java"
).read_text(encoding="utf-8")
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


# Preserve all PID bindings while maintaining a separate latest-authority pointer per Clone.
assert "Map<Integer, Binding> ACTIVE_BY_PID" in REGISTRY
assert "Map<String, PidBinding> LATEST_BY_CLONE" in REGISTRY
begin = body_after(REGISTRY, "public static synchronized boolean begin(")
for token in (
    "Binding previous = ACTIVE_BY_PID.get(processId)",
    "LATEST_BY_CLONE.get(previousCloneKey)",
    "previousLatest.processId == processId",
    "previousLatest.binding == previous",
    "LATEST_BY_CLONE.remove(previousCloneKey)",
    "ACTIVE_BY_PID.put(processId, binding)",
    "LATEST_BY_CLONE.put(cloneKey(packageName, userId), new PidBinding(processId, binding))",
):
    assert token in begin, token

matches = body_after(REGISTRY, "public static synchronized boolean matches(")
assert "ACTIVE_BY_PID.get(processId)" in matches
assert "binding.matches(packageName, userId, processName, bindingToken)" in matches

latest = body_after(REGISTRY, "public static synchronized boolean matchesLatestForClone(")
for token in (
    "matches(processId, packageName, userId, processName, bindingToken)",
    'LATEST_BY_CLONE.get(cloneKey(packageName, userId))',
    "latest.processId == processId",
    "latest.binding == active",
    "latest.binding.matches(packageName, userId, processName, bindingToken)",
):
    assert token in latest, token

# Provider checks latest per-Clone authority under the same cleanup lock before status persistence.
call = body_after(PROVIDER, "public Bundle call(")
status_branch = body_after(call, "if (statusRequest)")
blocks = synchronized_blocks(status_branch, "synchronized (CloneStore.class)")
assert any(
    "CloneStore.requireActiveCloneForProfileWrite(context, packageName, userId)" in block
    and "ProfileRuntimeBindingRegistry.matchesLatestForClone(callingPid, packageName, userId," in block
    and "ProfileRuntimeStatusStore.record(context, packageName, userId," in block
    and block.index("ProfileRuntimeBindingRegistry.matchesLatestForClone(")
        < block.index("ProfileRuntimeStatusStore.record(")
    for block in blocks
)

# Both direct Store writes and UI reads use the same CloneStore-first lock order.
for name, signature in (
    ("record", "public static boolean record("),
    ("remove", "public static boolean remove("),
    ("read", "public static Snapshot read("),
):
    assert "public static synchronized" not in STATUS_STORE[
        STATUS_STORE.find(signature):STATUS_STORE.find(signature) + 60
    ], f"{name} must not acquire StatusStore.class before CloneStore.class"
    method = body_after(STATUS_STORE, signature)
    assert "synchronized (CloneStore.class)" in method, name

record = body_after(STATUS_STORE, "public static boolean record(")
assert "ProfileRuntimeBindingRegistry.matchesLatestForClone(processId, packageName, userId," in record

read = body_after(STATUS_STORE, "public static Snapshot read(")
assert "ProfileRuntimeBindingRegistry.matchesLatestForClone(processId, packageName, userId," in read
assert "new Snapshot(true, false, revision, updatedAt, processName, processId," in read
assert "Collections.<String, ProfileFieldRegistry.ApplyStatus>emptyMap()" in read

# Existing multi-PID registry test preserves both bindings but only latest has status authority.
multi = body_after(
    REGISTRY_TESTS,
    "public void multipleWorkerPidsCanBindSeparateProcessesForTheSameClone()",
)
for token in (
    "ProfileRuntimeBindingRegistry.matches(",
    "ProfileRuntimeBindingRegistry.matchesLatestForClone(",
    "assertFalse(ProfileRuntimeBindingRegistry.matchesLatestForClone(",
    "assertTrue(ProfileRuntimeBindingRegistry.matchesLatestForClone(",
    "Rebinding the latest PID to another Clone removes only its old latest pointer",
):
    assert token in multi, token

# Registering a sibling Clone must not alter another Clone's current status authority.
sibling = body_after(
    REGISTRY_TESTS,
    "public void bindingSiblingCloneDoesNotChangeOtherClonesLatestAuthority()",
)
assert "matchesLatestForClone(" in sibling
assert sibling.count("assertTrue(ProfileRuntimeBindingRegistry.matchesLatestForClone(") == 2

# Status instrumentation must seed exact synthetic Clone rows and restore the whole registry map.
assert STATUS_TESTS.count("SharedPreferences clones =") == 5
assert STATUS_TESTS.count("Map<String, ?> clonesBefore") == 5
assert STATUS_TESTS.count("TestCloneStoreFixtures.seedClone(") == 4
assert STATUS_TESTS.count("TestCloneStoreFixtures.seedClones(") == 1
assert STATUS_TESTS.count("restorePreferences(clones, clonesBefore)") == 5

# Delayed older status is rejected even though old PID is still independently active.
concurrent = body_after(
    STATUS_TESTS,
    "public void olderWorkerCannotOverwriteLatestSameCloneReadback()",
)
for token in (
    "olderPid", "newerPid", "ProfileRuntimeBindingRegistry.begin(",
    "assertTrue(ProfileRuntimeBindingRegistry.matches(",
    "assertFalse(ProfileRuntimeBindingRegistry.matchesLatestForClone(",
    "assertTrue(ProfileRuntimeBindingRegistry.matchesLatestForClone(",
    "assertFalse(ProfileRuntimeStatusStore.record(context, packageName, userId,",
    "assertTrue(ProfileRuntimeStatusStore.record(context, packageName, userId,",
    "assertEquals(newerPid, latest.processId)",
    "assertEquals(newerToken, latest.processBindingToken)",
    "assertFalse(superseded.current)",
    "assertTrue(superseded.statuses.isEmpty())",
):
    assert token in concurrent, token

# No Worker termination or process-kill side effect is introduced.
assert "Engine.stopClone(" not in PROVIDER
assert "killApplication(" not in PROVIDER
assert "stopPackage(" not in PROVIDER

# Stage 9.03 contract follows 9.02 in CI while retaining all previous stage checks.
assert "python3 scripts/test_stage_9_02_process_instance_bound_runtime_readback.py" in WORKFLOW
assert "python3 scripts/test_stage_9_03_latest_clone_binding_status.py" in WORKFLOW
assert WORKFLOW.index("test_stage_9_02_process_instance_bound_runtime_readback.py") < WORKFLOW.index(
    "test_stage_9_03_latest_clone_binding_status.py"
)

print("Stage 9.03 latest per-Clone Worker status contract: PASS (source contract only)")
