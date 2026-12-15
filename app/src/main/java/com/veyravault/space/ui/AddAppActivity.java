package com.veyravault.space.ui;

import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.os.Handler;
import android.os.Looper;
import android.os.Bundle;
import android.os.Build;
import android.text.Editable;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.Button;
import android.widget.EditText;
import android.widget.GridLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import com.veyravault.space.R;
import com.veyravault.space.core.LocaleHelper;
import com.veyravault.space.core.AsyncCloneProvisionRepository;
import com.veyravault.space.core.EngineOperationQueue;
import com.veyravault.space.core.NativeAbiPreflight;
import com.veyravault.space.core.Runtime32Installer;
import com.veyravault.space.core.Runtime32EngineClient;
import com.veyravault.space.core.Runtime32Installer;
import com.veyravault.space.core.Runtime32EngineClient;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class AddAppActivity extends BaseActivity {

    private static class InstalledApp {
        String pkg;
        String label;
        Drawable icon;
    }

    private final List<InstalledApp> allApps = new ArrayList<InstalledApp>();
    private final Set<String> batchSelected = new HashSet<String>();
    private boolean batchMode = false;
    private GridLayout grid;
    private ScrollView appScrollView;
    private Button batchConfirmBtn;
    private boolean fa;
    private String currentQuery = "";
    private AsyncCloneProvisionRepository provisionRepository;
    private boolean cloneOperationRunning;
    private TextView loadingStatus;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private ExecutorService appEnumerationExecutor;
    private InstalledApp pendingRuntime32App;
    private CloneCallback pendingRuntime32Callback;
    private boolean appEnumerationRunning;
    private int appEnumerationGeneration;
    private int gridRenderGeneration;
    private InstalledApp pendingRuntime32App;
    private CloneCallback pendingRuntime32Callback;
    private boolean awaitingRuntime32SourcePermission;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        fa = LocaleHelper.isPersian(this);
        provisionRepository = AsyncCloneProvisionRepository.getInstance(getApplicationContext());

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(UiPalette.page(this));

        // Brand identity and a real back affordance; icons are local vectors.
        LinearLayout brandHeader = new LinearLayout(this);
        brandHeader.setOrientation(LinearLayout.HORIZONTAL);
        brandHeader.setGravity(Gravity.CENTER_VERTICAL);
        brandHeader.setPadding(dp(16), dp(10), dp(16), dp(4));

        ImageView shield = new ImageView(this);
        shield.setImageResource(R.drawable.ic_veyra_shield_mark);
        shield.setScaleType(ImageView.ScaleType.FIT_CENTER);
        shield.setContentDescription(fa ? "نشان VeyraVault" : "VeyraVault shield");
        brandHeader.addView(shield, new LinearLayout.LayoutParams(dp(42), dp(46)));

        LinearLayout brandCopy = new LinearLayout(this);
        brandCopy.setOrientation(LinearLayout.VERTICAL);
        brandCopy.setPaddingRelative(dp(9), 0, dp(8), 0);
        TextView brandName = new TextView(this);
        brandName.setText("VeyraVault");
        brandName.setTextSize(18f);
        brandName.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        brandName.setTextColor(UiPalette.textPrimary(this));
        brandCopy.addView(brandName);
        TextView brandTagline = new TextView(this);
        brandTagline.setText(fa ? "فضاهای مستقل و مدیریت امن" : "Independent spaces, managed securely");
        brandTagline.setTextSize(10.5f);
        brandTagline.setTextColor(UiPalette.muted(this));
        brandCopy.addView(brandTagline);
        brandHeader.addView(brandCopy, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        FrameLayout backTarget = new FrameLayout(this);
        backTarget.setMinimumWidth(dp(48));
        backTarget.setMinimumHeight(dp(48));
        backTarget.setFocusable(true);

        android.graphics.drawable.GradientDrawable backSurface =
                new android.graphics.drawable.GradientDrawable();
        backSurface.setColor(UiPalette.accentSurface(this));
        backSurface.setCornerRadius(dp(15));
        backSurface.setStroke(dp(1), UiPalette.border(this));
        backTarget.setBackground(backSurface);

        ImageView backIcon = new ImageView(this);
        backIcon.setImageResource(R.drawable.ic_vv_nav_chevron_right);
        backIcon.setColorFilter(UiPalette.accent(this));
        backIcon.setScaleType(ImageView.ScaleType.CENTER);
        backIcon.setRotation(fa ? 0f : 180f);
        backIcon.setContentDescription(null);
        backTarget.addView(backIcon,
                new FrameLayout.LayoutParams(dp(24), dp(24), Gravity.CENTER));
        backTarget.setContentDescription(fa ? "بازگشت" : "Back");
        backTarget.setOnClickListener(v -> finish());
        brandHeader.addView(backTarget, new LinearLayout.LayoutParams(dp(48), dp(48)));
        root.addView(brandHeader);

        // These are the same locale and authenticated quick-lock actions used elsewhere.
        LinearLayout utilityRow = new LinearLayout(this);
        utilityRow.setPadding(dp(16), dp(6), dp(16), dp(12));
        populateResponsiveHeaderActions(utilityRow, fa);
        root.addView(utilityRow);

        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setOrientation(LinearLayout.HORIZONTAL);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        titleRow.setPadding(dp(18), dp(3), dp(18), dp(8));

        LinearLayout titleCopy = new LinearLayout(this);
        titleCopy.setOrientation(LinearLayout.VERTICAL);
        TextView title = new TextView(this);
        title.setText(getString(R.string.my_apps));
        title.setTextSize(21f);
        title.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        title.setTextColor(UiPalette.textPrimary(this));
        titleCopy.addView(title);
        TextView subtitle = new TextView(this);
        subtitle.setText(fa
                ? "فهرست برنامه‌های قابل اجرا روی این دستگاه"
                : "Launchable apps available on this device");
        subtitle.setTextSize(11f);
        subtitle.setTextColor(UiPalette.muted(this));
        subtitle.setPadding(0, dp(3), 0, 0);
        titleCopy.addView(subtitle);
        titleRow.addView(titleCopy, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        final TextView batchBtn = new TextView(this);
        batchBtn.setText(fa ? "انتخاب چندگانه" : "Select multiple");
        batchBtn.setTextColor(UiPalette.textPrimary(this));
        batchBtn.setBackground(batchSelectionSurface(false));
        batchBtn.setPadding(dp(12), dp(9), dp(12), dp(9));
        batchBtn.setMinHeight(dp(48));
        batchBtn.setMinWidth(dp(104));
        batchBtn.setTextSize(11.5f);
        batchBtn.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        batchBtn.setGravity(Gravity.CENTER);
        batchBtn.setContentDescription(fa
                ? "تغییر حالت انتخاب چندگانه برنامه‌ها"
                : "Toggle multi-select mode for apps");
        batchBtn.setOnClickListener(v -> {
            batchMode = !batchMode;
            batchSelected.clear();
            batchConfirmBtn.setVisibility(batchMode ? View.VISIBLE : View.GONE);
            batchBtn.setText(batchMode
                    ? (fa ? "لغو انتخاب" : "Cancel selection")
                    : (fa ? "انتخاب چندگانه" : "Select multiple"));
            batchBtn.setTextColor(batchMode ? UiPalette.accent(this) : UiPalette.textPrimary(this));
            batchBtn.setBackground(batchSelectionSurface(batchMode));
            renderGrid(currentQuery);
        });
        titleRow.addView(batchBtn);
        root.addView(titleRow);

        LinearLayout searchContainer = new LinearLayout(this);
        searchContainer.setOrientation(LinearLayout.HORIZONTAL);
        searchContainer.setGravity(Gravity.CENTER_VERTICAL);
        searchContainer.setBackground(searchFieldBackground());
        searchContainer.setPadding(dp(14), 0, dp(14), 0);
        searchContainer.setMinimumHeight(dp(48));

        ImageView searchIcon = new ImageView(this);
        searchIcon.setImageResource(R.drawable.ic_vv_action_search);
        searchIcon.setColorFilter(UiPalette.muted(this));
        searchIcon.setContentDescription(null);
        LinearLayout.LayoutParams searchIconParams = new LinearLayout.LayoutParams(dp(20), dp(20));
        searchIconParams.setMarginEnd(dp(10));
        searchContainer.addView(searchIcon, searchIconParams);

        EditText searchEt = new EditText(this);
        searchEt.setHint(getString(R.string.search_apps));
        searchEt.setHintTextColor(UiPalette.muted(this));
        searchEt.setTextColor(UiPalette.textPrimary(this));
        searchEt.setBackgroundColor(Color.TRANSPARENT);
        searchEt.setSingleLine(true);
        searchEt.setTextSize(14f);
        searchEt.setPadding(0, dp(12), 0, dp(12));
        searchEt.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH);
        searchEt.setContentDescription(fa ? "جست‌وجوی برنامه‌ها" : "Search installed apps");
        searchContainer.addView(searchEt, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout.LayoutParams searchParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        searchParams.setMargins(dp(16), dp(5), dp(16), dp(12));
        root.addView(searchContainer, searchParams);

        ScrollView sv = new ScrollView(this);
        appScrollView = sv;
        sv.setFillViewport(false);
        sv.setClipToPadding(false);
        LinearLayout appContent = new LinearLayout(this);
        appContent.setOrientation(LinearLayout.VERTICAL);
        appContent.setPadding(dp(14), dp(8), dp(14), dp(16));

        loadingStatus = new TextView(this);
        loadingStatus.setText(fa
                ? "در حال آماده‌سازی فهرست برنامه‌ها…"
                : "Preparing your app list…");
        loadingStatus.setTextSize(13f);
        loadingStatus.setTextColor(UiPalette.textSecondary(this));
        loadingStatus.setGravity(Gravity.CENTER);
        loadingStatus.setPadding(dp(18), dp(22), dp(18), dp(22));
        loadingStatus.setBackground(loadStateBackground());
        appContent.addView(loadingStatus, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        grid = new GridLayout(this);
        grid.setColumnCount(calculateAppGridColumnCount());
        grid.setPadding(0, dp(8), 0, dp(24));
        grid.setVisibility(View.GONE);
        appContent.addView(grid);
        sv.addView(appContent);
        root.addView(sv, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        sv.addOnLayoutChangeListener((view, left, top, right, bottom,
                                      oldLeft, oldTop, oldRight, oldBottom) -> {
            if (right - left == oldRight - oldLeft || allApps.isEmpty()) return;
            renderGrid(currentQuery);
        });

        batchConfirmBtn = new Button(this);
        batchConfirmBtn.setVisibility(View.GONE);
        batchConfirmBtn.setText(fa ? "کلون کردن برنامه‌های انتخابی" : "Clone Selected Apps");
        styleVeyraPrimaryAction(batchConfirmBtn);
        LinearLayout.LayoutParams batchConfirmParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        batchConfirmParams.setMargins(dp(16), dp(8), dp(16), dp(12));
        batchConfirmBtn.setOnClickListener(v -> {
            if (cloneOperationRunning || batchSelected.isEmpty()) return;
            List<InstalledApp> selected = new ArrayList<InstalledApp>();
            for (InstalledApp app : allApps) {
                if (batchSelected.contains(app.pkg)) selected.add(app);
            }
            cloneOperationRunning = true;
            batchConfirmBtn.setEnabled(false);
            cloneBatchAt(selected, 0, 0, 0);
        });
        root.addView(batchConfirmBtn, batchConfirmParams);
        root.addView(createVeyraBottomNavigation(fa, "add"));

        // Install the first useful frame before starting PackageManager discovery.
        setContentView(root);
        loadInstalledApps();

        searchEt.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                currentQuery = s.toString();
                renderGrid(currentQuery);
            }
            @Override public void afterTextChanged(Editable s) {}
        });
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == Runtime32Installer.REQUEST_SOURCE_PERMISSION) {
            awaitingRuntime32SourcePermission = false;
            if (!Runtime32Installer.resumeAfterSourcePermission(this)) {
                completePendingRuntime32Install(false,
                        fa ? "اجازهٔ نصب برنامه‌های خارج از فروشگاه داده نشد؛ عملیات Clone متوقف شد."
                           : "Android did not grant this app permission to request package installs. Clone was not started.");
            }
            return;
        }
        if (requestCode == Runtime32Installer.REQUEST_PACKAGE_INSTALL) {
            retryPendingRuntime32CloneAfterInstall();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        // Some Android vendor Settings screens do not reliably return an Activity result.
        // Re-check the user's explicit permission when VeyraVault becomes foreground again.
        if (awaitingRuntime32SourcePermission && Build.VERSION.SDK_INT >= 26
                && getPackageManager().canRequestPackageInstalls()) {
            awaitingRuntime32SourcePermission = false;
            if (!Runtime32Installer.resumeAfterSourcePermission(this)) {
                completePendingRuntime32Install(false,
                        fa ? "راه‌اندازی نصب‌کنندهٔ اندروید ناموفق بود."
                           : "Android's package installer could not be opened.");
            }
        }
    }

    private android.graphics.drawable.GradientDrawable batchSelectionSurface(boolean active) {
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(active ? UiPalette.accentSurface(this) : UiPalette.surfaceSecondary(this));
        surface.setCornerRadius(dp(15));
        surface.setStroke(dp(1), active ? UiPalette.accent(this) : UiPalette.border(this));
        return surface;
    }

    private android.graphics.drawable.GradientDrawable appCardBackground(boolean selected) {
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(selected ? UiPalette.accentSurface(this) : UiPalette.surface(this));
        surface.setCornerRadius(dp(18));
        surface.setStroke(dp(selected ? 2 : 1),
                selected ? UiPalette.accent(this) : UiPalette.border(this));
        return surface;
    }

    private android.graphics.drawable.GradientDrawable searchFieldBackground() {
        android.graphics.drawable.GradientDrawable field =
                new android.graphics.drawable.GradientDrawable();
        field.setColor(UiPalette.surfaceElevated(this));
        field.setCornerRadius(dp(16));
        field.setStroke(dp(1), UiPalette.border(this));
        return field;
    }

    private android.graphics.drawable.GradientDrawable loadStateBackground() {
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(UiPalette.surfaceElevated(this));
        surface.setCornerRadius(dp(18));
        surface.setStroke(dp(1), UiPalette.border(this));
        return surface;
    }

        @Override
    protected void onDestroy() {
        appEnumerationGeneration++;
        gridRenderGeneration++;
        if (appEnumerationExecutor != null) {
            appEnumerationExecutor.shutdownNow();
            appEnumerationExecutor = null;
        }
        mainHandler.removeCallbacksAndMessages(null);
        super.onDestroy();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void loadInstalledApps() {
        if (appEnumerationRunning || isFinishing() || isDestroyed()) return;
        appEnumerationRunning = true;
        final int generation = ++appEnumerationGeneration;
        if (loadingStatus != null) {
            loadingStatus.setVisibility(View.VISIBLE);
            loadingStatus.setText(fa ? "در حال خواندن برنامه‌های قابل اجرا…" : "Reading launchable apps…");
            loadingStatus.setOnClickListener(null);
        }
        if (appEnumerationExecutor == null || appEnumerationExecutor.isShutdown()) {
            appEnumerationExecutor = Executors.newSingleThreadExecutor();
        }
        appEnumerationExecutor.execute(() -> {
            final List<InstalledApp> discovered = new ArrayList<InstalledApp>();
            String failureMessage = null;
            try {
                PackageManager pm = getApplicationContext().getPackageManager();
                Intent mainIntent = new Intent(Intent.ACTION_MAIN, null);
                mainIntent.addCategory(Intent.CATEGORY_LAUNCHER);
                List<ResolveInfo> launchers = pm.queryIntentActivities(mainIntent, 0);
                Set<String> seen = new HashSet<String>();
                for (ResolveInfo resolveInfo : launchers) {
                    if (Thread.currentThread().isInterrupted()) return;
                    if (resolveInfo == null || resolveInfo.activityInfo == null) continue;
                    String packageName = resolveInfo.activityInfo.packageName;
                    if (packageName == null || packageName.equals(getPackageName())
                            || !seen.add(packageName)) continue;
                    InstalledApp app = new InstalledApp();
                    app.pkg = packageName;
                    app.label = String.valueOf(resolveInfo.loadLabel(pm));
                    app.icon = resolveInfo.loadIcon(pm);
                    discovered.add(app);
                }
                Collections.sort(discovered, new Comparator<InstalledApp>() {
                    @Override public int compare(InstalledApp a, InstalledApp b) {
                        return a.label.compareToIgnoreCase(b.label);
                    }
                });
            } catch (RuntimeException failure) {
                failureMessage = failure.getClass().getSimpleName();
            }
            final String resultFailure = failureMessage;
            mainHandler.post(() -> {
                if (isFinishing() || isDestroyed() || generation != appEnumerationGeneration) return;
                appEnumerationRunning = false;
                if (resultFailure != null) {
                    loadingStatus.setVisibility(View.VISIBLE);
                    loadingStatus.setText(fa
                            ? "فهرست برنامه‌ها بارگذاری نشد؛ برای تلاش دوباره لمس کنید."
                            : "Could not load apps. Tap to retry.");
                    loadingStatus.setOnClickListener(v -> loadInstalledApps());
                    grid.setVisibility(View.GONE);
                    return;
                }
                allApps.clear();
                allApps.addAll(discovered);
                if (allApps.isEmpty()) {
                    loadingStatus.setVisibility(View.VISIBLE);
                    loadingStatus.setText(fa
                            ? "هیچ برنامهٔ قابل اجرایی برای افزودن پیدا نشد."
                            : "No launchable apps were found.");
                    loadingStatus.setOnClickListener(null);
                    grid.setVisibility(View.GONE);
                } else {
                    loadingStatus.setVisibility(View.GONE);
                    grid.setVisibility(View.VISIBLE);
                    renderGrid(currentQuery);
                }
            });
        });
    }

    private int calculateAppGridAvailableWidth() {
        int viewportWidth = appScrollView == null ? 0 : appScrollView.getWidth();
        if (viewportWidth <= 0) {
            viewportWidth = getResources().getDisplayMetrics().widthPixels;
        }
        return Math.max(dp(112), viewportWidth - dp(28));
    }

    private int calculateAppGridColumnCount() {
        int minimumTileWidth = dp(72);
        int columns = calculateAppGridAvailableWidth() / minimumTileWidth;
        return Math.max(1, Math.min(4, columns));
    }

private void renderGrid(final String query) {
        final int generation = ++gridRenderGeneration;
        if (grid == null || isFinishing() || isDestroyed()) return;
        grid.removeAllViews();
        String q = query == null ? "" : query.trim().toLowerCase();
        final List<InstalledApp> visibleApps = new ArrayList<InstalledApp>();
        for (InstalledApp app : allApps) {
            if (q.isEmpty() || (app.label != null && app.label.toLowerCase().contains(q))
                    || (app.pkg != null && app.pkg.toLowerCase().contains(q))) {
                visibleApps.add(app);
            }
        }
        if (visibleApps.isEmpty()) {
            grid.setVisibility(View.GONE);
            if (loadingStatus != null && !allApps.isEmpty()) {
                loadingStatus.setVisibility(View.VISIBLE);
                loadingStatus.setText(fa ? "برنامه‌ای با این عبارت پیدا نشد." : "No apps match this search.");
            }
            return;
        }
        if (loadingStatus != null) loadingStatus.setVisibility(View.GONE);
        grid.setColumnCount(calculateAppGridColumnCount());
        grid.setVisibility(View.VISIBLE);
        renderGridBatch(visibleApps, 0, generation, query);
    }

    private void renderGridBatch(final List<InstalledApp> visibleApps, final int startIndex,
                                 final int generation, final String query) {
        if (generation != gridRenderGeneration || isFinishing() || isDestroyed()) return;
        final int endIndex = Math.min(startIndex + 18, visibleApps.size());
        final int columns = calculateAppGridColumnCount();
        final int cellW = Math.max(dp(1), calculateAppGridAvailableWidth() / columns);
        for (int i = startIndex; i < endIndex; i++) {
            final InstalledApp app = visibleApps.get(i);
            final boolean selected = batchMode && batchSelected.contains(app.pkg);
            LinearLayout card = new LinearLayout(this);
            card.setOrientation(LinearLayout.VERTICAL);
            card.setGravity(Gravity.CENTER);
            card.setBackground(appCardBackground(selected));
            card.setPadding(dp(4), dp(12), dp(4), dp(12));
            card.setFocusable(true);
            card.setSelected(selected);
            card.setContentDescription(batchMode
                    ? (fa
                        ? app.label + (selected ? "، انتخاب شده" : "، انتخاب نشده")
                        : app.label + (selected ? ", selected" : ", not selected"))
                    : (fa ? app.label + "، افزودن به فضا" : "Add " + app.label + " to a Space"));
            GridLayout.LayoutParams glp = new GridLayout.LayoutParams();
            glp.width = cellW - dp(12);
            glp.setMargins(dp(6), dp(6), dp(6), dp(6));
            card.setLayoutParams(glp);

            FrameLayout iconFrame = new FrameLayout(this);
            ImageView iv = new ImageView(this);
            iv.setImageDrawable(app.icon);
            iv.setScaleType(ImageView.ScaleType.FIT_CENTER);
            iv.setContentDescription(null);
            iconFrame.addView(iv, new FrameLayout.LayoutParams(dp(48), dp(48), Gravity.CENTER));
            if (selected) {
                ImageView selectedMark = new ImageView(this);
                selectedMark.setImageResource(R.drawable.ic_vv_state_selected);
                selectedMark.setColorFilter(UiPalette.accent(this));
                selectedMark.setContentDescription(null);
                FrameLayout.LayoutParams markParams = new FrameLayout.LayoutParams(
                        dp(18), dp(18), Gravity.TOP | Gravity.END);
                iconFrame.addView(selectedMark, markParams);
            }
            card.addView(iconFrame, new LinearLayout.LayoutParams(dp(48), dp(48)));

            TextView tv = new TextView(this);
            tv.setText(app.label);
            tv.setTextSize(10.5f);
            tv.setTextColor(UiPalette.textPrimary(getApplicationContext()));
            tv.setSingleLine(false);
            tv.setMaxLines(2);
            tv.setMinHeight(dp(30));
            tv.setEllipsize(TextUtils.TruncateAt.END);
            tv.setGravity(Gravity.CENTER);
            tv.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            tv.setPadding(0, dp(8), 0, 0);
            card.addView(tv, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

            card.setOnClickListener(v -> {
                if (batchMode) {
                    if (batchSelected.contains(app.pkg)) batchSelected.remove(app.pkg);
                    else batchSelected.add(app.pkg);
                    batchConfirmBtn.setText((fa ? "کلون کردن (" : "Clone (") + batchSelected.size() + ")");
                    renderGrid(query);
                } else if (!cloneOperationRunning) {
                    cloneOperationRunning = true;
                    cloneSingleApp(app, saved -> {
                        cloneOperationRunning = false;
                        if (saved && !isFinishing() && !isDestroyed()) finish();
                    });
                }
            });
            grid.addView(card);
        }
        if (endIndex < visibleApps.size()) {
            grid.post(() -> renderGridBatch(visibleApps, endIndex, generation, query));
        }
    }

private interface CloneCallback {
        void onComplete(boolean saved);
    }

    private void cloneBatchAt(final List<InstalledApp> selected, final int index,
                              final int savedCount, final int failedCount) {
        if (isFinishing() || isDestroyed()) return;
        if (index >= selected.size()) {
            cloneOperationRunning = false;
            if (batchConfirmBtn != null) batchConfirmBtn.setEnabled(true);
            Toast.makeText(this,
                    fa ? ("پایان عملیات: " + savedCount + " موفق، " + failedCount + " ناموفق")
                       : ("Batch complete: " + savedCount + " succeeded, " + failedCount + " failed"),
                    Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        cloneSingleApp(selected.get(index), new CloneCallback() {
            @Override public void onComplete(boolean saved) {
                if (isFinishing() || isDestroyed()) return;
                cloneBatchAt(selected, index + 1, savedCount + (saved ? 1 : 0),
                        failedCount + (saved ? 0 : 1));
            }
        });
    }

    private void cloneSingleApp(final InstalledApp app, final CloneCallback callback) {
        cloneSingleApp(app, callback, false);
    }

    private void cloneSingleApp(final InstalledApp app, final CloneCallback callback,
                                final boolean companionInstallAlreadyAttempted) {
        if (app == null || app.pkg == null || app.pkg.trim().isEmpty()) {
            showCloneError(fa ? "برنامهٔ انتخاب‌شده معتبر نیست." : "The selected app is invalid.");
            callback.onComplete(false);
            return;
        }
        // The app-scoped coordinator owns install/commit/rollback beyond Activity lifetime.
        provisionRepository.createClone(app.pkg, app.label, fa, outcome -> {
            if (outcome == null || !outcome.success) {
                String failureMessage = outcome == null
                        ? (fa ? "نتیجهٔ نصب مشخص نشد؛ رزروهای معلق را بررسی کنید."
                              : "The install result is unknown; inspect pending reservations.")
                        : outcome.message;
                if (!companionInstallAlreadyAttempted && isRuntime32CompanionMissing(failureMessage)) {
                    requestRuntime32CompanionInstall(app, callback);
                    return;
                }
                if (failureMessage != null
                        && failureMessage.contains("RUNTIME32_COMPANION_NOT_READY_OR_NOT_INSTALLED")) {
                    showRuntime32InstallPrompt(app, callback);
                    return;
                }
                if (!batchMode && isAbiPreflightFailure(failureMessage)) {
                    showAbiPreflightDiagnostic(app.pkg, failureMessage);
                } else {
                    showCloneError(failureMessage);
                }
                callback.onComplete(false);
                return;
            }
            if (!batchMode && !isFinishing() && !isDestroyed()) {
                Toast.makeText(AddAppActivity.this,
                        fa ? (app.label + " به فضای " + outcome.clone.getSpaceNumber() + " اضافه شد")
                           : (app.label + " cloned into Space " + outcome.clone.getSpaceNumber()),
                        Toast.LENGTH_SHORT).show();
            }
            callback.onComplete(true);
        });
    }

    private boolean isRuntime32CompanionMissing(String message) {
        return message != null
                && message.contains("RUNTIME32_COMPANION_NOT_READY_OR_NOT_INSTALLED");
    }

    private void requestRuntime32CompanionInstall(
            InstalledApp app, CloneCallback callback) {
        if (isFinishing() || isDestroyed()) {
            callback.onComplete(false);
            return;
        }
        if (pendingRuntime32Callback != null) {
            showCloneError(fa ? "نصب موتور کمکی دیگری در حال انجام است."
                    : "Another 32-bit Engine installation is already pending.");
            callback.onComplete(false);
            return;
        }
        pendingRuntime32App = app;
        pendingRuntime32Callback = callback;
        new AlertDialog.Builder(this)
                .setTitle(fa ? "نیاز به موتور ۳۲ بیتی" : "32-bit compatibility Engine required")
                .setMessage(fa
                        ? "این برنامه فقط کتابخانه‌های ARM ۳۲ بیتی دارد. برای اجرای آن، VeyraVault باید موتور کمکی ۳۲ بیتی را نصب کند. Android نصب را جداگانه به شما نشان می‌دهد و نیاز به تأیید شما دارد. هیچ برنامه‌ای بدون تأیید نصب نمی‌شود."
                        : "This app contains only ARM 32-bit native libraries. VeyraVault needs its separately signed 32-bit companion Engine. Android will show the package installer and ask you to approve it; nothing is installed silently.")
                .setPositiveButton(fa ? "ادامه و نصب" : "Continue to install",
                        (dialog, which) -> {
                            awaitingRuntime32SourcePermission = Build.VERSION.SDK_INT >= 26
                                    && !getPackageManager().canRequestPackageInstalls();
                            if (!Runtime32Installer.startInstallFlow(AddAppActivity.this)) {
                                completePendingRuntime32Install(false,
                                        fa ? "فایل موتور کمکی معتبر نیست یا نصب‌کنندهٔ Android در دسترس نیست."
                                           : "The bundled companion package is invalid or Android's installer is unavailable.");
                            }
                        })
                .setNegativeButton(fa ? "فعلاً نه" : "Not now",
                        (dialog, which) -> completePendingRuntime32Install(false,
                                fa ? "نصب موتور ۳۲ بیتی لغو شد؛ برنامه کلون نشد."
                                   : "The 32-bit Engine installation was cancelled; the app was not cloned."))
                .setOnCancelListener(dialog ->
                        completePendingRuntime32Install(false,
                                fa ? "نصب موتور ۳۲ بیتی لغو شد؛ برنامه کلون نشد."
                                   : "The 32-bit Engine installation was cancelled; the app was not cloned."))
                .show();
    }

    private void retryPendingRuntime32CloneAfterInstall() {
        InstalledApp app = pendingRuntime32App;
        CloneCallback callback = pendingRuntime32Callback;
        if (app == null || callback == null) return;
        if (!Runtime32EngineClient.isReady(getApplicationContext())) {
            completePendingRuntime32Install(false,
                    fa ? "موتور کمکی نصب یا تأیید امضای آن کامل نشد. هیچ Clone ناقصی ثبت نشد."
                       : "The companion Engine is not installed or its signer did not match. No incomplete Clone was registered.");
            return;
        }
        pendingRuntime32App = null;
        pendingRuntime32Callback = null;
        cloneSingleApp(app, callback, true);
    }

    private void completePendingRuntime32Install(boolean retry, String failureMessage) {
        InstalledApp app = pendingRuntime32App;
        CloneCallback callback = pendingRuntime32Callback;
        pendingRuntime32App = null;
        pendingRuntime32Callback = null;
        awaitingRuntime32SourcePermission = false;
        if (callback == null) return;
        if (retry && app != null && Runtime32EngineClient.isReady(getApplicationContext())) {
            cloneSingleApp(app, callback, true);
            return;
        }
        showCloneError(failureMessage);
        callback.onComplete(false);
    }

    private void showRuntime32InstallPrompt(
            InstalledApp app, CloneCallback callback) {
        if (isFinishing() || isDestroyed()) {
            callback.onComplete(false);
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle(fa ? "موتور ۳۲ بیتی لازم است" : "32-bit Engine required")
                .setMessage(fa
                        ? "این برنامه فقط کتابخانهٔ ARMv7 (۳۲ بیتی) دارد. برای ساخت کلون، باید موتور همراه ۳۲ بیتی را با تأیید Android نصب کنید. پس از نصب، همین برنامه دوباره کلون می‌شود."
                        : "This app contains ARMv7-only native libraries. VeyraVault needs its separate 32-bit Engine. Android will ask you to approve the companion installation; this app will be retried afterward.")
                .setPositiveButton(fa ? "نصب موتور ۳۲ بیتی" : "Install 32-bit Engine",
                        (dialog, which) -> {
                            pendingRuntime32App = app;
                            pendingRuntime32Callback = callback;
                            if (!Runtime32Installer.startInstallFlow(this)) {
                                finishPendingRuntime32Install(false,
                                        fa
                                                ? "بستهٔ امن موتور ۳۲ بیتی آماده نیست یا امضای آن معتبر نیست."
                                                : "The signed 32-bit companion is unavailable or failed its integrity/signature check.");
                            }
                        })
                .setNegativeButton(fa ? "فعلاً نه" : "Not now",
                        (dialog, which) -> callback.onComplete(false))
                .show();
    }

    private void finishPendingRuntime32Install(boolean installed, String error) {
        InstalledApp app = pendingRuntime32App;
        CloneCallback callback = pendingRuntime32Callback;
        pendingRuntime32App = null;
        pendingRuntime32Callback = null;
        if (callback == null) return;
        if (installed && app != null && !isFinishing() && !isDestroyed()) {
            Toast.makeText(this,
                    fa ? "موتور ۳۲ بیتی آماده شد؛ نصب کلون دوباره آغاز می‌شود."
                       : "32-bit Engine is ready. Retrying the Clone installation.",
                    Toast.LENGTH_LONG).show();
            cloneSingleApp(app, callback);
            return;
        }
        if (error != null && !error.trim().isEmpty()) showCloneError(error);
        callback.onComplete(false);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == Runtime32Installer.REQUEST_SOURCE_PERMISSION) {
            if (!Runtime32Installer.resumeAfterSourcePermission(this)) {
                finishPendingRuntime32Install(false,
                        fa
                                ? "اجازهٔ نصب از این منبع داده نشد؛ کلون ساخته نشد."
                                : "Permission to install this companion was not granted; no Clone was created.");
            }
            return;
        }
        if (requestCode == Runtime32Installer.REQUEST_PACKAGE_INSTALL) {
            boolean ready = Runtime32EngineClient.isReady(getApplicationContext());
            if (!ready) {
                finishPendingRuntime32Install(false,
                        fa
                                ? "نصب موتور ۳۲ بیتی تأیید نشد؛ کلون ساخته نشد."
                                : "The 32-bit companion installation was not confirmed; no Clone was created.");
                return;
            }
            finishPendingRuntime32Install(true, null);
        }
    }

    private boolean isAbiPreflightFailure(String message) {
        return message != null && (message.contains("NATIVE_ABI_PREFLIGHT_")
                || message.contains("PREFLIGHT_"));
    }

    private void showAbiPreflightDiagnostic(String packageName, String failureMessage) {
        if (isFinishing() || isDestroyed()) return;
        EngineOperationQueue.submit(
                () -> NativeAbiPreflight.inspectInstalledPackage(
                        getApplicationContext(), packageName),
                (result, failure) -> {
                    if (isFinishing() || isDestroyed()) return;
                    StringBuilder body = new StringBuilder();
                    body.append(failureMessage == null ? "" : failureMessage);
                    body.append("\n\n");
                    if (failure == null && result != null) {
                        body.append(result.getDiagnosticDetails(fa));
                    } else {
                        body.append(fa
                                ? "جزئیات ABI دوباره خوانده نشد؛ کنترل نصب همچنان ردشده باقی می‌ماند."
                                : "ABI details could not be re-read; the installation gate remains fail-closed.");
                    }
                    new AlertDialog.Builder(AddAppActivity.this)
                            .setTitle(fa ? "گزارش تشخیصی ABI" : "Native ABI Diagnostic")
                            .setMessage(body.toString())
                            .setPositiveButton(fa ? "باشه" : "OK", null)
                            .show();
                });
    }

    private void showCloneError(String message) {
        if (isFinishing() || isDestroyed()) return;
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }
}
