#!/usr/bin/env python3
"""Read-only contract for generated Stage 8.38 AccountManager AIDL Stub/Proxy code.

Run after the prepared-workspace Gradle assemble tasks. This verifies generated
source shape only; it does not invoke Binder or start the virtual Engine.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


METHOD = "getKnownAccountUserIds"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--workspace",
        default="build_workspace",
        help="Prepared Engine workspace containing Bcore/build/generated",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    workspace = Path(args.workspace)
    if not workspace.is_absolute():
        workspace = Path.cwd() / workspace
    generated_root = workspace / "Bcore" / "build" / "generated"
    require(generated_root.is_dir(), f"Generated AIDL directory missing: {generated_root}")

    matches = sorted(
        path for path in generated_root.rglob("IBAccountManagerService.java")
        if "aidl" in path.as_posix().lower()
    )
    require(
        len(matches) == 1,
        f"Expected exactly one generated IBAccountManagerService.java; found {len(matches)}",
    )

    source = matches[0].read_text(encoding="utf-8")
    require(
        re.search(r"int\\s*\\[\\]\\s+" + METHOD + r"\\s*\\(", source) is not None,
        "Generated AIDL interface does not expose int[] getKnownAccountUserIds()",
    )

    stub_start = source.find("abstract class Stub")
    proxy_start = source.find("class Proxy", stub_start + 1)
    require(stub_start >= 0, "Generated AIDL Stub class was not found")
    require(proxy_start > stub_start, "Generated AIDL Proxy class was not found after Stub")

    stub = source[stub_start:proxy_start]
    proxy = source[proxy_start:]
    transaction = "TRANSACTION_" + METHOD
    require(transaction in stub, "Generated Stub transaction constant is missing")
    require(
        re.search(r"case\\s+" + transaction + r"\\s*:", stub) is not None,
        "Generated Stub onTransact does not dispatch the inventory transaction",
    )
    require(
        "writeIntArray(" in stub,
        "Generated Stub does not marshal the int[] reply",
    )

    proxy_method_start = proxy.find(METHOD + "(")
    require(proxy_method_start >= 0, "Generated Proxy inventory method is missing")
    proxy_method = proxy[proxy_method_start:]
    require(
        re.search(r"mRemote\\.transact\\s*\\(\\s*Stub\\." + transaction, proxy_method) is not None,
        "Generated Proxy does not transact the inventory method",
    )
    require(
        "createIntArray()" in proxy_method,
        "Generated Proxy does not unmarshal the int[] reply",
    )

    print("[PASS] Generated AccountManager AIDL interface exposes int[] inventory.")
    print("[PASS] Generated Stub dispatches the inventory transaction and writes int[].")
    print("[PASS] Generated Proxy transacts and reads the int[] reply.")
    print("[INFO] Source-generation contract only; live Binder runtime is NOT tested.")
    print(f"[INFO] Verified generated source: {matches[0]}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        raise SystemExit(1)
