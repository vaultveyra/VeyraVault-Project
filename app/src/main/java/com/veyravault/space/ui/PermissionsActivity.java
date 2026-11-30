package com.veyravault.space.ui;

import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.CheckBox;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import com.veyravault.space.R;
import com.veyravault.space.core.CloneStore;
import com.veyravault.space.core.LocaleHelper;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Read-only permission inventory for the VeyraVault host or one exact Clone identity. */
public class PermissionsActivity extends BaseActivity {
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private ExecutorService permissionExecutor;
    private int permissionLoadGeneration;
    private boolean fa;

    private static final class PermissionRow {
        final String permission;
        final boolean checked;
        final String stateLabel;
        final String contentDescription;

        PermissionRow(String permission, boolean checked, String stateLabel,
                      String contentDescription) {
            this.permission = permission;
            this.checked = checked;
            this.stateLabel = stateLabel;
            this.contentDescription = contentDescription;
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        fa = LocaleHelper.isPersian(this);

        final boolean cloneContext = getIntent().hasExtra("pkg") || getIntent().hasExtra("uid");
        final String requestedPackage = getIntent().getStringExtra("pkg");
        final int requestedUserId = getIntent().getIntExtra("uid", -1);
        CloneStore.CloneEntry cloneEntry = null;
        String identityFailure = null;

        if (cloneContext) {
            if (requestedPackage == null || requestedPackage.trim().isEmpty()
                    || requestedUserId < 0) {
                identityFailure = fa
                        ? "شناسهٔ Clone ناقص یا نامعتبر است؛ مجوزهای برنامهٔ میزبان جایگزین نمی‌شوند."
                        : "Clone identity is missing or invalid; host permissions will not be used as a fallback.";
            } else {
                cloneEntry = CloneStore.getClone(this, requestedPackage, requestedUserId);
                if (cloneEntry == null || !requestedPackage.equals(cloneEntry.packageName)
                        || requestedUserId != cloneEntry.userId) {
                    identityFailure = fa
                            ? "Clone دقیق در فهرست فضاها پیدا نشد؛ اطلاعات میزبان نمایش داده نمی‌شود."
                            : "The exact Clone identity was not found; host permission data will not be shown.";
                }
            }
        }

        final boolean exactClone = cloneContext && cloneEntry != null && identityFailure == null;
        final String targetPackage = exactClone ? requestedPackage : getPackageName();
        final Set<String> savedDenied = new HashSet<String>();
        if (exactClone && cloneEntry.deniedPermissions != null) {
            savedDenied.addAll(cloneEntry.deniedPermissions);
        }

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(false);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(16), dp(12), dp(16), dp(24));
        root.setBackgroundColor(UiPalette.page(this));
        scroll.addView(root);

        final String title = exactClone
                ? (fa ? "مجوزهای Clone" : "Clone Permissions")
                : (identityFailure != null
                        ? (fa ? "هویت Clone نامعتبر" : "Invalid Clone Identity")
                        : (fa ? "مجوزهای VeyraVault" : "VeyraVault Permissions"));
        final String subtitle;
        if (exactClone) {
            subtitle = (fa ? "برنامه: " : "App: ")
                    + cloneEntry.displayName + "  •  " + requestedPackage
                    + "  •  " + (fa ? "فضای " : "Space ") + cloneEntry.getSpaceNumber();
        } else if (identityFailure != null) {
            subtitle = identityFailure;
        } else {
            subtitle = fa
                    ? "وضعیت واقعی مجوزهای Android برای برنامهٔ میزبان؛ فقط‌خواندنی"
                    : "Actual Android permission state for the host app; read-only";
        }
        root.addView(createVeyraDetailHeader(fa, title, subtitle));

        LinearLayout noticeCard = new LinearLayout(this);
        noticeCard.setOrientation(LinearLayout.VERTICAL);
        noticeCard.setPadding(dp(14), dp(12), dp(14), dp(12));
        noticeCard.setBackground(permissionSurface());
        LinearLayout.LayoutParams noticeParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        noticeParams.topMargin = dp(12);
        noticeCard.setLayoutParams(noticeParams);

        TextView noticeTitle = new TextView(this);
        noticeTitle.setText(fa ? "شفافیت و محدودهٔ گزارش" : "Transparency & report scope");
        noticeTitle.setTextSize(13f);
        noticeTitle.setTypeface(Typeface.DEFAULT_BOLD);
        noticeTitle.setTextColor(UiPalette.textPrimary(this));
        noticeCard.addView(noticeTitle);

        TextView notice = new TextView(this);
        notice.setText(getString(R.string.permission_policy_notice));
        notice.setTextSize(12f);
        notice.setTextColor(UiPalette.textSecondary(this));
        notice.setPadding(0, dp(5), 0, 0);
        noticeCard.addView(notice);

        TextView scopeNote = new TextView(this);
        scopeNote.setText(exactClone
                ? (fa
                        ? "وضعیت‌های زیر فقط فلگ‌های محلی ذخیره‌شده برای همین Clone هستند؛ این موارد وضعیت اعطای مجوز در Android یا اعمال‌شدن در Engine را اثبات نمی‌کنند."
                        : "The rows below are saved local flags for this exact Clone only; they do not prove Android runtime grants or Engine enforcement.")
                : (fa
                        ? "وضعیت‌های زیر از PackageManager خود Android برای VeyraVault خوانده می‌شوند و هیچ تغییری در مجوزها ایجاد نمی‌کنند."
                        : "The rows below are read from Android PackageManager for VeyraVault and do not change any permission."));
        scopeNote.setTextSize(11f);
        scopeNote.setTextColor(UiPalette.muted(this));
        scopeNote.setPadding(0, dp(7), 0, 0);
        noticeCard.addView(scopeNote);
        root.addView(noticeCard);

