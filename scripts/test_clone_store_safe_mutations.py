#!/usr/bin/env python3
"""Guard fail-closed legacy CloneStore mutations and clone provisioning."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
store = (root / "app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text(encoding="utf-8")
engine = (root / "app/src/main/java/com/veyravault/space/core/Engine.java").read_text(encoding="utf-8")
main_ui = (root / "app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")
add_ui = (root / "app/src/main/java/com/veyravault/space/ui/AddAppActivity.java").read_text(encoding="utf-8")
test = (root / "app/src/androidTest/java/com/veyravault/space/core/CloneStoreSafetyInstrumentationTest.java").read_text(encoding="utf-8")
provision = (root / "app/src/main/java/com/veyravault/space/core/AsyncCloneProvisionRepository.java").read_text(encoding="utf-8")
queue = (root / "app/src/main/java/com/veyravault/space/core/EngineOperationQueue.java").read_text(encoding="utf-8")

def body(source, signature):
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

reader = body(store, "static List<CloneEntry> readAllStrict(")
assert "values.containsKey(KEY_CLONES)" in reader
assert "new JSONArray((String) rawValue)" in reader
assert "Duplicate clone identity" in reader
assert "invalid enabled-location coordinates" in reader

save = body(store, "public static synchronized boolean saveAll(")
assert "requireDefaultHostProcess(c)" in save
assert "existing.size() != list.size()" in save
assert "identities.contains(identityKey(entry.packageName, entry.userId))" in save
assert "writeRegistryEntries(c, list)" in save
assert "return false;" in save
serializer = body(store, "private static String serializeEntries(")
assert "identities.add(" in serializer
assert "e.mockGpsEnabled" in serializer and "e.latitude < -90.0d" in serializer

upsert = body(store, "public static synchronized boolean upsertClone(")
remove = body(store, "static synchronized boolean removeClone(")
next_id = body(store, "public static synchronized int nextFreeUserIdForPackage(")
assert "readAllStrict(c)" in upsert and "if (!found) return false;" in upsert
assert "readPendingReservationsStrict(c)" in upsert
assert "requireDefaultHostProcess(c)" in upsert
assert "readAllStrict(c)" in remove and "return false;" in remove
assert "readPendingReservationsStrict(c)" in remove
# Registry retirement and the exact permanent tombstone share one durable preference commit.
assert "if (entry.packageName.equals(pkg) && entry.userId == userId) found = true;" in remove
assert "else kept.add(entry);" in remove
assert "if (!found) return false;" in remove
assert "retired.add(identityKey(pkg, userId))" in remove
assert "SharedPreferences.Editor editor = prefs(c).edit()" in remove
assert '.putString(KEY_CLONES, serializeEntries(kept))' in remove
assert '.putString(KEY_RETIRED_IDENTITIES, serializeRetiredIdentities(retired))' in remove
assert "return editor.commit();" in remove
assert "writeRegistryEntries(c, kept)" not in remove
assert "requireDefaultHostProcess(c)" in remove
assert "readAllStrict(c)" in next_id and "readReservationsStrict(c)" in next_id and "return -1;" in next_id
reserve_default_signature = "static synchronized CloneReservation reserveNextUserId(Context c, String packageName)"
reserve_default = body(store, reserve_default_signature)
assert 'return reserveNextUserId(c, packageName, "host");' in reserve_default
reserve_default_end = store.index(reserve_default_signature) + len(reserve_default_signature)
reserve_tail = store[reserve_default_end:]
reserve = body(reserve_tail, "static synchronized CloneReservation reserveNextUserId(")
assert "KEY_PENDING_RESERVATIONS" in reserve and ".commit()" in reserve
assert "requireDefaultHostProcess(c)" in reserve
assert "selectedEngineAbi" in reserve
assert 'item.put("engineAbi", canonicalEngineAbi(reservation.engineAbi));' in store
assert "public static List<CloneEntry> getAll(Context c)" in store

assert "CloneStore.nextFreeUserIdForPackage(" not in add_ui
assert "CloneStore.upsertClone(" not in add_ui
add_clone = add_ui[add_ui.index("private void cloneSingleApp("):
                   add_ui.index("private void showCloneError(")]
assert "provisionRepository.createClone(app.pkg, app.label, fa" in add_clone
assert "Engine.installPackageAsUser(" not in add_clone
assert "Engine.uninstallClone(" not in add_clone
assert "repository.allocateNextUserId" not in add_ui

assert "duplicateCloneWithPreflight(item);" in main_ui
duplicate = main_ui[main_ui.index("private void duplicateCloneWithPreflight("):
                   main_ui.index("private void showRenameDialog(")]
assert "provisionRepository.createClone(item.packageName, item.displayName, fa" in duplicate
assert "Engine.installPackageAsUser(" not in duplicate
assert "Engine.uninstallClone(" not in duplicate
assert "repository.allocateNextUserId" not in main_ui

assert "persistence.inspectNativeAbi(packageName" in provision
assert "persistence.reserveNextUserId(packageName, selectedEngineAbi" in provision
assert "entry.engineAbi = selectedEngineAbi;" in provision
assert "Engine.installPackageAsUser(" in provision
assert "persistence.commitReservedClone(entry, reservation" in provision
assert provision.index("persistence.inspectNativeAbi(packageName") < provision.index("persistence.reserveNextUserId(packageName")
assert provision.index("persistence.reserveNextUserId(packageName") < provision.index("Engine.installPackageAsUser(")
assert provision.index("Engine.installPackageAsUser(") < provision.index("persistence.commitReservedClone(entry, reservation")
assert "Engine.CloneInstallState.ABSENT" in provision
assert "releaseAfterConfirmedAbsence" in provision
assert "reservation remains blocked" in provision
assert "private static final ExecutorService ENGINE" in queue

uninstall = body(engine, "public static boolean uninstallClone(")
assert "Boolean.FALSE.equals(queryInstalledAsUser(pkg, userId))" in uninstall
assert "return false;" in uninstall
# The confirmation dialog delegates to the journal-driven single-uninstall path.
single = body(main_ui, "private void confirmUninstallClone(")
assert "executeCloneUninstall(item)" in single
assert "Engine.uninstallClone(" not in single
assert "repository.removeClone(" not in single

execute_single = body(main_ui, "private void executeCloneUninstall(")
assert "EngineOperationQueue.submit(" in execute_single
assert "requestExactCloneUninstall(item)" in execute_single
assert "repository.resumeCloneCleanup(item.packageName, item.userId" in execute_single
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in execute_single
assert "CloneUninstallDispatch.ENGINE_FAILED" in execute_single
assert execute_single.index("EngineOperationQueue.submit(") < execute_single.index(
    "requestExactCloneUninstall(item)"
) < execute_single.index("repository.resumeCloneCleanup(item.packageName, item.userId")

# One helper persists exact cleanup intent before querying Engine and fails closed on UNKNOWN.
request_uninstall = body(main_ui, "private CloneUninstallDispatch requestExactCloneUninstall(")
assert "CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)" in request_uninstall
assert "Engine.getCloneInstallState(item.packageName, item.userId)" in request_uninstall
assert "if (state == Engine.CloneInstallState.UNKNOWN) return CloneUninstallDispatch.ENGINE_UNKNOWN;" in request_uninstall
assert "if (state == Engine.CloneInstallState.ABSENT) return CloneUninstallDispatch.ALREADY_ABSENT;" in request_uninstall
assert "Engine.uninstallClone(item.packageName, item.userId)" in request_uninstall
assert request_uninstall.index("CloneStore.requestCloneCleanup(") < request_uninstall.index(
    "Engine.getCloneInstallState("
) < request_uninstall.index("Engine.uninstallClone(")

# Batch uninstall uses the same serialized exact-identity helper and verified cleanup resume.
batch_uninstall = body(main_ui, "private void runBatchUninstall(")
assert "EngineOperationQueue.submit(" in batch_uninstall
assert "requestExactCloneUninstall(entry)" in batch_uninstall
assert "repository.resumeCloneCleanup(entry.packageName, entry.userId" in batch_uninstall
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in batch_uninstall
assert "CloneUninstallDispatch.ENGINE_FAILED" in batch_uninstall
assert batch_uninstall.index("EngineOperationQueue.submit(") < batch_uninstall.index(
    "requestExactCloneUninstall(entry)"
) < batch_uninstall.index("repository.resumeCloneCleanup(entry.packageName, entry.userId")
assert "Engine.uninstallClone(" not in batch_uninstall
for marker in (
    "malformedRegistryBlocksMutationAndUserIdAllocationWithoutChangingBytes",
    "duplicateCompositeIdentityBlocksMutationAndAllocation",
    "invalidEnabledCoordinatesCannotOverwriteAnExistingClone",
    "genericMutationApisUpdateExistingRowsButCannotInsertOrDelete",
):
    assert marker in test, "Missing Android safety test: " + marker

print("CloneStore default-process and no-new-identity mutation contract: PASS")
print("Clone provisioning and uninstall failure handling contract: PASS")
print("Android instrumentation coverage for malformed/duplicate/invalid/valid data: PASS")
