#!/usr/bin/env python3
"""Guard the per-clone locale/time-zone runtime integration boundary."""
from pathlib import Path

root = Path("app/src/main/java/com/veyravault/space")
engine = (root / "core/Engine.java").read_text(encoding="utf-8")
vault = (root / "VaultApp.java").read_text(encoding="utf-8")
store = (root / "core/ProfileStore.java").read_text(encoding="utf-8")
callback = (root / "core/CloneProfileLifecycleCallback.java").read_text(encoding="utf-8")
trace = (root / "core/CloneRuntimeTrace.java").read_text(encoding="utf-8")
applier = (root / "core/ProfileRuntimeApplier.java").read_text(encoding="utf-8")
client = (root / "core/ProfileRuntimeClient.java").read_text(encoding="utf-8")
provider = (root / "core/ProfileRuntimeProvider.java").read_text(encoding="utf-8")
status_store = (root / "core/ProfileRuntimeStatusStore.java").read_text(encoding="utf-8")
fingerprint = (root / "core/ProfileRuntimeFingerprint.java").read_text(encoding="utf-8")
process = (root / "core/ProcessUtils.java").read_text(encoding="utf-8")
manifest = Path("app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
instrumentation = Path(
    "app/src/androidTest/java/com/veyravault/space/core/ProfileRuntimeApplierInstrumentationTest.java"
).read_text(encoding="utf-8")
status_instrumentation = Path(
    "app/src/androidTest/java/com/veyravault/space/core/ProfileRuntimeStatusStoreInstrumentationTest.java"
).read_text(encoding="utf-8")

assert "registerCloneProfileLifecycleCallback(this)" in vault

# Guard host Worker initialization and callback registration order.
attach_start = vault.index("protected void attachBaseContext(Context base)")
create_start = vault.index("public void onCreate()")
assert attach_start < create_start
attach_section = vault[attach_start:create_start]
assert "Engine.doAttachBaseContext(this, localized)" in attach_section
create_section = vault[create_start:]
assert create_section.index("Engine.doOnCreate(this)") < create_section.index(
    "Engine.registerCloneProfileLifecycleCallback(this)"
)
assert "ProcessUtils.isBlackBoxWorkerProcess(hostProcessName" in callback
assert "boolean lifecycleCallbackRegistered" in vault
assert vault.index("Engine.doOnCreate(this)") < vault.index(
    "Engine.registerCloneProfileLifecycleCallback(this)"
)
assert "Engine.getProfileLifecycleDiagnostic()" in vault
assert "if (lifecycleCallbackRegistered)" in vault
assert 'Log.i(TAG, "Clone lifecycle callback registered for host process "' in vault
assert 'Log.e(TAG, "Clone lifecycle callback registration failed for host process "' in vault
assert "safeHostProcessName()" in vault
assert "ProcessUtils.currentProcessName(this)" in vault
assert vault.index("ProfileStore.migrateLegacyLocationSettings(this)") < vault.index(
    "Engine.registerCloneProfileLifecycleCallback(this)"
)
assert "addAppLifecycleCallback" in engine
assert "AppLifecycleCallback" in engine
assert "beforeCreateApplication" in callback
assert "ProfileRuntimeClient.resolve" in callback
assert "ProfileRuntimeApplier.applyAndVerify(packageContext, packageName, resolved)" in callback
assert "PROFILE_READBACK_VERIFIED" in callback
assert "PROFILE_READBACK_FAILED" in callback
assert "expectedPackageName.equals(actualPackageName)" in applier
assert "Locale.getDefault()" in applier
assert "readResourceLocaleTag(packageContext)" in applier
assert "TimeZone.getDefault()" in applier
assert "ApplyStatus.APPLIED" in applier
assert "applyAndVerifyRejectsWrongTargetContextWithoutApplyingProfile" in instrumentation
assert "verification.isFullyVerified()" in instrumentation
assert "ProfileStore.resolveStrict" not in callback
assert "ContentResolver().call" in client
assert "METHOD_RESOLVE_CLONE_PROFILE_DOCUMENT" in client
assert "ResolvedDocument resolveDocument(" in client
assert "class ResolvedDocument" in client
assert "Collections.unmodifiableMap" in client
assert "PROFILE_PROVIDER_FAILURE:FIELD_COUNT_MISMATCH" in client
assert "verifyMetadata(item, definition)" in client
assert "document.toRuntimeProfile()" in callback
assert "PROFILE_DOCUMENT_RESOLVED" in callback
assert "PROFILE_DOCUMENT_RESOLVED" in (root / "core/CloneRuntimeTrace.java").read_text(encoding="utf-8")
assert "withRuntimeVerification(verification)" in callback
assert callback.index("applyAndVerify(packageContext, packageName, resolved)") < callback.index("withRuntimeVerification(verification)")
assert "fullSnapshotPromotesOnlyFieldsWithSuccessfulRuntimeReadback" in instrumentation
assert "ProfileResolver.resolveDocuments" in provider
assert "ProfileDocumentResolver.resolveAll" in provider
assert "ProfileStore.readCloneOverrideStrict" in provider
assert "ProfileStore.readGlobalStrict" in provider
assert 'android:exported="false"' in manifest
assert 'android:authorities="${applicationId}.profile-runtime"' in manifest
assert "Binder.getCallingUid() != Process.myUid()" in provider
assert "Binder.getCallingPid()" in provider
auth = provider.split("private static String authorizationFailureCode(", 1)[1].split(
    "static boolean matchesCloneIdentity(", 1
)[0]
assert "Binder.getCallingPid()" in auth
assert "METHOD_VALIDATE_BLACKBOX_WORKER" in auth
assert 'request.putInt("workerPid", callingPid)' in auth
assert 'context.getPackageName() + ".blackbox.SystemCallProvider"' in auth
assert "context.getContentResolver().call(" in auth
assert 'response.getInt("processId", -1) != callingPid' in auth
assert "WORKER_VALIDATION_NO_RESPONSE" in auth
assert "WORKER_VALIDATION_PID_MISMATCH" in auth
assert "WORKER_VALIDATION_SECURITY_EXCEPTION" in auth
assert "safeAuthorizationCode(remote)" in auth
assert "Class.forName(" not in auth
assert "findProcessByPid" not in auth
assert "CALLER_CLONE_IDENTITY_MISMATCH" not in provider
assert provider.index("authorizationFailureCode(context, packageName, userId, null)") < provider.index("ProfileStore.readCloneOverrideStrict")
assert "profileFingerprint" in provider
assert "ProfileRuntimeFingerprint.isValid(profileFingerprint)" in provider
assert "ProfileRuntimeFingerprint" in status_store
assert "currentRuntimeFingerprint" in status_store
assert "revision > currentRevision || !ProfileRuntimeFingerprint.isValid(storedFingerprint)" in status_store
assert 'profile.put("profileFingerprint", profileFingerprint)' in status_store
assert "compute(profile.localeTag, profile.timeZoneId)" in fingerprint
assert "document.runtimeFingerprint" in callback
assert "profileFingerprint" in client
assert "runtimeProviderCallerIdentityRejectsCrossCloneAndUserAndProcess" in instrumentation
assert "matchesCloneIdentity(" in instrumentation
assert "legacyProfileEditsInvalidateReadbackWithoutTypedRevisionChange" in status_instrumentation
assert "cloneReadbacksRemainScopedAndOnlyEffectiveRuntimeChangesInvalidate" in status_instrumentation
assert "ProfileRuntimeStatusStore.record" in status_instrumentation
assert "ProfileRuntimeStatusStore.read" in status_instrumentation
assert "ProcessUtils.isMainProcess(this)" in vault
assert "ProfileStore.migrateLegacyLocationSettings(this)" in vault
assert "Application.getProcessName()" in process
assert "getRunningAppProcesses()" in process
assert "ProfileRuntimeApplier.initializeSystemFallback(this)" in vault
assert "ProfileRuntimeApplier.applySafeDefaults(packageContext)" in callback
callback_start = callback.index("public void beforeCreateApplication(")
callback_end = callback.index("public void beforeApplicationOnCreate(", callback_start)
callback_method = callback[callback_start:callback_end]
safe_defaults_helper = callback[
    callback.index("private void applySafeDefaultsOrFail("):
    callback.index("private boolean isTargetProcess(")
]
worker_gate = "ProcessUtils.isBlackBoxWorkerProcess(hostProcessName, appContext.getPackageName())"
safe_defaults_call = 'applySafeDefaultsOrFail(packageContext, packageName, userId, "before_profile_resolution")'
assert callback_method.index(worker_gate) < callback_method.index(safe_defaults_call)
assert callback_method.index(safe_defaults_call) < callback_method.index("ProfileRuntimeClient.beginRuntimeBinding")
assert callback_method.index("ProfileRuntimeClient.beginRuntimeBinding") < callback_method.index("ProfileRuntimeClient.resolveDocument")
assert 'String profileStage = "safe_defaults"' in callback_method
assert 'profileStage = "begin_binding"' in callback_method
assert 'profileStage = "resolve_document"' in callback_method
assert 'profileStage = "apply_and_verify"' in callback_method
assert 'profileStage = "record_status"' in callback_method
assert 'ProfileRuntimeClient.getLastRuntimeBindingFailureCode()' in callback_method
assert '"stage_" + profileStage + "_reason_" + failureCode' in callback_method
assert "ProfileRuntimeApplier.applySafeDefaults(packageContext)" in safe_defaults_helper
assert "CloneRuntimeTrace.Event.PROFILE_DEFAULTS_APPLY_FAILED" in safe_defaults_helper
assert "VEYRAVAULT_PROFILE_SAFE_DEFAULTS_FAILED" in safe_defaults_helper
assert "ProfileRuntimeApplier.restoreSystemDefaults(packageContext)" not in callback
callback_start = callback.index("public void beforeCreateApplication(")
callback_end = callback.index("public void beforeApplicationOnCreate(", callback_start)
callback_method = callback[callback_start:callback_end]
safe_defaults_helper = callback[
    callback.index("private void applySafeDefaultsOrFail("):
    callback.index("private boolean isTargetProcess(")
]
worker_gate = "ProcessUtils.isBlackBoxWorkerProcess(hostProcessName, appContext.getPackageName())"
safe_defaults_call = 'applySafeDefaultsOrFail(packageContext, packageName, userId, "before_profile_resolution")'
assert callback_method.index(worker_gate) < callback_method.index(safe_defaults_call)
assert callback_method.index(safe_defaults_call) < callback_method.index("ProfileRuntimeClient.beginRuntimeBinding")
assert callback_method.index("ProfileRuntimeClient.beginRuntimeBinding") < callback_method.index("ProfileRuntimeClient.resolveDocument")
assert 'String profileStage = "safe_defaults"' in callback_method
assert 'profileStage = "begin_binding"' in callback_method
assert 'profileStage = "resolve_document"' in callback_method
assert 'profileStage = "apply_and_verify"' in callback_method
assert 'profileStage = "record_status"' in callback_method
assert 'ProfileRuntimeClient.getLastRuntimeBindingFailureCode()' in callback_method
assert '"stage_" + profileStage + "_reason_" + failureCode' in callback_method
assert "CloneRuntimeTrace.Event.PROFILE_DEFAULTS_APPLY_FAILED" in safe_defaults_helper
assert "VEYRAVAULT_PROFILE_SAFE_DEFAULTS_FAILED" in safe_defaults_helper
assert 'SAFE_DEFAULT_LOCALE_TAG = "en-US"' in applier
assert 'SAFE_DEFAULT_TIME_ZONE_ID = "America/New_York"' in applier
assert "fallback.localeTag = SAFE_DEFAULT_LOCALE_TAG" in applier
assert "fallback.timeZoneId = SAFE_DEFAULT_TIME_ZONE_ID" in applier
assert "fallback.locationEnabled = Boolean.TRUE" in applier
assert "fallback.latitude = Double.valueOf(40.7128d)" in applier
assert "fallback.longitude = Double.valueOf(-74.0060d)" in applier
assert "safeFallbackNeverUsesHostLocaleOrTimeZone" in instrumentation
assert "nextCloneBindStartsFromSafeDefaultsWithoutHostOrPreviousCloneLeakage" in instrumentation
assert "packageName.equals(appContext.getPackageName())" in callback

# Correlate each callback milestone to its host :pN worker without conflating
# that host process with the Engine-supplied target process name.
assert 'append(line, "process", processName);' in trace
assert 'append(line, "hostProcess", hostProcessName);' in trace
assert "record(event, packageName, processName, virtualUserId, null, outcome);" in trace
assert "String hostProcessName = currentHostProcessName();" in callback
assert "Engine.getCurrentHostWorkerProcessName(appContext)" in callback
assert "ProcessUtils.currentProcessName(appContext)" not in callback
assert "mainHostCannotBePromotedToBlackBoxWorkerByVirtualizedProcessList" in instrumentation
worker_identity = engine.split("public static String getCurrentHostWorkerProcessName(Context hostContext)", 1)[1].split(
    "public static List<Integer> getKnownVirtualUserIds()", 1
)[0]
assert 'getMethod("isBlackProcess")' in worker_identity
assert 'getMethod("getHostPkg")' in worker_identity
assert 'getMethod("getAppPid")' in worker_identity
assert "ProcessUtils.isBlackBoxWorkerProcess(hostProcessName, appContext.getPackageName())" in callback
assert 'packageName, processName, userId, hostProcessName, "callback_entered"' in callback
assert "hostProcessName, statusSummary(document)" in callback
assert "CloneRuntimeTrace.record(event, hostPackage, null, -1, processName, outcome);" in engine
assert "userId, currentHostProcessName(), \"entered\"" in callback
assert "userId, currentHostProcessName(), \"returned\"" in callback
assert "ProfileRuntimeStatusStore" not in callback
# Locale readback is API-aware: API 24+ uses LocaleList primary entry,
# while API 21-23 retain the deprecated field only inside a guarded fallback.
assert "static Locale readPrimaryLocale(Configuration configuration)" in applier
assert "if (Build.VERSION.SDK_INT >= 24)" in applier
assert "configuration.getLocales()" in applier
assert "locales == null || locales.isEmpty() ? null : locales.get(0)" in applier
assert "return configuration.locale;" in applier
assert "readPrimaryLocale(configuration)" in applier
assert "readPrimaryLocale(Resources.getSystem().getConfiguration())" in applier
assert "Resources.getSystem().getConfiguration().locale" not in applier
assert "primaryLocaleReadbackUsesVersionCompatibleConfigurationAccessor" in instrumentation
assert "Build.VERSION.SDK_INT >= 24" in instrumentation
assert "ProfileRuntimeApplier.readPrimaryLocale(configuration)" in instrumentation
assert "minSdkVersion 21" in Path("app/build.gradle").read_text(encoding="utf-8")
assert "ContentResolver().call" in client
assert "Locale.setDefault(locale)" in applier
assert "TimeZone.setDefault(TimeZone.getTimeZone(profile.timeZoneId))" in applier
assert "systemTimeZoneId" in applier
assert "Intent.ACTION_TIMEZONE_CHANGED" in applier
assert "lastAppliedSystemTimeZone" in applier
assert "Resources resources = packageContext.getResources()" in applier
assert "resources.updateConfiguration(configuration, resources.getDisplayMetrics())" in applier
assert "readCloneOverrideStrict(context, packageName, userId)" in store
assert "readGlobalStrict(context)" in store

# Locale/time-zone changes must not mutate the host process from the launch screen.
assert "Locale.setDefault" not in engine
assert "TimeZone.setDefault" not in engine

print("Clone lifecycle callback registration contract: PASS")
print("Safe isolated defaults before profile IPC contract: PASS")
print("Pre-Application package/user profile resolution contract: PASS")
print("Runtime Provider authenticates virtual callers by Engine PID, package, user and process identity: PASS")
print("Readback status is fingerprinted against effective Typed+Legacy Locale/Time Zone: PASS")
print("Per-Clone runtime readback freshness follows effective Locale/Time Zone values: PASS")
print("Process-scoped locale/time-zone application contract: PASS")
print("API 21–23 legacy locale fallback and API 24+ LocaleList readback contract: PASS")
