# Stage 8.7.3 — Shared language and immediate-lock header switch

## User-facing behavior
- The language control and immediate-lock switch are placed together in the top header on Spaces, Dashboard, Settings, Launcher Icon & Label, and About.
- Settings no longer places language selection at the bottom of the page.
- The switch has explicit localized states: Persian «باز / قفل» and English «Open / Locked».
- The switch reflects the effective app-session lock state when the screen resumes.

## Security contract
- Turning the switch ON requires an already configured PIN or Pattern, calls the existing SecurityManager.lockSession(), and opens the existing SecurityLockActivity.
- If no PIN or Pattern exists, the switch returns to OFF and directs the user to Security Settings.
- Turning the switch OFF never unlocks the app and never changes credentials; the existing PIN/Pattern verification flow remains the only unlock path.
- The switch state is refreshed after the lock screen returns, so a successful credential verification updates it to OFF.
- The dedicated security lock screen remains independent of the header controls.

## Data and project boundaries
- No CloneStore, clone package/user identity, clone data, account/session contents, Engine, Room migration, VPN, GPS, or Device Admin state is modified.
- No new credential store, exported component, or authentication bypass is introduced.
- The existing PR remains open and Draft; main is not changed.

## Verification
- Extended scripts/test_appearance_preferences_quick_lock_contract.py to require the shared header controls, localized switch states, existing credential verification, lock-state refresh, and the absence of a language section at the bottom of Settings.
- The original CI attempt exposed stale quick-lock method calls in Launcher Icon & Label and About. Both screens are now migrated to the shared header controls, and the static contract includes all five headers. Android instrumentation, source audit, unsigned release compilation, APK audit, and artifact upload remain required.
- Physical-device layout and touch-flow validation in Persian RTL and English LTR remain outstanding.


## 2026-12-03 — Settings consumes the shared responsive header-action builder

### Observed failure
Push CI run 47182887955 passed the Dashboard date/calendar contract and reached the Appearance/Quick Lock contract. It then failed because the test expected SettingsHubActivity to call createLanguageAction(fa) directly.

### Current source behavior
- SettingsHubActivity.addBrandHeader constructs the header's actions container and calls populateResponsiveHeaderActions(actions, fa).
- BaseActivity.populateResponsiveHeaderActions is the shared source of truth. It creates the language action via createLanguageAction(fa), creates the authenticated quick-lock control via createQuickLockControl(fa), and reflows the same View instances between horizontal and stacked layouts based on available width.
- This shared helper is deliberately used by Settings alongside Dashboard, Spaces, Launcher Icon & Label and About, preventing duplicate language and lock controls or divergent behavior.
- SettingsHubActivity therefore does not call createLanguageAction or createQuickLockControl directly.

### Bounded test-contract correction
- Replace the two stale SettingsHubActivity expectations for direct createLanguageAction(fa) and createQuickLockControl(fa) calls with the actual populateResponsiveHeaderActions(actions, fa) call inside addBrandHeader.
- Assert the shared BaseActivity helper itself creates both controls and preserves the responsive reflow behavior.
- Keep the five-screen route/header checks, localized labels, Quick Lock credential authority, no-unlock-on-OFF guarantee, settings collapsible sections, future-backup placeholder, read-only boundaries and theme-aware styling checks.
- Do not duplicate header controls in SettingsHubActivity or change BaseActivity.

### Acceptance and safety
- Read back this amendment before editing scripts/test_appearance_preferences_quick_lock_contract.py.
- Read back SettingsHubActivity and BaseActivity assertions and confirm the screen calls the shared helper while BaseActivity owns both controls.
- Run the Appearance/Quick Lock source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — shared header helper extraction boundary

### Observed failure
Push CI run 47183479617 passed Dashboard date verification, then scripts/test_appearance_preferences_quick_lock_contract.py failed while extracting the shared header-action helper from BaseActivity.

### Source/test comparison
- BaseActivity declares the next method after populateResponsiveHeaderActions as protected View createVeyraBottomNavigation(boolean fa, String selectedTab).
- The source contract used the shorter marker protected View createVeyraBottomNavigation, which did not match the complete declaration string used by its exact source slicing.
- The Settings header itself and shared language/quick-lock behavior are present; the failure is only a method-boundary locator mismatch.

### Bounded test-contract correction
- Change only the end-boundary string used to extract populateResponsiveHeaderActions from BaseActivity so it includes the complete createVeyraBottomNavigation signature, including boolean fa and String selectedTab.
- Keep assertions that Settings delegates to populateResponsiveHeaderActions, and the helper constructs language + authenticated Quick Lock controls, preserves the same View instances, and supports horizontal/compact responsive reflow.
- Keep the existing PIN/Pattern-only unlock, lockSession authority, no-unlock-on-OFF, Settings collapsible section, Appearance persistence, future Backup & Restore, theme palette, and five-route navigation assertions unchanged.
- Do not change BaseActivity or SettingsHubActivity production code.

### Acceptance and safety
- Read back this amendment before editing scripts/test_appearance_preferences_quick_lock_contract.py.
- Read back the source-contract locator and confirm it matches the full Java method signature exactly.
- Run the Appearance and authenticated quick-lock source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
