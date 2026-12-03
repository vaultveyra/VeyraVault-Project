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
