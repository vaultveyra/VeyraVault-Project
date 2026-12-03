from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text(encoding="utf-8")
LAUNCH = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneLaunchRepository.java").read_text(encoding="utf-8")
ENGINE = (ROOT / "app/src/main/java/com/veyravault/space/core/Engine.java").read_text(encoding="utf-8")
PROVIDER = (ROOT / "app/src/main/java/com/veyravault/space/core/ProfileRuntimeProvider.java").read_text(encoding="utf-8")
MAIN = (ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
TESTS = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/CloneStoreSafetyInstrumentationTest.java").read_text(encoding="utf-8")


def method_body(source: str, signature: str) -> str:
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    in_string = False
    escaped = False
    for index in range(brace, len(source)):
        char = source[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[brace + 1:index]
    raise AssertionError(f"Unclosed method: {signature}")


request = method_body(
    STORE,
    "public static synchronized void requestCloneCleanup(Context c, String packageName, int userId)",
)
assert "beginCloneCleanup(c, packageName, userId)" in request

launch = method_body(
    LAUNCH,
    "public void launchClone(String packageName, int userId, Callback callback)",
)
journal_check = launch.index("CloneStore.requireCloneOperational(appContext, packageName, userId)")
engine_launch = launch.index("Engine.launchCloneDetailed(appContext, target)")
assert journal_check < engine_launch
assert '"CLONE_CLEANUP_IN_PROGRESS"' in launch

engine_method = method_body(
    ENGINE,
    "public static CloneLaunchResult launchCloneDetailed(Context ctx, CloneStore.CloneEntry entry)",
)
engine_guard = engine_method.index("CloneStore.requireCloneOperational(ctx, entry.packageName, entry.userId)")
engine_install_state = engine_method.index("getCloneInstallState(entry.packageName, entry.userId)")
assert engine_guard < engine_install_state

provider_call = method_body(PROVIDER, "public Bundle call(String method, String arg, Bundle extras)")
provider_lock_start = provider_call.index("synchronized (CloneStore.class)", provider_call.rindex("CLONE_NOT_REGISTERED"))
provider_profile_read = provider_call.index("ProfileDocumentStore.readCloneStrict(context, packageName, userId)")
provider_lock_close = provider_call.index("        } catch (Exception error)", provider_profile_read)
assert provider_lock_start < provider_profile_read < provider_lock_close

operational = method_body(
    STORE,
    "public static synchronized void requireCloneOperational(",
)
assert "readCleanupJournalStrict(c).containsKey(identity)" in operational
assert "readRetiredIdentitiesStrict(c).contains(identity)" in operational

single_dialog = method_body(MAIN, "private void confirmUninstallClone(")
assert "executeCloneUninstall(item)" in single_dialog

single = method_body(MAIN, "private void executeCloneUninstall(")
assert "EngineOperationQueue.submit(" in single
assert "requestExactCloneUninstall(item)" in single
assert "repository.resumeCloneCleanup(item.packageName, item.userId, result ->" in single
assert single.index("requestExactCloneUninstall(item)") < single.index(
    "repository.resumeCloneCleanup(item.packageName, item.userId, result ->"
)

batch = method_body(MAIN, "private void runBatchUninstall(")
assert "EngineOperationQueue.submit(" in batch
assert "requestExactCloneUninstall(entry)" in batch
assert "repository.resumeCloneCleanup(entry.packageName, entry.userId, result ->" in batch
assert batch.index("requestExactCloneUninstall(entry)") < batch.index(
    "repository.resumeCloneCleanup(entry.packageName, entry.userId, result ->"
)

request = method_body(MAIN, "private CloneUninstallDispatch requestExactCloneUninstall(")
intent = request.index("CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)")
engine_state = request.index("Engine.getCloneInstallState(item.packageName, item.userId)")
unknown_gate = request.index("if (state == Engine.CloneInstallState.UNKNOWN)")
absent_gate = request.index("if (state == Engine.CloneInstallState.ABSENT)")
engine_uninstall = request.index("Engine.uninstallClone(item.packageName, item.userId)")
assert intent < engine_state < unknown_gate < absent_gate < engine_uninstall
assert "return CloneUninstallDispatch.ENGINE_UNKNOWN;" in request
assert "return CloneUninstallDispatch.ALREADY_ABSENT;" in request[absent_gate:engine_uninstall]

clear_data = method_body(MAIN, "private void confirmClearCloneData(")
assert "CloneStore.requireCloneOperational(getApplicationContext()" in clear_data

assert "cleanupIntentIsDurableIdempotentAndScopedBeforeEngineRemoval" in TESTS
assert "queuedLaunchIsRejectedAfterEarlierCleanupIntentOnEngineQueue" in TESTS
assert "CLONE_CLEANUP_IN_PROGRESS" in TESTS

print("Stage 8.91 cleanup-intent and launch-gate source contract: PASS")
