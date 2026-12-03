# Stage 8.8.2 — Tehran Jalali and New York Gregorian Dashboard dates

## Product behavior
- Tehran card displays live local time in a fixed 12-hour format and the Jalali calendar date.
- New York card displays live local time in a fixed 12-hour format and the Gregorian calendar date.
- Both cards use explicit IANA zones: `Asia/Tehran` and `America/New_York`; neither changes the Android device zone or any Clone profile.
- Persian UI localizes date digits; English UI uses ASCII digits.
- Date labels refresh with TextClock minute ticks and are initialized immediately when Dashboard is created.

## Calendar correctness
- Add a pure-Java Jalali converter with no new runtime dependency and no Android API-level dependency.
- Automated test compiles and executes the production Java formatter directly with `javac`/ `java`.
- Cover Nowruz boundaries, leap-year Esfand 30, non-leap Esfand 29, Tehran-vs-New-York date rollover, and Persian digit localization.

## Safety and compatibility
- No CloneStore, Engine, package/user identity, profile, account/session, VPN, manifest, permission, Room schema, or migration changes.
- No network calls or third-party calendar service.
- Existing live TextClock time-zone separation and device metadata remain intact.
- The date utility is additive and uses only Java standard-library APIs available at the app minimum SDK.

## Verification
- `scripts/test_dashboard_date_format_contract.py` compiles and executes the production formatter and checks Dashboard wiring.
- The script is part of GitHub Actions before Android Emulator startup.
- CI Android instrumentation, release build, source audit and APK audit remain required on the exact commit.
- Physical-device visual validation in Persian RTL and English LTR remains outstanding.


## 2026-12-03 — system-preference-aware clock format correction

### Observed failure
Push CI run 47181537451 (run #1841) passed the Premium Dashboard design contract and then failed the date-format contract because it expected the 24-hour pattern hh:mm:ss a.

### Current source behavior
- DashboardActivity sets TextClock format24Hour to HH:mm:ss.
- It sets format12Hour to h:mm:ss a.
- TextClock selects the correct pattern according to the Android user's 12/24-hour system preference.
- A 24-hour pattern must not append an AM/PM marker; the 12-hour pattern keeps the AM/PM marker.
- Both clocks retain their separate IANA time zones: Asia/Tehran and America/New_York. The date formatters continue to provide Jalali Tehran and Gregorian New York dates.

### Bounded test-contract correction
- Replace the stale expected 24-hour format hh:mm:ss a with HH:mm:ss.
- Replace the stale expected 12-hour format hh:mm:ss a with h:mm:ss a.
- Keep timezone, TextClock, date refresh lifecycle, Jalali/Gregorian conversion, leap-year/Nowruz boundary tests and Tehran-vs-New-York rollover assertions unchanged.
- Do not change DashboardActivity clock patterns or impose a fixed 12-hour display. System-selected 12/24-hour preference remains authoritative.

### Acceptance and safety
- Read back this amendment before editing scripts/test_dashboard_date_format_contract.py.
- Read back both clock-pattern assertions and confirm they match DashboardActivity exactly.
- Run the Stage 8.8.2 date-format source/Java contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
