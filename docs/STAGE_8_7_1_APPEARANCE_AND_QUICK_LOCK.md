# Stage 8.7.1 — Appearance preferences and authenticated quick lock

## Scope implemented
- Add a separately persisted AppearanceManager preference with exactly three accepted modes: System, Light, and Dark.
- Apply the saved AppCompat DayNight mode before BaseActivity creation and during Application startup.
- Add light/night color resources and a semantic UiPalette for programmatic screens.
- Update primary screens and card/pill drawables to resolve colors from current day/night resources.
- Add System/Light/Dark selection to Settings while preserving language, About/Compatibility, Security, Permissions, Global Environment, and Pending Reservations entries.
- Add a shared quick-lock header control to Dashboard, Spaces, and Settings; this was subsequently refined to an explicit ON/OFF switch beside the language control (see Stage 8.7.3).

## Security contract
- Quick Lock uses the existing SecurityManager lock state and existing SecurityLockActivity PIN/Pattern verification flow.
- The action first verifies that a PIN or Pattern is configured. If none exists, it directs the user to Security Settings instead of pretending to lock.
- For a configured lock, the action calls SecurityManager.lockSession() synchronously and opens the existing authenticated lock screen.
- No second credential store, bypass path, fake lock indicator, Device Admin escalation, or new exported component is introduced.
- The dedicated lock screen intentionally retains its existing dark high-contrast surface.

## Data and runtime boundaries
- Appearance is stored in a new preference namespace `veyra_appearance_prefs` under `theme_mode`.
- No CloneStore keys, clone package/user identities, clone data, account/session contents, Engine operations, GPS settings, or VPN state are changed.
- No Room migration or persistence cutover is introduced.
- Unsupported/unknown theme values are rejected and fall back to System when read.
- Theme preference commits are checked before AppCompat night mode is changed.

## Automated verification
- `scripts/test_appearance_preferences_quick_lock_contract.py` checks accepted modes, persistence wiring, DayNight palette resources, and that quick lock reuses the existing credential mechanism without touching CloneStore or Engine.
- `AppearanceManagerInstrumentationTest` tests default System behavior, Light/Dark persistence and AppCompat mode application, System reset, invalid-value rejection, malformed preference-type fallback, and restores the original preference after each test.
- Both checks are part of the feature branch CI; Android Instrumentation and Release/Audit must pass before this stage is CI-verified.

## Not yet verified
- Physical-device rendering in Light/Dark/System, including Persian RTL and English LTR, has not been reviewed.
- Quick-lock user-flow validation on a physical device has not yet been performed.
- This is a functional foundation, not a complete visual redesign of every widget or third-party app screen.

## 2026-12-03 — semantic primary-blue resource values

