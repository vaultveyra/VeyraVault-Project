#!/usr/bin/env python3
"""Stage 9.05: read-only audit of per-Clone notification inventory semantics."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "build_workspace"
ENGINE = WORKSPACE / "Bcore/src/main/java/top/niunaijun/blackbox/core/system/notification"
NOTIFICATION_MANAGER = ENGINE / "BNotificationManagerService.java"
NOTIFICATION_RECORD = ENGINE / "NotificationRecord.java"
ENGINE_MANIFEST = WORKSPACE / "Bcore/src/main/AndroidManifest.xml"
MAIN_ACTIVITY = ROOT / "app/src/main/java/com/veyravault/space/ui/MainActivity.java"
MANIFEST = ROOT / "app/src/main/AndroidManifest.xml"


def read_required(path: Path) -> str:
    if not path.is_file():
        raise AssertionError("Required source is missing: {}".format(path.relative_to(ROOT)))
    return path.read_text(encoding="utf-8")


def java_method_body(source: str, signature: str) -> str:
    start = source.find(signature)
    if start < 0:
        raise AssertionError("Pinned Engine method signature missing: " + signature)
    if source.find(signature, start + len(signature)) >= 0:
        raise AssertionError("Pinned Engine method signature is not unique: " + signature)
    opening = source.find("{", start)
    if opening < 0:
        raise AssertionError("Method body missing: " + signature)
    depth = 0
    state = "code"
    escaped = False
    index = opening
    while index < len(source):
        char = source[index]
        next_char = source[index + 1] if index + 1 < len(source) else ""
        if state == "line_comment":
            if char == "\n":
                state = "code"
        elif state == "block_comment":
            if char == "*" and next_char == "/":
                state = "code"
                index += 1
        elif state in ("string", "char"):
            quote = '"' if state == "string" else "'"
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                state = "code"
        else:
            if char == "/" and next_char == "/":
                state = "line_comment"
                index += 1
            elif char == "/" and next_char == "*":
                state = "block_comment"
                index += 1
            elif char == '"' :
                state = "string"
            elif char == "'":
                state = "char"
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return source[opening + 1:index]
        index += 1
    raise AssertionError("Unbalanced Java braces in method: " + signature)


def java_string_hash(value: str) -> int:
    """Java String.hashCode(), returned as a signed 32-bit integer."""
    result = 0
    for char in value:
        result = (31 * result + ord(char)) & 0xFFFFFFFF
    return result if result < 0x80000000 else result - 0x100000000


def engine_notification_id(package_name: str, user_id: int, notification_id: int) -> int:
    return java_string_hash(package_name + str(user_id) + str(notification_id))


def format_unread_badge(count):
    """Pure display rule only; never connected to a notification source in this stage."""
    if count is None or count <= 0:
        return ""
    return "∞" if count > 99 else str(count)


class Stage905ReadOnlyNotificationAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager = read_required(NOTIFICATION_MANAGER)
        cls.record = read_required(NOTIFICATION_RECORD)
        cls.engine_manifest = read_required(ENGINE_MANIFEST)
        cls.main = read_required(MAIN_ACTIVITY)
        cls.manifest = read_required(MANIFEST)

    def test_notification_record_is_process_local_package_user_inventory(self):
        self.assertIn("private final static BNotificationManagerService sService", self.manager)
        self.assertIn("private final Map<String, NotificationRecord> mNotificationRecords", self.manager)
        self.assertIn("private final Map<String, NotificationRecord> mNotificationRecords = new HashMap<>()", self.manager)
        key_body = java_method_body(
            self.manager, "private NotificationRecord getNotificationRecord(String packageName, int userId)"
        )
        self.assertIn('String key = packageName + "-" + userId;', key_body)
        self.assertIn("mNotificationRecords.get(key)", key_body)
        self.assertIn("mNotificationRecords.put(key, notificationRecord)", key_body)
        self.assertIn("public final Set<Integer> mIds = new HashSet<>()", self.record)
        self.assertNotRegex(self.manager + self.record, r"SharedPreferences|RoomDatabase|SQLiteDatabase|AtomicFile")

    def test_engine_id_formula_omits_tag(self):
        signature = "public static int getNotificationId(int userId, int notificationId, String packageName)"
        body = java_method_body(self.manager, signature)
        self.assertIn("return (packageName + userId + notificationId).hashCode();", body)
        self.assertNotIn("tag", signature.lower())
        self.assertNotIn("tag", body.lower())

    def test_distinct_user_and_notification_tuples_can_have_identical_input(self):
        # Delimiters are absent: (user 1, notification 23) and (user 12, notification 3)
        # collapse to the exact same Java hash input for the same synthetic package.
        package_name = "com.synthetic.audit.app"
        first = package_name + str(1) + str(23)
        second = package_name + str(12) + str(3)
        self.assertNotEqual((1, 23), (12, 3))
        self.assertEqual(first, second)
        self.assertEqual(
            engine_notification_id(package_name, 1, 23),
            engine_notification_id(package_name, 12, 3),
        )

    def test_distinct_package_names_can_also_collide_under_java_hashcode(self):
        first_package = "com.synthetic.Aa"
        second_package = "com.synthetic.BB"
        self.assertNotEqual(first_package, second_package)
        self.assertEqual(
            engine_notification_id(first_package, 7, 42),
            engine_notification_id(second_package, 7, 42),
        )

    def test_distinct_tags_for_same_tuple_are_not_distinguished(self):
        package_name, user_id, notification_id = "com.synthetic.tagcheck", 4, 91
        first_tag = "inbox-primary"
        second_tag = "inbox-secondary"
        self.assertNotEqual(first_tag, second_tag)
        # The production signature accepts no tag; changing only the tag cannot alter its ID.
        tagged_id = lambda _tag: engine_notification_id(package_name, user_id, notification_id)
        self.assertEqual(tagged_id(first_tag), tagged_id(second_tag))
        enqueue = java_method_body(
            self.manager, "public void enqueueNotificationWithTag(int id, String tag, Notification notification, int userId)"
        )
        self.assertIn("getNotificationId(userId, id, processByPid.getPackageName())", enqueue)
        self.assertNotIn("tag", enqueue[enqueue.find("int notificationId"):enqueue.find("int notificationId") + 120])

    def test_post_and_app_cancel_only_mutate_the_integer_id_set(self):
        enqueue = java_method_body(
            self.manager, "public void enqueueNotificationWithTag(int id, String tag, Notification notification, int userId)"
        )
        cancel = java_method_body(
            self.manager, "public void cancelNotificationWithTag(int id, String tag, int userId)"
        )
        self.assertIn("synchronized (notificationRecord.mIds)", enqueue)
        self.assertIn("notificationRecord.mIds.add(notificationId)", enqueue)
        self.assertIn("mRealNotificationManager.notify(notificationId, notification)", enqueue)
        self.assertIn("mRealNotificationManager.cancel(notificationId)", cancel)
        self.assertIn("synchronized (notificationRecord.mIds)", cancel)
        self.assertIn("notificationRecord.mIds.remove(notificationId)", cancel)
        # A Set coalesces updates/collisions to one key; it is not a message unread counter.
        id_set = set()
        id_set.add(engine_notification_id("com.synthetic.set", 2, 8))
        id_set.add(engine_notification_id("com.synthetic.set", 2, 8))
        self.assertEqual(1, len(id_set))

    def test_package_cleanup_cancels_only_tracked_ids_then_drops_record(self):
        cleanup = java_method_body(
            self.manager, "public void deletePackageNotification(String packageName, int userId)"
        )
        self.assertIn("getNotificationRecord(packageName, userId)", cleanup)
        self.assertIn("for (Integer id : notificationRecord.mIds)", cleanup)
        self.assertIn("mRealNotificationManager.cancel(id)", cleanup)
        self.assertIn("removeNotificationRecord(packageName, userId)", cleanup)
        remove_body = java_method_body(
            self.manager, "private void removeNotificationRecord(String packageName, int userId)"
        )
        self.assertIn('String key = packageName + "-" + userId;', remove_body)
        self.assertIn("mNotificationRecords.remove(key)", remove_body)

    def test_source_has_no_os_dismissal_or_semantic_unread_callback(self):
        combined = self.manager + self.record
        for unsupported in ("NotificationListenerService", "onNotificationRemoved(",
                            "onNotificationPosted(", "onMessageRead(", "unreadCount"):
            self.assertNotIn(unsupported, combined)
        for manifest in (self.manifest, self.engine_manifest):
            self.assertNotIn("android.service.notification.BIND_NOTIFICATION_LISTENER_SERVICE", manifest)
            self.assertNotIn("NotificationListenerService", manifest)
        # Existing posting/launcher-badge permissions do not declare an OS notification listener.
        self.assertIn("android.permission.POST_NOTIFICATIONS", self.engine_manifest)
        self.assertIn("android.permission.READ_APP_BADGE", self.engine_manifest)

    def test_spaces_retains_existing_markers_and_does_not_fake_unread_zero(self):
        self.assertIn("final boolean hasCustomProfile = cloneProfileConfiguredIdentities.contains(cloneIdentity);", self.main)
        self.assertIn("profileBadge.setImageResource(R.drawable.ic_vv_settings_location)", self.main)
        self.assertIn("Gravity.BOTTOM | Gravity.RIGHT", self.main)
        self.assertIn("Gravity.TOP | Gravity.RIGHT", self.main)
        self.assertIn("final TextView notificationBadge = new TextView(this);", self.main)
        self.assertIn("notificationBadge.setVisibility(View.GONE);", self.main)
        self.assertIn("Gravity.TOP | Gravity.LEFT", self.main)
        self.assertNotIn("unreadMessageCount", self.main)
        self.assertIn("Gravity.TOP | Gravity.RIGHT", self.main)

    def test_unread_badge_formatting_thresholds_without_ui_integration(self):
        # Pure presentation rule matching the request; this helper is not wired into MainActivity.
        self.assertEqual("", format_unread_badge(None))
        self.assertEqual("", format_unread_badge(0))
        self.assertEqual("", format_unread_badge(-1))
        self.assertEqual("1", format_unread_badge(1))
        self.assertEqual("99", format_unread_badge(99))
        self.assertEqual("∞", format_unread_badge(100))
        self.assertEqual("∞", format_unread_badge(1000))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Stage905ReadOnlyNotificationAudit)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("Stage 9.05 read-only Clone notification badge audit: PASS (synthetic/source-only)")
