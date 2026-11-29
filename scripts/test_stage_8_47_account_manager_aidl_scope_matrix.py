#!/usr/bin/env python3
"""Read-only audit of pinned upstream and VeyraVault overlay AccountManager AIDL scope."""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "build_workspace"
ENGINE_COMMIT = "89b59836c66f173756a4ae258cf379a957649820"
BASE = "Bcore/src/main/java/top/niunaijun/blackbox/"
AIDL_PATH = (
    "Bcore/src/main/aidl/top/niunaijun/blackbox/core/system/accounts/"
    "IBAccountManagerService.aidl"
)
INVENTORY_EXTENSION = "getKnownAccountUserIds"


def read_workspace(relative: str) -> str:
    path = WORKSPACE / relative
    assert path.is_file(), f"Expected prepared pinned source missing: {path}"
    return path.read_text(encoding="utf-8")


def read_project(relative: str) -> str:
    path = ROOT / relative
    assert path.is_file(), f"Expected VeyraVault project source missing: {path}"
    return path.read_text(encoding="utf-8")


def method_body(source: str, name: str, visibility: str = "public") -> str:
    """Return a Java method body by balanced-brace scan, ignoring strings/comments."""
    pattern = re.compile(
        rf"\b{visibility}\s+(?:(?:static|final|synchronized)\s+)*"
        rf"[\w<>\[\], ?]+\s+{re.escape(name)}\s*\(",
        re.MULTILINE,
    )
    match = pattern.search(source)
    assert match, f"Missing {visibility} method implementation: {name}"
    open_brace = source.find("{", match.end())
    assert open_brace >= 0, f"Missing method body opener: {name}"

    depth = 0
    state = "code"
    escaped = False
    i = open_brace
    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if state == "line_comment":
            if ch == "\n":
                state = "code"
        elif state == "block_comment":
            if ch == "*" and nxt == "/":
                state = "code"
                i += 1
        elif state == "string":
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                state = "code"
        elif state == "char":
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == "'":
                state = "code"
        else:
            if ch == "/" and nxt == "/":
                state = "line_comment"
                i += 1
            elif ch == "/" and nxt == "*":
                state = "block_comment"
                i += 1
            elif ch == '"':
                state = "string"
            elif ch == "'":
                state = "char"
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return source[open_brace + 1 : i]
        i += 1
    raise AssertionError(f"Unbalanced Java method body: {name}")


def parse_aidl_methods(aidl: str) -> list[str]:
    """Parse active AIDL declarations; comments (including commented-out methods) are ignored."""
    clean = re.sub(r"/\*.*?\*/", "", aidl, flags=re.DOTALL)
    clean = re.sub(r"(?m)//.*$", "", clean)
    pattern = re.compile(
        r"(?m)^\s*[\w<>\[\].]+\s+([A-Za-z_]\w*)\s*\([^;]*?\)\s*;"
    )
    return pattern.findall(clean)


def run_git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=WORKSPACE,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


# Each immutable upstream transaction must appear in exactly one category.
UPSTREAM_METHOD_GROUPS = {
    "numeric_bucket": {
        "getPassword",
        "getUserData",
        "getAuthenticatorTypes",
        "getAccountsForPackage",
        "getAccountsByTypeForPackage",
        "getAccountsAsUser",
        "removeAccountAsUser",
        "removeAccountExplicitly",
        "invalidateAuthToken",
        "peekAuthToken",
        "setAuthToken",
        "setPassword",
        "setUserData",
        "getAuthToken",
        "addAccount",
        "updateCredentials",
        "editProperties",
        "accountAuthenticated",
        "getAuthTokenLabel",
        "addAccountExplicitlyWithVisibility",
        "setAccountVisibility",
        "getAccountVisibility",
        "getAccountsAndVisibilityForPackage",
    },
    "numeric_bucket_with_binder_package_filter": {
        "getAccountByTypeAndFeatures",
        "getAccountsByFeatures",
    },
    "delegates_to_numeric_bucket_method": {
        "addAccountExplicitly",
        "clearPassword",
    },
    "two_numeric_buckets_no_package_scope": {
        "copyAccountToUser",
    },
    "stub_or_empty_result": {
        "updateAppPermission",
        "addAccountAsUser",
        "confirmCredentialsAsUser",
        "getPackagesAndVisibilityForAccount",
        "registerAccountListener",
        "unregisterAccountListener",
    },
}

