#!/usr/bin/env python3
"""Generated-workspace and host-side contract for the split APK install pipeline."""
from pathlib import Path
import importlib.util

root = Path("build_workspace/Bcore/src/main/java/top/niunaijun/blackbox")
manager = (root / "core/system/pm/BPackageManagerService.java").read_text(encoding="utf-8")
bpackage = (root / "core/system/pm/BPackage.java").read_text(encoding="utf-8")
copy = (root / "core/system/pm/installer/CopyExecutor.java").read_text(encoding="utf-8")
installer_service = (root / "core/system/pm/BPackageInstallerService.java").read_text(encoding="utf-8")
compat = (root / "core/system/pm/PackageManagerCompat.java").read_text(encoding="utf-8")
thread = (root / "app/BActivityThread.java").read_text(encoding="utf-8")
facade = (root / "fake/frameworks/BPackageManager.java").read_text(encoding="utf-8")
core = (root / "BlackBoxCore.java").read_text(encoding="utf-8")
native_utils = (root / "utils/NativeUtils.java").read_text(encoding="utf-8")
hcallback = (root / "fake/service/HCallbackProxy.java").read_text(encoding="utf-8")
system_provider_stub = Path("build_workspace/Bcore/src/main/java/top/niunaijun/blackbox/fake/service/context/providers/SystemProviderStub.java").read_text(encoding="utf-8")
content_provider_stub = Path("build_workspace/Bcore/src/main/java/top/niunaijun/blackbox/fake/service/context/providers/ContentProviderStub.java").read_text(encoding="utf-8")
provider_delegate = Path("build_workspace/Bcore/src/main/java/top/niunaijun/blackbox/fake/delegate/ContentProviderDelegate.java").read_text(encoding="utf-8")
proxy_manifest = (root / "proxy/ProxyManifest.java").read_text(encoding="utf-8")
activity_manager_proxy = (root / "fake/service/IActivityManagerProxy.java").read_text(encoding="utf-8")

proxy_method = proxy_manifest.split("public static boolean isProxy(String msg)", 1)[1].split(
    "public static String getBindProvider()", 1
)[0]
assert "VEYRAVAULT_PROFILE_RUNTIME_PROVIDER_PASSTHROUGH" in proxy_method
assert 'String hostPackage = BlackBoxCore.getHostPkg();' in proxy_method
assert '(hostPackage + ".profile-runtime").equals(msg)' in proxy_method
assert "msg.endsWith(\".profile-runtime\")" not in proxy_method
provider_hook = activity_manager_proxy.split('@ProxyMethod("getContentProvider")', 1)[1].split(
    '@ProxyMethod("startService")', 1
)[0]
assert provider_hook.index("ProxyManifest.isProxy((String) auth)") < provider_hook.index("resolveContentProvider(")

# BlackBox owns its live ProcessRecord map inside the dedicated :black service
# process. The host ProfileRuntimeProvider must query that service, not reflect
# BProcessManagerService.get() in the default app process (a different singleton).
system_provider = Path(
    "build_workspace/Bcore/src/main/java/top/niunaijun/blackbox/core/system/SystemCallProvider.java"
).read_text(encoding="utf-8")
blackbox_manifest = Path("build_workspace/Bcore/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
blackbox_strings = Path("build_workspace/Bcore/src/main/res/values/strings.xml").read_text(encoding="utf-8")
host_profile_provider = Path(
    "app/src/main/java/com/veyravault/space/core/ProfileRuntimeProvider.java"
).read_text(encoding="utf-8")
prepare_script = Path("scripts/prepare_workspace.py").read_text(encoding="utf-8")
assert "patch_system_call_provider_worker_identity(WORKSPACE)" in prepare_script
assert "VEYRAVAULT_AUTHENTICATE_WORKER_PID_IN_BLACKBOX_SERVICE" in system_provider
assert "VEYRA_VALIDATE_WORKER" in system_provider
assert "BProcessManagerService.get().findProcessByPid(workerPid)" in system_provider
assert "record.getPackageName()" in system_provider
assert "record.userId" in system_provider
assert "record.processName" in system_provider
assert "response.putInt(\"processId\", workerPid)" in system_provider
assert "isDefaultHostProcessCaller(context, hostCallerPid)" in system_provider
assert "hostPackage.equals(process.processName)" in system_provider
assert "process.uid == Process.myUid()" in system_provider
assert system_provider.count("public Cursor query(") == 1
assert system_provider.count("public Bundle call(") == 1
system_provider_manifest = blackbox_manifest.split(
    'android:name="top.niunaijun.blackbox.core.system.SystemCallProvider"', 1
)[1].split("</provider>", 1)[0]
assert 'android:process="@string/black_box_service_name"' in system_provider_manifest
assert '<string name="black_box_service_name">:black</string>' in blackbox_strings
host_auth = host_profile_provider.split("private static String authorizationFailureCode(", 1)[1].split(
    "static boolean matchesCloneIdentity(", 1
)[0]
assert 'context.getPackageName() + ".blackbox.SystemCallProvider"' in host_auth
assert "METHOD_VALIDATE_BLACKBOX_WORKER" in host_auth
assert 'request.putInt("workerPid", callingPid)' in host_auth
assert 'response.getInt("processId", -1) != callingPid' in host_auth
assert "WORKER_VALIDATION_NO_RESPONSE" in host_auth
assert "WORKER_VALIDATION_PID_MISMATCH" in host_auth
assert "safeAuthorizationCode(remote)" in host_auth
assert "Class.forName(" not in host_auth
assert "findProcessByPid" not in host_auth

def extract_java_method(source, signature):
    assert source.count(signature) == 1, "expected exactly one generated Core method: " + signature
    start = source.index(signature)
    opening = source.index("{", start + len(signature))
    depth = 0
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start:index + 1]
    raise AssertionError("unbalanced generated Core method: " + signature)

