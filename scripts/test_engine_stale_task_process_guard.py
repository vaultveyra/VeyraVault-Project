#!/usr/bin/env python3
"""Regression-test the generated BlackBox stale-task Binder liveness guard."""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from patch_engine_stale_task_process_guard import apply

RELATIVE = "Bcore/src/main/java/top/niunaijun/blackbox/core/system/am/ActivityStack.java"
FIXTURE = """class ActivityStack {
    public int startActivityLocked() {
        if (taskRecord == null || taskRecord.needNewTask()) {
            return startActivityInNewTaskLocked();
        }
        return 0;
    }

    private void finishAllActivity(int userId) {
    }
}
"""

REQUIRED = (
    "VEYRAVAULT_STALE_TASK_PROCESS_GUARD_V1",
    "hasLiveVirtualProcess(taskRecord, userId, activityInfo.packageName)",
    "recorded.appThread.asBinder()",
    "recorded.bActivityThread.asBinder()",
    "appThreadBinder.isBinderAlive()",
    "activityThreadBinder.isBinderAlive()",
    "if (staleTargetActivityFound)",
    "taskRecord = null;",
)


def test_fixture_patch_is_complete_and_idempotent():
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / RELATIVE
        target.parent.mkdir(parents=True)
        target.write_text(FIXTURE, encoding="utf-8")
        apply(directory)
        first = target.read_text(encoding="utf-8")
        for required in REQUIRED:
            assert required in first, required
        assert first.count("VEYRAVAULT_STALE_TASK_PROCESS_GUARD_V1") == 1
        apply(directory)
        assert target.read_text(encoding="utf-8") == first


def test_generated_workspace_has_binder_guard(workspace: str):
    target = Path(workspace) / RELATIVE
    if not target.is_file():
        raise AssertionError("Generated pinned Engine ActivityStack is missing")
    source = target.read_text(encoding="utf-8")
    for required in REQUIRED:
        if required not in source:
            raise AssertionError("Generated Engine is missing stale-task guard: " + required)
    if source.count("VEYRAVAULT_STALE_TASK_PROCESS_GUARD_V1") != 1:
        raise AssertionError("Generated stale-task guard is missing or duplicated")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace")
    args = parser.parse_args()
    test_fixture_patch_is_complete_and_idempotent()
    if args.workspace:
        test_generated_workspace_has_binder_guard(args.workspace)
    print("Generated BlackBox stale-task Binder liveness guard: PASS")
