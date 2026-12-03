# Stage 8.5.3 — Spaces cards and clone grid refinement

Date: 2026-11-19
Implementation commit: `106d770c544f5deee5cb1c5976d2838a7d41fd37`
Contract/CI commits: `cdce0553e81e1019bf2c69030d5cf5d38f13704a`, `e60c004cb155f949c50706ee413b4785ac5007b8`

## Changes

File: `app/src/main/java/com/veyravault/space/ui/MainActivity.java`

- Reduced Space card padding and inter-card spacing; added subtle elevation.
- Reduced collapsed preview app icons to 28dp.
- Changed the expanded clone grid to three columns with density-aware cell sizing.
- Reduced clone app icon frames to 64dp and refined cell/label spacing.
- Converted updated dimensions and margins to density-independent dp units.

## Preserved behavior

- Space collapse/expand still uses the existing asynchronous repository call.
- GMS enabled-state read and toggle remain wired to the existing Engine methods.
- Clone launch still uses `AsyncCloneLaunchRepository.launchClone`.
- Clone configuration bottom sheet remains reachable from each clone cell.
- No CloneStore/session/account payload, package/user mapping, engine, or Room behavior changed.

## Regression guard

Added `scripts/test_spaces_cards_ui_contract.py` and wired it into CI. It checks preserved collapse/GMS/async-launch/configuration paths and the new compact dimensions.

## Verification status

Source contract added; CI outcome pending. No physical-device visual review or clone interaction validation has been performed. The preceding CI runs failed at Android Emulator boot (device `emulator-5554` not found / boot timeout), not at the source-contract steps. A passing emulator run is still required before the UI slice is fully verified.


## 2026-12-03 — premium Spaces vector asset source-path correction

### Observed failure
In Push CI run 47175050821, the Premium Spaces design contract reached its final vector-icon assertion and raised FileNotFoundError for drawable/ic_vv_nav_more_vertical.xml.

### Source/path comparison
- scripts/test_spaces_premium_design_contract.py sets root to the repository root using Path(__file__).resolve().parents[1].
- The referenced icon exists at app/src/main/res/drawable/ic_vv_nav_more_vertical.xml.
- The current vector asset is 24dp × 24dp and contains the expected pathData.
- The assertion omitted app/src/main/res from the repository-relative path. This is a test path error; the icon asset is present and must not be duplicated or moved.

### Bounded test-contract correction
- Change only the icon read path to root / "app/src/main/res/drawable/ic_vv_nav_more_vertical.xml".
- Keep the 24dp width/height and pathData assertions.
- Keep the Spaces brand header, real Space cards, canonical IDs, collapse persistence, async refresh, GMS, launch, Clone settings, provisioning/uninstall, responsive performance and no-blocking-work assertions unchanged.
- Do not move or duplicate the vector drawable, edit production MainActivity, or alter any UI behavior.

### Acceptance and safety
- Read back this amendment before editing scripts/test_spaces_premium_design_contract.py.
- Read back the contract and confirm the corrected repository-relative path points to the existing vector asset.
- Run the Premium Spaces source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — Spaces grid contract Python syntax correction

### Observed failure
Push CI run 47175452564 passed the Premium Spaces design contract after the vector resource path correction, then scripts/test_spaces_cards_ui_contract.py failed to parse with a Python SyntaxError: unterminated string literal at line 158.

### Source/test comparison
- The affected assertion intends to verify that the expanded GridLayout is assigned LinearLayout.LayoutParams with MATCH_PARENT width and WRAP_CONTENT height.
- Current MainActivity source contains exactly that constructor call; the two constructor arguments are wrapped across Java source lines.
- The Python assertion placed a literal newline inside a normal double-quoted string. Python therefore fails during parsing before any Spaces card assertions execute.
- This is a source-contract syntax defect, not a production UI defect or a failure of the actual responsive grid.