core_attach = extract_java_method(core, "public void doAttachBaseContext(Context context,")
core_create = extract_java_method(core, "public void doCreate()")
assert "VEYRAVAULT_DEFER_HOOK_MANAGER_UNTIL_POST_PROVIDER_PUBLISH" in core_attach
assert "HookManager.get().init()" not in core_attach
assert "VEYRAVAULT_POST_PROVIDER_HOOK_INIT" in core_create
assert "HookManager.get().init()" in core_create
assert core_create.index("HookManager.get().init()") < core_create.index("ensureBlackProcessInitialized()")
assert 'mVeyraHookInitStatus = "COMPLETED"' in core_create
assert "VEYRAVAULT_POST_PROVIDER_HOOK_INIT_COMPLETE" in core_create

# The remote Worker bind request is posted to the same main Handler that runs
# Application.onCreate, then waits. Therefore target Application binding cannot
# overtake the deferred HookManager initialization in doCreate().
worker_bind = extract_java_method(
    thread, "public void bindApplication(final String packageName, final String processName)"
)
assert "Looper.myLooper() != Looper.getMainLooper()" in worker_bind
assert "BlackBoxCore.get().getHandler().post" in worker_bind
assert "handleBindApplication(packageName, processName)" in worker_bind
assert "conditionVariable.block()" in worker_bind
assert "VEYRAVAULT_SPLIT_EXECUTOR_STAGE_DIAGNOSTICS" in installer_service
assert "VEYRAVAULT_SPLIT_EXECUTOR_START" in installer_service
assert "VEYRAVAULT_SPLIT_EXECUTOR_RESULT" in installer_service
assert "VEYRAVAULT_SPLIT_EXECUTOR_FAILURE" in installer_service
assert "failure instanceof Error" in installer_service
assert "failure.getClass().getName(), failure);" in installer_service
assert "VEYRAVAULT_SPLIT_APK_INSTALL" in manager
assert "VEYRAVAULT_SPLIT_INSTALL_FAILURE" in manager
assert 'android.util.Log.e("VeyraSplitInstall", "VEYRAVAULT_SPLIT_INSTALL_FAILURE:' in manager
assert 'veyraInstallStage = "parse base and split manifests";' in manager
assert 'veyraInstallStage = "validate complete split cluster and ABI";' in manager
assert 'veyraInstallStage = "register parsed package settings";' in manager
assert 'veyraInstallStage = "run package installer executors";' in manager
assert "+ t.getClass().getName(), t);" in manager
assert "validateSplitPackageDirectory" in manager
assert "isSplitPackageAbiSupported" in manager
assert "PackageParser.Package aPackage = parserApk(apkFile.getAbsolutePath());" in manager
assert "PackageParserCompat.parsePackage(parser, packageInput, 0)" in manager
# The compatibility bridge call above is the exact parser contract; do not pin
# a textual hidden-framework signature that varies between Engine API adapters.
assert "readSplitNameFromApk" in manager
assert "BRAssetManager.get(assets).addAssetPath" in manager
assert 'openXmlResourceParser(cookie.intValue(), "AndroidManifest.xml")' in manager
assert "if (manifestAssets != null)" in manager
assert "manifestAssets.close();" in manager
assert "parsed.applicationInfo.splitSourceDirs = splitPaths.clone();" in manager
assert "parsed.applicationInfo.splitPublicSourceDirs = splitPaths.clone();" in manager
assert 'getField("splitNames")' in manager
assert "aPackage.splitCodePaths" not in manager
assert "parsed.baseCodePath" not in manager
assert "VEYRAVAULT_SPLIT_BASE_CODE_PATH_FROM_APPLICATION_INFO" in bpackage
assert "this.baseCodePath = aPackage.applicationInfo == null ? null : aPackage.applicationInfo.sourceDir;" in bpackage
assert "aPackage.baseCodePath" not in bpackage
assert "VEYRAVAULT_SIGNING_HISTORY_FIELD_COMPAT" in bpackage
assert 'getDeclaredField("pastSigningCertificates")' in bpackage
assert "return signingDetails.signatures;" in bpackage
assert "signingDetails.pastSigningCertificates" not in bpackage
assert "VEYRAVAULT_SAFE_ACTIVITY_HANDLER_MESSAGE_CODES" in hcallback
callback_handler = extract_java_method(hcallback, "public boolean handleMessage(@NonNull Message msg)")
assert 'isHandlerMessage(msg, "EXECUTE_TRANSACTION",' in callback_handler
assert 'isHandlerMessage(msg, "LAUNCH_ACTIVITY",' in callback_handler
assert 'isHandlerMessage(msg, "CREATE_SERVICE",' in callback_handler
assert "BRActivityThreadH.get().EXECUTE_TRANSACTION()" not in callback_handler
assert "BRActivityThreadH.get().LAUNCH_ACTIVITY()" not in callback_handler
assert "BRActivityThreadH.get().CREATE_SERVICE()" not in callback_handler
assert "catch (Throwable unavailable)" in hcallback
assert "android.app.servertransaction.ClientTransaction" in hcallback
assert "android.app.ActivityThread$CreateServiceData" in hcallback
assert "VEYRAVAULT_SYSTEM_PROVIDER_CALLER_IDENTITY" in system_provider_stub
system_provider_stub_invoke = extract_java_method(
    system_provider_stub, "public Object invoke(Object proxy, Method method, Object[] args) throws Throwable"
)
assert "mAppPkg = appPkg;" in system_provider_stub
assert "BActivityThread.getAppPackageName()" in system_provider_stub_invoke
assert "method.getParameterTypes()[0] == String.class" in system_provider_stub_invoke
assert "virtualPackage.equals(args[0])" in system_provider_stub_invoke
assert "args[0] = hostPackage;" in system_provider_stub_invoke
assert "BlackBoxCore.getHostPkg()" in system_provider_stub_invoke
assert "VEYRAVAULT_SYSTEM_PROVIDER_CALL_INTERCEPTED" in system_provider_stub_invoke
assert "VEYRAVAULT_CONTENT_PROVIDER_CALL_IDENTITY_FALLBACK" in content_provider_stub
content_provider_stub_invoke = extract_java_method(
    content_provider_stub, "public Object invoke(Object proxy, Method method, Object[] args) throws Throwable"
)
assert "mAppPkg = appPkg;" in content_provider_stub
assert "BActivityThread.getAppPackageName()" in content_provider_stub_invoke
assert "method.getParameterTypes()[0] == String.class" in content_provider_stub_invoke
assert "virtualPackage.equals(args[0])" in content_provider_stub_invoke
assert "args[0] = hostPackage;" in content_provider_stub_invoke
assert "VEYRAVAULT_PROVIDER_WRAPPER_SELECTED" in provider_delegate
assert "VEYRAVAULT_SYSTEM_PROVIDER_UPDATE_ALREADY_WRAPPED" in provider_delegate
assert "VEYRAVAULT_SYSTEM_PROVIDER_WRAPPER_PRESERVATION" in provider_delegate
delegate_init = extract_java_method(provider_delegate, "public static void init()")
assert "isSystemProviderAuthority(mNames)" in delegate_init
assert "boolean systemProvider = isSystemProviderAuthority(mNames)" in delegate_init
assert "new SystemProviderStub().wrapper(provider, BlackBoxCore.getHostPkg())" in delegate_init
assert "new ContentProviderStub().wrapper(provider, BlackBoxCore.getHostPkg())" in delegate_init
assert "resolver = BlackBoxCore.getContext().getContentResolver()" in delegate_init
assert 'resolver.call(Uri.parse("content://settings")' in delegate_init
assert 'primeAndWrapSettingsCache("system", systemCache, resolver)' in delegate_init
assert 'primeAndWrapSettingsCache("secure", secureCache, resolver)' in delegate_init
assert 'primeAndWrapSettingsCache("global", globalCache, resolver)' in delegate_init
settings_cache_helper = extract_java_method(
    provider_delegate,
    "private static void primeAndWrapSettingsCache(String namespace, Object cache, android.content.ContentResolver resolver)",
)
assert "SystemClock.elapsedRealtimeNanos()" in settings_cache_helper
assert 'Settings.System.getString(resolver, probeName)' in settings_cache_helper
assert 'Settings.Secure.getString(resolver, probeName)' in settings_cache_helper
assert 'Settings.Global.getString(resolver, probeName)' in settings_cache_helper
assert "BRSettingsNameValueCacheOreo.get(cache).mProviderHolder()" in settings_cache_helper
assert "BRSettingsContentProviderHolder.get(holder).mContentProvider()" in settings_cache_helper
assert "BRSettingsContentProviderHolder.get(holder)._set_mContentProvider(wrapped)" in settings_cache_helper
assert "BRSettingsNameValueCache.get(cache).mContentProvider()" in settings_cache_helper
assert "provider = (IInterface) BRSettingsNameValueCache.get(cache).mContentProvider();" in settings_cache_helper
assert "BRSettingsNameValueCache.get(cache)._set_mContentProvider(wrapped)" in settings_cache_helper
assert "new SystemProviderStub().wrapper(" in settings_cache_helper
assert "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_WRAPPED" in settings_cache_helper
assert "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_FAILURE" in settings_cache_helper
assert "Proxy.getInvocationHandler(provider)" in settings_cache_helper
assert "isVeyraProviderStub(provider)" in settings_cache_helper
assert "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_READBACK_VERIFIED" in settings_cache_helper
system_wrapper_guard = extract_java_method(
    provider_delegate, "private static boolean isSystemProviderStub(IInterface provider)"
)
assert "Proxy.getInvocationHandler(provider) instanceof SystemProviderStub" in system_wrapper_guard
clear_provider_cache = extract_java_method(
    provider_delegate, "private static void clearContentProvider(Object cache)"
)
assert "isSystemProviderStub(current)" in clear_provider_cache
assert "VEYRAVAULT_SETTINGS_CACHE_PROVIDER_PRESERVED" in clear_provider_cache
assert "BRSettingsContentProviderHolder.get(holder)._set_mContentProvider(null)" in clear_provider_cache
delegate_helper = extract_java_method(
    provider_delegate, "private static boolean isSystemProviderAuthority(String[] authorities)"
)
assert "for (String authority : authorities)" in delegate_helper
assert '"settings".equals(authority)' in delegate_helper
assert '"media".equals(authority)' in delegate_helper
assert '"telephony".equals(authority)' in delegate_helper
provider_wrapper_guard = extract_java_method(
    provider_delegate, "private static boolean isVeyraProviderStub(IInterface provider)"
)
assert "Proxy.isProxyClass(provider.getClass())" in provider_wrapper_guard
assert "handler instanceof SystemProviderStub" in provider_wrapper_guard
assert "handler instanceof ContentProviderStub" in provider_wrapper_guard
assert "parsed.applicationInfo.sourceDir = canonicalBase.getPath();" in manager
assert "parsed.applicationInfo.publicSourceDir = canonicalBase.getPath();" in manager
assert "BASE_MANIFEST_MISSING" in manager
assert "BASE_MANIFEST_DUPLICATE" in manager
assert "VEYRAVAULT_SPLIT_CLUSTER_REJECTED" in manager
assert "CLUSTER_PART_COUNT_MISMATCH" in manager
assert "DECLARED_SPLIT_COUNT_MISMATCH" in manager
assert "SPLIT_NAME_PATH_MAPPING_INVALID" in manager
assert "aPackage.splitNames" not in manager
assert 'getDeclaredField("splitCodePaths")' not in manager
assert 'getDeclaredField("splitNames")' not in manager
assert '"parsePackageLite"' not in manager
assert 'getField("splitDependencies")' not in manager
assert "PackageParserCompat.collectCertificates(parser, aPackage, 0);" in manager
assert "VEYRAVAULT_SPLIT_PARSER_FAILURE" in manager
assert 'parserStage = "parse package or split cluster";' in manager
assert "VEYRAVAULT_SPLIT_CLUSTER_VALIDATED" in manager
assert "VEYRAVAULT_SPLIT_CLUSTER_VALIDATION_FAILURE" in manager
assert 'parserStage = "read split cluster paths and names";' not in manager
assert 'parserStage = "collect package and split certificates";' in manager
assert 'android.util.Log.e("VeyraSplitParser"' in manager
assert "isPackageAbiSupported" in manager
assert "getEnginePrimaryAbi" in manager
engine_abi_validator = extract_java_method(
    manager, "private boolean isPackageAbiSupported(List<File> packageParts)"
)
assert "for (File part : packageParts)" in engine_abi_validator
assert "Set<String> partAbis = new HashSet<String>()" in engine_abi_validator
assert "allPartsSupportArm64 &= partSupportsArm64" in engine_abi_validator
assert "allPartsSupportArm32 &= partSupportsArm32" in engine_abi_validator
native_copy_method = extract_java_method(
    native_utils,
    "public static void copyNativeLib(File apk, File nativeLibDir) throws Exception",
)
assert "VEYRAVAULT_PROCESS_ABI_NATIVE_EXTRACTION" in native_copy_method
assert "BlackBoxCore.is64Bit()" in native_copy_method
assert 'String processAbi = process64Bit ? "arm64-v8a" : "armeabi-v7a";' in native_copy_method
assert native_copy_method.index("BlackBoxCore.is64Bit()") < native_copy_method.index(
    "findAndCopyNativeLib(zipfile, processAbi, nativeLibDir)"
)
assert 'if (!copied && !process64Bit)' in native_copy_method
assert 'findAndCopyNativeLib(zipfile, "armeabi", nativeLibDir)' in native_copy_method
assert "Build.CPU_ABI" not in native_copy_method
assert "No native libraries match the Engine process ABI" in native_copy_method
assert "copyPackageNativeLibraries(packageParts, generationLibraryDirectory)" in copy
assert "publishNativeLibraryDirectory(" in copy
assert "BEnvironment.getAppLibDir(ps.pkg.packageName)" in copy
assert "ps.pkg.applicationInfo.nativeLibraryDir" in copy
assert "verifyNativeLibraryDirectory(" in copy
assert "backup.renameTo(destinationDirectory)" in copy
assert 'new File(canonicalVirtualRoot, "data/app")' in copy
assert "canonicalAppsRoot.equals(canonicalAppParent)" in copy
assert 'canonicalGeneration.getName().startsWith("generation-")' in copy
assert "canonicalCodeRoot.equals(canonicalGeneration.getParentFile().getCanonicalFile())" in copy
assert "expectedDestination.equals(canonicalDestination)" in copy
assert "appDirectory.getAbsoluteFile().equals(canonicalApp)" not in copy
assert "sourceDirectory.getAbsoluteFile().equals(canonicalSource)" not in copy
assert 'new File(canonicalApp, ".lib-next-" + UUID.randomUUID())' in copy
assert 'new File(canonicalApp, ".lib-backup-" + UUID.randomUUID())' in copy
assert "stagingDirectory.renameTo(generationDirectory)" in copy
assert copy.index("stagingDirectory.renameTo(generationDirectory)") < copy.index("publishNativeLibraryDirectory(")
assert "FileUtils.deleteDir(BEnvironment.getAppDir" not in copy
assert "addAssetPath(splitPath)" in compat
assert "dexPath.append(File.pathSeparator)" in thread
assert "VEYRAVAULT_SPLIT_PM_READY" in facade
assert "awaitInstallService()" in facade
assert "PACKAGE_MANAGER_SERVICE_UNAVAILABLE" in facade
facade_install = extract_java_method(
    facade, "public InstallResult installPackageAsUser(String file, InstallOption option, int userId)"
)
assert "!new File(file).isDirectory()" in facade_install
assert facade_install.index("!new File(file).isDirectory()") < facade_install.index("getPackageArchiveInfo")
assert "CopyExecutor failed at stage" in copy
assert 'android.util.Log.e("VeyraSplitInstall"' in copy
assert 'String stage = "validate source and split paths";' in copy
assert 'stage = "extract native libraries from Base and Split APKs";' in copy
assert 'stage = "publish native-library directory";' in copy
assert "return getService().installPackageAsUser(file, option, userId);" not in facade
core_guard_index = core.index("VEYRAVAULT_SPLIT_CORE_DIRECTORY_GUARD")
core_directory_check = core.index("if (apk.isDirectory())", core_guard_index)
core_archive_probe = core.index("getPackageArchiveInfo", core_guard_index)
assert core_guard_index < core_directory_check < core_archive_probe

