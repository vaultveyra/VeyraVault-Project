package com.veyravault.space.ui;

import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import com.veyravault.space.core.CompatibilityManager;
import com.veyravault.space.core.EngineOperationQueue;
import com.veyravault.space.core.LocaleHelper;

public class CompatibilityReportActivity extends BaseActivity {
    private LinearLayout diagnosticsRows;
    private boolean fa;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        fa = LocaleHelper.isPersian(this);
        int ink = UiPalette.textPrimary(getApplicationContext());
        int muted = UiPalette.textSecondary(getApplicationContext());
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(16), dp(12), dp(16), dp(28));
        root.setBackgroundColor(UiPalette.page(this));

        root.addView(createVeyraDetailHeader(fa,
                fa ? "گزارش سازگاری" : "Compatibility Report",
                fa
                        ? "بررسی تشخیصی فقط‌خواندنی؛ بدون تغییر تنظیمات، مجوزها، مسیر شبکه یا داده Clone"
                        : "Read-only diagnostics; no settings, permissions, network routes or Clone data are changed"));

        diagnosticsRows = new LinearLayout(this);
        diagnosticsRows.setOrientation(LinearLayout.VERTICAL);
        TextView loading = new TextView(this);
        loading.setText(fa ? "در حال بررسی وضعیت سازگاری..." : "Checking compatibility status...");
        loading.setTextSize(14);
        loading.setTextColor(ink);
        diagnosticsRows.addView(loading);
        root.addView(diagnosticsRows);

        Button cloneDiagnostics = new Button(this);
        cloneDiagnostics.setAllCaps(false);
        cloneDiagnostics.setText(fa ? "عیب‌یابی اختصاصی Cloneها" : "Per-Clone App Diagnostics");
        styleVeyraSecondaryAction(cloneDiagnostics);
        cloneDiagnostics.setOnClickListener(v ->
                startActivity(new android.content.Intent(
                        CompatibilityReportActivity.this, AppCompatibilityDiagnosticsActivity.class)));
        root.addView(cloneDiagnostics);

        TextView footer = new TextView(this);
        footer.setText(fa
                ? "محدودیت: این گزارش سازگاری برنامه‌های مجازی‌شده یا موفقیت نشست‌ها را تضمین نمی‌کند. برای خطای ABI هنگام افزودن برنامه، جزئیات معماری میزبان و ABIهای APK همان برنامه در پنجرهٔ خطای افزودن نمایش داده می‌شود."
                : "Limit: this report does not certify compatibility of virtualized apps or session behavior. App-specific failures require separate diagnosis. For an ABI rejection while adding an app, the Add App error dialog shows host bitness and the selected APK set's ABI directories.");
        footer.setTextSize(13);
        footer.setTextColor(muted);
        footer.setPadding(0, dp(8), 0, dp(8));
        root.addView(footer);

        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(UiPalette.page(this));
        scroll.addView(root);
        setContentView(scroll);
        loadCompatibilitySnapshot(ink);
    }

    private android.graphics.drawable.GradientDrawable reportRowSurface() {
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

    private void addCompatibilityStatusCard(CompatibilityManager.CheckItem item) {
        String key = item.key.toUpperCase(java.util.Locale.ROOT);
        if ("engine_abi_selection".equals(item.key)) {
            key = fa ? "انتخاب ABI موتور" : "ENGINE ABI SELECTION";
        }
        String status = item.status.name();

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(14), dp(12), dp(14), dp(12));
        card.setBackground(reportRowSurface());
        card.setElevation(dp(1));
        card.setFocusable(true);
        card.setClickable(false);
        card.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        card.setContentDescription(key + ", " + status + ". " + item.detail);

        LinearLayout heading = new LinearLayout(this);
        heading.setOrientation(LinearLayout.HORIZONTAL);
        heading.setGravity(Gravity.CENTER_VERTICAL);
        heading.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);

        TextView title = new TextView(this);
        title.setText(key);
        title.setTextSize(13f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(UiPalette.textPrimary(this));
        title.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        heading.addView(title, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView statusChip = new TextView(this);
        statusChip.setText(status);
        statusChip.setTextSize(11f);
        statusChip.setTypeface(Typeface.DEFAULT_BOLD);
        statusChip.setGravity(Gravity.CENTER);
        statusChip.setPadding(dp(10), dp(5), dp(10), dp(5));
        statusChip.setClickable(false);
        statusChip.setFocusable(false);
        statusChip.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        int foreground;
        int background;
        switch (item.status) {
            case OK:
                foreground = UiPalette.success(this);
                background = UiPalette.successSurface(this);
                break;
            case WARNING:
                foreground = UiPalette.warning(this);
                background = UiPalette.warningSurface(this);
                break;
            case INFO:
            default:
                foreground = UiPalette.accent(this);
                background = UiPalette.accentSurface(this);
                break;
        }
        statusChip.setTextColor(foreground);
        GradientDrawable chipSurface = new GradientDrawable();
        chipSurface.setColor(background);
        chipSurface.setCornerRadius(dp(12));
        chipSurface.setStroke(dp(1), UiPalette.border(this));
        statusChip.setBackground(chipSurface);
        LinearLayout.LayoutParams chipParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        chipParams.setMarginStart(dp(8));
        heading.addView(statusChip, chipParams);
        card.addView(heading);

        TextView detail = new TextView(this);
        detail.setText(item.detail);
        detail.setTextSize(13f);
        detail.setTextColor(UiPalette.textSecondary(this));
        detail.setLineSpacing(dp(2), 1f);
        detail.setPadding(0, dp(7), 0, 0);
        detail.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        card.addView(detail, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout.LayoutParams cardParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cardParams.bottomMargin = dp(12);
        diagnosticsRows.addView(card, cardParams);
    }

    private void loadCompatibilitySnapshot(final int ink) {
        EngineOperationQueue.submit(
                () -> CompatibilityManager.collect(getApplicationContext()),
                (items, failure) -> {
                    if (isFinishing() || isDestroyed() || diagnosticsRows == null) return;
                    diagnosticsRows.removeAllViews();
                    if (failure != null || items == null) {
                        TextView error = new TextView(this);
                        error.setText(fa
                                ? "خواندن وضعیت سازگاری ناموفق بود؛ هیچ تغییری اعمال نشد."
                                : "Compatibility diagnostics could not be read; no changes were made.");
                        error.setTextSize(14);
                        error.setTextColor(ink);
                        diagnosticsRows.addView(error);
                        return;
                    }
                    for (CompatibilityManager.CheckItem item : items) {
                        addCompatibilityStatusCard(item);
                    }
                });
    }
}
