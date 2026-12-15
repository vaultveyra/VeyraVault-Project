#!/usr/bin/env python3
"""Guard the durable, token-bound clone ID reservation contract."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
STORE = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text(encoding="utf-8")
REPO = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java").read_text(encoding="utf-8")
ENGINE = (ROOT / "app/src/main/java/com/veyravault/space/core/Engine.java").read_text(encoding="utf-8")
ADD = (ROOT / "app/src/main/java/com/veyravault/space/ui/AddAppActivity.java").read_text(encoding="utf-8")
MAIN = (ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
PROVISION = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneProvisionRepository.java").read_text(encoding="utf-8")
QUEUE = (ROOT / "app/src/main/java/com/veyravault/space/core/EngineOperationQueue.java").read_text(encoding="utf-8")
TEST = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/AsyncCloneRepositoryInstrumentationTest.java").read_text(encoding="utf-8")


def method_body(source: str, signature: str) -> str:
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[brace + 1:index]
    raise AssertionError("Unclosed method: " + signature)


# Journal is versioned, strict, and persisted into the existing CloneStore preference file.
assert 'KEY_PENDING_RESERVATIONS = "pending_clone_reservations_json"' in STORE
assert "RESERVATION_SCHEMA_VERSION = 1" in STORE
assert "readReservationsStrict" in STORE
assert "Reservation journal schema is unsupported" in STORE
assert "duplicate token or identity" in STORE
assert "UUID.randomUUID().toString()" in STORE

reserve_default = method_body(
    STORE, "static synchronized CloneReservation reserveNextUserId(Context c, String packageName)"
)
assert 'return reserveNextUserId(c, packageName, "host");' in reserve_default

reserve = method_body(
    STORE, "static synchronized CloneReservation reserveNextUserId(\n            Context c, String packageName, String engineAbi)"
)
assert "canonicalEngineAbi(engineAbi)" in reserve
assert "selectedEngineAbi" in reserve
assert "readAllStrict(c)" in reserve
assert "readReservationsStrict(c)" in reserve
assert "Reservation journal conflicts with the clone registry" in reserve
assert "new CloneReservation(" in reserve
assert "selectedEngineAbi" in reserve
assert "prefs(c).edit().putString(KEY_PENDING_RESERVATIONS" in reserve
assert ".commit()" in reserve
assert "throw new PersistenceException(\"Reservation journal commit failed\")" in reserve

reservation_type = STORE[STORE.index("public static final class CloneReservation"):
                         STORE.index("public static class CloneEntry")]
assert "private final String engineAbi;" in reservation_type
assert "public String getEngineAbi()" in reservation_type
assert 'item.put("engineAbi", canonicalEngineAbi(reservation.engineAbi));' in STORE
assert 'canonicalEngineAbi(rawEngineAbi instanceof String' in STORE
classify = method_body(REPO, "static Failure classify(Throwable error)")
assert "error instanceof PersistenceFailureException" in classify
assert "error instanceof CloneStore.PersistenceException" in classify
assert "return Failure.PERSISTENCE_FAILURE;" in classify
assert "reservationJournalCommitFailureIsClassifiedAsPersistenceFailure" in TEST

commit = method_body(STORE, "static synchronized boolean commitReservedClone(")
assert "reservation.token.equals(supplied.token)" in commit
assert "entry.userId != supplied.userId" in commit
assert "canonicalEngineAbi(entry.engineAbi).equals(supplied.engineAbi)" in commit
assert "owned.engineAbi.equals(supplied.engineAbi)" in commit
assert "putString(KEY_CLONES, serializeEntries(clones))" in commit
assert "editor.remove(KEY_PENDING_RESERVATIONS)" in commit
assert "editor.putString(KEY_PENDING_RESERVATIONS" in commit
assert "return editor.commit();" in commit

release = method_body(STORE, "static synchronized boolean releaseReservationAfterEngineAbsence(")
assert "if (!engineAbsenceConfirmed) return false;" in release
assert "readPendingReservationsStrict(c)" in release
assert "reservation.token.equals(supplied.token)" in release
assert "return editor.commit();" in release

upsert = method_body(STORE, "public static synchronized boolean upsertClone(")
assert "current.packageName.equals(entry.packageName) && current.userId == entry.userId" in upsert
assert "all.set(i, entry);" in upsert
assert "if (!found) return false;" in upsert
assert "readPendingReservationsStrict(c)" in upsert
assert "isRetired(readRetiredIdentitiesStrict(c), entry.packageName, entry.userId)" in upsert
assert "readCleanupJournalStrict(c).containsKey(identityKey(entry.packageName, entry.userId))" in upsert
assert "return writeRegistryEntries(c, all);" in upsert

save_all = method_body(STORE, "public static synchronized boolean saveAll(")
assert "List<CloneEntry> existing = readAllStrict(c);" in save_all
assert "readPendingReservationsStrict(c)" in save_all
assert "Set<String> retired = readRetiredIdentitiesStrict(c);" in save_all
assert "Map<String, CleanupJournalEntry> cleanupJournal = readCleanupJournalStrict(c);" in save_all
assert "if (existing.size() != list.size()) return false;" in save_all
assert "identities.add(identityKey(entry.packageName, entry.userId));" in save_all
assert "entry == null || !identities.contains(identityKey(entry.packageName, entry.userId))" in save_all
assert "isRetired(retired, entry.packageName, entry.userId)" in save_all
assert "cleanupJournal.containsKey(identityKey(entry.packageName, entry.userId))" in save_all
assert "return writeRegistryEntries(c, list);" in save_all

# Engine absence is a positive-only check; reflection/query uncertainty cannot free a reservation.
absence = method_body(ENGINE, "public static boolean isCloneConfirmedAbsent(")
assert "getCloneInstallState(pkg, userId) == CloneInstallState.ABSENT" in absence
install_state = method_body(ENGINE, "public static CloneInstallState getCloneInstallState(")
assert "Boolean runtime32Route = isRuntime32CloneAssigned(pkg, userId);" in install_state
assert "if (runtime32Route == null) return CloneInstallState.UNKNOWN;" in install_state
assert "Runtime32EngineClient.getCloneInstallState(context, pkg, userId)" in install_state
assert "classifyInstalledQueryResult(queryInstalledAsUser(pkg, userId))" in install_state
route = method_body(ENGINE, "private static Boolean isRuntime32CloneAssigned(")
assert "CloneStore.readEngineAbiForIdentityOrReservationStrict" in route
assert "return null;" in route

# Repository APIs expose reservation operations without performing Engine side effects.
for api in (
    "reserveNextUserId", "commitReservedClone",
    "releaseReservationAfterEngineAbsence", "loadPendingReservations",
):
    assert api in REPO
assert "ENGINE_STATE_UNCONFIRMED" in REPO
# The async persistence layer may inject a read-only Engine absence verifier, but it
# must not perform package installation, launch, stop, clear or uninstall operations.
repo_code = re.sub(r"/\\*.*?\\*/|//[^\\n]*", "", REPO, flags=re.S)
assert "Engine::isCloneConfirmedAbsent" in repo_code
assert "engineAbsenceVerifier.isConfirmedAbsent" in repo_code
for forbidden in (
    "Engine.installPackageAsUser(", "Engine.launchCloneDetailed(",
    "Engine.stopClone(", "Engine.clearCloneData(", "Engine.uninstallClone(",
    "VirtualHookManager",
):
    assert forbidden not in repo_code, forbidden
assert "ClonePersistenceDatabase" not in REPO

# Both UIs delegate into one service that owns the entire preflight/reservation/install/commit transaction.
for ui in (ADD, MAIN):
    assert "provisionRepository.createClone(" in ui
    assert "Engine.installPackageAsUser(" not in ui
assert "persistence.inspectNativeAbi(packageName" in PROVISION
assert "persistence.reserveNextUserId(packageName, selectedEngineAbi" in PROVISION
assert "entry.engineAbi = selectedEngineAbi;" in PROVISION
assert "Engine.installPackageAsUser(" in PROVISION
assert "persistence.commitReservedClone(entry, reservation" in PROVISION
assert PROVISION.index("persistence.inspectNativeAbi(packageName") < PROVISION.index("persistence.reserveNextUserId(packageName")
assert PROVISION.index("persistence.reserveNextUserId(packageName") < PROVISION.index("Engine.installPackageAsUser(")
assert PROVISION.index("Engine.installPackageAsUser(") < PROVISION.index("persistence.commitReservedClone(entry, reservation")
assert "Engine.CloneInstallState.ABSENT" in PROVISION
assert "releaseAfterConfirmedAbsence" in PROVISION
assert "reservation remains blocked" in PROVISION
assert "private static final ExecutorService ENGINE" in QUEUE
assert "veyravault-engine-operations" in QUEUE
assert "EngineOperationQueue.submit(" in PROVISION

# Concurrency, durable recreation, token mismatch, safe release, and collision protection are instrumented.
for test_name in (
    "independentRepositoriesCannotReserveSamePackageUserId",
    "reservationSurvivesRepositoryRecreationAndCommitConsumesOnlyItsToken",
    "reservationReleaseRequiresExplicitEngineAbsenceAndAllowsSafeReuse",
    "reservationReleaseRefusesRegistryConflictAndPreservesJournal",
    "pendingReservationCannotBeStolenByOrdinaryCloneUpsert",
    "malformedReservationJournalBlocksAllocationWithoutOverwritingIt",
    "reservationJournalConflictWithExistingCloneBlocksAllocation",
):
    assert test_name in TEST, test_name

print("Atomic clone ID reservation source contract: PASS")
