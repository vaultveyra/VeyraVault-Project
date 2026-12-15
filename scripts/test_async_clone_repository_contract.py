#!/usr/bin/env python3
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneRepository.java"
STORE = ROOT / "app/src/main/java/com/veyravault/space/core/CloneStore.java"
PROFILE = ROOT / "app/src/main/java/com/veyravault/space/core/ProfileStore.java"
TEST = ROOT / "app/src/androidTest/java/com/veyravault/space/core/AsyncCloneRepositoryInstrumentationTest.java"

repo = REPO.read_text(encoding="utf-8")
store = STORE.read_text(encoding="utf-8")
profile = PROFILE.read_text(encoding="utf-8")
test = TEST.read_text(encoding="utf-8")

assert "Executors.newSingleThreadExecutor" in repo
assert "new Handler(Looper.getMainLooper())" in repo
assert "CloneStore.readAllStrict(appContext)" in repo
assert "Failure.CORRUPT_DATA" in repo
assert "Failure.PERSISTENCE_FAILURE" in repo
assert "copyEntries" in repo and "copyEntry" in repo
for api in (
    "reserveNextUserId", "commitReservedClone", "releaseReservationAfterEngineAbsence",
    "loadPendingReservations", "loadCollapsedSpaces", "setSpaceCollapsed", "loadMasterMockGpsEnabled",
    "setMasterMockGpsEnabled", "loadGlobalEnvironment", "saveGlobalEnvironment",
    "loadLastActiveLaunch", "recordActiveLaunch", "loadGlobalProfile",
    "saveGlobalProfile", "loadCloneProfile", "saveCloneProfile",
    "clearCloneProfileField", "clearGlobalProfileField", "migrateLegacyLocationProfiles",
):
    assert api in repo, api
assert "readCollapsedSpaceNumbersStrict" in store
assert "readMasterMockGpsEnabledStrict" in store
assert "readGlobalEnvStrict" in store
assert "readLastActiveLaunchStrict" in store
assert "readGlobalStrict" in profile and "readCloneOverrideStrict" in profile
assert "ClonePersistenceDatabase" not in repo and "androidx.room" not in repo
# Documentation may mention the Engine by name; executable repository code must not
# perform direct Engine operations or mutate profile hooks. Only the injected read-only
# confirmed-absence verifier is allowed for safe pending-reservation release.
repo_code = re.sub(r"/\\*.*?\\*/|//[^\\n]*", "", repo, flags=re.S)
assert "Engine." not in repo_code and "VirtualHookManager" not in repo_code
assert "Engine::isCloneConfirmedAbsent" in repo_code
assert "engineAbsenceVerifier.isConfirmedAbsent" in repo_code
assert "ENGINE_STATE_UNCONFIRMED" in repo
assert "static List<CloneEntry> readAllStrict" in store
assert "CloneStore.readAllStrict(context)" in profile
assert "CloneStore.getAll(context)" not in profile[profile.index("migrateLegacyLocationSettings"):profile.index("private static boolean validLatitude")]
for case in (
    "queuedUpsertThenReadPreservesSubmissionOrder",
    "callbacksAreDispatchedOnMainLooper",
    "returnedMutableRecordsDoNotMutatePersistedState",
    "corruptRegistryIsReturnedAsTypedFailure",
    "closedRepositoryRejectsNewWorkExplicitly",
    "profileMigrationDoesNotMarkCorruptRegistryAsImported",
    "collapsedSpacesAndMasterGpsRoundTripThroughRepository",
    "globalEnvironmentAndProfilesRoundTrip",
    "activeLaunchMarkerRequiresAndReturnsExistingClone",
    "malformedSettingsAreReportedAsCorruptData",
    "unsupportedProfileSchemaIsNotReportedAsEmptySuccess",
):
    assert case in test, case

print("Async persistence repository contract: PASS")
