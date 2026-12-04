package com.veyravault.space.ui;

import android.content.Intent;
import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkInfo;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.ImageView;
import android.widget.TextView;
import android.widget.TextClock;
import com.veyravault.space.core.AsyncCloneRepository;
import com.veyravault.space.core.CloneStore;
import com.veyravault.space.core.LocaleHelper;
import com.veyravault.space.core.ProfileSettings;
import com.veyravault.space.core.ProfileResolver;
import com.veyravault.space.core.ProfileRuntimeApplier;
import com.veyravault.space.core.DashboardDateFormatter;
import com.veyravault.space.core.Engine;
import com.veyravault.space.core.EngineOperationQueue;
import com.veyravault.space.security.VaultDeviceAdminReceiver;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.TimeZone;
import java.lang.ref.WeakReference;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;

public class DashboardActivity extends BaseActivity {
    private final Handler dateRefreshHandler = new Handler(Looper.getMainLooper());
    private final List<Runnable> dateRefreshTasks = new ArrayList<>();
    private int dashboardStatusGeneration;
    private TextView platformSecuritySummary;
    private TextView hostNetworkSummary;
    private final ExecutorService dashboardNetworkExecutor = Executors.newSingleThreadExecutor(runnable -> {
        Thread thread = new Thread(runnable, "Veyra-DashboardNetwork");
        thread.setDaemon(true);
        return thread;
    });
    private int dashboardNetworkGeneration;

    @Override protected void onResume() {
        super.onResume();
        scheduleDateRefreshTasks();
        if (hostNetworkSummary != null) {
            loadHostNetworkSummary(hostNetworkSummary, LocaleHelper.isPersian(this));
        }
        if (com.veyravault.space.security.SecurityManager.isSessionUnlocked(this)) {
            refreshReadOnlyPlatformStatus();
        } else {
            hideReadOnlyPlatformStatus();
        }
    }

    @Override protected void onPause() {
        dashboardStatusGeneration++;
        dashboardNetworkGeneration++;
        for (Runnable task : dateRefreshTasks) dateRefreshHandler.removeCallbacks(task);
        hideReadOnlyPlatformStatus();
        super.onPause();
    }

    private void hideReadOnlyPlatformStatus() {
        if (platformSecuritySummary == null) return;
        boolean fa = LocaleHelper.isPersian(this);
        platformSecuritySummary.setText(fa
                ? "وضعیت امنیت و موتور برای حفظ حریم خصوصی پنهان شده است."
                : "Security and Engine status are hidden while this screen is inactive.");
    }

    @Override protected void onDestroy() {
        dashboardStatusGeneration++;
        dashboardNetworkGeneration++;
        dashboardNetworkExecutor.shutdownNow();
        for (Runnable task : dateRefreshTasks) dateRefreshHandler.removeCallbacks(task);
        dateRefreshTasks.clear();
        super.onDestroy();
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        final boolean fa = LocaleHelper.isPersian(this);

        LinearLayout shell = new LinearLayout(this);
        shell.setOrientation(LinearLayout.VERTICAL);
        shell.setBackgroundColor(UiPalette.page(this));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(16), dp(12), dp(16), dp(18));
        root.setBackgroundColor(UiPalette.page(this));
        scroll.addView(root);
        shell.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        // Utility controls share the exact same real language and authenticated lock actions.
        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(android.view.Gravity.CENTER);
        actions.addView(createLanguageAction(fa));
        View actionGap = new View(this);
        actions.addView(actionGap, new LinearLayout.LayoutParams(dp(10), 1));
        actions.addView(createQuickLockControl(fa));
        root.addView(actions);

        // Lightweight brand hero: vector shield only; no remote image or bitmap decoding.
        LinearLayout brand = new LinearLayout(this);
        brand.setOrientation(LinearLayout.HORIZONTAL);
        brand.setGravity(android.view.Gravity.CENTER);
        brand.setPadding(0, dp(12), 0, dp(4));
        ImageView shield = new ImageView(this);
        shield.setImageResource(com.veyravault.space.R.drawable.ic_veyra_shield_mark);
        shield.setContentDescription(fa ? "نشان VeyraVault" : "VeyraVault shield");
        brand.addView(shield, new LinearLayout.LayoutParams(dp(42), dp(42)));

        LinearLayout brandCopy = new LinearLayout(this);
        brandCopy.setOrientation(LinearLayout.VERTICAL);
        brandCopy.setPadding(dp(10), 0, dp(10), 0);
        TextView brandName = new TextView(this);
        brandName.setText("VeyraVault");
        brandName.setTextSize(24f);
        brandName.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        brandName.setTextColor(UiPalette.textPrimary(this));
        brandCopy.addView(brandName);
        TextView tagline = new TextView(this);
        tagline.setText(fa ? "امنیت، آزادی، آرامش" : "Secure spaces. Independent by design.");
        tagline.setTextSize(11f);
        tagline.setTextColor(UiPalette.muted(this));
        brandCopy.addView(tagline);
        brand.addView(brandCopy);
        root.addView(brand);