e2e_test = Path("app/src/androidTest/java/com/veyravault/space/core/SplitApkEngineEndToEndInstrumentationTest.java").read_text(encoding="utf-8")
assert "top.niunaijun.blackbox.proxy.ProxyManifest" in e2e_test
assert 'appendField(report, coreClass, core, "sContext")' in e2e_test
assert 'appendField(report, coreClass, core, "mServices")' in e2e_test
assert "cursor.getSuperclass()" in e2e_test

debug_manifest = Path("app/src/debug/AndroidManifest.xml").read_text(encoding="utf-8")
generated_gradle = Path("build_workspace/app/build.gradle").read_text(encoding="utf-8")
assert 'android:name="top.niunaijun.blackbox.app.LauncherActivity"' in debug_manifest
assert 'android:hardwareAccelerated="${debugLauncherHardwareAcceleration}"' in debug_manifest
assert "debugLauncherHardwareAcceleration: veyraSplitE2E ? 'false' : 'true'" in generated_gradle

app = Path("app/src/main/java/com/veyravault/space/core")
preflight = (app / "NativeAbiPreflight.java").read_text(encoding="utf-8")
policy = (app / "NativeAbiPolicy.java").read_text(encoding="utf-8")
engine = (app / "Engine.java").read_text(encoding="utf-8")
assert "public static Result evaluateParts(" in policy
assert "List<Set<String>> nativeAbisByPart" in policy
assert "allPartsSupportArm64" in policy and "allPartsSupportArm32" in policy
assert "scanInstalledApkSet(info)" in preflight
assert "final List<Set<String>> nativeAbisByPart" in preflight
assert "unionNativeAbis(nativeAbisByPart)" in preflight
assert "NativeAbiPolicy.evaluateParts(" in preflight
assert "String physicalAbi = diagnosticSnapshot.primaryAbi" in preflight
assert 'if ("arm64-v8a".equals(physicalAbi)) return "armeabi-v7a";' in preflight
assert 'if ("armeabi-v7a".equals(physicalAbi)) return "arm64-v8a";' in preflight
assert "validateSplitMetadata(info, splitCount)" in preflight
assert "UnsupportedSplitTopologyException" not in preflight
assert "NativeAbiPolicy.unsupportedSplitDependencies()" not in preflight
assert "splitDependencies" not in preflight
assert "validateSplitDependencyGraph(info, splitCount)" not in preflight
assert "FileUtils" not in preflight
assert "resolveHostPrimaryAbi()" in preflight
assert "Build.SUPPORTED_32_BIT_ABIS" in preflight
assert "Build.SUPPORTED_64_BIT_ABIS" in preflight
assert "cacheDirectory.mkdirs()" in preflight
assert "isDescendantOf(cache, appDataRoot)" in preflight
assert "SNAPSHOT_CACHE_CREATE_FAILED" in preflight
assert "prepareInstallSource(Context context, String packageName, Result preflight)" in preflight
assert "discardInstallSource(Context context, File cluster)" in preflight
assert "if (splitCount > 0) return new Result(Decision.REJECT_SPLIT_APK);" not in policy
assert "NativeAbiPreflight.prepareInstallSource(context, pkg, preflight)" in engine
assert 'getMethod("installPackageAsUser", File.class, int.class)' in engine
assert "NativeAbiPreflight.discardInstallSource(context, splitInput)" in engine
assert "PREFLIGHT_SPLIT_METADATA_INVALID" in preflight
assert "PREFLIGHT_APK_ARCHIVE_SCAN_FAILED" in preflight
assert "SNAPSHOT_PACKAGE_CHANGED_DURING_COPY" in preflight
assert "SNAPSHOT_COPY_OR_VALIDATION_FAILED" in preflight
assert "cacheDirectory.getAbsoluteFile().equals(cache)" not in preflight
assert "getLastSnapshotDiagnostic()" in engine
assert "NATIVE_ABI_PREFLIGHT_SPLIT_SNAPSHOT_FAILED:" in engine

