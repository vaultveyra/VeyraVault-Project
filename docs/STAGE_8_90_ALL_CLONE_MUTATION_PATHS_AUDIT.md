# Stage 8.90 — All Clone Mutation Paths Audit and Cleanup Guard

Date: 2026-12-03

## Scope

Audit every app-owned path that can create a Clone identity, change Clone metadata, read or write Clone profile data, or write runtime readback metadata while exact Clone cleanup is pending.

## Findings and changes

1. **Profile editor repository surface**
   - Found additional Clone mutation APIs beyond the methods guarded in Stage 8.89: whole-document save, single-field save, multi-field save, document-field clear, and Safe Default selection.
   - Added the same `CloneStore.class` monitor and `requireActiveCloneForProfileWrite` check to all of them.
   - Added the guard to Clone profile document/status reads so a pending cleanup is not exposed as an active editable Clone through these repository reads.

2. **Runtime readback IPC**
   - The main-process `ProfileRuntimeProvider` accepts runtime status reports from virtual Clone processes.
   - Added exact identity validation under `CloneStore.class` before recording status. Reports arriving after cleanup REQUESTED are rejected with `CLONE_CLEANUP_IN_PROGRESS`.
   - Clone profile resolution is also rejected after cleanup begins. Lock order remains CloneStore monitor -> ProfileRuntimeStatusStore monitor, matching cleanup's order.

3. **Reservation commit**
   - Hardened `CloneStore.commitReservedClone` to reject an exact identity that has any cleanup journal entry, even if a stale reservation token exists.
   - This complements the permanent retired-identity tombstone check.

4. **Startup legacy migration**
   - `VaultApp.onCreate` runs legacy location migration in the main host process.
   - Migration previously iterated the registry snapshot without checking cleanup journal state; it could re-materialize legacy profile values for a Clone whose cleanup had begun.
   - Migration now uses the same CloneStore -> ProfileStore lock order and skips exact identities with a cleanup journal entry. Malformed journal data fails closed; it is not treated as an empty journal.

5. **Metadata writes**
   - Stage 8.89 already guarded `saveAll` and `upsertClone`; this audit confirmed those checks remain in place.
   - Added instrumentation assertions that repository metadata updates are rejected once cleanup is journaled.

## Test coverage added/expanded

Expanded `profileWritesAreRejectedOnceExactCloneCleanupJournalBegins` to assert rejection of:
- legacy profile save;
- typed whole-document save;
- typed single-field save;
- typed multi-field save;
- field clear;
- Safe Default mutation;
- Clone metadata upsert.

It also verifies the pre-existing target profile value, Global profile, and Clone registry identity remain unchanged after rejected writes.

## Lock order

For app-owned paths in this audit, the intended order is:
`CloneStore.class -> ProfileDocumentStore/ProfileStore/ProfileRuntimeStatusStore`.

No audited path should acquire CloneStore while already holding one of those profile-store monitors. Legacy migration was changed from method-level `synchronized` to explicit nested locks in the same order. Runtime status IPC follows the same order.

## Verification boundary

- Changed Java and instrumentation files were fetched back from GitHub and inspected.
- Brace/string/comment structural scan reports balanced braces for the edited Java files; this is not Java compilation.
- The instrumentation test was expanded but not compiled or executed.
- No Gradle build, CI, APK, emulator or physical-device validation is claimed.
- The current GitHub connector does not expose a new workflow-dispatch action; no current-head CI run exists.
- No real Clone, profile, account, credential, session, shortcut or app-private data was accessed or deleted.
- PR #4 remains open and Draft; no merge or main-branch change.

## Status

`APP_OWNED_CLONE_MUTATION_PATHS_AUDITED`; `PROFILE_EDITOR_GUARDS_EXPANDED`; `RUNTIME_STATUS_AND_RESOLUTION_GUARDED`; `LEGACY_MIGRATION_SKIP_CLEANUP_IDENTITIES`; `INSTRUMENTATION_TEST_EXPANDED_NOT_RUN`.