        // Centered page title with thin semantic dividers.
        LinearLayout pageTitleRow = new LinearLayout(this);
        pageTitleRow.setOrientation(LinearLayout.HORIZONTAL);
        pageTitleRow.setGravity(android.view.Gravity.CENTER);
        pageTitleRow.setPadding(0, dp(14), 0, dp(8));
        View leftRule = new View(this);
        leftRule.setBackgroundColor(UiPalette.divider(this));
        pageTitleRow.addView(leftRule, new LinearLayout.LayoutParams(0, dp(1), 1f));
        TextView pageTitle = new TextView(this);
        pageTitle.setText(fa ? "داشبورد" : "Dashboard");
        pageTitle.setTextSize(23f);
        pageTitle.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        pageTitle.setTextColor(UiPalette.textPrimary(this));
        pageTitle.setGravity(android.view.Gravity.CENTER);
        pageTitle.setPadding(dp(14), 0, dp(14), 0);
        pageTitleRow.addView(pageTitle);
        View rightRule = new View(this);
        rightRule.setBackgroundColor(UiPalette.divider(this));
        pageTitleRow.addView(rightRule, new LinearLayout.LayoutParams(0, dp(1), 1f));
        root.addView(pageTitleRow);

        // Display metrics are only a temporary first-layout fallback. The measured
        // root width below becomes authoritative for narrow/split-screen windows.
        float initialDisplayWidthDp = getResources().getDisplayMetrics().widthPixels
                / getResources().getDisplayMetrics().density;
        float initialFontScale = getResources().getConfiguration().fontScale;
        boolean initiallyCompactDashboardRows = initialDisplayWidthDp <= 380f
                || initialFontScale >= 1.25f;
        LinearLayout clocks = new LinearLayout(this);
        clocks.setGravity(android.view.Gravity.CENTER_VERTICAL);
        clocks.setPadding(0, dp(6), 0, dp(4));
        View tehranClock = clockCard(fa ? "تهران" : "Tehran", "Asia/Tehran", fa, true);
        View newYorkClock = clockCard(fa ? "نیویورک" : "New York",
                "America/New_York", fa, false);
        applyResponsiveDashboardPairLayout(
                clocks, tehranClock, newYorkClock, initiallyCompactDashboardRows);
        root.addView(clocks, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // Host device facts and saved virtual metadata are kept separate and clearly labelled.
        String hostDevice = (fa ? "دستگاه میزبان: " : "Host device: ")
                + Build.MANUFACTURER + " " + Build.MODEL
                + "  •  Android " + Build.VERSION.RELEASE;
        final TextView deviceInfo = addSummaryCard(root,
                fa ? "اطلاعات دستگاه" : "Device information", hostDevice);

        hostNetworkSummary = addSummaryCard(root,
                fa ? "وضعیت VPN و شبکه سیستم" : "System VPN & network status",
                fa ? "در حال مشاهده وضعیت واقعی Android…" : "Observing Android system state…");
        final TextView globalMetadataSummary = addSummaryCard(root,
                fa ? "مشخصات عمومی ذخیره‌شده (فقط Metadata)" : "Saved Global metadata (metadata only)",
                fa ? "در حال خواندن اطلاعات ذخیره‌شده…" : "Reading saved metadata…");
        final TextView profileSummary = addSummaryCard(root,
                fa ? "خلاصه پروفایل مؤثر Clone" : "Effective Clone profile summary",
                fa ? "در حال خواندن پروفایل‌ها…" : "Reading profile documents…");

        loadGlobalDeviceMetadata(globalMetadataSummary, fa);

        addSectionHeading(root, fa ? "آمار فضاهای شما" : "Your spaces");
        LinearLayout stats = new LinearLayout(this);
        final LinearLayout cloneCard = statCard(fa ? "تعداد کلون‌ها" : "Clones", "…");
        final TextView cloneCount = (TextView) cloneCard.getChildAt(0);
        final LinearLayout spaceCard = statCard(fa ? "تعداد فضاها" : "Spaces", "…");
        final TextView spaceCount = (TextView) spaceCard.getChildAt(0);
        applyResponsiveDashboardPairLayout(
                stats, cloneCard, spaceCard, initiallyCompactDashboardRows);
        root.addView(stats, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        final TextView registryStatus = new TextView(this);
        registryStatus.setTextSize(12f);
        registryStatus.setTextColor(UiPalette.error(this));
        registryStatus.setPadding(dp(4), dp(8), dp(4), 0);
        registryStatus.setVisibility(View.GONE);
        root.addView(registryStatus);

        // Strict async repository read: never block first-frame rendering or guess zero counts.
        AsyncCloneRepository.getInstance(getApplicationContext()).loadClones(
                new AsyncCloneRepository.Callback<List<CloneStore.CloneEntry>>() {
                    @Override public void onComplete(
                            AsyncCloneRepository.Result<List<CloneStore.CloneEntry>> result) {
                        if (isFinishing() || isDestroyed()) return;
                        if (!result.isSuccess() || result.getValue() == null) {
                            cloneCount.setText("—");
                            spaceCount.setText("—");
                            registryStatus.setText(fa
                                    ? "خواندن فهرست فضاها ناموفق بود؛ آمار در دسترس نیست."
                                    : "The Space registry could not be validated; counts are unavailable.");
                            registryStatus.setVisibility(View.VISIBLE);
                            profileSummary.setText(fa
                                    ? "پروفایل مؤثر در دسترس نیست؛ فهرست Clone قابل اعتبارسنجی نبود."
                                    : "Effective profile unavailable because the Clone registry could not be validated.");
                            return;
                        }
                        Set<Integer> spaces = new HashSet<Integer>();
                        for (CloneStore.CloneEntry clone : result.getValue()) {
                            spaces.add(clone.getSpaceNumber());
                        }
                        cloneCount.setText(String.valueOf(result.getValue().size()));
                        spaceCount.setText(String.valueOf(spaces.size()));
                        loadEffectiveProfileSummary(result.getValue(), profileSummary, fa);
                    }
                });

        platformSecuritySummary = addSummaryCard(root,
                fa ? "وضعیت امنیت و موتور (فقط خواندنی)" : "Security & Engine status (read-only)",
                fa ? "وضعیت پس از بازشدن نشست احراز‌شده خوانده می‌شود."
                   : "Read-only status is loaded while the authenticated session is active.");

        addSummaryCard(root,
                fa ? "نشانی IP عمومی" : "Public IP",
                fa ? "بررسی نشده است؛ هیچ درخواست IP به سرویس بیرونی ارسال نشده است."
                   : "Not checked. No public-IP lookup request has been sent to an external service.");

        addSectionHeading(root, fa ? "دسترسی سریع" : "Quick actions");
        addAction(root, com.veyravault.space.R.drawable.ic_vv_nav_spaces,
                fa ? "مدیریت فضاها" : "Manage Spaces",
                fa ? "مشاهده و اجرای Cloneهای موجود" : "View and launch your existing Clones",
                v -> {
                    startActivity(new Intent(DashboardActivity.this, MainActivity.class));
                    finish();
                });
        addAction(root, com.veyravault.space.R.drawable.ic_vv_nav_add,
                fa ? "افزودن برنامه" : "Add an app",
                fa ? "ساخت Clone جدید در فضای مستقل" : "Create a Clone in an independent Space",
                v -> startActivity(new Intent(DashboardActivity.this, AddAppActivity.class)));
        addAction(root, com.veyravault.space.R.drawable.ic_vv_nav_vpn,
                "VPN", fa ? "مشاهده وضعیت واقعی VPN سیستم" : "View the observed Android VPN state",
                v -> startActivity(new Intent(DashboardActivity.this, VpnStatusActivity.class)));
        addAction(root, com.veyravault.space.R.drawable.ic_vv_nav_settings,
                fa ? "تنظیمات" : "Settings",
                fa ? "پروفایل عمومی، امنیت، زبان و عیب‌یابی" : "Global profile, security, language and diagnostics",
                v -> startActivity(new Intent(DashboardActivity.this, SettingsHubActivity.class)));

        TextView zone = new TextView(this);
        zone.setText((fa ? "منطقه زمانی دستگاه میزبان: " : "Host device time zone: ")
                + TimeZone.getDefault().getID());
        zone.setTextSize(11f);
        zone.setTextColor(UiPalette.muted(this));
        zone.setGravity(android.view.Gravity.CENTER);
        zone.setPadding(0, dp(14), 0, dp(4));
        root.addView(zone);

        // Reflow both rows from the actual usable Dashboard width when the app window changes.
        // Height-only changes are ignored; existing card/TextClock instances are moved, not rebuilt.
        root.addOnLayoutChangeListener((view, left, top, right, bottom,
                                        oldLeft, oldTop, oldRight, oldBottom) -> {
            if ((right - left) == (oldRight - oldLeft)) return;
            int availableWidth = root.getWidth()
                    - root.getPaddingLeft() - root.getPaddingRight();
            if (availableWidth <= 0) return;
            boolean compact = availableWidth <= dp(380)
                    || getResources().getConfiguration().fontScale >= 1.25f;
            applyResponsiveDashboardPairLayout(
                    clocks, tehranClock, newYorkClock, compact);
            applyResponsiveDashboardPairLayout(
                    stats, cloneCard, spaceCard, compact);
        });

        shell.addView(createVeyraBottomNavigation(fa, "dashboard"));
        setContentView(shell);
    }

    // Keep periodic date refreshes active only while Dashboard is in the foreground.
    private void scheduleDateRefreshTasks() {
        for (Runnable task : dateRefreshTasks) {
            dateRefreshHandler.removeCallbacks(task);
            dateRefreshHandler.postDelayed(task, 60_000L);
        }
    }

    /**
     * Reuses the same two child views while switching between roomy and compact
     * Dashboard rows. Existing TextClock timers and async count TextViews remain attached
     * to their original card instances through a window resize.
     */
    private void applyResponsiveDashboardPairLayout(LinearLayout row,
                                                    View first,
                                                    View second,
                                                    boolean compact) {
        int wantedOrientation = compact ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL;
        if (row.getOrientation() == wantedOrientation && row.getChildCount() == 2) return;

        row.removeAllViews();
        row.setOrientation(wantedOrientation);
        if (compact) {
            row.addView(first, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            LinearLayout.LayoutParams secondParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            secondParams.topMargin = dp(8);
            row.addView(second, secondParams);
        } else {
            row.addView(first, new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
            LinearLayout.LayoutParams secondParams = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            secondParams.setMarginStart(dp(10));
            row.addView(second, secondParams);
        }
    }

    private android.graphics.drawable.GradientDrawable dashboardCardBackground() {
        android.graphics.drawable.GradientDrawable shape =
                new android.graphics.drawable.GradientDrawable();
        shape.setColor(UiPalette.surfaceElevated(this));
        shape.setCornerRadius(dp(18));
        shape.setStroke(dp(1), UiPalette.border(this));
        return shape;
    }

    private void addSectionHeading(LinearLayout root, String label) {
        TextView heading = new TextView(this);
        heading.setText(label);
        heading.setTextSize(15f);
        heading.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        heading.setTextColor(UiPalette.textPrimary(this));
        heading.setPadding(dp(3), dp(16), dp(3), dp(7));
        root.addView(heading);
    }

    private TextView addSummaryCard(LinearLayout root, String heading, String initialValue) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(14), dp(16), dp(14));
        card.setBackground(dashboardCardBackground());
        card.setElevation(dp(2));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(10);

        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setOrientation(LinearLayout.HORIZONTAL);
        titleRow.setGravity(android.view.Gravity.CENTER_VERTICAL);
        View marker = new View(this);
        marker.setBackgroundColor(UiPalette.accent(this));
        titleRow.addView(marker, new LinearLayout.LayoutParams(dp(3), dp(19)));

        TextView title = new TextView(this);
        title.setText(heading);
        title.setTextSize(14f);
        title.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        title.setTextColor(UiPalette.textPrimary(this));
        title.setPaddingRelative(dp(9), 0, dp(4), 0);
        titleRow.addView(title, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        card.addView(titleRow);

        TextView value = new TextView(this);
        value.setText(initialValue);
        value.setTextSize(12.5f);
        value.setTextColor(UiPalette.textSecondary(this));
        value.setLineSpacing(dp(2), 1f);
        value.setPadding(0, dp(8), 0, 0);
        card.addView(value);

        root.addView(card, params);
        return value;
    }

    private void refreshReadOnlyPlatformStatus() {
        if (platformSecuritySummary == null) return;
        final int generation = ++dashboardStatusGeneration;
        final Context appContext = getApplicationContext();
        final boolean fa = LocaleHelper.isPersian(this);

        // Security, system-service, and Engine status reads share one background queue.
        EngineOperationQueue.submit(() -> {
            String appLockState;
            try {
                boolean lockEnabled = com.veyravault.space.security.SecurityManager
                        .isLockEnabled(appContext);
                appLockState = !lockEnabled
                        ? (fa ? "تنظیم نشده" : "Not configured")
                        : (com.veyravault.space.security.SecurityManager.isSessionUnlocked(appContext)
                            ? (fa ? "فعال؛ نشست باز است" : "Configured; session unlocked")
                            : (fa ? "فعال؛ نشست قفل است" : "Configured; session locked"));
            } catch (RuntimeException failure) {
                appLockState = fa ? "وضعیت در دسترس نیست" : "Status unavailable";
            }

            String deviceAdminState;
            try {
                if (appContext.getSystemService(Context.DEVICE_POLICY_SERVICE) == null) {
                    deviceAdminState = fa ? "سرویس مدیر دستگاه در دسترس نیست"
                            : "Device Admin service unavailable";
                } else {
                    deviceAdminState = VaultDeviceAdminReceiver.isAntiUninstallActive(appContext)
                            ? (fa ? "فعال" : "Active")
                            : (fa ? "غیرفعال" : "Inactive");
                }
            } catch (RuntimeException failure) {
                deviceAdminState = fa ? "وضعیت در دسترس نیست" : "Status unavailable";
            }

            String engineCoreState;
            try {
                engineCoreState = Engine.getCore() != null
                        ? (fa ? "Core شناسایی شد؛ آماده‌بودن کامل تأیید نشده"
                              : "Core detected; full readiness is not verified")
                        : (fa ? "Core شناسایی نشد" : "Core not detected");
            } catch (RuntimeException failure) {
                engineCoreState = fa ? "وضعیت در دسترس نیست"
                        : "Core status unavailable";
            }

            String profileLifecycleState;
            try {
                profileLifecycleState = describeProfileLifecycle(
                        Engine.getProfileLifecycleDiagnostic(), fa);
            } catch (RuntimeException failure) {
                profileLifecycleState = fa ? "وضعیت Callback در دسترس نیست"
                        : "Callback status unavailable";
            }

            return (fa ? "قفل برنامه: " : "App lock: ") + appLockState
                    + (fa ? "\nمدیر دستگاه Android: " : "\nAndroid Device Admin: ") + deviceAdminState
                    + (fa ? "\nوضعیت Core موتور: " : "\nEngine Core: ") + engineCoreState
                    + (fa ? "\nچرخه عمر پروفایل Clone: " : "\nClone profile lifecycle: ")
                    + profileLifecycleState
                    + (fa ? "\nاین بخش فقط وضعیت را می‌خواند و هیچ تنظیم امنیتی را تغییر نمی‌دهد."
                          : "\nThis panel is read-only and does not change security settings.");
        }, (summary, failure) -> {
            final String display = failure == null && summary != null
                    ? summary
                    : (fa ? "خواندن وضعیت تشخیصی ناموفق بود؛ هیچ تغییری اعمال نشد."
                          : "Diagnostic status could not be read; no changes were made.");
            dateRefreshHandler.post(() -> {
                if (isFinishing() || isDestroyed()
                        || generation != dashboardStatusGeneration
                        || platformSecuritySummary == null) return;
                platformSecuritySummary.setText(display);
            });
        });
    }

    private String describeProfileLifecycle(String diagnostic, boolean fa) {
        if ("REGISTERED".equals(diagnostic))
            return fa ? "ثبت شده" : "Registered";
        if ("NOT_REGISTERED".equals(diagnostic))
            return fa ? "هنوز ثبت نشده" : "Not registered";
        if ("ENGINE_UNAVAILABLE".equals(diagnostic))
            return fa ? "موتور در دسترس نیست" : "Engine unavailable";
        if ("INVALID_CONTEXT".equals(diagnostic))
            return fa ? "Context معتبر نیست" : "Invalid context";
        if (diagnostic != null && diagnostic.startsWith("REGISTRATION_FAILED:"))
            return fa ? "ثبت Callback ناموفق بود" : "Callback registration failed";
        return fa ? "وضعیت نامشخص" : "Unknown status";
    }

    private void loadHostNetworkSummary(TextView target, boolean fa) {
        final int generation = ++dashboardNetworkGeneration;
        final Context appContext = getApplicationContext();
        final WeakReference<DashboardActivity> owner = new WeakReference<>(this);
        final WeakReference<TextView> targetReference = new WeakReference<>(target);
        final Handler mainHandler = dateRefreshHandler;
        try {
            dashboardNetworkExecutor.execute(() -> {
                String summary = describeHostNetwork(appContext, fa);
                mainHandler.post(() -> {
                    DashboardActivity activity = owner.get();
                    TextView view = targetReference.get();
                    if (activity == null || view == null || activity.isFinishing()
                            || activity.isDestroyed()
                            || activity.dashboardNetworkGeneration != generation) return;
                    view.setText(summary);
                });
            });
        } catch (RejectedExecutionException unavailable) {
            target.setText(fa ? "وضعیت شبکه میزبان در دسترس نیست."
                    : "Host network status is unavailable.");
        }
    }

    private String describeHostNetwork(Context context, boolean fa) {
        try {
        ConnectivityManager manager =
                (ConnectivityManager) context.getSystemService(Context.CONNECTIVITY_SERVICE);
        if (manager == null) {
            return fa ? "وضعیت شبکه میزبان در دسترس نیست."
                    : "Host network status is unavailable.";
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            Network active = manager.getActiveNetwork();
            NetworkCapabilities capabilities = active == null
                    ? null : manager.getNetworkCapabilities(active);
            if (capabilities == null) {
                return fa ? "شبکه میزبان متصل نیست یا وضعیت آن قابل خواندن نیست."
                        : "Host network is offline or its state is unavailable.";
            }

            String transport;
            if (capabilities.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) {
                transport = fa ? "حمل‌ونقل VPN سیستم" : "System VPN transport";
            } else if (capabilities.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) {
                transport = "Wi-Fi";
            } else if (capabilities.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) {
                transport = fa ? "شبکه موبایل" : "Cellular";
            } else if (capabilities.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) {
                transport = "Ethernet";
            } else {
                transport = fa ? "شبکه دیگر" : "Other network";
            }

            boolean internetCapability =
                    capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET);
            boolean validated =
                    capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
            String status = validated
                    ? (fa ? "اینترنت توسط Android تأیید شده" : "Android reports Internet validated")
                    : internetCapability
                        ? (fa ? "شبکه دارای قابلیت Internet است؛ اعتبارسنجی نشده"
                              : "Internet capability present; not validated")
                        : (fa ? "اتصال شبکه بدون قابلیت Internet" : "Connected without Internet capability");
            return (fa ? "شبکه میزبان: " : "Host network: ") + transport + " — " + status
                    + (capabilities.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
                        ? (fa ? ". این وضعیت به‌تنهایی مسیر هر Clone را اثبات نمی‌کند."
                              : ". This alone does not prove each Clone traffic route.")
                        : "");
        }

        @SuppressWarnings("deprecation")
        NetworkInfo info = manager.getActiveNetworkInfo();
        if (info == null || !info.isConnected()) {
            return fa ? "شبکه میزبان متصل نیست." : "Host network is offline.";
        }
        @SuppressWarnings("deprecation")
        String typeName = info.getTypeName();
        return (fa ? "شبکه میزبان: " : "Host network: ") + typeName
                + (fa ? " (متصل؛ دسترسی اینترنت جداگانه تأیید نشده است)"
                      : " (connected; Internet reachability is not independently verified)");
        } catch (RuntimeException failure) {
            return fa ? "وضعیت شبکه میزبان در دسترس نیست."
                    : "Host network status is unavailable.";
        }
    }

    private void loadGlobalDeviceMetadata(TextView target, boolean fa) {
        AsyncCloneRepository.getInstance(getApplicationContext()).loadGlobalEnvironment(result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess() || result.getValue() == null) {
                target.setText((fa ? "خواندن Metadata سراسری ناموفق بود: "
                        : "Could not read Global metadata: ") + result.getMessage());
                return;
            }
            CloneStore.GlobalEnvConfig config = result.getValue();
            String brand = safeDisplayValue(config.brand);
            String model = safeDisplayValue(config.model);
            String country = safeDisplayValue(config.countryIso);
            String operator = safeDisplayValue(config.simOperator);
            target.setText((fa ? "برند/مدل ذخیره‌شده: " : "Saved brand/model: ")
                    + brand + " / " + model
                    + (fa ? "\nکد کشور ذخیره‌شده: " : "\nSaved country code: ") + country
                    + (fa ? "\nکد اپراتور ذخیره‌شده: " : "\nSaved operator code: ") + operator
                    + (fa ? "\nاین مقادیر فقط Metadata هستند و موتور فعلی آن‌ها را به برنامه‌های Clone اعمال نمی‌کند."
                          : "\nThese are metadata only; the pinned engine does not apply them to cloned apps."));
        });
    }

    private void loadEffectiveProfileSummary(List<CloneStore.CloneEntry> clones,
                                             TextView target, boolean fa) {
        AsyncCloneRepository repository = AsyncCloneRepository.getInstance(getApplicationContext());
        repository.loadGlobalProfile(globalResult -> {
            if (isFinishing() || isDestroyed()) return;
            if (!globalResult.isSuccess() || globalResult.getValue() == null) {
                target.setText((fa ? "خواندن پیش‌فرض‌های سراسری ناموفق بود: "
                        : "Could not read Global defaults: ") + globalResult.getMessage());
                return;
            }
            ProfileSettings global = globalResult.getValue();
            repository.loadLastActiveLaunch(activeResult -> {
                if (isFinishing() || isDestroyed()) return;
                if (!activeResult.isSuccess()) {
                    target.setText((fa ? "خواندن آخرین Clone ناموفق بود: "
                            : "Could not read the last launched Clone: ") + activeResult.getMessage());
                    return;
                }
                CloneStore.CloneEntry active = activeResult.getValue();
                if (active == null) {
                    renderEffectiveProfile(target, new ProfileSettings(), global, fa,
                            fa ? "آخرین Clone ثبت‌شده‌ای وجود ندارد؛ پیش‌فرض Global/System نمایش داده می‌شود."
                               : "No last-launched Clone is recorded; showing Global/System defaults.");
                    return;
                }

                boolean identityFound = false;
                for (CloneStore.CloneEntry entry : clones) {
                    if (entry != null && active.packageName != null
                            && active.packageName.equals(entry.packageName)
                            && active.userId == entry.userId) {
                        identityFound = true;
                        break;
                    }
                }
                if (!identityFound) {
                    target.setText(fa
                            ? "آخرین نشانگر اجرا با Registry فعلی Clone تطبیق ندارد؛ پروفایل Clone نمایش داده نمی‌شود."
                            : "The last-launch marker does not match the current Clone registry; Clone profile is not displayed.");
                    return;
                }

                repository.loadCloneProfile(active.packageName, active.userId, cloneResult -> {
                    if (isFinishing() || isDestroyed()) return;
                    if (!cloneResult.isSuccess() || cloneResult.getValue() == null) {
                        target.setText((fa ? "خواندن پروفایل Clone ناموفق بود: "
                                : "Could not read Clone profile: ") + cloneResult.getMessage());
                        return;
                    }
                    String label = active.displayName == null || active.displayName.trim().isEmpty()
                            ? active.packageName : active.displayName;
                    String context = (fa ? "آخرین Clone ثبت‌شده: " : "Last recorded Clone: ")
                            + label + " (" + (fa ? "فضای " : "Space ") + active.getSpaceNumber() + ")";
                    renderEffectiveProfile(target, cloneResult.getValue(), global, fa, context);
                });
            });
        });
    }

    private void renderEffectiveProfile(TextView target, ProfileSettings clone,
                                        ProfileSettings global, boolean fa, String context) {
        ProfileResolver.ResolvedProfile effective = ProfileResolver.resolve(
                clone, global, ProfileRuntimeApplier.systemFallback());
        String locale = effective.localeTag == null ? "UNSET"
                : effective.localeTag + " (" + effective.localeSource + ")";
        String zone = effective.timeZoneId == null ? "UNSET"
                : effective.timeZoneId + " (" + effective.timeZoneSource + ")";
        String location = effective.locationEnabled == null ? "UNSET"
                : (Boolean.TRUE.equals(effective.locationEnabled)
                    ? (fa ? "فعال" : "Enabled") : (fa ? "غیرفعال" : "Disabled"))
                    + " (" + effective.locationEnabledSource + ")";
        target.setText(context
                + (fa ? "\nزبان مؤثر: " : "\nEffective Locale: ") + locale
                + (fa ? "\nمنطقه زمانی مؤثر: " : "\nEffective Time Zone: ") + zone
                + (fa ? "\nوضعیت موقعیت مؤثر: " : "\nEffective location policy: ") + location
                + (fa ? "\nمنبع هر فیلد جداگانه محاسبه می‌شود: Clone ← Global ← System."
                      : "\nEach field resolves independently: Clone → Global → System."));
    }

    private String safeDisplayValue(String value) {
        return value == null || value.trim().isEmpty() ? "—" : value.trim();
    }

    private View clockCard(String city, String zoneId, boolean fa, boolean jalaliDate) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(android.view.Gravity.CENTER);
        card.setPadding(dp(10), dp(13), dp(10), dp(13));
        card.setMinimumHeight(dp(150));
        card.setBackground(dashboardCardBackground());
        card.setElevation(dp(2));

        TextView label = new TextView(this);
        label.setText(city);
        label.setTextSize(15f);
        label.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        label.setTextColor(UiPalette.textPrimary(this));
        label.setGravity(android.view.Gravity.CENTER);
        card.addView(label);

        TextClock clock = new TextClock(this);
        // Use distinct, correct clock patterns for the device's selected 24h/12h mode.
        // 24-hour time must not append an AM/PM marker; 12-hour time keeps the marker.
        clock.setFormat24Hour("HH:mm:ss");
        clock.setFormat12Hour("h:mm:ss a");
        clock.setTimeZone(zoneId);
        clock.setTextSize(23f);
        clock.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        clock.setTextColor(UiPalette.accent(this));
        clock.setGravity(android.view.Gravity.CENTER);
        clock.setPadding(0, dp(8), 0, dp(2));
        card.addView(clock);

        TextView date = new TextView(this);
        date.setTextSize(12f);
        date.setTextColor(UiPalette.textSecondary(this));
        date.setGravity(android.view.Gravity.CENTER);
        date.setPadding(0, dp(4), 0, 0);
        Runnable updateDate = () -> {
            long now = System.currentTimeMillis();
            String formatted = jalaliDate
                    ? DashboardDateFormatter.formatTehranJalaliDate(now, fa)
                    : DashboardDateFormatter.formatNewYorkGregorianDate(now, fa);
            date.setText((jalaliDate
                    ? (fa ? "تاریخ شمسی: " : "Jalali date: ")
                    : (fa ? "تاریخ میلادی: " : "Gregorian date: ")) + formatted);
        };
        updateDate.run();
        Runnable refreshTask = new Runnable() {
            @Override public void run() {
                if (isFinishing() || isDestroyed()) return;
                updateDate.run();
                dateRefreshHandler.postDelayed(this, 60_000L);
            }
        };
        dateRefreshTasks.add(refreshTask);
        card.addView(date);

        TextView zone = new TextView(this);
        zone.setText(zoneId);
        zone.setTextSize(12f);
        zone.setTextColor(UiPalette.muted(this));
        zone.setGravity(android.view.Gravity.CENTER);
        zone.setPadding(0, dp(4), 0, 0);
        card.addView(zone);
        return card;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private LinearLayout statCard(String label, String value) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(android.view.Gravity.CENTER);
        card.setPadding(dp(12), dp(16), dp(12), dp(15));
        card.setBackground(dashboardCardBackground());
        card.setElevation(dp(2));

        TextView number = new TextView(this);
        number.setText(value);
        number.setTextSize(29f);
        number.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        number.setTextColor(UiPalette.accent(this));
        number.setGravity(android.view.Gravity.CENTER);
        card.addView(number);

        TextView caption = new TextView(this);
        caption.setText(label);
        caption.setTextSize(12f);
        caption.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        caption.setTextColor(UiPalette.textSecondary(this));
        caption.setGravity(android.view.Gravity.CENTER);
        caption.setPadding(0, dp(5), 0, 0);
        card.addView(caption);
        return card;
    }

    private void addAction(LinearLayout root, int iconResource, String heading,
                           String detail, View.OnClickListener click) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.HORIZONTAL);
        card.setGravity(android.view.Gravity.CENTER_VERTICAL);
        card.setPadding(dp(14), dp(12), dp(14), dp(12));
        android.graphics.drawable.GradientDrawable rippleMask =
                new android.graphics.drawable.GradientDrawable();
        rippleMask.setColor(android.graphics.Color.WHITE);
        rippleMask.setCornerRadius(dp(18));
        card.setBackground(new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(UiPalette.accentSurface(this)),
                dashboardCardBackground(), rippleMask));
        card.setMinimumHeight(dp(64));
        card.setElevation(dp(1));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(9);

        ImageView icon = new ImageView(this);
        icon.setImageResource(iconResource);
        icon.setColorFilter(UiPalette.accent(this));
        icon.setPadding(dp(10), dp(10), dp(10), dp(10));
        android.graphics.drawable.GradientDrawable iconSurface =
                new android.graphics.drawable.GradientDrawable();
        iconSurface.setColor(UiPalette.accentSurface(this));
        iconSurface.setCornerRadius(dp(14));
        icon.setBackground(iconSurface);
        icon.setContentDescription(heading);
        card.addView(icon, new LinearLayout.LayoutParams(dp(44), dp(44)));

        LinearLayout copy = new LinearLayout(this);
        copy.setOrientation(LinearLayout.VERTICAL);
        copy.setPaddingRelative(dp(12), 0, dp(8), 0);
        TextView h = new TextView(this);
        h.setText(heading);
        h.setTextSize(14f);
        h.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        h.setTextColor(UiPalette.textPrimary(this));
        copy.addView(h);
        TextView d = new TextView(this);
        d.setText(detail);
        d.setTextSize(11.5f);
        d.setTextColor(UiPalette.muted(this));
        d.setPadding(0, dp(3), 0, 0);
        copy.addView(d);
        card.addView(copy, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView arrow = new TextView(this);
        arrow.setText(LocaleHelper.isPersian(this) ? "‹" : "›");
        arrow.setTextSize(22f);
        arrow.setTextColor(UiPalette.accentSecondary(this));
        card.addView(arrow);
        card.setClickable(true);
        card.setFocusable(true);
        card.setContentDescription(heading + ". " + detail);
        card.setOnClickListener(click);
        root.addView(card, params);
    }

    
}