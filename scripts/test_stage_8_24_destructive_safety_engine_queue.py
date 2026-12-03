from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "app/src/main/java/com/veyravault/space/ui"
CORE = ROOT / "app/src/main/java/com/veyravault/space/core"

main = (UI / "MainActivity.java").read_text(encoding="utf-8")
engine = (CORE / "Engine.java").read_text(encoding="utf-8")
per_clone = (UI / "AppCompatibilityDiagnosticsActivity.java").read_text(encoding="utf-8")
compat_report = (UI / "CompatibilityReportActivity.java").read_text(encoding="utf-8")
dashboard = (UI / "DashboardActivity.java").read_text(encoding="utf-8")
queue = (CORE / "EngineOperationQueue.java").read_text(encoding="utf-8")

# Destructive per-Clone actions require an explicit warning and affirmative action.
assert "confirmClearCloneData(item)" in main
assert "confirmUninstallClone(item)" in main
assert "confirmBatchUninstall(all, checked, selected)" in main
for evidence in (
    "This action cannot be undone",
    "Saved sign-ins and sessions",
    "make an independent backup",
    "Final confirmation for batch uninstall",
    "may be permanently lost",
):
    assert evidence in main, f"Missing destructive-action warning: {evidence}"
assert main.index("confirmClearCloneData(item)") < main.index("Engine.clearCloneData(item.packageName")
assert main.index("confirmUninstallClone(item)") < main.index("Engine.uninstallClone(item.packageName")
assert main.index("confirmBatchUninstall(all, checked, selected)") < main.index("runBatchUninstall(all, checked, 0")

# Engine wrappers report dispatch only; they do not fabricate successful completion.
assert "public static boolean stopClone(String pkg, int userId)" in engine
assert "public static boolean clearCloneData(String pkg, int userId)" in engine
assert "pinned Engine clearPackage call returns normally" in engine
assert "may still mean partial deletion occurred" in engine
assert "forensic secure-erasure guarantee" in engine
assert "process-termination result" in engine
# Clear Data runs in a block lambda on the shared queue, guarded for this exact Clone.
clear_start = main.index("private void confirmClearCloneData(")
clear_end = main.index("private void confirmUninstallClone(", clear_start)
clear_method = main[clear_start:clear_end]
assert "EngineOperationQueue.submit(" in clear_method
assert "CloneStore.requireCloneOperational(getApplicationContext()," in clear_method
assert "item.packageName, item.userId" in clear_method
assert "Engine.clearCloneData(item.packageName, item.userId)" in clear_method
assert clear_method.index("CloneStore.requireCloneOperational(") < clear_method.index(
    "Engine.clearCloneData(item.packageName, item.userId)"
)
assert "(dispatched, failure) ->" in clear_method
assert "failure == null && Boolean.TRUE.equals(dispatched)" in clear_method
assert "forensic erasure is not independently verified" in clear_method
assert "Boolean.TRUE.equals(dispatched)" in main
assert "Engine.stopClone(item.packageName, item.userId)" in main

# All production Activity callers of CompatibilityManager perform Engine work through
# the single process-wide Engine queue, rather than private Executors or the UI thread.
assert "EngineOperationQueue.submit" in per_clone
assert "CompatibilityManager.formatCloneReport(getApplicationContext(), clone)" in per_clone
assert "ExecutorService diagnosticsWorker" not in per_clone
assert "EngineOperationQueue.submit" in compat_report
assert "CompatibilityManager.collect(getApplicationContext())" in compat_report
assert "CompatibilityManager.collect(this)" not in compat_report
assert "EngineOperationQueue.submit" in dashboard
assert "Engine.getCore()" in dashboard
assert "dashboardStatusExecutor" not in dashboard
# Dashboard keeps a separate worker only for host-network observation (no virtual Engine calls).
assert "private final ExecutorService dashboardNetworkExecutor" in dashboard
network_start = dashboard.index("private void loadHostNetworkSummary(")
network_end = dashboard.index("private String describeHostNetwork(", network_start)
network_observation = dashboard[network_start:network_end]
assert "dashboardNetworkExecutor.execute(" in network_observation
assert "describeHostNetwork(appContext, fa)" in network_observation
assert "Engine." not in network_observation
assert "dashboardStatusExecutor" not in dashboard

# Security, Device Admin and Engine diagnostic reads stay inside the shared queue worker.
status_start = dashboard.index("private void refreshReadOnlyPlatformStatus(")
status_end = dashboard.index("private String describeProfileLifecycle(", status_start)
status_method = dashboard[status_start:status_end]
assert "EngineOperationQueue.submit(() -> {" in status_method
worker_start = status_method.index("EngineOperationQueue.submit(() -> {")
worker_end = status_method.index("}, (summary, failure) ->", worker_start)
status_worker = status_method[worker_start:worker_end]
assert "Engine.getCore()" in status_worker
assert "Engine.getProfileLifecycleDiagnostic()" in status_worker
assert "private static final ExecutorService ENGINE" in queue

print("PASS: Clear Data and single/batch uninstall require explicit, data-loss-aware confirmation.")
print("PASS: Stop and Clear wrappers distinguish dispatch from verified completion.")
print("PASS: compatibility and Dashboard Engine diagnostics share the serialized Engine queue.")