# The E2E device spec uses bounded read-only property queries. It prefers the
# emulator density property and uses the Android product density only as a
# read-only fallback; it never invokes WindowManager shell services or guesses DPI.
workflow = Path(".github/workflows/split-apk-engine-e2e.yml").read_text(encoding="utf-8")
native_abi_test = Path(
    "app/src/androidTest/java/com/veyravault/space/core/NativeNeonPolicyInstrumentationTest.java"
).read_text(encoding="utf-8")
assert "mismatchedNativeAbisAcrossBaseAndFeatureAreRejected" in native_abi_test
assert "alternateRuntimeIsSelectedOnlyWhenEveryNativePartSupportsIt" in native_abi_test
# The AVD config is the pre-boot source for the bundletool density; the
# device spec is not created by querying an emulator before boot.
assert 'density = int(config.get("hw.lcd.density", "0"))' in workflow
assert "if density <= 0:" in workflow
assert '"screenDensity": density' in workflow
assert '"supportedLocales": ["en-US"]' in workflow
assert 'DENSITY_RAW="$(adb shell getprop qemu.sf.lcd_density' in workflow
assert 'DENSITY_RAW="$(adb shell getprop ro.sf.lcd_density' in workflow
assert "EXPECTED_DENSITY=" in workflow
assert "EXPECTED_LOCALE=" in workflow
assert 'adb shell wm density' not in workflow
assert "Override density:" not in workflow

