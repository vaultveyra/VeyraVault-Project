#!/usr/bin/env python3
"""Read-only complete AIDL-to-AccountManager scope matrix audit for the pinned Engine."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "build_workspace"
BASE = "Bcore/src/main/java/top/niunaijun/blackbox/"
AIDL_PATH = (
    "Bcore/src/main/aidl/top/niunaijun/blackbox/core/system/accounts/"
    "IBAccountManagerService.aidl"
)


def read(relative: str) -> str:
    path = WORKSPACE / relative
    assert path.is_file(), f"Expected prepared pinned source missing: {path}"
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
    # Strip comments first so commented-out future transactions are not counted.
    clean = re.sub(r"/\*.*?\*/", "", aidl, flags=re.DOTALL)
    clean = re.sub(r"(?m)//.*$", "", clean)
    pattern = re.compile(
        r"(?m)^\s*[\w<>\[\].]+\s+([A-Za-z_]\w*)\s*\([^;]*?\)\s*;"
    )
    return pattern.findall(clean)


# Each active AIDL transaction must appear in exactly one category.
METHOD_GROUPS = {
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

EXPECTED_METHODS = set().union(*METHOD_GROUPS.values())
assert sum(len(values) for values in METHOD_GROUPS.values()) == len(EXPECTED_METHODS), (
    "AIDL method classification contains duplicates"
)

aidl = read(AIDL_PATH)
aidl_methods = parse_aidl_methods(aidl)
assert len(aidl_methods) == 34, (
    f"Expected exactly 34 active AccountManager AIDL transactions, found {len(aidl_methods)}"
)
assert len(aidl_methods) == len(set(aidl_methods)), "AIDL contains duplicate method names"
assert set(aidl_methods) == EXPECTED_METHODS, (
    "AIDL transaction inventory differs from Stage 8.47 matrix; "
    f"missing={sorted(set(aidl_methods) - EXPECTED_METHODS)}, "
    f"unexpected={sorted(EXPECTED_METHODS - set(aidl_methods))}"
)

service = read(BASE + "core/system/accounts/BAccountManagerService.java")
facade = read("Bcore/src/main/java/top/niunaijun/blackbox/fake/frameworks/BAccountManager.java")
process_record = read("Bcore/src/main/java/top/niunaijun/blackbox/core/system/ProcessRecord.java")
process_manager = read("Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java")
user_accounts = read(BASE + "core/system/accounts/BUserAccounts.java")
account_record = read(BASE + "core/system/accounts/BAccount.java")
token_cache = read(BASE + "core/system/accounts/TokenCache.java")

service_methods = {name: method_body(service, name) for name in EXPECTED_METHODS}
facade_methods = {name: method_body(facade, name) for name in EXPECTED_METHODS}

# All normal facade calls pass the virtual userId; target package parameters remain distinct.
for name, body in facade_methods.items():
    assert f"getService().{name}(" in body, (
        f"Facade no longer routes {name} through the audited AccountManager service"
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

# Numeric-only account bucket remains the current storage boundary.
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

# Two feature-list methods use PID-derived package filtering but still lack userId binding.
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

print("PASS: all 34 active AccountManager AIDL transactions are present and classified exactly once.")
print("PASS: every AIDL transaction maps to the BAccountManager facade and pinned service implementation.")
print("PASS: numeric storage, direct methods, target visibility methods, delegates and two-bucket copy are guarded.")
print("KNOWN GAP: Binder helper resolves package from PID but does not validate ProcessRecord.userId.")
print("KNOWN GAP: getAuthToken uses the package name supplied in loginOptions for custom-token scope.")
print("KNOWN GAP: async Session retains BUserAccounts but no immutable composite AccountScope.")
print("KNOWN GAP: six APIs are empty or return a stub empty map in this Engine pin.")
print("AUDIT ONLY: no account data, credentials, tokens, sessions, caches or persistent runtime records were read or changed.")
