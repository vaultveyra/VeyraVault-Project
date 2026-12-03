# Stage 8.4.2 — Global Locale and Time Zone defaults

## Scope
- Add Global BCP-47 Locale and IANA Time Zone defaults to the existing Global Environment screen.
- Show the effective Locale and Time Zone after resolving Global values against safe System fallbacks.
- Save Locale and Time Zone independently through the asynchronous `AsyncCloneRepository.saveGlobalProfile` API.
- Reset one selected Global field through `clearGlobalProfileField`; do not clear sibling fields.
- Validate values before dispatching writes.
- Provide common Locale and Time Zone presets.
- Explain that Global defaults apply only when a Clone has no per-field override and take effect on the Clone's next launch.

## Data and precedence guarantees
- Per-field precedence remains Clone > Global > System.
- Global partial writes set only the supplied field. Existing `ProfileStore.toJson` semantics preserve unspecified siblings.
- Reset removes only `localeTag` or `timeZoneId` from the Global profile.
- Clone override storage is not called by this screen. Existing per-Clone values remain untouched.
- The Locale/Time Zone actions do not call location-hook synchronization or modify Master Mock GPS.
- Existing device metadata, Global location defaults, and Master Mock GPS workflows remain separate and unchanged.
- Room remains inactive. No migration, cutover, or schema change is introduced.

## Verification
- Source-contract checks are added to `scripts/test_global_environment_persistence_ui_contract.py`, which is already wired into CI.
- `AsyncCloneRepositoryInstrumentationTest.globalLocaleAndTimeZoneDefaultsAreFieldScopedAndPreserveCloneOverrides` verifies asynchronous persistence, per-field reset, Clone override preservation, and resolver source selection.
- CI's Android Instrumentation run exercises the added test.
- Physical-device testing with two disposable test Clones remains necessary to confirm third-party app Locale/Time Zone observations; CI emulator success is not a substitute for that test.


## 2026-12-03 — Global Environment field-surface line-wrap contract

### Observed failure
Push CI run 47185039131 (run #1854) passed the Appearance/Quick Lock contract and failed the Settings/detail visual contract at its Global Environment field-surface assertion.

### Current source behavior
- GlobalEnvironmentActivity.styleEnvironmentInput applies its field background using a multi-line call:
  input.setBackground(roundEnvironmentSurface(
      UiPalette.surfaceSecondary(this), UiPalette.border(this)));
- roundEnvironmentSurface creates a GradientDrawable with the supplied semantic fill and border, a 14dp corner radius, and a 1dp stroke.
- The separate environment cards use UiPalette.surfaceElevated(this), a 20dp corner radius, and a 1dp UiPalette border with 2dp elevation.
- The visual contract expected the helper and its two semantic palette arguments as one contiguous single-line substring. The source wraps the arguments across lines; the theme-aware field styling is present.

### Bounded test-contract correction
- Replace the one-line helper-call marker with the exact current multi-line source call, or an equivalent whitespace-tolerant check.
- Keep the separate card-surface assertions for UiPalette.surfaceElevated and UiPalette.border.
- Preserve all Environment card section/control membership, profile data precedence, asynchronous save/reset actions, Master Mock GPS isolation, Clone override isolation, semantic typography and RTL spacing checks.
- Do not change GlobalEnvironmentActivity production styling or collapse the card and field surfaces into one shared color.

### Acceptance and safety
- Read back this amendment before editing scripts/test_settings_detail_visual_system_contract.py.
- Read back the assertion and confirm it verifies the multi-line surfaceSecondary/border call while preserving the elevated card surface contract.
- Run the Settings/detail visual safety source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