# The real Split E2E also verifies diagnostic coverage for the per-Clone profile IPC path.
callback = (app / "CloneProfileLifecycleCallback.java").read_text(encoding="utf-8")
client = (app / "ProfileRuntimeClient.java").read_text(encoding="utf-8")
e2e_test = Path("app/src/androidTest/java/com/veyravault/space/core/SplitApkEngineEndToEndInstrumentationTest.java").read_text(encoding="utf-8")
assert "ProfileRuntimeClient.beginRuntimeBinding(" in callback
assert "appContext, packageName, userId, processName, processBindingToken" in callback
assert "ProfileRuntimeClient.getLastRuntimeBindingFailureCode()" in callback
assert 'String profileStage = "safe_defaults"' in callback
assert '"stage_" + profileStage + "_reason_" + failureCode' in callback
assert 'lastRuntimeBindingFailureCode = "NO_RESPONSE"' in client
assert 'lastRuntimeBindingFailureCode = "PID_MISMATCH"' in client
assert 'lastRuntimeBindingFailureCode = "IPC_SECURITY_EXCEPTION"' in client
assert 'ProfileRuntimeStatusStore.read(context, PACKAGE, cloneUserId)' in e2e_test
assert 'profileStatus.current' in e2e_test
assert 'ProfileFieldRegistry.ApplyStatus.APPLIED' in e2e_test

