package com.veyravault.space.core;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutManager;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.Icon;
import android.os.Build;
import android.widget.Toast;
import com.veyravault.space.ui.MainActivity;

public class ShortcutHelper {
    public static void addCloneToHome(Context ctx, CloneStore.CloneEntry entry) {
        if (ctx == null || entry == null || entry.packageName == null
                || entry.packageName.trim().isEmpty() || entry.userId < 0) return;
        final Context appContext = ctx.getApplicationContext();
        final CloneStore.CloneEntry target = new CloneStore.CloneEntry();
        target.packageName = entry.packageName;
        target.userId = entry.userId;
        target.displayName = entry.displayName;

        // Use the same FIFO as launch/uninstall so a shortcut cannot be published
        // after a cleanup intent for this exact package/user identity.
        EngineOperationQueue.submit(() -> {
            CloneStore.requireCloneOperational(appContext, target.packageName, target.userId);
            Intent launchIntent = new Intent(appContext, MainActivity.class);
            launchIntent.setAction(Intent.ACTION_VIEW);
            launchIntent.putExtra("shortcut_pkg", target.packageName);
            launchIntent.putExtra("shortcut_uid", target.userId);
            launchIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);

            Bitmap bmp = getAppBitmap(appContext, target.packageName);
            String label = (target.displayName == null ? target.packageName : target.displayName)
                    + " (" + target.getSpaceNumber() + ")";
            if (Build.VERSION.SDK_INT >= 26) {
                ShortcutManager sm = appContext.getSystemService(ShortcutManager.class);
                if (sm != null && sm.isRequestPinShortcutSupported()) {
                    ShortcutInfo info = new ShortcutInfo.Builder(appContext,
                            target.packageName + "_" + target.userId)
                            .setShortLabel(label)
                            .setIcon(Icon.createWithBitmap(bmp))
                            .setIntent(launchIntent)
                            .build();
                    PendingIntent cb = PendingIntent.getBroadcast(appContext, 0, new Intent(),
                            PendingIntent.FLAG_IMMUTABLE);
                    return sm.requestPinShortcut(info, cb.getIntentSender());
                }
            }
            Intent legacy = new Intent("com.android.launcher.action.INSTALL_SHORTCUT");
            legacy.putExtra(Intent.EXTRA_SHORTCUT_INTENT, launchIntent);
            legacy.putExtra(Intent.EXTRA_SHORTCUT_NAME, label);
            legacy.putExtra(Intent.EXTRA_SHORTCUT_ICON, bmp);
            appContext.sendBroadcast(legacy);
            return true;
        }, (created, failure) -> {
            if (failure != null || !Boolean.TRUE.equals(created)) {
                Toast.makeText(appContext,
                        LocaleHelper.isPersian(appContext)
                                ? "میانبر ایجاد نشد؛ ممکن است کلون در حال حذف باشد."
                                : "Shortcut was not created; the Clone may be retiring.",
                        Toast.LENGTH_LONG).show();
                return;
            }
            Toast.makeText(appContext,
                    LocaleHelper.isPersian(appContext)
                            ? "درخواست افزودن میانبر ارسال شد"
                            : "Shortcut request submitted",
                    Toast.LENGTH_SHORT).show();
        });
    }
    private static Bitmap getAppBitmap(Context ctx, String pkg) {
        try {
            Drawable d = ctx.getPackageManager().getApplicationIcon(pkg);
            Bitmap b = Bitmap.createBitmap(128, 128, Bitmap.Config.ARGB_8888);
            Canvas c = new Canvas(b);
            d.setBounds(0, 0, 128, 128);
            d.draw(c);
            return b;
        } catch (Exception e) {
            return Bitmap.createBitmap(64, 64, Bitmap.Config.ARGB_8888);
        }
    }
}
