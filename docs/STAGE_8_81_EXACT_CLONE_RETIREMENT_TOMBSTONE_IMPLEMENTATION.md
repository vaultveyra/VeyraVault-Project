# Stage 8.81 — Exact Clone Retirement Tombstone Implementation

Date: 2026-12-02

## Result

Implemented a narrow, package-scoped retired-identity tombstone in CloneStore. The change prevents an identity retired by the guarded CloneStore removal primitive from being allocated or committed again for the same package, while leaving the same numeric userId available to a different package.

This stage does not implement the full durable cleanup saga/journal or launcher shortcut retirement. Those remain separate work.

## Source changes

File: `app/src/main/java/com/veyravault/space/core/CloneStore.java`

New preference key:
- `retired_clone_identities_json`

Schema:
- independent schemaVersion 1;
- typed `pkg` and `uid` fields per tombstone;
- strict type, range, schema and duplicate validation;
- malformed, unsupported or unreadable state fails closed for allocation and mutations;
- no existing Clone registry or pending-reservation key/schema was renamed or migrated.

Behavior:
1. `removeClone(context, pkg, userId)` validates the strict Clone registry and pending reservation state, reads the strict tombstone set, adds only the exact composite identity, then commits the filtered Clone registry and tombstone JSON in one SharedPreferences Editor commit.
2. `reserveNextUserId` excludes tombstoned IDs only when the package name matches.
3. `nextFreeUserIdForPackage` uses the same package-scoped tombstone exclusion and returns -1 on invalid/corrupt state.
4. `commitReservedClone` rejects a stale reservation if its exact identity is now retired.
5. `upsertClone` rejects updates that target a retired identity.
6. `saveAll` rejects any attempted write that conflicts with a retired identity.
7. Other packages may still allocate the same numeric userId; packageA#7 tombstone does not block packageB#7.

The tombstone is stored in the same SharedPreferences file as the Clone registry, so final row removal and tombstone creation are one local preference commit. This does not make the earlier ProfileDocumentStore/ProfileStore/ProfileRuntimeStatusStore cleanup operations a cross-file transaction.

## Compatibility and migration boundary

Existing installations without `retired_clone_identities_json` are treated as having no tombstones yet. Historical deleted Clone identities cannot be reconstructed reliably from the current registry and pending-reservation data. This implementation therefore protects exact identities retired after this feature is installed; it does not claim to recover historical deletions, renumber live Clones, or synthesize tombstones for unknown identities.

No existing Clone row is migrated, renumbered, or deleted by this feature.

## Tests added

Instrumentation file:
- `app/src/androidTest/java/com/veyravault/space/core/CloneStoreSafetyInstrumentationTest.java`

New cases:
- `retiredIdentityBlocksOnlySamePackageAndUserIdFromReuse`: fills packageA IDs 0–8 and packageB IDs 0–6, retires only packageA#7, verifies packageA allocates 9, packageB can still allocate 7, siblings remain, and generic upsert cannot resurrect packageA#7.
- `staleCreationReservationCannotCommitAfterIdentityIsRetired`: creates a pending reservation, introduces the matching tombstone, and verifies the stale reservation cannot commit.
- `malformedRetiredIdentityJournalBlocksAllocationWithoutChangingBytes`: malformed tombstone bytes block both read-only allocation and reservation without being overwritten.

Static contract:
- Added `scripts/test_stage_8_81_clone_retirement_tombstone.py`.
- Wired it into `.github/workflows/build-and-audit.yml`.
- It checks strict schema parsing, exact package/user identity, allocator and mutation guards, and atomic same-preference row+tombstone commit.

## Explicit limitations

- The instrumentation tests and static script were added but have NOT been executed in this stage.
- No Gradle build, Java compilation, CI run, APK, emulator, or physical-device test was performed.
- GitHub Actions workflow dispatch is not available through the connected GitHub action set in this session; no dispatch is claimed.
- ShortcutManager exact retirement remains unimplemented. API 21–25 legacy shortcut behavior remains unsupported for reliable exact retirement; no broad launcher broadcast was added.
- The full multi-store deletion journal/recovery saga remains unimplemented.
- No real Clone, app data, account, token, session, launcher shortcut, or user device data was accessed or deleted during this engineering stage.

## Required follow-up

Stage 8.82 should:
1. run the wired static contract and instrumentation suite in CI;
2. inspect the exact diff and verify no unguarded Clone identity creation path bypasses reservations;
3. design and implement the per-stage cleanup journal only after the tombstone contract is validated;
4. verify Android API 26+ exact shortcut disable semantics before integrating any launcher IPC;
5. keep API 21–25 as explicit unsupported/unconfirmed and preserve stale-launch fail-closed behavior;
6. never remove or mutate any sibling Clone, Global profile, shared APK or uncertain AccountManager data.

Status:
- EXACT_PACKAGE_USER_TOMBSTONE_IMPLEMENTED
- SAME_PREF_REGISTRY_AND_TOMBSTONE_COMMIT
- ALLOCATOR_AND_GENERIC_MUTATION_GUARDS_ADDED
- CROSS_PACKAGE_NUMERIC_ID_REMAINS_AVAILABLE
- INSTRUMENTATION_AND_STATIC_CONTRACT_ADDED_NOT_RUN
- NO_BUILD_CI_APK_OR_DEVICE_VERIFICATION
- FULL_CLEANUP_JOURNAL_AND_SHORTCUT_RETIREMENT_PENDING


## 2026-12-03 — safe-mutation contract follows atomic tombstone Editor

### Observed failure
In Push CI run 47157064746, the lifecycle trace contract passed, then scripts/test_clone_store_safe_mutations.py failed because it expected removeClone to call writeRegistryEntries(c, kept).

### Current source behavior
- CloneStore.removeClone strictly reads the Clone registry and pending reservation journal, filters only the exact packageName + userId row, and rejects a missing target identity.
- It strictly reads retired identities and adds only identityKey(pkg, userId) to the retired set.
- It creates one SharedPreferences.Editor that writes both KEY_CLONES using serializeEntries(kept) and KEY_RETIRED_IDENTITIES using serializeRetiredIdentities(retired).
- It returns editor.commit(), making registry-row retirement and the exact permanent tombstone one atomic preference commit.
- The previous writeRegistryEntries(c, kept) assertion is stale and would permit the test to miss the tombstone half of the atomic retirement operation.

### Bounded test-contract correction
- Keep the strict registry read, exact identity match, found-target guard, pending-reservation read, retired-journal validation, and default-host-process guard assertions.
- Replace only the obsolete writeRegistryEntries assertion with checks that:
  1. the exact identity is added to the retired set;
  2. one editor writes KEY_CLONES with serializeEntries(kept);
  3. the same editor writes KEY_RETIRED_IDENTITIES with serializeRetiredIdentities(retired);
  4. commit success is returned from that same editor.
- Do not change CloneStore production source or route this low-level helper back through a non-atomic registry-only writer.
- Do not weaken the journal-driven production cleanup path in AsyncCloneRepository.resumeCloneCleanup / CloneStore.finalizeCloneCleanup.

### Acceptance and safety
- Read back this amendment before editing scripts/test_clone_store_safe_mutations.py.
- Read back the contract and confirm both durable keys and the shared Editor commit are checked.
- Run the safe-mutation contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