# Provider authorization failures must remain fail-closed but identify the exact
# boundary that rejected the Binder caller; do not collapse every failure into
# a generic Clone identity mismatch.
provider = (app / "ProfileRuntimeProvider.java").read_text(encoding="utf-8")
assert "authorizationFailureCode(" in provider and "userId, expectedProcessName)" in provider
assert "WORKER_VALIDATION_NO_RESPONSE" in provider
assert "WORKER_VALIDATION_PID_MISMATCH" in provider
assert "WORKER_VALIDATION_SECURITY_EXCEPTION" in provider
assert "WORKER_VALIDATION_RUNTIME_EXCEPTION" in provider
assert "safeAuthorizationCode(remote)" in provider
assert "isAuthorizedCaller(" not in provider
assert provider.count("authorizationFailureCode(") == 4
assert "INVALID_STATUS_BINDING_REQUEST" in provider
assert "INVALID_BINDING_REQUEST" in provider
assert "WORKER_VALIDATION_PID_MISMATCH" in provider
assert "PROFILE_PROCESS_BOUNDARY_REJECTED" in callback

# Applying the patch twice must not mutate the already-generated workspace.
patch_path = Path("scripts/patch_engine_split_apk_install.py")
spec = importlib.util.spec_from_file_location("patch_engine_split_apk_install", patch_path)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)
module.apply("build_workspace")

# The :black worker-authentication patch must be safe to reapply to the generated Engine.
prepare_spec = importlib.util.spec_from_file_location(
    "prepare_workspace_contract", Path("scripts/prepare_workspace.py")
)
prepare_module = importlib.util.module_from_spec(prepare_spec)
assert prepare_spec.loader is not None
prepare_spec.loader.exec_module(prepare_module)
system_provider_path = Path(
    "build_workspace/Bcore/src/main/java/top/niunaijun/blackbox/core/system/SystemCallProvider.java"
)
system_provider_before = system_provider_path.read_bytes()
prepare_module.patch_system_call_provider_worker_identity("build_workspace")
assert system_provider_path.read_bytes() == system_provider_before

