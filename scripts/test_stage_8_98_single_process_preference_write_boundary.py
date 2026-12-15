from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "app/src/main/java/com/veyravault/space"
STORE = (JAVA / "core/CloneStore.java").read_text(encoding="utf-8")
PROCESS = (JAVA / "core/ProcessUtils.java").read_text(encoding="utf-8")
APP = (JAVA / "VaultApp.java").read_text(encoding="utf-8")
LIFECYCLE = (JAVA / "core/CloneProfileLifecycleCallback.java").read_text(encoding="utf-8")
PROVIDER = (JAVA / "core/ProfileRuntimeProvider.java").read_text(encoding="utf-8")
QUEUE = (JAVA / "core/EngineOperationQueue.java").read_text(encoding="utf-8")
MANIFEST = (ROOT / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
STAGE_DOC = (ROOT / "docs/STAGE_8_98_SINGLE_PROCESS_PREFERENCE_WRITE_BOUNDARY.md").read_text(encoding="utf-8")


def method_body(source: str, signature: str) -> str:
    start = source.find(signature)
    assert start >= 0, f"Missing method declaration: {signature}"
    opening = source.find("{", start)
    assert opening >= 0, f"Missing method body: {signature}"
    depth = 0
    for index in range(opening, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[opening + 1:index]
    raise AssertionError(f"Unclosed Java method body: {signature}")


def assert_guard_before_write(signature: str, delegated_guard: str = "requireDefaultHostProcess(c)") -> None:
    body = method_body(STORE, signature)
    guard_at = body.find(delegated_guard)
    write_at = body.find(".edit()")
    assert guard_at >= 0, f"{signature} lacks the default-process guard"
    assert write_at >= 0, f"{signature} no longer contains its expected preference write"
    assert guard_at < write_at, f"{signature} reaches preference write before process guard"


# The three public CloneStore mutation APIs found without a process boundary in Stage 8.98.
for signature in (
    "public static boolean setSpaceCollapsed(",
    "public static boolean setMasterMockGpsEnabled(",
    "public static boolean saveGlobalEnv(",
):
    assert_guard_before_write(signature)

# The legacy host reservation overload delegates without writing; the ABI-aware overload
# retains the exact default-process guard immediately before its durable journal write.
reserve_default = method_body(
    STORE, "static synchronized CloneReservation reserveNextUserId(Context c, String packageName)"
)
assert 'return reserveNextUserId(c, packageName, "host");' in reserve_default
default_reservation_signature = "static synchronized CloneReservation reserveNextUserId(Context c, String packageName)"
default_reservation_end = STORE.index(default_reservation_signature) + len(default_reservation_signature)
reservation_tail = STORE[default_reservation_end:]
reserve_abi = method_body(
    reservation_tail, "static synchronized CloneReservation reserveNextUserId("
)
assert "requireDefaultHostProcess(c)" in reserve_abi
assert reserve_abi.index("requireDefaultHostProcess(c)") < reserve_abi.index(".edit()")

# Existing registry, reservation, cleanup-journal and marker writers retain the same boundary.
guarded_writers = (
    "static synchronized CleanupJournalEntry beginCloneCleanup(",
    "static synchronized boolean advanceCloneCleanup(",
    "static synchronized boolean finalizeCloneCleanup(",
    "static synchronized boolean completeCloneCleanup(",
    "static synchronized boolean commitReservedClone(",
    "static synchronized boolean releaseReservationAfterEngineAbsence(",
    "private static boolean writeRegistryEntries(",
    "static synchronized boolean removeClone(",
)
for signature in guarded_writers:
    assert_guard_before_write(signature)

for signature in (
    "public static synchronized boolean saveAll(",
    "public static synchronized boolean upsertClone(",
):
    body = method_body(STORE, signature)
    assert "requireDefaultHostProcess(c)" in body
    assert body.index("requireDefaultHostProcess(c)") < body.index("writeRegistryEntries(c,")

# Active launch marker mutation delegates to the exact operational guard.
active_launch = method_body(STORE, "public static synchronized boolean recordActiveLaunch(")
assert "requireCloneOperational(c, entry.packageName, entry.userId)" in active_launch
assert active_launch.index("requireCloneOperational") < active_launch.index(".edit()")
operational = method_body(STORE, "public static synchronized void requireCloneOperational(")
profile_write = method_body(STORE, "static synchronized void requireActiveCloneForProfileWrite(")
assert "requireDefaultHostProcess(c)" in operational
assert "requireDefaultHostProcess(c)" in profile_write

# The default process is an exact-name check; inability to resolve the name fails closed.
main_process = method_body(PROCESS, "public static boolean isMainProcess(")
assert "String name = currentProcessName(context)" in main_process
assert "return name != null && context.getPackageName().equals(name)" in main_process
worker_check = method_body(PROCESS, "public static boolean isBlackBoxWorkerProcess(")
assert 'String slotPrefix = hostPackageName + ":p"' in worker_check
assert "if (slot.isEmpty()) return false" in worker_check

# Runtime Clone workers consume profile data through the provider boundary, not CloneStore writes.
assert "CloneStore" not in LIFECYCLE
assert "ProfileRuntimeClient.resolveDocument(appContext, packageName, userId)" in LIFECYCLE
assert "ProfileRuntimeClient.recordRuntimeVerification(" in LIFECYCLE
assert 'android:name="com.veyravault.space.core.ProfileRuntimeProvider"' in MANIFEST
provider_entry = MANIFEST[MANIFEST.index('android:name="com.veyravault.space.core.ProfileRuntimeProvider"'):]
provider_entry = provider_entry[:provider_entry.index("/>")]
assert 'android:exported="false"' in provider_entry

# Startup migration/reconciliation is restricted to the default host process.
main_guard = APP.index("if (ProcessUtils.isMainProcess(this))")
main_guard_end = APP.index("\n        }", main_guard)
main_startup = APP[main_guard:main_guard_end]
assert "CloneStore.recoverRetiredCloneCleanupCompletions(this)" in main_startup
assert "ProfileStore.migrateLegacyLocationSettings(this)" in main_startup
assert "syncAllCloneLocationHooks" in main_startup

# The Java monitor and Engine FIFO are process-local only; this contract does not claim
# a cross-process mutex or multi-process SharedPreferences coherence.
assert "Executors.newSingleThreadExecutor" in QUEUE
assert "process-local" in STAGE_DOC.lower()
assert "cross-process mutex" in STAGE_DOC.lower()
assert "single-writer" in STAGE_DOC.lower()

print("Stage 8.98 single-process CloneStore preference write boundary: PASS (source contract only)")
