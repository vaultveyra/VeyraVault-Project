#!/usr/bin/env python3
"""Repair stale BlackBox ActivityStack tasks after their virtual process is killed."""
from __future__ import annotations
from pathlib import Path

RELATIVE = "Bcore/src/main/java/top/niunaijun/blackbox/core/system/am/ActivityStack.java"
MARKER = "VEYRAVAULT_STALE_TASK_PROCESS_GUARD_V1"
BRANCH_ANCHOR = "        if (taskRecord == null || taskRecord.needNewTask()) {"
HELPER_ANCHOR = "    private void finishAllActivity(int userId) {"

GUARD = """        // VEYRAVAULT_STALE_TASK_PROCESS_GUARD_V1
        // A task can outlive its virtual process. Never bring that stale task
        // forward as if its app Activity/Worker were still alive.
        if (taskRecord != null && !hasLiveVirtualProcess(taskRecord, userId, activityInfo.packageName)) {
            boolean staleTargetActivityFound = false;
            synchronized (taskRecord.activities) {
                for (ActivityRecord stale : taskRecord.activities) {
                    if (stale != null && stale.userId == userId && stale.info != null
                            && activityInfo.packageName.equals(stale.info.packageName)) {
                        staleTargetActivityFound = true;
                        if (!stale.finished) {
                            stale.finished = true;
                            Log.w(TAG, "VEYRAVAULT_STALE_TASK_ACTIVITY_RETIRED package="
                                    + stale.info.packageName + " userId=" + userId);
                        }
                    }
                }
            }
            // A shared-affinity Task may still contain another package's live Activity.
            // Do not let that unrelated Activity prevent a fresh Task for this package.
            if (staleTargetActivityFound) {
                taskRecord = null;
            }
        }

"""

HELPER = """    private boolean hasLiveVirtualProcess(TaskRecord taskRecord, int userId, String packageName) {
        if (taskRecord == null) return false;
        List<ProcessRecord> recordedProcesses = new LinkedList<>();
        synchronized (taskRecord.activities) {
            for (ActivityRecord activity : taskRecord.activities) {
                if (activity == null || activity.finished || activity.userId != userId
                        || activity.processRecord == null || activity.info == null
                        || !packageName.equals(activity.info.packageName)) {
                    continue;
                }
                recordedProcesses.add(activity.processRecord);
            }
        }
        // Do not nest the Activity list lock with the Process Manager map lock.
        List<ProcessRecord> current = BProcessManagerService.get().getPackageProcessAsUser(packageName, userId);
        for (ProcessRecord recorded : recordedProcesses) {
            if (recorded == null || recorded.pid <= 0
                    || recorded.appThread == null || recorded.bActivityThread == null) {
                continue;
            }
            // The ProcessRecord may still be present while its Binder death callback
            // is waiting to run. PID/map membership alone is not a live Worker proof.
            android.os.IBinder appThreadBinder = recorded.appThread.asBinder();
            android.os.IBinder activityThreadBinder = recorded.bActivityThread.asBinder();
            if (appThreadBinder == null || !appThreadBinder.isBinderAlive()
                    || activityThreadBinder == null || !activityThreadBinder.isBinderAlive()) {
                continue;
            }
            for (ProcessRecord live : current) {
                if (live == recorded && live.pid > 0 && live.userId == userId) {
                    return true;
                }
            }
        }
        return false;
    }

"""

def apply(workspace: str) -> None:
    path = Path(workspace) / RELATIVE
    if not path.is_file():
        raise RuntimeError("Pinned Engine ActivityStack is missing: " + RELATIVE)
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        if source.count(MARKER) != 1 or "hasLiveVirtualProcess(taskRecord, userId, activityInfo.packageName)" not in source or "private boolean hasLiveVirtualProcess(TaskRecord taskRecord, int userId, String packageName)" not in source or "if (staleTargetActivityFound)" not in source or "taskRecord = null;" not in source:
            raise RuntimeError("Partial stale-task guard detected")
        return
    if source.count(BRANCH_ANCHOR) != 1:
        raise RuntimeError("ActivityStack task-selection anchor drifted; refusing patch")
    if source.count(HELPER_ANCHOR) != 1:
        raise RuntimeError("ActivityStack helper insertion anchor drifted; refusing patch")
    if "hasLiveVirtualProcess(" in source:
        raise RuntimeError("Unmarked partial stale-task guard detected")
    updated = source.replace(BRANCH_ANCHOR, GUARD + BRANCH_ANCHOR, 1)
    updated = updated.replace(HELPER_ANCHOR, HELPER + HELPER_ANCHOR, 1)
    if updated.count(MARKER) != 1 or updated.count("private boolean hasLiveVirtualProcess(") != 1:
        raise RuntimeError("Stale-task guard generation did not produce a unique patch")
    path.write_text(updated, encoding="utf-8", newline="\n")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace")
    apply(parser.parse_args().workspace)
    print("ActivityStack stale-task process guard: PASS")
