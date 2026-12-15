#!/usr/bin/env python3
"""Static contract checks for exact Clone retirement tombstones and allocation isolation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = (ROOT / "app/src/main/java/com/veyravault/space/core/CloneStore.java").read_text(encoding="utf-8")
TESTS = (ROOT / "app/src/androidTest/java/com/veyravault/space/core/CloneStoreSafetyInstrumentationTest.java").read_text(encoding="utf-8")


def method_body(source, signature):
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[brace + 1:index]
    raise AssertionError("Unclosed method: " + signature)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


require('KEY_RETIRED_IDENTITIES = "retired_clone_identities_json"' in STORE,
        "Retired identities must use a separate versioned key")
reader = method_body(STORE, "private static Set<String> readRetiredIdentitiesStrict(")
require("schemaVersion" in reader and "identities" in reader and "throw new IllegalStateException" in reader,
        "Tombstone parsing must be versioned and fail closed")
serializer = method_body(STORE, "private static String serializeRetiredIdentities(")
require('item.put("pkg", pkg)' in serializer and 'item.put("uid", userId)' in serializer,
        "Tombstones must persist the exact composite identity, not userId alone")

# The two-argument API remains a compatibility wrapper; the ABI-aware overload
# owns the shared durable reservation transaction and retired-ID exclusion.
reserve_wrapper = method_body(
    STORE, "static synchronized CloneReservation reserveNextUserId(Context c, String packageName)"
)
require('return reserveNextUserId(c, packageName, "host");' in reserve_wrapper,
        "Legacy reservation entry point must route through the common Engine-aware allocator")
reserve = method_body(
    STORE, "static synchronized CloneReservation reserveNextUserId(\\n            Context c, String packageName, String engineAbi)"
)
require("readRetiredIdentitiesStrict(c)" in reserve and "retiredIdentity.startsWith(prefix)" in reserve,
        "Atomic allocator must exclude retired IDs only for the matching package")
next_free = method_body(STORE, "public static synchronized int nextFreeUserIdForPackage(")
require("readRetiredIdentitiesStrict(c)" in next_free,
        "Read-only next-free calculation must agree with the durable allocator")
commit = method_body(STORE, "static synchronized boolean commitReservedClone(")
require("isRetired(retired, supplied.packageName, supplied.userId)" in commit,
        "A stale reservation must not commit a retired identity")
save_all = method_body(STORE, "public static synchronized boolean saveAll(")
require("readRetiredIdentitiesStrict(c)" in save_all and "isRetired(retired, entry.packageName, entry.userId)" in save_all,
        "Bulk metadata updates must fail closed on retired identities")
upsert = method_body(STORE, "public static synchronized boolean upsertClone(")
require("isRetired(readRetiredIdentitiesStrict(c), entry.packageName, entry.userId)" in upsert,
        "Generic metadata update must not resurrect a retired identity")

remove = method_body(STORE, "static synchronized boolean removeClone(")
require("retired.add(identityKey(pkg, userId))" in remove
        and 'putString(KEY_CLONES, serializeEntries(kept))' in remove
        and 'putString(KEY_RETIRED_IDENTITIES, serializeRetiredIdentities(retired))' in remove
        and "editor.commit()" in remove,
        "Exact registry removal and tombstone must commit together in one preference editor")

require("retiredIdentityBlocksOnlySamePackageAndUserIdFromReuse" in TESTS,
        "Instrumentation must cover package-scoped ID reuse")
require("malformedRetiredIdentityJournalBlocksAllocationWithoutChangingBytes" in TESTS,
        "Instrumentation must cover corrupt-journal fail-closed behavior")
require("com.example.packagea" in TESTS and "com.example.packageb" in TESTS,
        "Instrumentation must distinguish same numeric userId across packages")
require("commitReservedClone" in TESTS,
        "Instrumentation must cover stale reservation rejection")

print("PASS: tombstone schema and strict parsing contract.")
print("PASS: allocator and read-only ID calculation exclude exact retired package/user identities.")
print("PASS: stale reservations and generic updates cannot resurrect retired identities.")
print("PASS: exact Clone row removal and tombstone share one durable preference commit.")
print("PASS: instrumentation covers package isolation, corruption and stale reservation.")