print("PASS: split APKs are parsed as a cluster, snapshotted, validated, stored, loaded and exposed to resources.")
print("PASS: generated Engine patch is idempotent and preserves the immutable active package generations.")
print("PASS: valid isolated-split graphs are no longer blanket-rejected; PackageParser validates cluster metadata.")
print("NOTE: CI source/compile tests do not replace physical testing of split-enabled third-party apps.")

# The real Split E2E fixture deliberately exposes both CATEGORY_INFO and CATEGORY_LAUNCHER.
# The virtual Engine must resolve the ordinary launcher Activity, never the diagnostic entry.
fixture_manifest = Path("tests/split-apk-fixture/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
fixture_info = Path("tests/split-apk-fixture/app/src/main/java/com/veyravault/splitfixture/InfoActivity.java").read_text(encoding="utf-8")
assert 'android:name=".MainActivity"' in fixture_manifest
assert 'android:name=".PreferredLauncherAlias"' in fixture_manifest
assert 'android:targetActivity=".MainActivity"' in fixture_manifest
assert 'android:name=".InfoActivity"' in fixture_manifest
assert 'android.intent.category.LAUNCHER' in fixture_manifest
assert 'android.intent.category.INFO' in fixture_manifest
assert "INFO_DIAGNOSTIC_SHOULD_NOT_LAUNCH" in fixture_info
assert "getLaunchIntentForPackage" in e2e_test
assert 'PACKAGE + ".PreferredLauncherAlias"' in e2e_test
assert "Intent.CATEGORY_LAUNCHER" in e2e_test
assert "Intent.CATEGORY_INFO" in e2e_test

# The real AAB must contain ARM64 JNI libraries in both the base and dynamic feature
# modules. The Engine must extract both from the complete selected APK cluster.
fixture_app_gradle = Path("tests/split-apk-fixture/app/build.gradle").read_text(encoding="utf-8")
fixture_feature_gradle = Path("tests/split-apk-fixture/feature/build.gradle").read_text(encoding="utf-8")
fixture_app_native = Path("tests/split-apk-fixture/app/src/main/jni/Android.mk").read_text(encoding="utf-8")
fixture_feature_native = Path("tests/split-apk-fixture/feature/src/main/jni/Android.mk").read_text(encoding="utf-8")
fixture_main = Path("tests/split-apk-fixture/app/src/main/java/com/veyravault/splitfixture/MainActivity.java").read_text(encoding="utf-8")
fixture_feature_probe = Path("tests/split-apk-fixture/feature/src/main/java/com/veyravault/splitfixture/feature/SplitProbe.java").read_text(encoding="utf-8")
assert 'ndkVersion "27.0.12077973"' in fixture_app_gradle
assert 'abiFilters' in fixture_app_gradle and 'arm64-v8a' in fixture_app_gradle
assert "externalNativeBuild" in fixture_app_gradle and "Android.mk" in fixture_app_gradle
assert 'ndkVersion "27.0.12077973"' in fixture_feature_gradle
assert 'abiFilters' in fixture_feature_gradle and 'arm64-v8a' in fixture_feature_gradle
assert "externalNativeBuild" in fixture_feature_gradle and "Android.mk" in fixture_feature_gradle
assert 'LOCAL_MODULE := splitfixture' in fixture_app_native
assert 'LOCAL_MODULE := featureprobe' in fixture_feature_native
assert "System.loadLibrary(\"splitfixture\")" in fixture_main
assert "baseNativeProbe() != 1107" in fixture_main
assert "System.loadLibrary(\"featureprobe\")" in fixture_feature_probe
assert "featureNativeProbe() != 2209" in fixture_feature_probe
assert "hasArm64ConfigurationSplit" in e2e_test
assert 'engineFile("getAppLibDir"' in e2e_test
assert 'libsplitfixture.so' in e2e_test and 'libfeatureprobe.so' in e2e_test
assert "SELECTED_APKS=()" in workflow
assert 'SELECTED_APKS+=("$APK_PATH")' in workflow
assert 'adb install-multiple --no-streaming -r "${SELECTED_APKS[@]}"' in workflow
assert "PATH_COUNT" in workflow and "grep -qi 'arm64'" in workflow
# The primary Split E2E path must force verified Hypervisor.Framework
# acceleration. The independent Runtime32 qualification uses explicit software
# TCG on hosted macOS, then separately verifies the guest's real ARMv7 ABI.
assert '"system-images;android-30;default;arm64-v8a"' in workflow
assert '"system-images;android-30;google_apis;arm64-v8a"' not in workflow
assert '--channel=3 --install' in workflow
assert '--licenses --channel=3' in workflow
assert '"hw.ramSize": "3072M"' in workflow
assert '"vm.heapSize": "256M"' in workflow
assert '"disk.dataPartition.size": "2048M"' in workflow
assert '"hw.cpu.ncore": "3"' in workflow
assert '"hw.gps": "yes"' in workflow
assert '"hw.gsmModem": "no"' in workflow
assert 'config.write_text("\\n".join(lines) + "\\n"' in workflow
assert '"$SDK_ROOT/emulator/emulator" -version' in workflow
assert workflow.count('"$SDK_ROOT/emulator/emulator" -accel-check') == 1
assert '"$EMULATOR" -accel-check' not in workflow
assert workflow.count("Hypervisor.Framework") >= 4
assert workflow.count("grep -Fxq '0'") >= 1
assert workflow.count("guest_acceleration=hardware_hvf_forced") == 1
assert workflow.count("guest_acceleration=software_tcg_forced") == 1
assert "host_accelerator_requirement=Hypervisor.Framework" in workflow
runtime32_boot = workflow.split(
    "- name: Boot official Android 11 ARM64 SDK image and verify native dual-ABI support",
    1,
)[1].split("\n      - name:", 1)[0]
assert workflow.count('ANDROID_I_WANT_MY_TCG: "yes"') == 1
assert 'ANDROID_I_WANT_MY_TCG: "yes"' in runtime32_boot
assert "-accel off" in runtime32_boot
assert "-accel on" not in runtime32_boot
assert "-feature -HVF" not in workflow
assert workflow.count("-accel on") == 1
assert '-no-boot-anim -no-audio -no-metrics -cores 3 -memory 3072' in workflow
primary_boot = workflow.split(
    "- name: Boot API 30 native ARM64 AOSP emulator with Hypervisor.Framework",
    1,
)[1].split("\n      - name:", 1)[0]
assert '"$SDK_ROOT/emulator/emulator" -accel-check' in primary_boot
assert "grep -Fxq '0'" in primary_boot
assert "grep -Fq 'Hypervisor.Framework'" in primary_boot
assert "-accel on" in primary_boot
assert "guest_acceleration=hardware_hvf_forced" in primary_boot
assert "ANDROID_I_WANT_MY_TCG" not in primary_boot
assert "-accel off" not in primary_boot
assert 'GNSS_SERVICE="vendor.gnss_service"' not in primary_boot
assert 'adb shell stop ' not in primary_boot
assert "gnss-service-control.txt" not in primary_boot
assert "Keep the emulator-provided GNSS HIDL service in its normal boot lifecycle." in primary_boot
assert "LAST_STABLE_SYSTEM_SERVER_PID" in primary_boot
assert 'stable_same_pid=%s' in primary_boot
assert "for attempt in $(seq 1 24); do" in primary_boot
assert "cmd battery unplug" in primary_boot
assert "cmd jobscheduler cancel android 801" in primary_boot
assert "cmd jobscheduler cancel android 800" in primary_boot
assert "cmd battery unplug" in workflow
assert "cmd jobscheduler cancel android 801" in workflow
assert "cmd jobscheduler cancel android 800" in workflow
assert "BatteryService's shell override" in workflow

assert 'PACKAGE_SERVICE="$(adb shell service check package' in workflow
assert 'ACTIVITY_SERVICE="$(adb shell service check activity' in workflow
assert 'adb shell cmd package list packages' in workflow
assert 'framework-services-ready.txt' in workflow
assert 'framework-logcat.txt' in workflow
assert 'preboot-processes.txt' in workflow
assert 'preboot-logcat.txt' in workflow
# The readiness printf must pipe on the same shell line; a dangling pipe
# on the following line is a Bash syntax error after the emulator has booted.
assert 'package_list=ready' in workflow
assert "preinstall-health.txt" in workflow
assert "live-logcat.txt" in workflow
assert "install-failure-state.txt" in workflow
assert "INSTALL_STATUS=${PIPESTATUS[0]}" in workflow
assert "--no-streaming" in workflow
assert "ARMv7 process ABI optional" in workflow
assert "on dual-ABI guest" not in workflow
prepare_step = workflow.index("      - name: Prepare signed Split APK sets from the real AAB before emulator boot")
boot_step = workflow.index("      - name: Boot API 30 native ARM64 AOSP emulator with Hypervisor.Framework")
install_step = workflow.index("      - name: Verify native ARM64 guest and install prebuilt signed Split APKs")
assert prepare_step < boot_step < install_step
assert workflow.index('java -jar "$BUNDLETOOL" build-apks', prepare_step) < boot_step
assert "five continuous minutes" not in workflow
assert "STABLE_REQUIRED=60" not in workflow
assert "pidof system_server" in workflow
assert "LAST_SYSTEM_SERVER_PID" not in workflow
assert "package-service-readiness.txt" in workflow
assert "readiness_samples=1" in workflow
assert "hw.lcd.density" in workflow
assert "EXPECTED_LOCALE" in workflow
assert "bundletool_apk_set_preparation=completed_before_emulator_boot" in workflow
install_section = workflow[install_step:workflow.index("      - name: Install and run the real Engine Split end-to-end instrumentation test", install_step)]
assert "build-apks" not in install_section
assert "curl --proto" not in install_section
assert "selected-apk-files.txt" in install_section
assert "preselected-apk-files.txt" in workflow
assert '\\n            | tee output_artifacts/split-apk-e2e/framework-services-ready.txt' not in workflow