        final TextView status = new TextView(this);
        status.setText(identityFailure == null
                ? (fa ? "در حال خواندن فهرست مجوزها…" : "Reading requested permissions…")
                : identityFailure);
        status.setTextSize(12f);
        status.setTextColor(identityFailure == null
                ? UiPalette.textSecondary(this) : UiPalette.error(this));
        status.setGravity(Gravity.CENTER);
        status.setPadding(dp(16), dp(18), dp(16), dp(18));
        status.setBackground(permissionSurface());
        LinearLayout.LayoutParams statusParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        statusParams.topMargin = dp(12);
        root.addView(status, statusParams);

        LinearLayout rows = new LinearLayout(this);
        rows.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams rowsParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rowsParams.topMargin = dp(8);
        root.addView(rows, rowsParams);

        setContentView(scroll);
        if (identityFailure == null) {
            loadPermissionRows(targetPackage, exactClone, savedDenied, status, rows);
        }
    }

    private void loadPermissionRows(String packageName, boolean exactClone, Set<String> savedDenied,
                                    TextView status, LinearLayout rows) {
        if (permissionExecutor != null) permissionExecutor.shutdownNow();
        permissionExecutor = Executors.newSingleThreadExecutor();
        final int generation = ++permissionLoadGeneration;
        final String target = packageName;
        permissionExecutor.execute(() -> {
            List<PermissionRow> resultRows = new ArrayList<PermissionRow>();
            String failure = null;
            boolean noRequestedPermissions = false;
            try {
                PackageManager manager = getApplicationContext().getPackageManager();
                PackageInfo info = manager.getPackageInfo(target, PackageManager.GET_PERMISSIONS);
                String[] requested = info.requestedPermissions;
                if (requested == null || requested.length == 0) {
                    noRequestedPermissions = true;
                } else {
                    for (String permission : requested) {
                        if (Thread.currentThread().isInterrupted()) return;
                        if (permission == null || permission.trim().isEmpty()) continue;
                        String name = permission.startsWith("android.permission.")
                                ? permission.substring("android.permission.".length())
                                : permission;
                        final boolean checked;
                        final String stateLabel;
                        if (exactClone) {
                            checked = !savedDenied.contains(permission);
                            stateLabel = fa
                                    ? (checked ? "فلگ ذخیره‌شده: مجاز (فقط Metadata)"
                                            : "فلگ ذخیره‌شده: مسدود (فقط Metadata)")
                                    : (checked ? "Saved Clone flag: Allowed (metadata only)"
                                            : "Saved Clone flag: Blocked (metadata only)");
                        } else {
                            checked = manager.checkPermission(permission, target)
                                    == PackageManager.PERMISSION_GRANTED;
                            stateLabel = fa
                                    ? (checked ? "وضعیت Android: اعطا شده" : "وضعیت Android: اعطا نشده")
                                    : (checked ? "Android state: Granted" : "Android state: Not granted");
                        }
                        resultRows.add(new PermissionRow(permission, checked, stateLabel,
                                name + ". " + stateLabel));
                    }
                    if (resultRows.isEmpty()) noRequestedPermissions = true;
                }
            } catch (Exception error) {
                failure = error.getClass().getSimpleName();
            }

            final List<PermissionRow> completedRows = resultRows;
            final String resultFailure = failure;
            final boolean empty = noRequestedPermissions;
            mainHandler.post(() -> {
                if (isFinishing() || isDestroyed() || generation != permissionLoadGeneration) return;
                rows.removeAllViews();
                if (resultFailure != null) {
                    status.setText(fa
                            ? "فهرست مجوزها در دسترس نیست؛ نتیجه به‌عنوان فهرست خالی ثبت نمی‌شود. (" + resultFailure + ")"
                            : "The permission list is unavailable; this is not reported as an empty list. (" + resultFailure + ")");
                    status.setTextColor(UiPalette.error(this));
                    return;
                }
                if (empty) {
                    status.setText(fa ? "این بسته مجوز درخواستی ثبت‌شده‌ای ندارد."
                            : "This package declares no requested permissions.");
                    status.setTextColor(UiPalette.textSecondary(this));
                    return;
                }
                status.setVisibility(View.GONE);
                for (PermissionRow item : completedRows) {
                    CheckBox row = new CheckBox(this);
                    row.setText(item.permission + "  •  " + item.stateLabel);
                    row.setTextSize(12f);
                    row.setTextColor(UiPalette.textPrimary(this));
                    row.setChecked(item.checked);
                    row.setEnabled(false);
                    row.setAlpha(1f);
                    row.setContentDescription(item.contentDescription);
                    row.setPadding(dp(10), dp(7), dp(10), dp(7));
                    LinearLayout.LayoutParams rowParams = new LinearLayout.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                    rowParams.topMargin = dp(4);
                    row.setBackground(permissionSurface());
                    rows.addView(row, rowParams);
                }
            });
        });
    }

    private android.graphics.drawable.GradientDrawable permissionSurface() {
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(UiPalette.surfaceElevated(this));
        surface.setCornerRadius(dp(15));
        surface.setStroke(dp(1), UiPalette.border(this));
        return surface;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    protected void onDestroy() {
        permissionLoadGeneration++;
        if (permissionExecutor != null) {
            permissionExecutor.shutdownNow();
            permissionExecutor = null;
        }
        mainHandler.removeCallbacksAndMessages(null);
        super.onDestroy();
    }
}
