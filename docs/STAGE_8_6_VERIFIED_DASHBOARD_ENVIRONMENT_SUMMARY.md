# Stage 8.6 — Verified Dashboard environment summary

## Scope
- Preserve the live Tehran and New York clocks, Android host-device summary, and asynchronous Clone/Space counts.
- Add the current Android host-network transport and connectivity validation state.
- Read the last recorded Clone launch asynchronously and validate its exact packageName + userId against the strict Clone registry before displaying its effective profile.
- Resolve supported Locale, Time Zone, and location-policy fields independently using Clone > Global > System.
- Display stored Global brand/model/country/operator values only as metadata, with an explicit disclosure that the pinned Engine does not apply those values to cloned apps.
- Display public IP as Not checked. No external public-IP lookup is performed by the Dashboard.

## Correctness and privacy boundaries
- Host network state is not represented as a per-Clone route or proof of traffic tunneling.
- A detected Android VPN transport is only a host OS network observation; it does not prove that each virtual Clone uses that tunnel.
- Country/operator fields remain stored profile metadata and are not represented as the observed country, SIM state, carrier, or public IP.
- No IP address, VPN endpoint, ping, country, or carrier is fabricated.
- No external IP-check service is called. A future public-IP check must be explicitly user initiated and disclose the external request.
- Last-launch data is shown only when its composite packageName + userId identity is still present in the validated Clone registry.
- The Dashboard performs asynchronous reads only. It does not mutate CloneStore, stop a Clone, clear app data, uninstall a virtual package, or change account/session state.
- No permissions, manifest components, Engine behavior, Room schema, or migration state changed.

## Verification
- scripts/test_dashboard_verified_environment_summary.py checks host-only network labeling, truthful Public IP state, metadata disclosure, asynchronous profile reads, identity validation, per-field resolver use, and non-destructive behavior.
- The test is wired into .github/workflows/build-and-audit.yml.
- Existing Dashboard clock/device-info contract remains enabled.
- CI Android Instrumentation and release build/audit are required before declaring this stage CI-verified.
- Physical-device checks remain required for display accuracy and network transport behavior.


## 2026-12-03 — host network refresh lifecycle contract

### Observed failure
Push CI run 47178604256 passed the Spaces cards and Clone Options visual contracts, then scripts/test_dashboard_verified_environment_summary.py failed because it expected loadHostNetworkSummary(hostNetworkSummary, fa) inside onCreate.

### Current source behavior
- onCreate constructs and assigns hostNetworkSummary after the Dashboard view hierarchy is built.
- onResume checks that hostNetworkSummary is non-null and then calls loadHostNetworkSummary(hostNetworkSummary, LocaleHelper.isPersian(this)).
- loadHostNetworkSummary performs the host ConnectivityManager observation on the dedicated dashboardNetworkExecutor, then posts its result to the UI only if the Activity/view still exists and the generation token is current.
- onPause/onDestroy lifecycle cancellation and generation invalidation prevent stale results from being applied.
- The host network worker is deliberately separate from EngineOperationQueue because it performs Android host-network observation only; Engine-backed diagnostics use the shared EngineOperationQueue in refreshReadOnlyPlatformStatus.
- This is a lifecycle placement change, not loss of the host-network summary.

### Bounded test-contract correction
- Assert that onCreate initializes hostNetworkSummary and does not directly invoke loadHostNetworkSummary or describeHostNetwork.
- Extract onResume and assert it calls loadHostNetworkSummary(hostNetworkSummary, LocaleHelper.isPersian(this)) only after hostNetworkSummary != null.
- Keep the existing asynchronous loader, WeakReference, generation guard, executor shutdown/rejection, and observed ConnectivityManager source assertions.
- Keep the explicit host-only/VPN disclaimer, no-public-IP fabrication, metadata-only Global profile disclosure, exact last-launch Clone identity validation, supported-field resolver precedence, and no data mutation assertions.
- Do not move network observation back into onCreate or into EngineOperationQueue, and do not change Dashboard production lifecycle behavior.

### Acceptance and safety
- Read back this amendment before editing scripts/test_dashboard_verified_environment_summary.py.
- Read back the contract and confirm host-network refresh is tested at onResume while view construction stays non-blocking.
- Run the Stage 8.6 Dashboard source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request, or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — exact Public IP disclosure wording

### Observed failure
After the host-network lifecycle assertion was corrected, Push CI run 47179147825 reached the privacy assertions and failed because the contract expected the phrase "has not sent a public-IP lookup request".

### Current source behavior
- Dashboard currently labels the field "Public IP".
- The displayed value is exactly: "Not checked. No public-IP lookup request has been sent to an external service."
- The wording explicitly states that no external lookup request has been sent; it is more precise than the stale reversed-word-order phrase in the test.
- The existing no-ipify/no hard-coded resolver checks remain valid.

### Bounded test-contract correction
- Replace only the outdated phrase assertion with the exact current UI disclosure string.
- Keep the "Public IP" label, "Not checked" state, no external IP-service marker, no fabricated address, host-only network scope and Global metadata-only disclosure checks unchanged.
- Do not change Dashboard wording or add any external public-IP request.

### Acceptance and safety
- Read back this amendment before editing scripts/test_dashboard_verified_environment_summary.py.
- Read back the assertion and confirm it matches the current Dashboard string exactly.
- Run the Stage 8.6 source contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.


## 2026-12-03 — Persian saved-metadata string parity

### Observed failure
Push CI run 47183839971 passed Dashboard date/calendar and Appearance/Quick Lock contracts, then the three-locale resource parity test failed because the Persian file lacked clone_saved_location and clone_saved_device_identity.

### Source comparison
- Default resources already define both keys with Persian text and the %1$s value placeholder.
- English resources define the same keys with English labels and the same %1$s placeholder.
- values-fa/strings.xml lacked both keys, so Persian screens could fall back to the default resource instead of using an explicit locale entry.
- Dashboard and Clone Options both call getString with these keys to display stored metadata.

### Bounded localization correction
- Add both keys to values-fa/strings.xml using the same Persian text as the default resource:
  - clone_saved_location: موقعیت ذخیره‌شده: %1$s
  - clone_saved_device_identity: هویت دستگاه ذخیره‌شده: %1$s
- Keep the exact resource names and %1$s positional placeholder.
- Do not change default/English wording, coordinate formatting, saved device metadata, location policy or Engine behavior.
- Keep the full default/Persian/English identical-key-set test and XML duplicate checks enabled.

### Acceptance and safety
- Read back this amendment before editing values-fa/strings.xml.
- Read back all three resource files and verify identical key sets, no duplicates, and matching positional placeholders for both keys.
- Run the bilingual resource parity contract in the feature-branch Push workflow.
- No Clone registry, reservation, account, credential, session, token, cookie, app-private data, profile document, real network request or Engine runtime state is accessed or changed.
- Keep main untouched and PR #4 open, Draft, and unmerged.