### Bounded test-contract correction
- Import Python re.
- Replace only the malformed multi-line exact-string assertion with a whitespace-tolerant regular expression matching:
  - new LinearLayout.LayoutParams(
  - ViewGroup.LayoutParams.MATCH_PARENT
  - ViewGroup.LayoutParams.WRAP_CONTENT
- Keep the surrounding assertions for card padding, no redundant grid bottom gap, minimum tile width, responsive column count, computed cell width and Clone-cell padding unchanged.
- Do not change MainActivity production source or alter Space grid sizing behavior.

### Acceptance and safety
- Read back this amendment before editing scripts/test_spaces_cards_ui_contract.py.
- Read back the contract and confirm Python syntax is valid and the same constructor argument contract remains checked.
- Run the Spaces cards source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — Spaces Clone label font-size contract consistency

### Observed contract inconsistency
After the malformed Python string assertion is corrected, scripts/test_spaces_cards_ui_contract.py still contains two conflicting expectations for the same Clone name TextView:
- The scoped name-label block expects nameTv.setTextSize(12f).
- A later assertion in the same buildCloneCell method requires nameTv.setTextSize(13f) and explicitly rejects 12f.
- Current MainActivity.buildCloneCell source sets the Clone name label to 13f, with two-line truncation, END ellipsizing and 2dp line spacing.

### Bounded test-contract correction
- Change only the stale 12f marker in the scoped name_label marker tuple to 13f.
- Retain the later whole-cell assertion requiring 13f and rejecting 12f.
- Keep the remaining label properties (item.displayName, semantic text color, line spacing, max lines, ellipsize and gravity) unchanged.
- Do not change MainActivity, lower the production label size, or weaken accessibility/truncation assertions.

### Acceptance and safety
- Read back this amendment before editing scripts/test_spaces_cards_ui_contract.py.
- Read back the source contract and confirm all label-size checks consistently require 13f and no longer require 12f.
- Run the Spaces cards source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — full Spaces cards contract alignment with current source

### Observed failure and source drift
Push CI run 47176753519 (run #1823) passed the Premium Spaces design contract but failed at Stage 8.5.3's Spaces cards test before executing its assertions because the accessibility content-description assertion for the Clone overflow tile used invalid Python escaping around the em-dash separator.

A complete read-only comparison of scripts/test_spaces_cards_ui_contract.py with the current MainActivity source identified additional stale assumptions in the same test. The production UI behavior is present; these are source-contract drift from later refactors.

### Current implementation facts
- The Space card renderer is the method "private SpaceCardRender buildSpaceCard(...)"; it does not return View. It returns the card plus an optional GridLayout and a cloned entry snapshot for batched tile rendering.
- Clone name is rendered at 13sp with 2dp line spacing, max two lines and END ellipsizing. Both label assertions must consistently require 13sp.
- The existing Space number badge on each Clone icon is placed at physical top-right (Gravity.TOP | Gravity.RIGHT) so Persian RTL and English LTR keep the same physical placement.
- The passive configured-profile marker, when present, is placed at physical bottom-right (Gravity.BOTTOM | Gravity.RIGHT). It is a device/profile marker, not GPS status.
- The current exact per-Clone unread-message count remains unavailable; the source deliberately does not render a fabricated unread badge. The existing Space number and configured-profile markers must remain unchanged.
- The Clone configuration sheet uses a ScrollView and a root padding of 20dp, 16dp, 20dp, 24dp. Its sections are rendered by the separate addSheetActionSection helper, which owns a responsive GridLayout. That helper uses a 136dp minimum action-tile width, a 1–3 column calculation, and the computed tileWidth; action buttons are then inserted with GridLayout.LayoutParams.
- makeSheetActionBtn uses a 112dp minimum tile height, a 54dp icon, a 36dp minimum text height, accessible content description containing the action, Clone name and Space number, and warning-specific semantic colors.
- confirmUninstallClone is intentionally a confirmation-only boundary. It delegates to executeCloneUninstall(item). The executor submits requestExactCloneUninstall(item) through EngineOperationQueue and only accepted outcomes call repository.resumeCloneCleanup for the same exact package/user identity.
- requestExactCloneUninstall records durable cleanup intent before reading Engine state; UNKNOWN returns without uninstall, ABSENT is treated idempotently, and otherwise only the exact packageName + userId is uninstalled.
- Batch uninstall confirmation dispatches runBatchUninstall with five counters. The batch worker also uses EngineOperationQueue -> exact helper -> resumeCloneCleanup(entry.packageName, entry.userId).
- Clear Data continues to require explicit bilingual warning and cancellation/confirmation; its queue worker rechecks exact Clone operational state before Engine clear dispatch.

### Bounded test-contract correction
- Fix the Python syntax in the wrap.setContentDescription assertion by using a valid single-quoted Python source string around the Java expression containing " — ".
- Assert SpaceCardRender buildSpaceCard(...) rather than the obsolete View return type.
- Assert the Space number badge's physical top-right Gravity.RIGHT placement and the optional configured-profile marker's physical bottom-right Gravity.RIGHT placement. Keep the explicit note that neither marker is an unread count or GPS state.
- Keep the 13sp Clone label assertion and the rejection of 12sp.
- Update the Clone configuration sheet root padding to its current 20/16/20/24dp values.
- Validate the responsive action layout in addSheetActionSection: 136dp minimum tile width, 1–3 columns, computed tile width, and GridLayout insertion. Do not expect obsolete actionGrid, actionColumns, or btnW locals.
- Update the action tile minimum height assertion to 112dp and keep icon, text, hit target, warning color, and accessible content-description checks.
- Replace direct Engine/uninstall repository assertions inside confirmUninstallClone with confirmation -> executeCloneUninstall assertions; verify the queue/helper/resume chain in the respective methods and exact identity in the shared helper.
- Keep the five-entry batch result array and assert batch uses the same queue/helper/resume sequence.
- Retain the current Clear Data confirmation, Clone rename/profile form, collapse/GMS/launch, responsive grid dimensions, theme contrast, RTL logical spacing and clone-tile accessibility checks.
- Do not change MainActivity or move Engine/cleanup work back into the dialog. Do not weaken the Stage 8.70/8.94 exact journal/Engine verification contracts.

### Acceptance and safety
- Read back this amendment before editing scripts/test_spaces_cards_ui_contract.py.
- Read back the corrected test and verify it parses, every expectation is grounded in the current MainActivity source, and no production UI code changed.
- Run the Spaces cards source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real notification or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — batch confirmation selected-count parameter assertion

### Observed failure
Push CI run 47177926646 (run #1825) passed the previously failing Spaces card, grid, Clone tile, badge, title, preview, GMS, configuration sheet and action-tile assertions. The updated contract then stopped at its assertion for "final int selectedCount".

### Source/test comparison
- Current MainActivity declares confirmBatchUninstall(final List<CloneStore.CloneEntry> all, final boolean[] checked, int selectedCount).
- selectedCount is a plain int parameter; the source does not mark it final.
- The count is only read to render the selected-count confirmation message. There is no need to change the production method signature.

### Bounded test-contract correction
- Change only the test's signature marker from final int selectedCount to int selectedCount.
- Retain the checked-selection loop, bilingual Space/package target list, final destructive warning, cancel/confirm controls, and five-counter runBatchUninstall dispatch.
- Keep the separate batch worker assertion for EngineOperationQueue -> exact requestExactCloneUninstall(entry) -> repository.resumeCloneCleanup(entry.packageName, entry.userId).
- Do not change MainActivity or batch-uninstall behavior.

### Acceptance and safety
- Read back this amendment before editing scripts/test_spaces_cards_ui_contract.py.
- Read back the assertion and confirm it matches the current Java method signature exactly.
- Run the Spaces cards source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real notification or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — Clone Options read-only render contract scope

### Observed failure
Push CI run 47178234928 passed the complete Spaces cards contract, then scripts/test_clone_options_bottom_sheet_visual_contract.py failed its final check labelled "bottom sheet rendering must not mutate CloneStore".

### Current source behavior
- showCloneConfigBottomSheet reads cleanup stage through CloneStore.CleanupStage/getCloneCleanupStage and displays the saved Clone location/device metadata.
- Its Stop action performs a fresh CloneStore.requireCloneOperational check inside EngineOperationQueue immediately before Engine.stopClone. This is an authorization/lifecycle guard; it is not a CloneStore mutation.
- No CloneStore registry/profile/reservation/cleanup mutator is called directly by the bottom-sheet construction method. User-triggered actions delegate to their dedicated repository, Engine or confirmation flows.
- The previous condition rejected any appearance of the text "CloneStore" or "save" in the complete method. It therefore misclassified read-only type references and ordinary "saved location"/"saved metadata" labels as mutations.

### Bounded test-contract correction
- Replace the broad negative condition with an explicit denylist of direct CloneStore mutation APIs in the bottom-sheet method:
  saveAll, upsertClone, removeClone, requestCloneCleanup, finalizeCloneCleanup, and commitReservedClone.
- Retain/require the read-only cleanup-stage use and the exact requireCloneOperational guard in the queued Stop handler.
- Keep the existing action-route, semantic group, locale, accessibility, responsive layout, saved-metadata and no-live-location assertions unchanged.
- Do not remove the Clone operational guard, hide saved metadata, or change MainActivity behavior.

### Acceptance and safety
- Read back this amendment before editing scripts/test_clone_options_bottom_sheet_visual_contract.py.
- Read back the contract and confirm all listed mutators are prohibited while read-only CloneStore lookups and pre-IPC operational guard remain covered.
- Run the Clone Options visual contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real notification or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
