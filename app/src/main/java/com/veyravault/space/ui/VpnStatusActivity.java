package com.veyravault.space.ui;

import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import com.veyravault.space.core.LocaleHelper;

public class VpnStatusActivity extends BaseActivity {
    private enum VpnObservation { ACTIVE, INACTIVE, UNKNOWN }

    private ImageView statusIconView;
    private TextView statusTitleView;
    private TextView statusChipView;
    private TextView statusDetailView;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        boolean fa = LocaleHelper.isPersian(this);
        LinearLayout shell = new LinearLayout(this);
        shell.setOrientation(LinearLayout.VERTICAL);
        shell.setBackgroundColor(UiPalette.page(this));
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(20), dp(18), dp(20), dp(24));
        scroll.addView(content);
        shell.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.VERTICAL);
        header.setPadding(dp(4), dp(4), dp(4), dp(18));
        header.setBackgroundResource(com.veyravault.space.R.drawable.bg_settings_wave);
        LinearLayout brandLine = new LinearLayout(this);
        brandLine.setGravity(Gravity.CENTER_VERTICAL);
        ImageView shield = new ImageView(this);
        shield.setImageResource(com.veyravault.space.R.drawable.ic_veyra_shield_mark);
        shield.setContentDescription(fa ? "نشان VeyraVault" : "VeyraVault shield");
        brandLine.addView(shield, new LinearLayout.LayoutParams(dp(42), dp(46)));
        LinearLayout brandCopy = new LinearLayout(this);
        brandCopy.setOrientation(LinearLayout.VERTICAL);
        brandCopy.setPadding(dp(10), 0, dp(8), 0);
        brandCopy.addView(heading("VeyraVault", 19));
        brandCopy.addView(body(fa ? "اتصال امن و شفاف" : "Secure and transparent connection status"));
        brandLine.addView(brandCopy, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        header.addView(brandLine);
        LinearLayout actions = new LinearLayout(this);
        actions.setGravity(Gravity.CENTER_VERTICAL);
        actions.setPadding(0, dp(12), 0, 0);
        actions.addView(createLanguageAction(fa), new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        actions.addView(createQuickLockControl(fa), new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        header.addView(actions);
        TextView pageTitle = heading(fa ? "وضعیت VPN" : "VPN Status", 23);
        pageTitle.setPadding(0, dp(17), 0, dp(4));
        header.addView(pageTitle);
        content.addView(header);

        LinearLayout statusCard = card();
        statusIconView = new ImageView(this);
        statusIconView.setScaleType(ImageView.ScaleType.FIT_CENTER);
        statusCard.addView(statusIconView,
                new LinearLayout.LayoutParams(dp(56), dp(56)));
        statusTitleView = heading("", 18);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        titleParams.topMargin = dp(12);
        statusCard.addView(statusTitleView, titleParams);
        statusChipView = new TextView(this);
        statusChipView.setTextSize(11f);
        statusChipView.setTypeface(Typeface.DEFAULT_BOLD);
        statusChipView.setPadding(dp(10), dp(6), dp(10), dp(6));
        statusChipView.setClickable(false);
        statusChipView.setFocusable(false);
        LinearLayout.LayoutParams chipParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        chipParams.topMargin = dp(10);
        statusCard.addView(statusChipView, chipParams);
        statusDetailView = body("");
        statusDetailView.setPadding(0, dp(8), 0, 0);
        statusCard.addView(statusDetailView);
        LinearLayout.LayoutParams statusParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        statusParams.topMargin = dp(12);
        content.addView(statusCard, statusParams);
        renderVpnObservation(fa);

        LinearLayout infoCard = card();
        ImageView infoIcon = new ImageView(this);
        infoIcon.setImageResource(com.veyravault.space.R.drawable.ic_vv_info);
        infoIcon.setColorFilter(UiPalette.accent(this));
        infoCard.addView(infoIcon, new LinearLayout.LayoutParams(dp(28), dp(28)));
        TextView infoTitle = heading(fa ? "شفافیت قابلیت‌ها" : "Capability transparency", 15);
        infoTitle.setPadding(0, dp(10), 0, dp(4));
        infoCard.addView(infoTitle);
        infoCard.addView(body(fa
                ? "در نسخهٔ فعلی، سرویس VPN اختصاصی VeyraVault، فهرست سرورها و اتصال/قطع اتصال توسط برنامه پیاده‌سازی نشده است. این صفحه فقط وضعیت انتقال VPN سیستم Android را به‌صورت خواندنی نمایش می‌دهد و هیچ تنظیم شبکه‌ای را تغییر نمی‌دهد."
                : "This release does not implement a dedicated VeyraVault VPN service, server inventory, or app-controlled connect/disconnect flow. This page only reads Android's system VPN transport status and does not change network settings."));
        LinearLayout.LayoutParams infoParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        infoParams.topMargin = dp(12);
        content.addView(infoCard, infoParams);
        shell.addView(createVeyraBottomNavigation(fa, "vpn"));
        setContentView(shell);
    }

    @Override protected void onResume() {
        super.onResume();
        if (statusIconView != null && statusTitleView != null && statusDetailView != null) {
            renderVpnObservation(LocaleHelper.isPersian(this));
        }
    }

    private void renderVpnObservation(boolean fa) {
        if (statusIconView == null || statusTitleView == null || statusDetailView == null) return;
        VpnObservation observation = readSystemVpnState();
        statusIconView.setImageResource(com.veyravault.space.R.drawable.ic_vv_nav_vpn);
        statusIconView.setColorFilter(observation == VpnObservation.ACTIVE
                ? UiPalette.success(this)
                : observation == VpnObservation.UNKNOWN ? UiPalette.warning(this)
                : UiPalette.accent(this));
        statusIconView.setContentDescription(observation == VpnObservation.ACTIVE
                ? (fa ? "وضعیت انتقال VPN شناسایی شد" : "VPN transport detected")
                : observation == VpnObservation.INACTIVE
                    ? (fa ? "انتقال VPN شناسایی نشد" : "No VPN transport detected")
                    : (fa ? "وضعیت VPN نامشخص" : "VPN status unknown"));

        statusTitleView.setText(observation == VpnObservation.ACTIVE
                ? (fa ? "انتقال VPN شناسایی شد" : "VPN transport detected")
                : observation == VpnObservation.INACTIVE
                    ? (fa ? "انتقال VPN فعال شناسایی نشد" : "No active VPN transport detected")
                    : (fa ? "وضعیت VPN در دسترس نیست" : "VPN status unavailable"));
        renderStatusChip(observation, fa);
        statusDetailView.setText(observation == VpnObservation.ACTIVE
                ? (fa ? "اندروید یک شبکه با نوع انتقال VPN را گزارش می‌کند. این وضعیت به‌تنهایی اتصال به سرویس اختصاصی VeyraVault را ثابت نمی‌کند."
                      : "Android reports a network with VPN transport. This alone does not prove a connection to a VeyraVault provider.")
                : observation == VpnObservation.INACTIVE
                    ? (fa ? "در snapshot قابل‌خواندن فعلی، Android شبکه‌ای با نوع انتقال VPN گزارش نکرد."
                          : "In the readable network snapshot, Android did not report a VPN transport.")
                    : (fa ? "اندروید اطلاعات کافی برای تشخیص وضعیت انتقال VPN ارائه نکرد. این وضعیت به معنی غیرفعال بودن VPN نیست."
                          : "Android did not provide a reliable VPN transport snapshot. This does not prove that VPN is inactive."));
    }

    private void renderStatusChip(VpnObservation observation, boolean fa) {
        final String label;
        final int foreground;
        final int backgroundColor;
        if (observation == VpnObservation.ACTIVE) {
            label = fa ? "اندروید: انتقال VPN شناسایی شد" : "ANDROID VPN TRANSPORT DETECTED";
            foreground = UiPalette.success(this);
            backgroundColor = UiPalette.successSurface(this);
        } else if (observation == VpnObservation.INACTIVE) {
            label = fa ? "اندروید: انتقال VPN شناسایی نشد" : "ANDROID VPN TRANSPORT NOT DETECTED";
            foreground = UiPalette.accent(this);
            backgroundColor = UiPalette.accentSurface(this);
        } else {
            label = fa ? "وضعیت VPN اندروید نامشخص" : "ANDROID VPN STATUS UNKNOWN";
            foreground = UiPalette.warning(this);
            backgroundColor = UiPalette.warningSurface(this);
        }
        statusChipView.setText(label);
        statusChipView.setTextColor(foreground);
        statusChipView.setContentDescription(label);
        GradientDrawable surface = new GradientDrawable();
        surface.setColor(backgroundColor);
        surface.setCornerRadius(dp(12));
        surface.setStroke(dp(1), UiPalette.border(this));
        statusChipView.setBackground(surface);
    }

    private LinearLayout card() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(16), dp(16), dp(16));
        GradientDrawable background = new GradientDrawable();
        background.setColor(UiPalette.surface(this));
        background.setCornerRadius(dp(19));
        background.setStroke(dp(1), UiPalette.border(this));
        card.setBackground(background);
        return card;
    }

    private TextView heading(String value, int size) {
        TextView text = new TextView(this);
        text.setText(value);
        text.setTextSize(size);
        text.setTypeface(Typeface.DEFAULT_BOLD);
        text.setTextColor(UiPalette.textPrimary(this));
        return text;
    }

    private TextView body(String value) {
        TextView text = new TextView(this);
        text.setText(value);
        text.setTextSize(13f);
        text.setTextColor(UiPalette.textSecondary(this));
        return text;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private VpnObservation readSystemVpnState() {
        if (Build.VERSION.SDK_INT < 23) return VpnObservation.UNKNOWN;
        try {
            ConnectivityManager cm = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm == null) return VpnObservation.UNKNOWN;
            Network[] networks = cm.getAllNetworks();
            if (networks == null || networks.length == 0) return VpnObservation.UNKNOWN;

            boolean sawCapabilities = false;
            boolean unreadableNetwork = false;
            for (Network network : networks) {
                if (network == null) {
                    unreadableNetwork = true;
                    continue;
                }
                NetworkCapabilities capabilities = cm.getNetworkCapabilities(network);
                if (capabilities == null) {
                    unreadableNetwork = true;
                    continue;
                }
                sawCapabilities = true;
                if (capabilities.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) {
                    return VpnObservation.ACTIVE;
                }
            }
            return sawCapabilities && !unreadableNetwork
                    ? VpnObservation.INACTIVE : VpnObservation.UNKNOWN;
        } catch (RuntimeException unavailable) {
            // Missing permission/service or a changing network snapshot is not proof of inactivity.
            return VpnObservation.UNKNOWN;
        }
    }
}
