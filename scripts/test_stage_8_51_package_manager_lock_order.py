#!/usr/bin/env python3
"""Stage 8.51: pinned Package Manager lock-order source audit and bounded model fixture."""
from __future__ import annotations

import importlib.util
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREPARE_PATH = ROOT / "scripts" / "prepare_workspace.py"
SPEC = importlib.util.spec_from_file_location("veyravault_prepare_stage_851", PREPARE_PATH)
assert SPEC is not None and SPEC.loader is not None
prepare = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare)

RELATIVE = Path(
    "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/"
    "BPackageManagerService.java"
)
FIXTURE = """class BPackageManagerService {
    final Object mPackages = new Object();
    final Object mInstallLock = new Object();

    public InstallResult installPackageAsUser(String file, InstallOption option, int userId) {
        synchronized (mInstallLock) {
            return installPackageAsUserLocked(file, option, userId);
        }
    }

    private InstallResult installPackageAsUserLocked(String file, InstallOption option, int userId) {
        synchronized (mPackages) {
            persistPackageState();
        }
        return result;
    }

    public void uninstallPackageAsUser(String packageName, int userId) throws RemoteException {
        synchronized (mInstallLock) {
            synchronized (mPackages) {
                BPackageSettings ps = mPackages.get(packageName);
            }
        }
    }

    public void deleteUser(int userId) throws RemoteException {
        synchronized (mPackages) {
            for (BPackageSettings ps : mPackages.values()) {
                uninstallPackageAsUser(ps.pkg.packageName, userId);
            }
        }
    }
}
"""


def run_opposing_order_fixture(timeout=0.35):
    """Model the source lock cycle with two locks; always release in finally."""
    package_lock = threading.Lock()
    install_lock = threading.Lock()
    rendezvous = threading.Barrier(2)
    attempts_finished = threading.Barrier(2)
    requested = [threading.Event(), threading.Event()]
    acquired_second = [None, None]
    errors = []

    def worker(index, first, second):
        first.acquire()
        try:
            rendezvous.wait(timeout=timeout)
            requested[index].set()
            got_second = second.acquire(timeout=timeout)
            acquired_second[index] = got_second
            if got_second:
                second.release()
            # Keep each first lock held until both reverse-order attempts have returned.
            # Otherwise the first timeout releases its lock early and lets the peer succeed.
            attempts_finished.wait(timeout=timeout * 3)
        except BaseException as exc:
            errors.append(exc)
        finally:
            first.release()

    threads = [
        threading.Thread(target=worker, args=(0, package_lock, install_lock), daemon=True),
        threading.Thread(target=worker, args=(1, install_lock, package_lock), daemon=True),
    ]
    for thread in threads:
        thread.start()
    try:
        assert requested[0].wait(timeout=timeout * 3)
        assert requested[1].wait(timeout=timeout * 3)
        for thread in threads:
            thread.join(timeout=timeout * 3)
        assert all(not thread.is_alive() for thread in threads), "fixture thread did not terminate"
        assert not errors, repr(errors)
        return acquired_second
    finally:
        # Timed acquisitions guarantee workers leave their finally blocks.
        for thread in threads:
            thread.join(timeout=timeout * 3)


def run_consistent_order_fixture(timeout=0.8):
    """Both threads acquire package then install; serialization must complete."""
    package_lock = threading.Lock()
    install_lock = threading.Lock()
    start = threading.Barrier(2)
    outcomes = []
    errors = []

    def worker():
        try:
            start.wait(timeout=timeout)
            with package_lock:
                if not install_lock.acquire(timeout=timeout):
                    outcomes.append(False)
                    return
                install_lock.release()
            outcomes.append(True)
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=timeout * 3)
    return outcomes, errors, any(thread.is_alive() for thread in threads)


class PackageManagerLockOrderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / RELATIVE
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(FIXTURE, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def run_audit(self):
        return prepare.audit_package_manager_lock_order(str(self.root))

    def test_detects_reviewed_lock_cycle_read_only(self):
        before = self.path.read_bytes()
        self.run_audit()
        self.assertEqual(before, self.path.read_bytes())

    def test_missing_nested_delete_user_call_fails_closed(self):
        self.path.write_text(FIXTURE.replace(
            "uninstallPackageAsUser(ps.pkg.packageName, userId);", "continue;"
        ), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "source contract changed"):
            self.run_audit()

    def test_missing_uninstall_package_lock_fails_closed(self):
        self.path.write_text(FIXTURE.replace(
            "synchronized (mPackages) {\n                BPackageSettings",
            "if (true) {\n                BPackageSettings"
        ), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "anchor missing or duplicated"):
            self.run_audit()

    def test_opposing_order_fixture_reaches_both_wait_points(self):
        outcomes = run_opposing_order_fixture()
        self.assertEqual(outcomes, [False, False])

    def test_consistent_order_fixture_completes_without_cycle(self):
        outcomes, errors, alive = run_consistent_order_fixture()
        self.assertEqual(outcomes, [True, True])
        self.assertEqual(errors, [])
        self.assertFalse(alive)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PackageManagerLockOrderTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("Stage 8.51 Package Manager lock-order source audit/model fixture: PASS")
