from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "app/src/main/java/com/veyravault/space/core"
REGISTRY = (JAVA / "ProfileRuntimeBindingRegistry.java").read_text(encoding="utf-8")
CLONE_STORE = (JAVA / "CloneStore.java").read_text(encoding="utf-8")
REGISTRY_TESTS = (
    ROOT / "app/src/androidTest/java/com/veyravault/space/core/"
    "ProfileRuntimeBindingRegistryInstrumentationTest.java"
).read_text(encoding="utf-8")
CLEANUP_TESTS = (
    ROOT / "app/src/androidTest/java/com/veyravault/space/core/"
    "ProfileRuntimeBindingCleanupInstrumentationTest.java"
).read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github/workflows/build-and-audit.yml").read_text(encoding="utf-8")
SPEC = (ROOT / "docs/STAGE_9_04_EXACT_CLONE_WORKER_BINDING_RETIREMENT.md").read_text(
    encoding="utf-8"
)
ROADMAP = (
    ROOT / "docs/execution/VEYRAVAULT_BEAUTIFICATION_ROADMAP_2026-12-01.txt"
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
        elif state in ("string", "char"):
            quote = '"' if state == "string" else "'"
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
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
    return source[opening + 1:matching_brace(source, opening)]


# The registry eviction is synchronized, exact on both composite identity fields, and bounded.
retire = body_after(REGISTRY, "static synchronized int retireClone(")
for token in (
    "if (!validIdentity(packageName, userId)) return -1;",
    "ACTIVE_BY_PID.entrySet().iterator()",
    "binding.packageName.equals(packageName)",
    "binding.userId == userId",
    "iterator.remove()",
    'LATEST_BY_CLONE.remove(cloneKey(packageName, userId))',
    "return removed;",
):
    assert token in retire, token
assert "LATEST_BY_CLONE.put(" not in retire, "Retirement must never promote an older PID"

# PID reuse still replaces one PID's prior record with a new binding/token.
begin = body_after(REGISTRY, "public static synchronized boolean begin(")
for token in (
    "ACTIVE_BY_PID.get(processId)",
    "previousLatest.binding == previous",
    "LATEST_BY_CLONE.remove(previousCloneKey)",
    "ACTIVE_BY_PID.put(processId, binding)",
    "LATEST_BY_CLONE.put(cloneKey(packageName, userId), new PidBinding(processId, binding))",
):
    assert token in begin, token

# Durable Clone retirement must commit before process-local bindings are evicted.
finalize = body_after(CLONE_STORE, "static synchronized boolean finalizeCloneCleanup(")
commit = finalize.find("if (!editor.commit()) return false;")
retire_after_commit = finalize.find("ProfileRuntimeBindingRegistry.retireClone(packageName, userId);", commit)
assert commit >= 0 and retire_after_commit > commit
already_retired = finalize.find("boolean alreadyRetired = !found && retired.contains(identity);")
assert already_retired >= 0
assert finalize.find("ProfileRuntimeBindingRegistry.retireClone(packageName, userId);",
                    already_retired) > already_retired
assert finalize.find("return alreadyRetired;", already_retired) > already_retired

# A REGISTRY_RETIRED retry/completion must also idempotently clear the exact in-memory identity.
complete = body_after(CLONE_STORE, "static synchronized boolean completeCloneCleanup(")
assert complete.find("if (current.stage == CleanupStage.COMPLETE)") >= 0
assert complete.count("ProfileRuntimeBindingRegistry.retireClone(packageName, userId);") >= 2
assert complete.find("if (!readRetiredIdentitiesStrict(c).contains(identity)) return false;") < complete.find(
    "ProfileRuntimeBindingRegistry.retireClone(packageName, userId);"
)
assert "ProfileRuntimeBindingRegistry.retireClone(packageName, userId);" in complete

# CloneStore monitor remains outer lock; registry calls are made from synchronized cleanup methods.
assert "static synchronized boolean finalizeCloneCleanup(" in CLONE_STORE
assert "static synchronized boolean completeCloneCleanup(" in CLONE_STORE

# Instrumentation proves multiple PIDs are removed and both composite sibling forms survive.
registry_retirement_test = body_after(
    REGISTRY_TESTS,
    "public void retiringCloneEvictsEveryTargetPidAndPreservesBothCompositeSiblingForms()",
)
for token in (
    "targetPidOne", "targetPidTwo", "samePackageOtherUserPid", "otherPackageSameUserPid",
    "ProfileRuntimeBindingRegistry.retireClone(PROCESS_ALPHA, 12)",
    "assertFalse(ProfileRuntimeBindingRegistry.matches(",
    "Same-package/different-user sibling must remain active",
    "Different-package/same-user sibling must remain active",
    "Repeated retirement is idempotent",
):
    assert token in registry_retirement_test, token

# Cleanup integration covers failed persistent finalization, successful commit, and REGISTRY_RETIRED retry.
for token in (
    'putString("retired_clone_identities_json", "{not-json")',
    "Failed durable finalization must preserve the target binding",
    "CloneStore.finalizeCloneCleanup(context, TARGET_PACKAGE, TARGET_USER)",
    "REGISTRY_RETIRED retry must retire exact stale bindings before COMPLETE",
    "CloneStore.completeCloneCleanup(context, TARGET_PACKAGE, TARGET_USER)",
    "Same-package/different-user sibling remains registered",
    "Different-package/same-user sibling remains registered",
    "restorePreferences(clonePreferences, clonePreferencesBefore)",
    "ProfileRuntimeBindingRegistry.clearForTest()",
):
    assert token in CLEANUP_TESTS, token

# Test-only data is synthetic and the complete touched CloneStore preference map is restored.
assert "TestCloneStoreFixtures.seedClones(" in CLEANUP_TESTS
assert "new HashMap<>(clonePreferences.getAll())" in CLEANUP_TESTS
assert "clonePreferences.edit().clear().commit()" in CLEANUP_TESTS
assert "new HashSet<>((Set<String>) value)" in CLEANUP_TESTS

# No Worker process-kill, stop, restart, polling, TTL or liveness inference is added here.
for forbidden in (
    "Engine.stopClone(", "Process.killProcess(", "killApplication(",
    "stopPackage(", "ProcessLifecycleOwner", "linkToDeath(", "TimeUnit.MINUTES",
):
    assert forbidden not in REGISTRY + CLONE_STORE

# Keep all prior contracts and wire Stage 9.04 exactly once after Stage 9.03.
stage_903 = "python3 scripts/test_stage_9_03_latest_clone_binding_status.py"
stage_904 = "python3 scripts/test_stage_9_04_exact_clone_worker_binding_retirement.py"
assert stage_903 in WORKFLOW
assert WORKFLOW.count(stage_904) == 1
assert WORKFLOW.index(stage_903) < WORKFLOW.index(stage_904)
assert "Stage 9.04 — Exact Clone Worker-binding retirement" in ROADMAP
assert "SPECIFICATION_ADDED_AND_READ_BACK" in ROADMAP
assert "No reliable Worker-death notification" in SPEC or "reliable Worker-death" in SPEC

print("Stage 9.04 exact Clone Worker-binding retirement contract: PASS (source contract only)")