### Observed failure
Push CI run 47179477550 (run #1833) passed the Dashboard navigation and environment-summary contracts, then scripts/test_dashboard_premium_design_contract.py failed because it expected Light primary_blue #245CF7.

### Current source of truth
- app/src/main/res/values/colors.xml defines primary_blue as #1D4ED8.
- app/src/main/res/values-night/colors.xml defines primary_blue as #9CB2FF.
- UiPalette.accent(Context) returns those same Light/Dark values (0xFF1D4ED8 / 0xFF9CB2FF).
- UiPalette.fromLegacyHex maps #245CF7 to the semantic accent for compatibility, but that alias is not the current resource value.
- The rest of the tested page/card/violet values remain aligned with the current resources.

### Bounded test-contract correction
- Update only the two primary_blue resource assertions to the actual Light/Dark resource values #1D4ED8 and #9CB2FF.
- Retain the Light/Dark page, card and violet colors, full light/dark resource parity, semantic UiPalette token coverage, Dashboard hierarchy ordering, clocks, profile/network/security behavior, quick-lock authority and first-frame performance/privacy assertions.
- Do not change colors.xml, values-night/colors.xml, UiPalette, or Dashboard styling to satisfy a stale test value.

### Acceptance and safety
- Read back this amendment before editing scripts/test_dashboard_premium_design_contract.py.
- Read back both expected primary-blue values and confirm they match resources and UiPalette.accent exactly.
- Run the premium Dashboard design contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — Settings header backdrop contract follows semantic theme gradient

### Observed failure
Push CI run 47182201873 passed the Dashboard date/calendar contract and reached scripts/test_appearance_preferences_quick_lock_contract.py, then failed because the test expected the SettingsHubActivity source to contain the resource name bg_settings_wave.

### Current source behavior
- SettingsHubActivity defines headerBackdrop() as a programmatic GradientDrawable.
- The gradient uses Orientation.BL_TR and semantic UiPalette.accentSurface(this), UiPalette.surface(this), and UiPalette.surfaceSecondary(this), so the header responds to the selected Light/Dark/System theme.
- The header applies that drawable using header.setBackground(headerBackdrop()).
- The repository still contains bg_settings_wave.xml and veyra_settings_wave_overlay.xml resources, but SettingsHubActivity does not currently reference those drawable resources. Their presence does not mean they are part of the rendered Settings header.

### Bounded test-contract correction
- Replace the stale assertion for the string bg_settings_wave with scoped assertions on the current headerBackdrop() method:
  - programmatic GradientDrawable with Orientation.BL_TR;
  - all three semantic UiPalette color roles;
  - header.setBackground(headerBackdrop()).
- Keep the DayNight colors, card/ripple resources, semantic palette, collapsible Settings categories, accessibility, language control, authenticated quick-lock, shared navigation, backup placeholder and no-CloneStore/no-Engine mutation checks.
- Do not change the Settings UI, remove the existing wave drawable resources, or claim those assets are currently rendered.

### Acceptance and safety
- Read back this amendment before editing scripts/test_appearance_preferences_quick_lock_contract.py.
- Read back the assertion and confirm it is scoped to the current headerBackdrop implementation and theme tokens.
- Run the Appearance/Quick Lock source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — Settings header semantic-gradient source contract

### Observed failure
Push CI run 47182201873 (run #1843) passed Dashboard date-format verification, then scripts/test_appearance_preferences_quick_lock_contract.py failed because it expected the literal bg_settings_wave drawable name inside SettingsHubActivity.

### Current source behavior
- SettingsHubActivity.addBrandHeader attaches headerBackdrop() to the brand header.
- headerBackdrop() builds a GradientDrawable at runtime with the current semantic palette colors:
  UiPalette.accentSurface(this), UiPalette.surface(this), and UiPalette.surfaceSecondary(this).
- The gradient uses bottom-left to top-right orientation, a 22dp corner radius, and a 1dp semantic border via UiPalette.border(this).
- This runtime construction responds to Light/Dark theme changes and replaces a legacy fixed resource-name expectation. The bg_settings_wave and veyra_settings_wave_overlay resource files still exist, but SettingsHubActivity no longer directly references that drawable.
- The Settings page itself uses UiPalette.page(this), while section and row cards use theme-aware semantic surfaces.
- Appearance preferences, language/quick-lock controls, collapsible Settings categories and future Backup & Restore placeholder remain in the current Settings page.

### Bounded test-contract correction
- Replace the stale assertion that SettingsHubActivity contains bg_settings_wave with assertions that addBrandHeader applies headerBackdrop() and that headerBackdrop():
  1. creates a GradientDrawable;
  2. uses GradientDrawable.Orientation.BL_TR;
  3. includes UiPalette.accentSurface, UiPalette.surface, and UiPalette.surfaceSecondary;
  4. sets the 22dp corner radius;
  5. sets the 1dp UiPalette border.
- Keep the existing theme resource, UiPalette, AppearanceManager, language action, authenticated quick-lock, five-destination navigation, collapsible section accessibility, Backup & Restore placeholder, instrumentation, and no CloneStore/Engine mutation assertions unchanged.
- Do not reintroduce the old static wave drawable or change SettingsHubActivity production styling to satisfy the stale source assertion.

### Acceptance and safety
- Read back this amendment before editing scripts/test_appearance_preferences_quick_lock_contract.py.
- Read back the contract and confirm all semantic gradient components and Light/Dark palette bindings are checked.
- Run the Appearance and authenticated quick-lock source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
