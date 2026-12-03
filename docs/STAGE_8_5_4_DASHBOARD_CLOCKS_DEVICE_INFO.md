# Stage 8.5.4 — Dashboard city clocks and device summary

Date: 2026-11-19
Implementation commit: `13645ed9ed586c5b88f1d63caab82789d31763a6`
Contract/CI commits: `f8639776ff4998b69ff3526026b4b0c779126a31`, `5846061706d8026bf89eda8f2f82f300c1d982fb`

## Changes

File: `app/src/main/java/com/veyravault/space/ui/DashboardActivity.java`

- Added live Tehran clock using Android `TextClock` with `Asia/Tehran`.
- Added live New York clock using Android `TextClock` with `America/New_York`.
- Both clocks display seconds and respect the user's 12/24-hour system preference.
- Added a device summary using Android platform fields: manufacturer, model and Android release.
- Added compact density-independent card spacing.

## Preserved behavior

- Clone and Space counts still load asynchronously from the existing Clone registry.
- Existing Dashboard navigation to Spaces, Add App, VPN Status and Settings remains unchanged.
- No IP address is fabricated or displayed. This slice does not implement public-IP lookup.
- VPN status remains the existing read-only Android system VPN transport indicator.
- No Clone/session/account data, profile payload, manifest, network configuration or Room migration changed.

## Regression guard

Added `scripts/test_dashboard_clocks_device_info_contract.py` and wired it into CI. It verifies the explicit time-zone IDs, platform TextClock usage, Android Build device fields and existing dashboard navigation/registry calls.

## Verification status

Static source contract is added; CI and Android Emulator results are pending. The preceding workflow runs failed while starting the hosted emulator (emulator-5554 missing / boot timeout). No physical-device rendering or clock accuracy review has yet been completed.


## 2026-12-03 — New York clock declaration line-wrap contract

### Observed failure
After the semantic primary-blue values were aligned, Push CI run 47180020772 passed the palette assertions and failed while locating the New York clock declaration in scripts/test_dashboard_premium_design_contract.py.

### Current source behavior
- DashboardActivity creates the New York card as View newYorkClock = clockCard(fa ? "نیویورک" : "New York", followed on the next source line by "America/New_York", fa, false);.
- The city label and exact America/New_York time-zone ID are unchanged.
- The test stored the complete invocation as one single-line marker. Its source search therefore failed only because Java wraps the argument list across lines.

### Bounded test-contract correction
- Replace the one-line New York invocation marker with two exact markers: the declaration/city prefix and the subsequent "America/New_York", fa, false); argument line.
- Keep the Tehran clock exact marker, both time-zone IDs, TextClock usage, 12/24-hour formatting, Jalali/Gregorian date formatters and ordered Dashboard hierarchy checks unchanged.
- Do not change DashboardActivity clock city, time-zone, label, date or layout.

### Acceptance and safety
- Read back this amendment before editing scripts/test_dashboard_premium_design_contract.py.
- Read back the contract and confirm both New York marker fragments are present and the exact timezone is still checked.
- Run the premium Dashboard design contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — Dashboard statistics container layout-parameter contract

### Observed failure
After the palette and wrapped New York clock expectations were corrected, Push CI run 47180591791 passed those checks and then failed the Premium Dashboard contract at the expected marker root.addView(stats).

### Current source behavior
- Dashboard builds a responsive horizontal/vertical stats row containing the Clone and Space count cards.
- The row is inserted with root.addView(stats, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)).
- The explicit LayoutParams are required for full-width responsive placement; a bare root.addView(stats) is not the current source spelling.
- The stats row remains between device/network/Global metadata summaries and the read-only Security & Engine status card; the Quick actions heading follows.

### Bounded test-contract correction
- Replace the obsolete root.addView(stats) marker with the exact source prefix root.addView(stats, new LinearLayout.LayoutParams(.
- Keep the order check for clocks, device summary, host network, Global metadata, stats row, Security & Engine card, and Quick actions.
- Retain the responsive pair-layout assertions and all live data, clock, theme, privacy, and performance checks.
- Do not remove the LayoutParams, change Dashboard sizing, or modify the production view hierarchy.

### Acceptance and safety
- Read back this amendment before editing scripts/test_dashboard_premium_design_contract.py.
- Read back the assertion and confirm it matches the current Java call including LayoutParams.
- Run the premium Dashboard design contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — Dashboard clock container layout-parameter contract

### Observed failure
After the stats-row marker was corrected, Push CI run 47181151567 passed the preceding Premium Dashboard palette, clock-city, privacy and component markers, then failed while checking the ordered hierarchy because it expected a bare root.addView(clocks).

### Current source behavior
- The paired Tehran/New York clock container is inserted with root.addView(clocks, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)).
- The explicit width/height parameters preserve the Dashboard's full-width responsive pair layout.
- The clocks remain the first major content row before device information, host network, Global metadata, stats, read-only security/Engine summary, and Quick actions.

### Bounded test-contract correction
- Replace the bare root.addView(clocks) order marker with the exact source prefix root.addView(clocks, new LinearLayout.LayoutParams(.
- Keep the order assertion for every following Dashboard section unchanged.
- Do not remove the LayoutParams, change responsive clock layout, or modify DashboardActivity.

### Acceptance and safety
- Read back this amendment before editing scripts/test_dashboard_premium_design_contract.py.
- Read back the marker and confirm it matches the actual Java layout call.
- Run the premium Dashboard design contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