EXPECTED_UPSTREAM_METHODS = set().union(*UPSTREAM_METHOD_GROUPS.values())
assert sum(len(values) for values in UPSTREAM_METHOD_GROUPS.values()) == len(
    EXPECTED_UPSTREAM_METHODS
), "Upstream AIDL classification contains duplicate method names"

# First prove the source origin: the build workspace must remain checked out at the exact pin.
checked_out_commit = run_git("rev-parse", "HEAD").strip()
assert checked_out_commit == ENGINE_COMMIT, (
    f"Prepared Engine HEAD changed: expected {ENGINE_COMMIT}, found {checked_out_commit}"
)

# Read raw upstream AIDL from the Git object, before any VeyraVault workspace overlay.
upstream_aidl = run_git("show", f"{ENGINE_COMMIT}:{AIDL_PATH}")
upstream_methods = parse_aidl_methods(upstream_aidl)
assert len(upstream_methods) == 34, (
    f"Expected 34 active upstream AccountManager AIDL transactions, found {len(upstream_methods)}"
)
assert len(upstream_methods) == len(set(upstream_methods)), (
    "Pinned upstream AIDL contains duplicate method names"
)
assert set(upstream_methods) == EXPECTED_UPSTREAM_METHODS, (
    "Pinned upstream AIDL differs from Stage 8.47 base matrix; "
    f"missing={sorted(set(upstream_methods) - EXPECTED_UPSTREAM_METHODS)}, "
    f"unexpected={sorted(EXPECTED_UPSTREAM_METHODS - set(upstream_methods))}"
)

# Then audit the actual AIDL after prepare_workspace.py's documented Stage 8.38 overlay.
workspace_aidl = read_workspace(AIDL_PATH)
workspace_methods = parse_aidl_methods(workspace_aidl)
EXPECTED_WORKSPACE_METHODS = EXPECTED_UPSTREAM_METHODS | {INVENTORY_EXTENSION}
assert len(workspace_methods) == 35, (
    f"Expected 35 prepared methods (34 upstream + one VeyraVault extension), "
    f"found {len(workspace_methods)}"
)
assert len(workspace_methods) == len(set(workspace_methods)), (
    "Prepared AccountManager AIDL contains duplicate method names"
)
assert set(workspace_methods) == EXPECTED_WORKSPACE_METHODS, (
    "Prepared AccountManager AIDL differs from 34+1 matrix; "
    f"missing={sorted(EXPECTED_WORKSPACE_METHODS - set(workspace_methods))}, "
    f"unexpected={sorted(set(workspace_methods) - EXPECTED_WORKSPACE_METHODS)}"
)
assert workspace_aidl.count("int[] getKnownAccountUserIds();") == 1
assert "VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY_AIDL" in workspace_aidl

# Confirm the extension has exactly one prepared service implementation.
service = read_workspace(BASE + "core/system/accounts/BAccountManagerService.java")
facade = read_workspace("Bcore/src/main/java/top/niunaijun/blackbox/fake/frameworks/BAccountManager.java")
process_record = read_workspace("Bcore/src/main/java/top/niunaijun/blackbox/core/system/ProcessRecord.java")
process_manager = read_workspace("Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java")
user_accounts = read_workspace(BASE + "core/system/accounts/BUserAccounts.java")
account_record = read_workspace(BASE + "core/system/accounts/BAccount.java")
token_cache = read_workspace(BASE + "core/system/accounts/TokenCache.java")

service_methods = {
    name: method_body(service, name) for name in EXPECTED_UPSTREAM_METHODS
}
facade_methods = {
    name: method_body(facade, name) for name in EXPECTED_UPSTREAM_METHODS
}
inventory_method = method_body(service, INVENTORY_EXTENSION)
assert service.count("public int[] getKnownAccountUserIds() throws RemoteException") == 1
assert "VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY" in service

# All 34 upstream transactions map to the service and the corresponding facade route.
for name, body in facade_methods.items():
    assert f"getService().{name}(" in body, (
        f"Facade no longer routes upstream transaction {name} through the audited service"
    )
for name, body in facade_methods.items():
    if name == "updateAppPermission":
        assert "BActivityThread.getUserId()" not in body, (
            "updateAppPermission signature has no userId; re-audit its caller and authorization"
        )
    elif name == "copyAccountToUser":
        assert "userFrom" in body and "userTo" in body
    else:
        assert "BActivityThread.getUserId()" in body, (
            f"{name} no longer forwards the virtual userId from BActivityThread"
        )

