#!/usr/bin/env python3
"""Stage 9.05: per-Clone active message/notification identity and lifecycle audit."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "build_workspace"
ENGINE = WORKSPACE / "Bcore/src/main/java/top/niunaijun/blackbox/core/system/notification"
SERVICE = ENGINE / "BNotificationManagerService.java"
RECORD = ENGINE / "NotificationRecord.java"
PROCESS = WORKSPACE / "Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java"
REMOVE_USER = WORKSPACE / "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/RemoveUserExecutor.java"
MAIN = ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java"
APP_ENGINE = ROOT / "app/src/main/java/com/veyravault/space/core/Engine.java"


def read(path: Path) -> str:
    if not path.is_file():
        raise AssertionError("Required source is missing: " + str(path))
    return path.read_text(encoding="utf-8")


def method(source: str, signature: str) -> str:
    start = source.find(signature)
    if start < 0 or source.find(signature, start + len(signature)) >= 0:
        raise AssertionError("Missing or duplicated Java method: " + signature)
    opening = source.find("{", start)
    depth = 0
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[opening + 1:index]
    raise AssertionError("Unbalanced Java method: " + signature)


def format_badge(count):
    if count is None or count <= 0:
        return ""
    return "∞" if count > 99 else str(count)


class CloneNotificationBadgeAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = read(SERVICE)
        cls.record = read(RECORD)
        cls.process = read(PROCESS)
        cls.remove_user = read(REMOVE_USER)
        cls.main = read(MAIN)
        cls.app_engine = read(APP_ENGINE)

    def test_notification_record_tracks_tagged_host_notification_identity(self):
        self.assertIn("VEYRAVAULT_CLONE_NOTIFICATION_ENTRY", self.record)
        self.assertIn("Map<String, NotificationEntry> mNotifications", self.record)
        self.assertIn("hostTag", self.record)
        self.assertIn("notificationId", self.record)

    def test_host_tag_scopes_each_active_notification_to_package_and_virtual_user(self):
        prefix = method(self.service, "private static String getHostTagPrefix(String packageName, int userId)")
        self.assertIn('"vv:" + userId + ":" + packageName + ":"', prefix)
        self.assertIn("getHostTagPrefix(packageName, userId)", self.service)
        self.assertIn("getActiveNotifications()", self.service)
        self.assertNotIn("getNotificationId(userId, id, processByPid.getPackageName())", self.service)
        self.assertNotIn("String.hashCode()", self.service)

    def test_enqueue_and_cancel_use_original_tag_plus_clone_scoped_host_tag(self):
        enqueue = method(self.service, "public void enqueueNotificationWithTag(int id, String tag, Notification notification, int userId)")
        cancel = method(self.service, "public void cancelNotificationWithTag(int id, String tag, int userId)")
        self.assertIn("getHostTag(processByPid.getPackageName(), userId, tag)", enqueue)
        self.assertIn("notify(hostTag, notificationId, notification)", enqueue)
        self.assertIn("mNotifications.put(getNotificationRecordKey(id, tag)", enqueue)
        self.assertIn("getHostTag(processByPid.getPackageName(), userId, tag)", cancel)
        self.assertIn("cancel(hostTag, notificationId)", cancel)
        self.assertIn("mNotifications.remove(getNotificationRecordKey(id, tag))", cancel)

    def test_counts_only_active_notifications_for_exact_clone_and_separates_messages(self):
        counts = method(self.service, "public int[] getNotificationCounts(String packageName, int userId)")
        self.assertIn("getHostTagPrefix(packageName, userId)", counts)
        self.assertIn("item.getTag().startsWith(prefix)", counts)
        self.assertIn("getMessageEntryCount(item.getNotification())", counts)
        self.assertIn("return new int[] {messages, other}", counts)
        classify = method(self.service, "private static int getMessageEntryCount(Notification notification)")
        self.assertIn("Notification.EXTRA_MESSAGES", classify)
        self.assertIn("messages.length", classify)
        self.assertIn("Notification.CATEGORY_MESSAGE", classify)
        for private_content in ("Notification.EXTRA_TEXT", "Notification.EXTRA_TITLE", "getText()", "getTitle()"):
            self.assertNotIn(private_content, classify)

    def test_unknown_counts_fail_closed_instead_of_becoming_zero(self):
        counts = method(self.service, "public int[] getNotificationCounts(String packageName, int userId)")
        self.assertIn("new int[] {-1, -1}", counts)
        self.assertIn("Build.VERSION.SDK_INT < Build.VERSION_CODES.M", counts)

    def test_process_death_preserves_notifications_but_user_removal_cleans_them(self):
        death = method(self.process, "public void onProcessDie(ProcessRecord record)")
        self.assertIn("import top.niunaijun.blackbox.core.system.notification.BNotificationManagerService;", self.remove_user)
        self.assertNotIn("deletePackageNotification", death)
        cleanup = method(self.remove_user, "public int exec(BPackageSettings ps, InstallOption option, int userId)")
        self.assertIn("BNotificationManagerService.get().deletePackageNotification(packageName, userId)", cleanup)
        self.assertLess(cleanup.index("deletePackageNotification"), cleanup.index("return 0"))

    def test_spaces_queries_exact_clone_counts_and_refreshes_without_false_zero(self):
        self.assertIn("Engine.getCloneNotificationCounts(clone.packageName, clone.userId)", self.main)
        self.assertIn("notificationBadge.setVisibility(View.GONE)", self.main)
        self.assertIn('total > 99 ? "∞" : String.valueOf(total)', self.main)
        self.assertIn("Gravity.TOP | Gravity.RIGHT", self.main)
        self.assertIn("postDelayed(notificationRefreshRunnable, 4000L)", self.main)
        self.assertIn("getCloneNotificationCounts(String packageName, int userId)", self.app_engine)

    def test_badge_formatting_thresholds(self):
        self.assertEqual("", format_badge(None))
        self.assertEqual("", format_badge(0))
        self.assertEqual("", format_badge(-1))
        self.assertEqual("1", format_badge(1))
        self.assertEqual("99", format_badge(99))
        self.assertEqual("∞", format_badge(100))
        self.assertEqual("∞", format_badge(1000))


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(CloneNotificationBadgeAudit))
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("Stage 9.05 per-Clone active notification count audit: PASS")
