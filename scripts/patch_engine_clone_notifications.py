#!/usr/bin/env python3
"""Apply the audited per-Clone notification identity/count patch to the pinned Engine workspace."""
from __future__ import annotations

from pathlib import Path


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count == 0:
        raise RuntimeError("Pinned notification patch anchor missing: " + label)
    if count != 1:
        raise RuntimeError("Pinned notification patch anchor is ambiguous: " + label)
    return source.replace(old, new, 1)



def ensure_method_terminal_return(source: str, signature: str, statement: str) -> str:
    start = source.find(signature)
    if start < 0 or source.find(signature, start + len(signature)) >= 0:
        raise RuntimeError("Pinned notification method missing or duplicated: " + signature)
    opening = source.find("{", start)
    if opening < 0:
        raise RuntimeError("Pinned notification method body missing: " + signature)
    depth = 0
    closing = -1
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                closing = index
                break
    if closing < 0:
        raise RuntimeError("Pinned notification method braces are unbalanced: " + signature)
    body = source[opening + 1:closing]
    if not body.rstrip().endswith(statement):
        source = source[:closing] + "\n        " + statement + "\n    " + source[closing:]
    return source

def write(root: Path, relative: str, source: str) -> None:
    path = root / relative
    if not path.is_file():
        raise RuntimeError("Pinned notification source is missing: " + relative)
    path.write_text(source, encoding="utf-8", newline="")