# The VeyraVault inventory extension is intentionally not a BAccountManager facade transaction.
assert INVENTORY_EXTENSION not in facade
engine_wrapper = read_project("app/src/main/java/com/veyravault/space/core/Engine.java")
engine_inventory = method_body(engine_wrapper, INVENTORY_EXTENSION)
assert "Class.forName(" in engine_inventory
assert '"top.niunaijun.blackbox.fake.frameworks.BAccountManager"' in engine_inventory
assert 'getMethod("getService")' in engine_inventory
assert '"top.niunaijun.blackbox.core.system.accounts.IBAccountManagerService"' in engine_inventory
assert 'getMethod("getKnownAccountUserIds")' in engine_inventory
assert "rawIds instanceof int[]" in engine_inventory
assert "id < 0 || !ids.add(id)" in engine_inventory
assert "Collections.unmodifiableList(new ArrayList<Integer>(ids))" in engine_inventory
assert "catch (" not in engine_inventory, (
    "Engine inventory wrapper must not convert Binder failures into an empty result"
)

# Guard the exact VeyraVault overlay source and its safe application order.
prepare = read_project("scripts/prepare_workspace.py")
stage38_doc = read_project("docs/STAGE_8_38_ACCOUNT_MANAGER_ID_ONLY_INVENTORY.md")
stage38_tests = read_project("scripts/test_stage_8_38_account_manager_id_inventory.py")
assert "def harden_account_manager_id_inventory(workspace):" in prepare
assert "VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY_AIDL" in prepare
assert "VEYRAVAULT_ACCOUNT_MANAGER_ID_ONLY_INVENTORY" in prepare
prepare_tail = prepare[prepare.index("def main():"): ]
assert prepare_tail.index("verify_engine_source(WORKSPACE)") < prepare_tail.index(
    "harden_account_manager_token_user_scope(WORKSPACE)"
) < prepare_tail.index("harden_account_manager_id_inventory(WORKSPACE)")
assert "int[] getKnownAccountUserIds();" in stage38_doc
assert "read-only" in stage38_doc.lower()
assert "does **not** enable or change ID allocation" in stage38_doc
assert "getKnownAccountUserIds" in stage38_tests

# Numeric-only account bucket remains the current upstream storage boundary.
assert "Map<Integer, BUserAccounts> mUserAccountsMap" in service
assert "BEnvironment.getAccountsConf()" in service
assert "public int userId;" in user_accounts
assert "packageName" not in user_accounts, (
    "BUserAccounts gained a package owner; the scope matrix must be reviewed before any behavior change"
)
assert "packageName" not in account_record, (
    "BAccount gained a package owner; the scope matrix must be reviewed before any behavior change"
)
assert "HashMap<String, String> authTokens" in account_record
assert "HashMap<String, String> accountUserData" in account_record
assert "HashMap<String, Integer> visibility" in account_record

# Validate direct numeric bucket accessors (delegates and multi-bucket operation are separate below).
direct_numeric_methods = {
    "getPassword",
    "getUserData",
    "getAuthenticatorTypes",
    "getAccountsForPackage",
    "getAccountsByTypeForPackage",
    "getAccountsAsUser",
    "removeAccountAsUser",
    "removeAccountExplicitly",
    "invalidateAuthToken",
    "peekAuthToken",
    "setAuthToken",
    "setPassword",
    "setUserData",
    "getAuthToken",
    "addAccount",
    "updateCredentials",
    "editProperties",
    "accountAuthenticated",
    "getAuthTokenLabel",
    "addAccountExplicitlyWithVisibility",
    "setAccountVisibility",
    "getAccountVisibility",
    "getAccountsAndVisibilityForPackage",
}
for name in direct_numeric_methods:
    assert "getUserAccounts(userId)" in service_methods[name], (
        f"{name} no longer resolves its numeric userId bucket directly; re-audit"
    )

# Two feature-list methods use PID-derived package filtering but do not validate userId binding.
for name in ("getAccountByTypeAndFeatures", "getAccountsByFeatures"):
    body = service_methods[name]
    assert "getUserAccounts(userId)" in body
    assert "getCallingPackageName()" in body

caller_identity = method_body(service, "getCallingPackageName", visibility="private")
assert "Binder.getCallingPid()" in caller_identity
assert "BProcessManagerService.get().findProcessByPid(callingPid)" in caller_identity
assert "processByPid.getPackageName()" in caller_identity
assert "processByPid.userId" not in caller_identity
assert "userId" not in caller_identity
assert "public int userId;" in process_record
assert "public ProcessRecord findProcessByPid(int pid)" in process_manager

