#!/usr/bin/env python3
"""Source contract for the isolated ARMv7 companion Engine and its exact-Clone bridge."""
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ANDROID = "{http://schemas.android.com/apk/res/android}"

runtime_manifest = ET.parse(ROOT / "runtime32/src/main/AndroidManifest.xml").getroot()
runtime_app = runtime_manifest.find("application")
assert runtime_app is not None
assert runtime_app.attrib[ANDROID + "name"] == "com.veyravault.space.VaultApp"
providers = runtime_app.findall("provider")
bridge = next((p for p in providers if p.attrib.get(ANDROID + "name", "").endswith("Runtime32BridgeProvider")), None)
profile = next((p for p in providers if p.attrib.get(ANDROID + "name", "").endswith("ProfileRuntimeProvider")), None)
assert bridge is not None and profile is not None
assert bridge.attrib[ANDROID + "exported"] == "true"
assert bridge.attrib[ANDROID + "permission"] == "com.veyravault.space.permission.RUNTIME32_BRIDGE"
assert profile.attrib[ANDROID + "exported"] == "false"
assert runtime_app.attrib[ANDROID + "allowBackup"] == "false"

main_manifest = ET.parse(ROOT / "app/src/main/AndroidManifest.xml").getroot()
permissions = {
    p.attrib.get(ANDROID + "name"): p.attrib.get(ANDROID + "protectionLevel")
    for p in main_manifest.findall("permission")
}
assert permissions.get("com.veyravault.space.permission.RUNTIME32_BRIDGE") == "signature"
assert any(p.attrib.get(ANDROID + "name") == "com.veyravault.space.permission.RUNTIME32_BRIDGE"
           for p in main_manifest.findall("uses-permission"))

prepare = (ROOT / "scripts/prepare_workspace.py").read_text(encoding="utf-8")
assert 'ws_runtime32 = os.path.join(WORKSPACE, "runtime32")' in prepare
assert 'applicationId "com.veyravault.space.runtime32"' in prepare
assert 'abiFilters "armeabi-v7a"' in prepare
assert 'modules = ["\u0027:app\u0027", "\u0027:Bcore\u0027", "\u0027:runtime32\u0027"]' in prepare

clone_store = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text(encoding="utf-8")
assert 'public String engineAbi = "host";' in clone_store
assert 'o.put("engineAbi", canonicalEngineAbi(e.engineAbi));' in clone_store
assert 'canonicalEngineAbi(readOptionalString(o, "engineAbi", "host"))' in clone_store
assert "exportRuntimeCloneSnapshotForReservation" in clone_store
assert "synchronizeRuntimeClone" in clone_store
assert "rollbackSynchronizedCloneAfterConfirmedAbsence" in clone_store

provider = (ROOT / "app/src/main/java/com/veyravault/space/core/Runtime32BridgeProvider.java").read_text(encoding="utf-8")
client = (ROOT / "app/src/main/java/com/veyravault/space/core/Runtime32EngineClient.java").read_text(encoding="utf-8")
provision = (ROOT / "app/src/main/java/com/veyravault/space/core/AsyncCloneProvisionRepository.java").read_text(encoding="utf-8")
engine = (ROOT / "app/src/main/java/com/veyravault/space/core/Engine.java").read_text(encoding="utf-8")
hooks = (ROOT / "app/src/main/java/com/veyravault/space/core/VirtualHookManager.java").read_text(encoding="utf-8")
assert "PackageManager.SIGNATURE_MATCH" in provider
assert "Binder.getCallingUid()" in provider
assert "com.veyravault.space.instrumentation" in provider
assert "ProcessUtils.isMainProcess(context)" in provider
assert "HostCpuCompatibility.snapshot()" in provider
assert 'hostSnapshot.processBitness' in provider
assert 'hostSnapshot.primaryAbi' in provider
assert "Engine.installPackageAsUser(context, packageName, userId, preflight)" in provider
assert "Engine.launchCloneDetailed(context, entry)" in provider
assert "EngineOperationQueue.execute(() -> {" in provider
assert "EngineOperationQueue.submit(operation" not in provider
assert "latch.countDown()" in provider
assert "RUNTIME32_ENGINE_QUEUE_REJECTED" in provider
assert "exportRuntimeCloneSnapshotForReservation" in client
assert "ProfileStore.exportRuntimeSnapshot" in client
assert "ProfileDocumentStore.exportRuntimeSnapshot" in client
assert "Runtime32BridgeProvider.METHOD_SYNC_CLONE" in client
assert "Runtime32BridgeProvider.METHOD_INSTALL" in client
assert '"armeabi-v7a".equals(entry.engineAbi)' in provision
assert 'preflight.getRequiredEngineAbi()' in provision
assert "Runtime32EngineClient.installReservedClone" in provision
assert "Runtime32EngineClient.rollbackPendingClone" in provision
assert "isRuntime32CloneAssigned" in engine
assert "Runtime32EngineClient.launchClone" in engine
assert "Runtime32EngineClient.uninstallClone" in engine
assert "Runtime32EngineClient.getCloneInstallState" in engine
assert "Runtime32EngineClient.syncCloneHooksDetailed" in hooks
# Strict CloneStore lookups can throw checked parse/read failures. Keep the Provider
# hook operation inside the companion FIFO and propagate those failures to runEngine's
# bounded error response instead of silently treating corrupt local state as empty.
assert "private Bundle syncHooks(Context context, String packageName, int userId) throws Exception" in provider
assert "return runEngine(() -> syncHooks(context, packageName, userId));" in provider

legacy_profile = (ROOT / "app/src/main/java/com/veyravault/space/core/ProfileStore.java").read_text(encoding="utf-8")
typed_profile = (ROOT / "app/src/main/java/com/veyravault/space/core/ProfileDocumentStore.java").read_text(encoding="utf-8")
assert "exportRuntimeSnapshot" in legacy_profile and "synchronizeRuntimeSnapshot" in legacy_profile
assert "exportRuntimeSnapshot" in typed_profile and "synchronizeRuntimeSnapshot" in typed_profile
assert 'clones.length() > 1' in legacy_profile
assert 'clones.length() > 1' in typed_profile

print("PASS: Runtime32 is a separate ARMv7-only Android package.")
print("PASS: the Bridge is exported only behind a signature permission and validates the caller UID/certificate.")
print("PASS: one pending/committed Clone plus Global and exact Clone profiles are synchronized; other Clone identities are excluded.")
print("PASS: provisioning, launch, hooks, stop, clear, uninstall and rollback route to the assigned Engine.")