def apply(workspace: str) -> None:
    root = Path(workspace)
    record_path = "Bcore/src/main/java/top/niunaijun/blackbox/core/system/notification/NotificationRecord.java"
    service_path = "Bcore/src/main/java/top/niunaijun/blackbox/core/system/notification/BNotificationManagerService.java"
    aidl_path = "Bcore/src/main/aidl/top/niunaijun/blackbox/core/system/notification/IBNotificationManagerService.aidl"
    facade_path = "Bcore/src/main/java/top/niunaijun/blackbox/fake/frameworks/BNotificationManager.java"
    process_path = "Bcore/src/main/java/top/niunaijun/blackbox/core/system/BProcessManagerService.java"
    remove_user_path = "Bcore/src/main/java/top/niunaijun/blackbox/core/system/pm/installer/RemoveUserExecutor.java"

    record = (root / record_path).read_text(encoding="utf-8")
    if "VEYRAVAULT_CLONE_NOTIFICATION_ENTRY" not in record:
        record = """package top.niunaijun.blackbox.core.system.notification;

import android.app.NotificationChannel;
import android.app.NotificationChannelGroup;

import java.util.HashMap;
import java.util.Map;

public class NotificationRecord {
    public final Map<String, NotificationChannel> mNotificationChannels = new HashMap<>();
    public final Map<String, NotificationChannelGroup> mNotificationChannelGroups = new HashMap<>();

    // VEYRAVAULT_CLONE_NOTIFICATION_ENTRY: exact virtual package/user notification ownership.
    public static final class NotificationEntry {
        public final String hostTag;
        public final int notificationId;
        public NotificationEntry(String hostTag, int notificationId) {
            this.hostTag = hostTag;
            this.notificationId = notificationId;
        }
    }
    public final Map<String, NotificationEntry> mNotifications = new HashMap<>();
}
"""
    else:
        required = ("VEYRAVAULT_CLONE_NOTIFICATION_ENTRY", "Map<String, NotificationEntry> mNotifications")
        if any(x not in record for x in required):
            raise RuntimeError("Partially applied Clone notification record patch")
    write(root, record_path, record)

    aidl = (root / aidl_path).read_text(encoding="utf-8")
    aidl = replace_once(
        aidl,
        "    List<NotificationChannel> getNotificationChannels(String packageName, int userId);\n",
        "    List<NotificationChannel> getNotificationChannels(String packageName, int userId);\n\n"
        "    int[] getNotificationCounts(String packageName, int userId);\n",
        "notification AIDL count method",
    )
    write(root, aidl_path, aidl)

    facade = (root / facade_path).read_text(encoding="utf-8")
    if "getNotificationCounts(String packageName, int userId)" not in facade:
        anchor = """    public List<NotificationChannel> getNotificationChannels(String packageName) {
        try {
            return getService().getNotificationChannels(packageName, BActivityThread.getUserId());
        } catch (RemoteException e) {
            e.printStackTrace();
        }
        return new ArrayList<>();
    }
"""
        addition = anchor + """
    /** Explicit package/user query for the host Spaces screen; returns null on IPC failure. */
    public int[] getNotificationCounts(String packageName, int userId) {
        try {
            return getService().getNotificationCounts(packageName, userId);
        } catch (RemoteException e) {
            e.printStackTrace();
        }
        return null;
    }
"""
        facade = replace_once(facade, anchor, addition, "notification facade count method")
    write(root, facade_path, facade)

    service = (root / service_path).read_text(encoding="utf-8")
    if "VEYRAVAULT_CLONE_NOTIFICATION_COUNT_QUERY" not in service:
        service = replace_once(
            service,
            "import android.os.RemoteException;\n",
            "import android.os.RemoteException;\nimport android.service.notification.StatusBarNotification;\n",
            "StatusBarNotification import",
        )
        service = replace_once(
            service,
            """    @Override
    public List<NotificationChannel> getNotificationChannels(String packageName, int userId) throws RemoteException {
        NotificationRecord notificationRecord = getNotificationRecord(packageName, userId);
        synchronized (notificationRecord.mNotificationChannels) {
            return new ArrayList<>(notificationRecord.mNotificationChannels.values());
        }
    }
""",
            """    @Override
    public List<NotificationChannel> getNotificationChannels(String packageName, int userId) throws RemoteException {
        NotificationRecord notificationRecord = getNotificationRecord(packageName, userId);
        synchronized (notificationRecord.mNotificationChannels) {
            return new ArrayList<>(notificationRecord.mNotificationChannels.values());
        }
    }

    // VEYRAVAULT_CLONE_NOTIFICATION_COUNT_QUERY
    // Counts active notifications owned by exactly one virtual package/user. Message
    // notifications are counted by MessagingStyle message entries where available.
    @Override
    public int[] getNotificationCounts(String packageName, int userId) throws RemoteException {
        if (packageName == null || packageName.trim().isEmpty() || userId < 0
                || Build.VERSION.SDK_INT < Build.VERSION_CODES.M) {
            return new int[] {-1, -1};
        }
        StatusBarNotification[] active;
        try {
            active = mRealNotificationManager.getActiveNotifications();
        } catch (RuntimeException unavailable) {
            return new int[] {-1, -1};
        }
        if (active == null) return new int[] {-1, -1};
        String prefix = getHostTagPrefix(packageName, userId);
        int messages = 0;
        int other = 0;
        for (StatusBarNotification item : active) {
            if (item == null || item.getTag() == null || !item.getTag().startsWith(prefix)) {
                continue;
            }
            int messageEntries = getMessageEntryCount(item.getNotification());
            if (messageEntries > 0) messages += messageEntries;
            else other++;
        }
        return new int[] {messages, other};
    }

    private static int getMessageEntryCount(Notification notification) {
        if (notification == null) return 0;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N && notification.extras != null) {
            android.os.Parcelable[] messages =
                    notification.extras.getParcelableArray(Notification.EXTRA_MESSAGES);
            if (messages != null && messages.length > 0) return messages.length;
        }
        return Notification.CATEGORY_MESSAGE.equals(notification.category) ? 1 : 0;
    }

    private static String getHostTagPrefix(String packageName, int userId) {
        return "vv:" + userId + ":" + packageName + ":";
    }

    private static String getHostTag(String packageName, int userId, String originalTag) {
        return getHostTagPrefix(packageName, userId)
                + (originalTag == null ? "null" : "tag:" + originalTag);
    }

    private static String getNotificationRecordKey(int id, String tag) {
        return id + ":" + (tag == null ? "-1:" : tag.length() + ":" + tag);
    }
""",
            "notification count query insertion",
        )
        service = replace_once(
            service,
            """    public void enqueueNotificationWithTag(int id, String tag, Notification notification, int userId) {
        ProcessRecord processByPid = BProcessManagerService.get().findProcessByPid(Binder.getCallingPid());
        if (processByPid == null)
            return;
        int notificationId = getNotificationId(userId, id, processByPid.getPackageName());
""",
            """    public void enqueueNotificationWithTag(int id, String tag, Notification notification, int userId) {
        ProcessRecord processByPid = BProcessManagerService.get().findProcessByPid(Binder.getCallingPid());
        if (processByPid == null)
            return;
        int notificationId = id;
        String hostTag = getHostTag(processByPid.getPackageName(), userId, tag);
""",
            "enqueue scoped notification identity",
        )
        service = replace_once(
            service,
            """        NotificationRecord notificationRecord = getNotificationRecord(processByPid.getPackageName(), userId);
        synchronized (notificationRecord.mIds) {
            notificationRecord.mIds.add(notificationId);
        }
        mRealNotificationManager.notify(notificationId, notification);
""",
            """        NotificationRecord notificationRecord = getNotificationRecord(processByPid.getPackageName(), userId);
        mRealNotificationManager.notify(hostTag, notificationId, notification);
        synchronized (notificationRecord.mNotifications) {
            notificationRecord.mNotifications.put(getNotificationRecordKey(id, tag),
                    new NotificationRecord.NotificationEntry(hostTag, notificationId));
        }
""",
            "enqueue tag-scoped notification storage",
        )
        service = replace_once(
            service,
            """        int notificationId = getNotificationId(userId, id, processByPid.getPackageName());
        mRealNotificationManager.cancel(notificationId);

        NotificationRecord notificationRecord = getNotificationRecord(processByPid.getPackageName(), userId);
        synchronized (notificationRecord.mIds) {
            notificationRecord.mIds.remove(notificationId);
        }
""",
            """        int notificationId = id;
        String hostTag = getHostTag(processByPid.getPackageName(), userId, tag);
        mRealNotificationManager.cancel(hostTag, notificationId);

        NotificationRecord notificationRecord = getNotificationRecord(processByPid.getPackageName(), userId);
        synchronized (notificationRecord.mNotifications) {
            notificationRecord.mNotifications.remove(getNotificationRecordKey(id, tag));
        }
""",
            "cancel tag-scoped notification",
        )
        service = replace_once(
            service,
            """        for (Integer id : notificationRecord.mIds) {
            mRealNotificationManager.cancel(id);
        }
        removeNotificationRecord(packageName, userId);
""",
            """        String prefix = getHostTagPrefix(packageName, userId);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            try {
                StatusBarNotification[] active = mRealNotificationManager.getActiveNotifications();
                if (active != null) {
                    for (StatusBarNotification item : active) {
                        if (item != null && item.getTag() != null && item.getTag().startsWith(prefix)) {
                            mRealNotificationManager.cancel(item.getTag(), item.getId());
                        }
                    }
                }
            } catch (RuntimeException ignored) {
                // User removal is already underway; no cross-Clone cancellation is attempted.
            }
        }
        synchronized (notificationRecord.mNotifications) {
            for (NotificationRecord.NotificationEntry entry : notificationRecord.mNotifications.values()) {
                mRealNotificationManager.cancel(entry.hostTag, entry.notificationId);
            }
            notificationRecord.mNotifications.clear();
        }
        removeNotificationRecord(packageName, userId);
""",
            "cleanup exact clone notification tags",
        )
        service = replace_once(
            service,
            """    public static int getNotificationId(int userId, int notificationId, String packageName) {
        return (packageName + userId + notificationId).hashCode();
    }
""",
            "",
            "remove collision-prone notification hash",
        )
    else:
        required = ("getNotificationCounts(String packageName, int userId)",
                    "getHostTagPrefix(packageName, userId)",
                    "mRealNotificationManager.notify(hostTag, notificationId, notification)",
                    "mRealNotificationManager.cancel(hostTag, notificationId)")
        if any(x not in service for x in required):
            raise RuntimeError("Partially applied Clone notification service patch")
    write(root, service_path, service)

    process = (root / process_path).read_text(encoding="utf-8")
    process = replace_once(
        process,
        "            BNotificationManagerService.get().deletePackageNotification(record.getPackageName(), record.userId);\n",
        "            // Keep active Clone notifications when an app Process exits; only user removal clears them.\n",
        "preserve notifications across process death",
    )
    write(root, process_path, process)

    remove_user = (root / remove_user_path).read_text(encoding="utf-8")
    if "import top.niunaijun.blackbox.core.system.notification.BNotificationManagerService;" not in remove_user:
        remove_user = replace_once(
            remove_user,
            "package top.niunaijun.blackbox.core.system.pm.installer;\\n",
            "package top.niunaijun.blackbox.core.system.pm.installer;\\n\\n"
            "import top.niunaijun.blackbox.core.system.notification.BNotificationManagerService;\\n",
            "RemoveUserExecutor notification service import",
        )
    if "VEYRAVAULT_REMOVE_USER_NOTIFICATIONS" not in remove_user:
        remove_user = replace_once(
            remove_user,
            "        return 0;",
            "        // VEYRAVAULT_REMOVE_USER_NOTIFICATIONS: cleanup only after scoped data removal succeeds.\n"
            "        BNotificationManagerService.get().deletePackageNotification(packageName, userId);\n"
            "        return 0;",
            "RemoveUserExecutor notification cleanup",
        )
    remove_user = ensure_method_terminal_return(
        remove_user,
        "public int exec(BPackageSettings ps, InstallOption option, int userId)",
        "return 0;",
    )
    remove_user = ensure_method_terminal_return(
        remove_user,
        "private static boolean isSafeDirectoryPath(File root, File directory)",
        "return false;",
    )
    write(root, remove_user_path, remove_user)

    print("[+] Applied Clone-scoped notification tags, active message/other counts, and uninstall-only cleanup.")