# Package-name arguments in these methods name a target visibility package.
for name in ("getAccountsForPackage", "getAccountsByTypeForPackage"):
    assert "packageName" in service_methods[name]
    assert "visibility.get(packageName)" in service_methods[name]
for name in ("setAccountVisibility", "getAccountVisibility", "getAccountsAndVisibilityForPackage"):
    assert "packageName" in service_methods[name]
    assert "getUserAccounts(userId)" in service_methods[name]

# Delegation paths must remain visible in the matrix.
assert "addAccountExplicitlyWithVisibility" in service_methods["addAccountExplicitly"]
assert "setPassword(account, null, userId)" in service_methods["clearPassword"]
assert "getUserAccounts(userFrom)" in service_methods["copyAccountToUser"]
assert "getUserAccounts(userTo)" in service_methods["copyAccountToUser"]

# getAuthToken uses request Bundle package, not the trusted Binder helper.
auth = service_methods["getAuthToken"]
assert "loginOptions.getString(AccountManager.KEY_ANDROID_PACKAGE_NAME)" in auth
assert "Binder.getCallingPid()" in auth
assert "getCallingPackageName()" not in auth
assert "readAuthTokenInternal(accounts, account, authTokenType)" in auth
assert "callerPkg" in auth
assert "String packageName;" in token_cache
assert "public int userId;" in token_cache
assert "public Account account;" in token_cache
assert "authTokenType" in token_cache
assert "callerPkg" in token_cache

# Persistent auth tokens remain per-account values inside a numeric bucket, not package-keyed.
assert "accounts.getAuthToken(account).put(authTokenType, authToken)" in service_methods["setAuthToken"]
assert "accounts.getAuthToken(account).get(authTokenType)" in service_methods["peekAuthToken"]
assert "bAccount.authTokens.clear()" in service_methods["setPassword"]
assert "mTokenCaches" in service_methods["invalidateAuthToken"]

# Async Session keeps only BUserAccounts, without immutable composite AccountScope.
session_start = service.index("private abstract class Session extends IAccountAuthenticatorResponse.Stub")
session_end = service.index("\n    private String getCallingPackageName()", session_start)
session = service[session_start:session_end]
assert "protected final BUserAccounts mAccounts;" in session
assert "mAccounts = accounts;" in session
assert "AccountScope" not in session
assert "mPackageName" not in session

# VeyraVault's Stage 8.38 extension is ID-only, sorted, fail-closed and read-only.
assert "if (!mAccountsLoadSucceeded)" in inventory_method
assert "throw new RemoteException(" in inventory_method
assert "new int[mUserAccountsMap.size()]" in inventory_method
assert "Map.Entry<Integer, BUserAccounts> entry" in inventory_method
assert "entry.getValue() == null" in inventory_method
assert "ids[index++] = key.intValue();" in inventory_method
assert "Arrays.sort(ids);" in inventory_method
assert "return ids;" in inventory_method
for forbidden in (
    "getPassword(",
    "getUserData(",
    "readPasswordInternal",
    "readUserDataInternal",
    "readAuthTokenInternal",
    "authTokens",
    "accountUserData",
    "saveAllAccounts(",
    "mTokenCaches",
    "removeAccount(",
    "setPassword(",
    "setUserData(",
    "setAuthToken(",
    "FileInputStream",
):
    assert forbidden not in inventory_method, (
        f"ID-only inventory extension must not access or mutate account payloads: {forbidden}"
    )

# These are real no-op methods in the pinned source; do not count them as implemented features.
for name in (
    "updateAppPermission",
    "addAccountAsUser",
    "confirmCredentialsAsUser",
    "registerAccountListener",
    "unregisterAccountListener",
):
    body = service_methods[name]
    assert not body.strip(), f"{name} is no longer an empty stub; re-audit its new behavior"
assert "return new HashMap<>()" in service_methods["getPackagesAndVisibilityForAccount"]

print("PASS: the exact pinned upstream AIDL Git object has all 34 expected active transactions.")
print("PASS: the prepared VeyraVault AIDL has exactly those 34 plus the single Stage 8.38 inventory extension (35 total).")
print("PASS: the workspace extension is applied after upstream verification and is not misclassified as an upstream method.")
print("PASS: all 34 upstream transactions map to the BAccountManager facade and pinned service implementation.")
print("PASS: numeric storage, target visibility, Binder, TokenCache, Session and stub boundaries are guarded.")
print("PASS: getKnownAccountUserIds returns validated sorted numeric IDs only and fails closed.")
print("AUDIT ONLY: no account data, credentials, tokens, sessions, caches or persistent runtime records were read or changed.")
