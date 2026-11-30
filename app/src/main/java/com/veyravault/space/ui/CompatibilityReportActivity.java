package com.veyravault.space.ui;

import android.os.Bundle;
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
        cloneDiagnostics.setBackgroundResource(com.veyravault.space.R.drawable.bg_pill_lightblue);
        cloneDiagnostics.setTextColor(UiPalette.textPrimary(this));
        cloneDiagnostics.setOnClickListener(v ->
                startActivity(new android.content.Intent(
                        CompatibilityReportActivity.this, AppCompatibilityDiagnosticsActivity.class)));
        root.addView(cloneDiagnostics);

        TextView footer = new TextView(this);
        footer.setText(fa
                ? "محدودیت: این گزارش سازگاری برنامه‌های مجازی‌شده یا موفقیت نشست‌ها را تضمین نمی‌کند. خطاهای اختصاصی هر برنامه باید جداگانه بررسی شوند."
                : "Limit: this report does not certify compatibility of virtualized apps or session behavior. App-specific failures require separate diagnosis.");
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
                        TextView row = new TextView(this);
                        String status = item.status.name();
                        row.setText(item.key.toUpperCase(java.util.Locale.ROOT)
                                + "  •  " + status + "\n" + item.detail);
                        row.setTextSize(14);
                        row.setTextColor(ink);
                        row.setPadding(dp(14), dp(13), dp(14), dp(13));
                        row.setBackground(reportRowSurface());
                        row.setElevation(dp(1));
                        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                        lp.bottomMargin = dp(16);
                        diagnosticsRows.addView(row, lp);
                    }
                });
    }
}
