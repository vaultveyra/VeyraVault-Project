package com.veyravault.space.ui;

import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.app.AlertDialog;
import android.text.InputType;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.View;
import android.view.ViewTreeObserver;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.HorizontalScrollView;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import com.veyravault.space.core.AsyncCloneRepository;
import com.veyravault.space.core.AsyncLocationHookRepository;
import com.veyravault.space.core.CloneStore;
import com.veyravault.space.core.LocaleHelper;
import com.veyravault.space.core.LocationProfileCatalog;
import com.veyravault.space.core.ProfileDocument;
import com.veyravault.space.core.ProfileDocumentResolver;
import com.veyravault.space.core.ProfileFieldRegistry;
import com.veyravault.space.core.ProfileRuntimeStatusStore;
import com.veyravault.space.core.VirtualHookManager;

import java.text.DateFormat;
import java.text.NumberFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** Registry-driven Global / per-Clone profile editor with asynchronous, field-scoped writes. */
public final class ProfileDocumentEditorActivity extends BaseActivity {
    private interface Mutation {
        void run(AsyncCloneRepository.Callback<Boolean> callback);
    }

    private static final String FIELD_VIEW_TAG_PREFIX = "veyra.profile.field:";
    private static final String CATEGORY_HEADER_TAG_PREFIX = "veyra.profile.category:";
    private static final String CATEGORY_CONTENT_TAG_PREFIX = "veyra.profile.category-content:";
    private static final String SEARCH_INPUT_TAG = "veyra.profile.search";
    private static final String SEARCH_COUNT_TAG = "veyra.profile.search-count";
    private static final String SEARCH_EMPTY_TAG = "veyra.profile.search-empty";
    private static final String SCROLL_VIEW_TAG = "veyra.profile.scroll";

    private static final class FieldPresentation {
        final ProfileFieldRegistry.Field field;
        final ProfileDocumentResolver.FieldResult effective;
        final ProfileFieldRegistry.ApplyStatus status;
        final String searchableText;
        View card;

        FieldPresentation(ProfileFieldRegistry.Field field,
                          ProfileDocumentResolver.FieldResult effective,
                          ProfileFieldRegistry.ApplyStatus status,
                          String searchableText) {
            this.field = field;
            this.effective = effective;
            this.status = status;
            this.searchableText = searchableText;
        }
    }

    private AsyncCloneRepository repository;
    private boolean fa;
    private boolean cloneMode;
    private String packageName;
    private int userId;
    private String cloneDisplayName;
    private int cloneSpaceNumber = -1;
    private boolean cloneLoaded;
    private boolean globalLoaded;
    private boolean registryLoaded;
    private boolean runtimeStatusLoaded;
    private boolean runtimeStatusUnavailable;
    private boolean loadFailed;
    private ProfileRuntimeStatusStore.Snapshot runtimeStatus;
    private boolean locationHookLoaded;
    private boolean locationHookUnavailable;
    private VirtualHookManager.LocationApplyResult locationHookResult;
    private TextView locationHookStatusView;
    private long loadGeneration;
    private ProfileDocument cloneDocument;
    private ProfileDocument globalDocument;
    private LinearLayout root;
    private ScrollView editorScrollView;
    private EditText searchInput;
    private Button clearSearchButton;
    private LinearLayout categoryFilterRail;
    private final Map<String, Button> categoryFilterButtons = new LinkedHashMap<String, Button>();
    private String activeCategoryFilter;
    private TextView searchCount;
    private TextView searchEmpty;
    private final Map<String, FieldPresentation> fieldIndex = new LinkedHashMap<>();
    private final Map<String, List<FieldPresentation>> fieldsByCategory = new LinkedHashMap<>();
    private final Set<String> materializedCategories = new HashSet<>();
    private final Map<String, View> categoryHeaders = new LinkedHashMap<>();
    private final Map<String, LinearLayout> categoryContents = new LinkedHashMap<>();
    private final Map<String, Boolean> categoryExpanded = new HashMap<>();
    private final Map<String, Integer> categoryRenderPositions = new HashMap<>();
    private final Set<String> materializingCategories = new HashSet<>();
    private final List<String> pendingCategoryRenders = new ArrayList<>();
    private boolean categoryRenderBatchPosted;
    private static final int FIELD_CARDS_PER_BATCH = 4;
    private static final long FIELD_RENDER_FRAME_DELAY_MS = 16L;
    private final Runnable categoryRenderBatch = this::renderPendingCategoryBatch;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private ViewTreeObserver.OnScrollChangedListener viewportScrollListener;
    private ViewTreeObserver.OnGlobalLayoutListener viewportLayoutListener;
    private boolean viewportMaterializationPosted;
    private boolean editorDestroyed;

    private final Runnable viewportMaterializationCheck = new Runnable() {
        @Override public void run() {
            viewportMaterializationPosted = false;
            if (editorDestroyed || editorScrollView == null || root == null) return;
            if (searchInput != null && !searchInput.getText().toString().trim().isEmpty()) return;

            int viewportHeight = editorScrollView.getHeight();
            if (viewportHeight <= 0) return;
            int scrollY = editorScrollView.getScrollY();
            int prefetch = Math.max(dp(96), Math.min(dp(240), viewportHeight / 3));
            int viewportTop = scrollY - prefetch;
            int viewportBottom = scrollY + viewportHeight + prefetch;

            for (Map.Entry<String, View> entry : categoryHeaders.entrySet()) {
                String categoryKey = entry.getKey();
                if (materializedCategories.contains(categoryKey)
                        || !Boolean.TRUE.equals(categoryExpanded.get(categoryKey))
                        || materializingCategories.contains(categoryKey)) {
                    continue;
                }
                View header = entry.getValue();
                if (header.getVisibility() != View.VISIBLE || header.getHeight() <= 0) continue;
                int headerTop = header.getTop();
                int headerBottom = headerTop + header.getHeight();
                if (headerBottom >= viewportTop && headerTop <= viewportBottom) {
                    materializeCategory(categoryKey);
                    // One category per pass. Its next layout recalculates all header
                    // positions before another category can be considered.
                    return;
                }
            }
        }
    };

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        fa = LocaleHelper.isPersian(this);
        packageName = getIntent().getStringExtra("pkg");
        userId = getIntent().getIntExtra("uid", -1);
        boolean forceGlobal = getIntent().getBooleanExtra("mode_global", false);
        cloneMode = !forceGlobal && packageName != null && !packageName.trim().isEmpty() && userId >= 0;
        if (!forceGlobal && packageName != null && !cloneMode) {
            Toast.makeText(this, fa ? "شناسه کلون معتبر نیست." : "Clone identity is invalid.",
                    Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        repository = AsyncCloneRepository.getInstance(getApplicationContext());
        showLoading();
        loadDocuments();
    }

    private void showLoading() {
        detachViewportListeners();
        mainHandler.removeCallbacks(viewportMaterializationCheck);
        mainHandler.removeCallbacks(categoryRenderBatch);
        viewportMaterializationPosted = false;
        categoryRenderBatchPosted = false;
        pendingCategoryRenders.clear();
        materializingCategories.clear();
        categoryRenderPositions.clear();
        materializedCategories.clear();
        editorScrollView = null;
        ScrollView scroll = new ScrollView(this);
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(18), dp(20), dp(28));
        root.setBackgroundColor(UiPalette.page(this));
        LinearLayout loadingPanel = new LinearLayout(this);
        loadingPanel.setOrientation(LinearLayout.HORIZONTAL);
        loadingPanel.setGravity(android.view.Gravity.CENTER_VERTICAL);
        loadingPanel.setPadding(dp(14), dp(12), dp(14), dp(12));
        loadingPanel.setMinimumHeight(dp(68));
        loadingPanel.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));
        loadingPanel.setContentDescription(fa
                ? "وضعیت بارگذاری: در حال خواندن و اعتبارسنجی تنظیمات پروفایل"
                : "Loading status: reading and validating profile settings");
        android.widget.ProgressBar loadingProgress = new android.widget.ProgressBar(this);
        loadingProgress.setIndeterminate(true);
        loadingPanel.addView(loadingProgress, new LinearLayout.LayoutParams(dp(22), dp(22)));
        TextView loading = new TextView(this);
        loading.setText(fa ? "در حال خواندن و اعتبارسنجی تنظیمات…" : "Loading and validating profile fields…");
        loading.setTextColor(UiPalette.textPrimary(this));
        loading.setTextSize(13f);
        loading.setPaddingRelative(dp(12), dp(4), 0, dp(4));
        loading.setLineSpacing(dp(2), 1f);
        loadingPanel.addView(loading, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout.LayoutParams loadingParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        loadingParams.topMargin = dp(8);
        root.addView(loadingPanel, loadingParams);
        scroll.addView(root);
        setContentView(scroll);
    }


    private void addEditorHeader() {
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.VERTICAL);
        header.setPadding(dp(4), dp(4), dp(4), dp(16));
        header.setBackgroundResource(com.veyravault.space.R.drawable.bg_settings_wave);

        LinearLayout brandLine = new LinearLayout(this);
        brandLine.setGravity(android.view.Gravity.CENTER_VERTICAL);
        android.widget.ImageView shield = new android.widget.ImageView(this);
        shield.setImageResource(com.veyravault.space.R.drawable.ic_veyra_shield_mark);
        shield.setScaleType(android.widget.ImageView.ScaleType.FIT_CENTER);
        shield.setContentDescription(fa ? "نشان سپر VeyraVault" : "VeyraVault shield mark");
        brandLine.addView(shield, new LinearLayout.LayoutParams(dp(50), dp(54)));

        LinearLayout brandCopy = new LinearLayout(this);
        brandCopy.setOrientation(LinearLayout.VERTICAL);
        brandCopy.setPaddingRelative(dp(12), 0, dp(8), 0);
        TextView brand = new TextView(this);
        brand.setText("VeyraVault");
        brand.setTextSize(20f);
        brand.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        brand.setTextColor(UiPalette.textPrimary(this));
        brandCopy.addView(brand);
        TextView tagline = new TextView(this);
        tagline.setText(fa ? "مدیریت چندفضایی · حریم خصوصی · کنترل" : "Multi-space · privacy · control");
        tagline.setTextSize(11f);
        tagline.setTextColor(UiPalette.textSecondary(this));
        brandCopy.addView(tagline);
        brandLine.addView(brandCopy, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        header.addView(brandLine);
        LinearLayout headerActions = new LinearLayout(this);
        headerActions.setPadding(0, dp(12), 0, dp(4));
        populateResponsiveHeaderActions(headerActions, fa);
        header.addView(headerActions);

        TextView pageTitle = title();
        pageTitle.setTextSize(23f);
        pageTitle.setPadding(0, dp(16), 0, dp(5));
        header.addView(pageTitle);

        TextView scope = new TextView(this);
        scope.setText(cloneMode
                ? (fa ? "تنظیمات اختصاصی Clone" : "CLONE-SPECIFIC SETTINGS")
                : (fa ? "تنظیمات اصلی VeyraVault" : "GLOBAL APP SETTINGS"));
        scope.setTextSize(11f);
        scope.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        scope.setTextColor(UiPalette.accent(this));
        scope.setPadding(dp(12), dp(7), dp(12), dp(7));
        scope.setBackground(editorSurface(UiPalette.accentSurface(this)));
        scope.setContentDescription(cloneMode
                ? (fa ? "محدوده تنظیمات: اختصاصی همین Clone" : "Settings scope: this Clone only")
                : (fa ? "محدوده تنظیمات: تنظیمات اصلی و سراسری VeyraVault" : "Settings scope: VeyraVault Global Settings"));
        header.addView(scope);

        if (cloneMode) {
            String displayName = cloneDisplayName == null || cloneDisplayName.trim().isEmpty()
                    ? packageName : cloneDisplayName.trim();
            TextView context = new TextView(this);
            context.setText(displayName + "  ·  " + packageName + "  ·  "
                    + (fa ? "شماره فضا: " : "Space: ")
                    + (cloneSpaceNumber > 0 ? cloneSpaceNumber : (fa ? "نامشخص" : "Unknown")));
            context.setTextSize(12f);
            context.setTextColor(UiPalette.textSecondary(this));
            context.setPadding(0, dp(9), 0, 0);
            context.setContentDescription(fa
                    ? "برنامه " + displayName + "، بسته " + packageName + "، شماره فضا " + cloneSpaceNumber
                    : "App " + displayName + ", package " + packageName + ", Space " + cloneSpaceNumber);
            header.addView(context);
        } else {
            TextView context = new TextView(this);
            context.setText(fa
                    ? "مقادیر پایه مشترک برای Cloneهای فاقد Override معتبر"
                    : "Shared defaults for Clones without valid overrides");
            context.setTextSize(12f);
            context.setTextColor(UiPalette.textSecondary(this));
            context.setPadding(0, dp(9), 0, 0);
            header.addView(context);
        }

        TextView readyStatus = new TextView(this);
        readyStatus.setText(fa
                ? "اطلاعات پروفایل آماده ویرایش است؛ اعمال Runtime جداگانه بررسی می‌شود."
                : "Profile data is ready to edit; Runtime application is verified separately.");
        readyStatus.setTextSize(11.5f);
        readyStatus.setTextColor(UiPalette.textSecondary(this));
        readyStatus.setPadding(dp(12), dp(9), dp(12), dp(9));
        readyStatus.setLineSpacing(dp(2), 1f);
        readyStatus.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));
        readyStatus.setContentDescription(fa
                ? "وضعیت آماده‌سازی: اسناد پروفایل و فهرست تنظیمات بارگذاری شده‌اند؛ این وضعیت تأیید اعمال Runtime نیست."
                : "Ready state: profile documents and settings registry are loaded; this does not verify Runtime application.");
        LinearLayout.LayoutParams readyParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        readyParams.topMargin = dp(10);
        header.addView(readyStatus, readyParams);

        root.addView(header);
    }

    private enum ProfileActionStyle { PRIMARY, SECONDARY, TERTIARY }

    private void styleProfileMetadataText(TextView text) {
        text.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        text.setLineSpacing(dp(2), 1f);
    }

    private void styleProfileValuePanel(TextView text, boolean emphasized) {
        text.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        text.setTextColor(UiPalette.textPrimary(this));
        text.setPadding(dp(12), dp(10), dp(12), dp(10));
        text.setLineSpacing(dp(2), 1f);
        text.setHorizontallyScrolling(false);
        text.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_SIMPLE);
        text.setHyphenationFrequency(android.text.Layout.HYPHENATION_FREQUENCY_NONE);
        text.setBackground(editorSurface(emphasized
                ? UiPalette.accentSurface(this) : UiPalette.surfaceSecondary(this)));
        LinearLayout.LayoutParams params = (LinearLayout.LayoutParams) text.getLayoutParams();
        params.topMargin = dp(4);
        params.bottomMargin = dp(6);
        text.setLayoutParams(params);
    }

    private void styleProfileInput(EditText input) {
        input.setTextColor(UiPalette.textPrimary(this));
        input.setHintTextColor(UiPalette.muted(this));
        input.setTextSize(14f);
        input.setPadding(dp(14), dp(10), dp(14), dp(10));
        input.setMinHeight(dp(48));
        input.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));
    }

    private void styleProfileCheckBox(CheckBox check) {
        check.setTextColor(UiPalette.textPrimary(this));
        check.setButtonTintList(veyraSelectionTint());
        check.setMinHeight(dp(48));
        check.setPadding(dp(4), dp(6), dp(4), dp(6));
    }

    private void styleProfileAction(Button button, ProfileActionStyle style) {
        final int fill;
        final int foreground;
        final int stroke;
        if (style == ProfileActionStyle.PRIMARY) {
            fill = UiPalette.accent(this);
            foreground = UiPalette.onAccent(this);
            stroke = UiPalette.accent(this);
        } else if (style == ProfileActionStyle.TERTIARY) {
            fill = UiPalette.accentSecondarySurface(this);
            foreground = UiPalette.textPrimary(this);
            stroke = UiPalette.accentSecondary(this);
        } else {
            fill = UiPalette.accentSurface(this);
            foreground = UiPalette.textPrimary(this);
            stroke = UiPalette.border(this);
        }
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(fill);
        surface.setCornerRadius(dp(14));
        surface.setStroke(dp(1), stroke);
        button.setBackground(surface);
        button.setTextColor(foreground);
        button.setAllCaps(false);
        button.setTextSize(13f);
        button.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        button.setMinHeight(dp(48));
        button.setPadding(dp(12), dp(8), dp(12), dp(8));
    }

    private android.graphics.drawable.GradientDrawable editorSurface(int fill) {
        android.graphics.drawable.GradientDrawable d = new android.graphics.drawable.GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(18));
        d.setStroke(dp(1), UiPalette.border(this));
        return d;
    }

    private View createEditorBottomNavigation() {
        return createVeyraBottomNavigation(fa, "settings");
    }



private TextView title() {
        TextView title = new TextView(this);
        title.setText(cloneMode
                ? (fa ? "تنظیمات اختصاصی اپ" : "App-specific Clone Settings")
                : (fa ? "تنظیمات اصلی VeyraVault" : "VeyraVault Global App Settings"));
        title.setTextSize(22f);
        title.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        title.setTextColor(UiPalette.textPrimary(this));
        return title;
    }

    private void loadDocuments() {
        final long generation = ++loadGeneration;
        cloneLoaded = !cloneMode;
        globalLoaded = false;
        registryLoaded = !cloneMode;
        runtimeStatusLoaded = !cloneMode;
        runtimeStatusUnavailable = false;
        runtimeStatus = null;
        locationHookLoaded = !cloneMode;
        locationHookUnavailable = false;
        locationHookResult = null;
        locationHookStatusView = null;
        loadFailed = false;
        if (cloneMode) {
            repository.loadClones(result -> {
                if (isFinishing() || isDestroyed() || generation != loadGeneration) return;
                if (!result.isSuccess() || result.getValue() == null) {
                    failLoad((fa ? "خواندن فهرست کلون‌ها ناموفق بود: " :
                            "Could not read Clone registry: ") + result.getMessage());
                    return;
                }
                boolean found = false;
                for (CloneStore.CloneEntry entry : result.getValue()) {
                    if (entry != null && packageName.equals(entry.packageName) && userId == entry.userId) {
                        found = true;
                        cloneDisplayName = entry.displayName;
                        cloneSpaceNumber = entry.getSpaceNumber();
                        break;
                    }
                }
                if (!found) {
                    failLoad(fa ? "کلون در فهرست معتبر پیدا نشد." :
                            "The requested Clone is not in the validated registry.");
                    return;
                }
                registryLoaded = true;
                finishLoadIfReady();
            });
            repository.loadCloneProfileDocument(packageName, userId, result -> {
                if (isFinishing() || isDestroyed() || generation != loadGeneration) return;
                if (!result.isSuccess() || result.getValue() == null) {
                    failLoad((fa ? "خواندن سند کلون ناموفق بود: " :
                            "Could not read Clone profile document: ") + result.getMessage());
                    return;
                }
                cloneDocument = result.getValue();
                cloneLoaded = true;
                finishLoadIfReady();
            });
            repository.loadCloneRuntimeStatus(packageName, userId, result -> {
                if (isFinishing() || isDestroyed() || generation != loadGeneration) return;
                if (!result.isSuccess() || result.getValue() == null) {
                    runtimeStatusUnavailable = true;
                } else {
                    runtimeStatus = result.getValue();
                }
                runtimeStatusLoaded = true;
                finishLoadIfReady();
            });
            // Reconcile only this exact Clone and show only a result bound to its package/user.
            AsyncLocationHookRepository.getInstance(getApplicationContext())
                    .syncCloneLocationHook(packageName, userId, (result, error) -> {
                        if (isFinishing() || isDestroyed() || generation != loadGeneration) return;
                        if (error != null || result == null || !result.belongsTo(packageName, userId)) {
                            locationHookUnavailable = true;
                            locationHookResult = null;
                        } else {
                            locationHookResult = result;
                        }
                        locationHookLoaded = true;
                        updateLocationHookStatusView();
                    });
        } else {
            cloneDocument = new ProfileDocument();
        }
        repository.loadGlobalProfileDocument(result -> {
            if (isFinishing() || isDestroyed() || generation != loadGeneration) return;
            if (!result.isSuccess() || result.getValue() == null) {
                failLoad((fa ? "خواندن سند سراسری ناموفق بود: " :
                        "Could not read Global profile document: ") + result.getMessage());
                return;
            }
            globalDocument = result.getValue();
            globalLoaded = true;
            finishLoadIfReady();
        });
    }

    private void finishLoadIfReady() {
        if (loadFailed || !cloneLoaded || !globalLoaded || !registryLoaded || !runtimeStatusLoaded) return;
        buildEditor();
    }

    private void buildEditor() {
        detachViewportListeners();
        mainHandler.removeCallbacks(viewportMaterializationCheck);
        viewportMaterializationPosted = false;

        ScrollView scroll = new ScrollView(this);
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(24), dp(20), dp(40));
        root.setBackgroundColor(UiPalette.page(this));
        addEditorHeader();

        fieldIndex.clear();
        fieldsByCategory.clear();
        materializedCategories.clear();
        categoryHeaders.clear();
        categoryContents.clear();
        categoryExpanded.clear();
        categoryRenderPositions.clear();
        materializingCategories.clear();
        pendingCategoryRenders.clear();
        categoryRenderBatchPosted = false;

        TextView identity = new TextView(this);
        identity.setText(cloneMode
                ? ((cloneDisplayName == null || cloneDisplayName.trim().isEmpty()
                        ? packageName : cloneDisplayName) + "  ·  "
                        + (fa ? "شماره فضا: " : "Space: ") + (cloneSpaceNumber > 0 ? cloneSpaceNumber : (fa ? "نامشخص" : "Unknown"))
                        + "  ·  " + packageName)
                : (fa ? "مرجع اصلی تنظیمات مشترک برای Cloneهای فاقد Override معتبر؛ مستقل از حذف Cloneها"
                        : "Persistent global defaults for Clones without valid overrides; independent of Clone deletion"));
        identity.setTextSize(12f);
        identity.setTextColor(UiPalette.textSecondary(this));
        identity.setPadding(dp(14), dp(12), dp(14), dp(12));
        identity.setBackground(editorSurface(UiPalette.accentSurface(this)));
        identity.setGravity(android.view.Gravity.CENTER_VERTICAL);
        root.addView(identity);

        TextView explanation = new TextView(this);
        explanation.setText(fa
                ? "اولویت هر فیلد: Override کلون ← Global ← Safe Isolated Default. ذخیره‌شدن به معنی اعمال‌شدن نیست؛ فقط Adapter و Readback واقعی وضعیت را تأیید می‌کنند. فیلدهای مشاهده‌ای و محدودشده قابل ویرایش نیستند."
                : "Per-field priority: Clone override → Global → Safe Isolated Default. Stored does not mean applied; only a real adapter and readback can verify application. Observed-only and restricted fields are read-only.");
        explanation.setTextSize(12f);
        explanation.setTextColor(UiPalette.textSecondary(this));
        explanation.setPadding(dp(14), dp(12), dp(14), dp(12));
        explanation.setBackground(editorSurface(UiPalette.accentSurface(this)));
        root.addView(explanation);
        root.addView(buildIsolationBoundaryPanel());
        root.addView(buildLocationProfileSectionIntro());
        root.addView(locationPresetButton());
        root.addView(locationResetButton());
        if (cloneMode) {
            root.addView(runtimeStatusSummary());
            root.addView(locationRuntimeStatusSummary());
        }

        Map<String, ProfileDocumentResolver.FieldResult> resolved =
                ProfileDocumentResolver.resolveAll(cloneDocument, globalDocument);
        root.addView(buildLocationEffectiveSummary(resolved));
        Map<String, ProfileFieldRegistry.ApplyStatus> displayStatuses = displayStatuses(resolved);
        prepareFieldPresentationIndex(resolved, displayStatuses);
        addSummary(resolved, displayStatuses);
        addSearchControls(fieldIndex.size());

        // All category headers and empty sections remain available immediately.
        // The field-card View trees are built lazily as whole categories enter the viewport.
        for (Map.Entry<String, List<FieldPresentation>> entry : fieldsByCategory.entrySet()) {
            final String categoryKey = entry.getKey();
            LinearLayout section = new LinearLayout(this);
            section.setOrientation(LinearLayout.VERTICAL);
            section.setTag(CATEGORY_CONTENT_TAG_PREFIX + categoryKey);

            TextView category = new TextView(this);
            category.setTextSize(15f);
            category.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
            category.setTextColor(UiPalette.textPrimary(this));
            category.setGravity(android.view.Gravity.CENTER_VERTICAL);
            category.setMinHeight(dp(64));
            category.setPadding(dp(16), dp(10), dp(16), dp(10));
            category.setBackground(editorSurface(UiPalette.surface(this)));
            category.setFocusable(true);
            category.setClickable(true);
            category.setTag(CATEGORY_HEADER_TAG_PREFIX + categoryKey);
            categoryHeaders.put(categoryKey, category);
            categoryContents.put(categoryKey, section);
            categoryExpanded.put(categoryKey, Boolean.TRUE);
            updateCategoryHeader(categoryKey);
            category.setOnClickListener(v -> toggleCategory(categoryKey));

            LinearLayout.LayoutParams headerParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            headerParams.topMargin = dp(14);
            root.addView(category, headerParams);
            root.addView(section);
        }

        searchEmpty = new TextView(this);
        searchEmpty.setText(fa
                ? "فیلدی با این عبارت و فیلتر انتخاب‌شده پیدا نشد. عبارت را پاک کنید یا «همه» را انتخاب کنید."
                : "No fields match this search and category. Clear the query or select All.");
        searchEmpty.setTextSize(13f);
        searchEmpty.setTextColor(UiPalette.textPrimary(this));
        searchEmpty.setPadding(dp(12), dp(14), dp(12), dp(14));
        searchEmpty.setLineSpacing(dp(2), 1f);
        searchEmpty.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));
        searchEmpty.setContentDescription(fa
                ? "وضعیت جست‌وجو: هیچ فیلدی با عبارت واردشده پیدا نشد"
                : "Search status: no profile fields match the entered query");
        searchEmpty.setTag(SEARCH_EMPTY_TAG);
        searchEmpty.setVisibility(View.GONE);
        LinearLayout.LayoutParams searchEmptyParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        searchEmptyParams.topMargin = dp(8);
        root.addView(searchEmpty, searchEmptyParams);

        scroll.setTag(SCROLL_VIEW_TAG);
        scroll.setFillViewport(false);
        scroll.addView(root);
        editorScrollView = scroll;
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(UiPalette.page(this));
        page.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        page.addView(createEditorBottomNavigation());
        setContentView(page);
        // Attach observers only after the ScrollView/root are attached to the Window.
        attachViewportListeners();
        scheduleViewportMaterialization();
    }

    private void prepareFieldPresentationIndex(
            Map<String, ProfileDocumentResolver.FieldResult> resolved,
            Map<String, ProfileFieldRegistry.ApplyStatus> displayStatuses) {
        for (ProfileFieldRegistry.Field field : ProfileFieldRegistry.all()) {
            String searchable = (field.label + " " + displayFieldLabel(field) + " " + field.key + " "
                    + field.category + " " + displayCategory(field.category) + " " + displayFieldNote(field) + " "
                    + field.validationRule + " " + field.unsupportedReason + " " + field.capability + " "
                    + field.adapterId + " " + field.apiSupport + " " + field.privacyClass + " "
                    + field.readbackMethod).toLowerCase(Locale.ROOT);
            FieldPresentation presentation = new FieldPresentation(
                    field, resolved.get(field.key), displayStatuses.get(field.key), searchable);
            fieldIndex.put(field.key, presentation);
            List<FieldPresentation> categoryFields = fieldsByCategory.get(field.category);
            if (categoryFields == null) {
                categoryFields = new ArrayList<>();
                fieldsByCategory.put(field.category, categoryFields);
            }
            categoryFields.add(presentation);
        }
    }

    /**
     * Enqueues one category without constructing field Views synchronously. All profile
     * cards share one fair renderer, so searching several categories cannot multiply the
     * per-frame work budget.
     */
    private void materializeCategory(String categoryKey) {
        if (categoryKey == null || materializedCategories.contains(categoryKey)
                || materializingCategories.contains(categoryKey)) return;
        List<FieldPresentation> fields = fieldsByCategory.get(categoryKey);
        LinearLayout content = categoryContents.get(categoryKey);
        if (fields == null || content == null) return;

        content.removeAllViews();
        categoryRenderPositions.put(categoryKey, 0);
        materializingCategories.add(categoryKey);
        pendingCategoryRenders.add(categoryKey);
        scheduleCategoryRenderBatch();
    }

    private void scheduleCategoryRenderBatch() {
        if (editorDestroyed || categoryRenderBatchPosted || pendingCategoryRenders.isEmpty()) return;
        categoryRenderBatchPosted = true;
        mainHandler.postDelayed(categoryRenderBatch, FIELD_RENDER_FRAME_DELAY_MS);
    }

    private boolean categoryStillNeeded(String categoryKey) {
        if (editorDestroyed) return false;
        String query = searchInput == null ? ""
                : searchInput.getText().toString().trim().toLowerCase(Locale.ROOT);
        List<FieldPresentation> fields = fieldsByCategory.get(categoryKey);
        if (fields == null) return false;
        if (!query.isEmpty()) {
            for (FieldPresentation presentation : fields) {
                if (presentation.searchableText.contains(query)) return true;
            }
            return false;
        }
        return Boolean.TRUE.equals(categoryExpanded.get(categoryKey));
    }

    private void cancelCategoryMaterialization(String categoryKey) {
        if (categoryKey == null || !materializingCategories.remove(categoryKey)) return;
        for (int i = pendingCategoryRenders.size() - 1; i >= 0; i--) {
            if (categoryKey.equals(pendingCategoryRenders.get(i))) {
                pendingCategoryRenders.remove(i);
            }
        }
        categoryRenderPositions.remove(categoryKey);
        LinearLayout content = categoryContents.get(categoryKey);
        if (content != null) content.removeAllViews();
        List<FieldPresentation> fields = fieldsByCategory.get(categoryKey);
        if (fields != null) {
            for (FieldPresentation presentation : fields) presentation.card = null;
        }
    }

    private void renderPendingCategoryBatch() {
        categoryRenderBatchPosted = false;
        if (editorDestroyed) return;

        int cardsBuilt = 0;
        int categoriesVisited = 0;
        while (!pendingCategoryRenders.isEmpty()
                && cardsBuilt < FIELD_CARDS_PER_BATCH
                && categoriesVisited < pendingCategoryRenders.size() + 1) {
            String categoryKey = pendingCategoryRenders.remove(0);
            categoriesVisited++;
            if (!materializingCategories.contains(categoryKey)) continue;
            if (!categoryStillNeeded(categoryKey)) {
                cancelCategoryMaterialization(categoryKey);
                continue;
            }

            List<FieldPresentation> fields = fieldsByCategory.get(categoryKey);
            LinearLayout content = categoryContents.get(categoryKey);
            if (fields == null || content == null) {
                cancelCategoryMaterialization(categoryKey);
                continue;
            }

            Integer savedPosition = categoryRenderPositions.get(categoryKey);
            int position = savedPosition == null ? 0 : savedPosition;
            while (position < fields.size() && cardsBuilt < FIELD_CARDS_PER_BATCH) {
                if (!categoryStillNeeded(categoryKey)) {
                    cancelCategoryMaterialization(categoryKey);
                    break;
                }
                FieldPresentation presentation = fields.get(position);
                View card = buildFieldCard(
                        presentation.field, presentation.effective, presentation.status);
                card.setTag(FIELD_VIEW_TAG_PREFIX + presentation.field.key);
                String query = searchInput == null ? ""
                        : searchInput.getText().toString().trim().toLowerCase(Locale.ROOT);
                card.setVisibility(query.isEmpty()
                        || presentation.searchableText.contains(query) ? View.VISIBLE : View.GONE);
                presentation.card = card;
                content.addView(card);
                position++;
                cardsBuilt++;
            }

            if (!materializingCategories.contains(categoryKey)) continue;
            if (position >= fields.size()) {
                categoryRenderPositions.remove(categoryKey);
                materializingCategories.remove(categoryKey);
                materializedCategories.add(categoryKey);
            } else {
                categoryRenderPositions.put(categoryKey, position);
                // Round-robin: unfinished categories move behind the other queued categories.
                pendingCategoryRenders.add(categoryKey);
            }
        }

        if (!pendingCategoryRenders.isEmpty()) {
            scheduleCategoryRenderBatch();
        } else if (searchInput == null || searchInput.getText().toString().trim().isEmpty()) {
            scheduleViewportMaterialization();
        }
    }

    private void toggleCategory(String categoryKey) {
        boolean expanded = !Boolean.TRUE.equals(categoryExpanded.get(categoryKey));
        categoryExpanded.put(categoryKey, expanded);
        String query = searchInput == null ? "" : searchInput.getText().toString().trim();
        if (expanded) {
            materializeCategory(categoryKey);
        } else if (searchInput == null || searchInput.getText().toString().trim().isEmpty()) {
            cancelCategoryMaterialization(categoryKey);
        }

        LinearLayout section = categoryContents.get(categoryKey);
        if (section != null) {
            section.setVisibility(!query.isEmpty() || expanded ? View.VISIBLE : View.GONE);
        }
        updateCategoryHeader(categoryKey);
        if (expanded && query.isEmpty()) scheduleViewportMaterialization();
    }

    private void attachViewportListeners() {
        detachViewportListeners();
        if (editorScrollView == null || root == null) return;
        viewportScrollListener = this::scheduleViewportMaterialization;
        viewportLayoutListener = this::scheduleViewportMaterialization;

        ViewTreeObserver scrollObserver = editorScrollView.getViewTreeObserver();
        if (scrollObserver.isAlive()) {
            scrollObserver.addOnScrollChangedListener(viewportScrollListener);
        }
        ViewTreeObserver rootObserver = root.getViewTreeObserver();
        if (rootObserver.isAlive()) {
            rootObserver.addOnGlobalLayoutListener(viewportLayoutListener);
        }
    }

    private void detachViewportListeners() {
        if (editorScrollView != null && viewportScrollListener != null) {
            ViewTreeObserver observer = editorScrollView.getViewTreeObserver();
            if (observer.isAlive()) observer.removeOnScrollChangedListener(viewportScrollListener);
        }
        if (root != null && viewportLayoutListener != null) {
            ViewTreeObserver observer = root.getViewTreeObserver();
            if (observer.isAlive()) observer.removeOnGlobalLayoutListener(viewportLayoutListener);
        }
        viewportScrollListener = null;
        viewportLayoutListener = null;
    }

    private void scheduleViewportMaterialization() {
        if (editorDestroyed || editorScrollView == null || viewportMaterializationPosted) return;
        viewportMaterializationPosted = true;
        mainHandler.post(viewportMaterializationCheck);
    }

    @Override
    protected void onDestroy() {
        editorDestroyed = true;
        mainHandler.removeCallbacks(viewportMaterializationCheck);
        mainHandler.removeCallbacks(categoryRenderBatch);
        viewportMaterializationPosted = false;
        categoryRenderBatchPosted = false;
        pendingCategoryRenders.clear();
        materializingCategories.clear();
        categoryRenderPositions.clear();
        detachViewportListeners();
        super.onDestroy();
    }

    /**
     * Displays the actual runtime-isolation boundary. Profile fields and Safe Defaults
     * are not a universal Android API firewall; every APPLIED state still needs readback.
     */
    private View buildIsolationBoundaryPanel() {
        int[] capabilityCounts = new int[ProfileFieldRegistry.Capability.values().length];
        for (ProfileFieldRegistry.Field field : ProfileFieldRegistry.all()) {
            capabilityCounts[field.capability.ordinal()]++;
        }
        int processScoped = capabilityCounts[ProfileFieldRegistry.Capability.PROCESS_SCOPED.ordinal()];
        int engineScoped = capabilityCounts[ProfileFieldRegistry.Capability.ENGINE_SCOPED.ordinal()];
        int localOnly = capabilityCounts[ProfileFieldRegistry.Capability.LOCAL_PREFERENCE_ONLY.ordinal()];
        int notImplemented = capabilityCounts[ProfileFieldRegistry.Capability.NOT_IMPLEMENTED.ordinal()];
        int networkRequired = capabilityCounts[ProfileFieldRegistry.Capability.NETWORK_PROVIDER_REQUIRED.ordinal()];
        int observedOnly = capabilityCounts[ProfileFieldRegistry.Capability.OBSERVED_ONLY.ordinal()];
        int platformRestricted = capabilityCounts[ProfileFieldRegistry.Capability.PLATFORM_RESTRICTED.ordinal()];
        int serviceOwned = capabilityCounts[ProfileFieldRegistry.Capability.SERVICE_OWNED.ordinal()];
        int total = ProfileFieldRegistry.all().size();

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(14), dp(14), dp(14), dp(14));
        card.setBackground(editorSurface(UiPalette.surfaceElevated(this)));
        LinearLayout.LayoutParams cardParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cardParams.bottomMargin = dp(12);
        card.setLayoutParams(cardParams);

        TextView heading = new TextView(this);
        heading.setText(fa ? "مرز ایزوله‌سازی / وضعیت واقعی قابلیت‌ها" : "Isolation Boundary / Runtime Capability Status");
        heading.setTextSize(14.5f);
        heading.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        heading.setTextColor(UiPalette.textPrimary(this));
        card.addView(heading);

        addIsolationBoundaryText(card, fa
                ? "وضعیت کلی: جزئی · هنوز به‌طور کامل تأیید نشده (PARTIAL / NOT FULLY VERIFIED)"
                : "Overall status: PARTIAL / NOT FULLY VERIFIED", true);
        addIsolationBoundaryText(card, fa
                ? "اولویت منبع هر فیلد: Override همین کلون ← پروفایل سراسری ← Safe Default مستقل. Safe Default فقط مقدار نهایی پروفایل است و به‌تنهایی مانع دسترسی همه APIهای اندروید به داده میزبان نمی‌شود."
                : "Per-field source precedence: this Clone override → Global App Profile → deterministic Safe Default. A Safe Default is only the final profile value; by itself it does not block every Android API from exposing host data.", false);

        addIsolationBoundaryText(card, fa
                ? "مسیرهای دارای Adapter مشخص: زبان و منطقه زمانی (" + processScoped + " فیلد Process)؛ موقعیت مکانی محدود به بسته و کاربر مجازی (" + engineScoped + " فیلد Engine). مجموع مسیرهای Adapterدار: " + (processScoped + engineScoped) + " از " + total + ". وضعیت APPLIED فقط با Readback واقعی همان فرایند یا Clone معتبر است."
                : "Adapter-backed paths: locale and time zone (" + processScoped + " process-scoped fields); package-and-virtual-user-scoped location (" + engineScoped + " Engine fields). Total adapter-backed fields: " + (processScoped + engineScoped) + " of " + total + ". APPLIED requires a real readback from the corresponding process or exact Clone.", false);

        addIsolationBoundaryText(card, fa
                ? "سایر گروه‌ها هنوز Adapter اجرایی تأییدشده عمومی ندارند: فقط ترجیحی " + localOnly + "، پیاده‌سازی‌نشده " + notImplemented + "، نیازمند ارائه‌دهنده شبکه " + networkRequired + "، صرفاً مشاهده‌ای " + observedOnly + "، محدودشده توسط پلتفرم " + platformRestricted + " و متعلق به سرویس " + serviceOwned + ". ذخیره‌شدن این فیلدها به معنی اعمال‌شدن نیست."
                : "Other groups do not have a generally verified runtime adapter: preference-only " + localOnly + ", not implemented " + notImplemented + ", network-provider required " + networkRequired + ", observed-only " + observedOnly + ", platform-restricted " + platformRestricted + ", and service-owned " + serviceOwned + ". Stored values are not proof of runtime application.", false);

        addIsolationBoundaryText(card, fa
                ? "محدودیت شبکه: مختصات مجازی نیویورک GPS واقعی، IP عمومی، مسیر VPN، DNS، اپراتور یا خروجی شبکه را تغییر نمی‌دهد. مسیریابی اختصاصی و کنترل نشت IPv4/IPv6/DNS هنوز به ارائه‌دهنده واقعی و آزمون بیرونی نیاز دارد."
                : "Network boundary: virtual New York coordinates do not change real GPS, public IP, VPN route, DNS, carrier or network egress. Per-Clone routing and IPv4/IPv6/DNS leak protection still require a real provider and external tests.", false);

        addIsolationBoundaryText(card, fa
                ? "محدودیت مهم حساب‌ها و Tokenها: هویت Clone در VeyraVault برابر (packageName, virtualUserId) است، اما Bucket پایدار AccountManager در نسخه فعلی Engine فقط با virtualUserId عددی کلیدگذاری می‌شود. در نتیجه دو بسته با شماره فضای یکسان ممکن است به Bucket مشترک برسند. فیلتر نمایش حساب‌ها، جداسازی رمز عبور و Token را ثابت نمی‌کند؛ ایزوله‌سازی کامل حساب و Token تأیید نشده است."
                : "Critical Account/Token limitation: VeyraVault Clone identity is (packageName, virtualUserId), but the pinned Engine's persistent AccountManager bucket is keyed only by numeric virtualUserId. Different packages with the same Space number may therefore address one bucket. Account-list visibility does not prove password or token isolation; full account/token isolation is NOT VERIFIED.", false);

        addIsolationBoundaryText(card, fa
                ? "برخی Hookهای سیستم، مخابرات و Wi-Fi در Engine ممکن است مقدار میزبان یا مقدار ثابت برگردانند؛ وجود Hook به معنی پروفایل اختصاصی و قابل‌تنظیم برای هر کلون نیست. شناسه‌های سخت‌افزاری و اطلاعات سرویس‌ها تا زمان اثبات Adapter و Readback، پشتیبانی‌شده محسوب نمی‌شوند."
                : "Some pinned Engine system, telephony and Wi-Fi hooks may return host-derived or fixed values; a hook's existence does not make it a configurable per-Clone profile adapter. Hardware identifiers and service-owned data remain unsupported until a real adapter and readback are proven.", false);
        return card;
    }

    private void addIsolationBoundaryText(LinearLayout parent, String value, boolean strong) {
        TextView text = new TextView(this);
        text.setText(value);
        text.setTextSize(strong ? 12.5f : 11.5f);
        text.setTypeface(strong ? android.graphics.Typeface.DEFAULT_BOLD : android.graphics.Typeface.DEFAULT);
        text.setTextColor(strong ? UiPalette.textPrimary(this) : UiPalette.textSecondary(this));
        text.setPadding(0, dp(8), 0, dp(2));
        parent.addView(text);
    }

    private void updateCategoryHeader(String categoryKey) {
        View view = categoryHeaders.get(categoryKey);
        if (!(view instanceof TextView)) return;
        TextView header = (TextView) view;
        boolean expanded = Boolean.TRUE.equals(categoryExpanded.get(categoryKey));
        int fieldCount = categoryFieldCount(categoryKey);
        header.setText(displayCategory(categoryKey) + "  ·  " + fieldCount);
        header.setContentDescription(fa
                ? "دسته " + displayCategory(categoryKey) + "، شامل " + fieldCount + " فیلد؛ "
                        + (expanded ? "باز است؛ برای بستن لمس کنید." : "بسته است؛ برای باز کردن لمس کنید.")
                : "Category " + displayCategory(categoryKey) + ", " + fieldCount + " fields; "
                        + (expanded ? "expanded; tap to collapse." : "collapsed; tap to expand."));
        header.setFocusable(true);
        header.setClickable(true);
        header.setCompoundDrawablePadding(dp(12));
        header.setCompoundDrawablesRelative(
                tintedDrawable(categoryIconResource(categoryKey), UiPalette.accent(this), 20),
                null,
                tintedDrawable(expanded
                        ? com.veyravault.space.R.drawable.ic_vv_nav_chevron_down
                        : com.veyravault.space.R.drawable.ic_vv_nav_chevron_right,
                        UiPalette.textSecondary(this), 18),
                null);
    }

    private android.graphics.drawable.Drawable tintedDrawable(int resourceId, int tint, int sizeDp) {
        android.graphics.drawable.Drawable drawable = getResources().getDrawable(resourceId).mutate();
        drawable.setColorFilter(tint, android.graphics.PorterDuff.Mode.SRC_IN);
        drawable.setBounds(0, 0, dp(sizeDp), dp(sizeDp));
        return drawable;
    }

    private int categoryIconResource(String categoryKey) {
        if ("Locale & Formatting".equals(categoryKey))
            return com.veyravault.space.R.drawable.ic_vv_settings_global;
        if ("Location".equals(categoryKey))
            return com.veyravault.space.R.drawable.ic_vv_settings_location;
        if ("Device & OS".equals(categoryKey))
            return com.veyravault.space.R.drawable.ic_vv_settings_launcher;
        if ("Network".equals(categoryKey))
            return com.veyravault.space.R.drawable.ic_vv_category_network;
        if ("Identifiers & Services".equals(categoryKey))
            return com.veyravault.space.R.drawable.ic_vv_category_identity;
        if ("Browser & WebView".equals(categoryKey))
            return com.veyravault.space.R.drawable.ic_vv_category_browser;
        if ("App Data & Privacy".equals(categoryKey))
            return com.veyravault.space.R.drawable.ic_vv_category_privacy;
        return com.veyravault.space.R.drawable.ic_vv_settings_security;
    }

    private int categoryFieldCount(String categoryKey) {
        List<FieldPresentation> fields = fieldsByCategory.get(categoryKey);
        return fields == null ? 0 : fields.size();
    }

    private void showFieldHelp(ProfileFieldRegistry.Field field,
                               ProfileDocumentResolver.FieldResult effective,
                               ProfileFieldRegistry.ApplyStatus status) {
        StringBuilder details = new StringBuilder();
        details.append(displayFieldLabel(field)).append("\n\n");
        details.append(fa ? "معنی فیلد: " : "Meaning: ").append(displayFieldNote(field)).append("\n\n");
        details.append(fa ? "مقدار مؤثر: " : "Effective value: ").append(valueTextForField(field.key, effective.value)).append("\n");
        details.append(fa ? "منبع مقدار: " : "Value source: ").append(displaySource(effective.source)).append("\n");
        details.append(fa ? "وضعیت: " : "Status: ").append(displayStatus(status)).append("\n");
        details.append(fa ? "قابلیت: " : "Capability: ").append(displayCapability(field.capability)).append("\n");
        details.append(fa ? "اعتبارسنجی: " : "Validation: ").append(displayValidation(field)).append("\n");
        details.append(fa ? "شناسه فیلد: " : "Field key: ").append(field.key).append("\n");
        details.append(fa ? "آداپتور: " : "Adapter: ").append(displayAdapter(field.adapterId)).append("\n");
        details.append(fa ? "پشتیبانی API: " : "API support: ").append(displayApiSupport(field.apiSupport)).append("\n");
        details.append(fa ? "حریم خصوصی: " : "Privacy class: ").append(displayPrivacyClass(field.privacyClass)).append("\n");
        details.append(fa ? "روش بازخوانی: " : "Readback method: ").append(displayReadbackMethod(field.readbackMethod)).append("\n");
        details.append(fa ? "محدودیت: " : "Limitation: ").append(displayUnsupportedReason(field)).append("\n");
        details.append(fa ? "قابل ویرایش: " : "Editable: ").append(field.editable
                ? (fa ? "بله" : "Yes") : (fa ? "خیر؛ فقط خواندنی" : "No — read-only"));
        if (cloneMode) {
            details.append("\n").append(fa ? "دامنه Clone: " : "Clone scope: ")
                    .append(packageName).append(" / ").append(cloneSpaceNumber > 0 ? cloneSpaceNumber : (fa ? "نامشخص" : "Unknown"));
        } else {
            details.append("\n").append(fa ? "دامنه: تنظیمات اصلی VeyraVault" : "Scope: VeyraVault Global Settings");
        }
        ScrollView helpScroll = new ScrollView(this);
        helpScroll.setFillViewport(true);
        helpScroll.setFocusable(true);
        helpScroll.setFocusableInTouchMode(true);
        helpScroll.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));

        TextView helpBody = new TextView(this);
        helpBody.setText(details.toString());
        helpBody.setTextSize(13f);
        helpBody.setTextColor(UiPalette.textPrimary(this));
        helpBody.setLineSpacing(dp(3), 1.15f);
        helpBody.setPadding(dp(12), dp(12), dp(12), dp(12));
        helpBody.setFocusable(true);
        helpBody.setFocusableInTouchMode(true);
        helpBody.setContentDescription(fa
                ? "جزئیات و مشخصات راهنمای فیلد"
                : "Detailed profile field help and diagnostics");
        helpScroll.addView(helpBody, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        int screenHeightDp = getResources().getConfiguration().screenHeightDp;
        int helpHeightDp = Math.max(240, Math.min(520, Math.round(screenHeightDp * 0.62f)));
        LinearLayout helpContainer = new LinearLayout(this);
        helpContainer.setOrientation(LinearLayout.VERTICAL);
        helpContainer.addView(helpScroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(helpHeightDp)));

        new AlertDialog.Builder(this)
                .setTitle(fa ? "راهنمای فیلد" : "Field help")
                .setView(helpContainer)
                .setPositiveButton(fa ? "متوجه شدم" : "Close", null)
                .show();
    }

    private void addSearchControls(int totalFields) {
        TextView label = new TextView(this);
        label.setText(fa ? "جست‌وجو در فیلدها" : "Search profile fields");
        label.setTextSize(14f);
        label.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        label.setTextColor(UiPalette.textPrimary(this));
        label.setPadding(0, dp(18), 0, dp(6));
        root.addView(label);

        searchInput = new EditText(this);
        searchInput.setTag(SEARCH_INPUT_TAG);
        searchInput.setSingleLine(true);
        searchInput.setHint(fa ? "نام فیلد، دسته، قابلیت یا توضیح…" : "Field, category, capability or description…");
        searchInput.setContentDescription(fa
                ? "جست‌وجو در نام، دسته، قابلیت و توضیحات فیلدهای پروفایل"
                : "Search profile field names, categories, capabilities and descriptions");
        styleProfileInput(searchInput);
        searchInput.setCompoundDrawablePadding(dp(10));
        searchInput.setCompoundDrawablesRelative(
                tintedDrawable(android.R.drawable.ic_menu_search, UiPalette.textSecondary(this), 20),
                null, null, null);
        LinearLayout searchRow = new LinearLayout(this);
        searchRow.setOrientation(LinearLayout.HORIZONTAL);
        searchRow.setGravity(android.view.Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams searchInputParams = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        searchRow.addView(searchInput, searchInputParams);
        clearSearchButton = new Button(this);
        clearSearchButton.setAllCaps(false);
        clearSearchButton.setText(fa ? "پاک‌کردن" : "Clear");
        clearSearchButton.setTextSize(11f);
        clearSearchButton.setTextColor(UiPalette.textPrimary(this));
        clearSearchButton.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));
        clearSearchButton.setMinHeight(dp(48));
        clearSearchButton.setContentDescription(fa
                ? "پاک‌کردن عبارت جست‌وجو بدون تغییر فیلتر دسته‌بندی"
                : "Clear search text without changing the category filter");
        clearSearchButton.setOnClickListener(v -> searchInput.setText(""));
        LinearLayout.LayoutParams clearParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        clearParams.leftMargin = dp(6);
        searchRow.addView(clearSearchButton, clearParams);
        root.addView(searchRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        HorizontalScrollView chipScroll = new HorizontalScrollView(this);
        chipScroll.setHorizontalScrollBarEnabled(false);
        chipScroll.setFillViewport(false);
        chipScroll.setContentDescription(fa
                ? "فیلترهای دسته‌بندی؛ برای مشاهده همه گزینه‌ها افقی پیمایش کنید"
                : "Category filters; scroll horizontally to see all options");
        categoryFilterRail = new LinearLayout(this);
        categoryFilterRail.setOrientation(LinearLayout.HORIZONTAL);
        categoryFilterRail.setGravity(android.view.Gravity.CENTER_VERTICAL);
        categoryFilterRail.setPadding(0, dp(4), 0, dp(4));
        chipScroll.addView(categoryFilterRail, new HorizontalScrollView.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout.LayoutParams chipScrollParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        chipScrollParams.topMargin = dp(5);
        root.addView(chipScroll, chipScrollParams);
        buildCategoryFilterChips();

        searchCount = new TextView(this);
        searchCount.setTag(SEARCH_COUNT_TAG);
        searchCount.setTextSize(11f);
        searchCount.setTextColor(UiPalette.textSecondary(this));
        searchCount.setPadding(dp(8), dp(6), dp(8), dp(6));
        searchCount.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));
        searchCount.setContentDescription(fa
                ? "تعداد فیلدهای منطبق با جست‌وجو"
                : "Profile search result count");
        LinearLayout.LayoutParams searchCountParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        searchCountParams.topMargin = dp(6);
        root.addView(searchCount, searchCountParams);
        updateSearchCount(totalFields, totalFields);
        searchInput.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                if (clearSearchButton != null) clearSearchButton.setEnabled(s != null && s.length() > 0);
                filterFields(s == null ? "" : s.toString());
            }
            @Override public void afterTextChanged(Editable editable) { }
        });
        clearSearchButton.setEnabled(false);
    }

    private void buildCategoryFilterChips() {
        if (categoryFilterRail == null) return;
        categoryFilterRail.removeAllViews();
        categoryFilterButtons.clear();
        addCategoryFilterChip("", fa ? "همه" : "All");
        for (String category : fieldsByCategory.keySet()) {
            addCategoryFilterChip(category, displayCategory(category));
        }
        updateCategoryFilterChipStyles();
    }

    private void addCategoryFilterChip(String category, String label) {
        Button chip = new Button(this);
        chip.setAllCaps(false);
        chip.setText(label);
        chip.setTextSize(11.5f);
        chip.setMinHeight(dp(48));
        chip.setPadding(dp(12), dp(4), dp(12), dp(4));
        chip.setContentDescription((fa ? "فیلتر دسته‌بندی: " : "Filter category: ") + label);
        chip.setOnClickListener(v -> {
            activeCategoryFilter = category;
            updateCategoryFilterChipStyles();
            filterFields(searchInput == null ? "" : searchInput.getText().toString());
        });
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.rightMargin = dp(6);
        categoryFilterRail.addView(chip, params);
        categoryFilterButtons.put(category, chip);
    }

    private void updateCategoryFilterChipStyles() {
        for (Map.Entry<String, Button> entry : categoryFilterButtons.entrySet()) {
            boolean selected = (activeCategoryFilter == null || activeCategoryFilter.isEmpty())
                    ? entry.getKey().isEmpty() : activeCategoryFilter.equals(entry.getKey());
            Button chip = entry.getValue();
            chip.setTextColor(selected ? UiPalette.textPrimary(this) : UiPalette.textSecondary(this));
            chip.setBackground(editorSurface(selected
                    ? UiPalette.accentSurface(this) : UiPalette.surfaceSecondary(this)));
            chip.setSelected(selected);
            chip.setContentDescription((fa ? "فیلتر دسته‌بندی: " : "Filter category: ")
                    + (entry.getKey().isEmpty() ? (fa ? "همه" : "All") : displayCategory(entry.getKey()))
                    + (selected ? (fa ? "، انتخاب‌شده" : ", selected") : ""));
        }
    }

    private void filterFields(String query) {
        String normalized = query == null ? "" : query.trim().toLowerCase(Locale.ROOT);
        boolean searching = !normalized.isEmpty();
        Set<String> matchingFieldKeys = new HashSet<>();
        Set<String> matchingCategories = new HashSet<>();

        // Search the complete registry-backed metadata index, including fields whose
        // card Views have not yet been materialized.
        for (FieldPresentation presentation : fieldIndex.values()) {
            boolean categoryMatches = activeCategoryFilter == null || activeCategoryFilter.isEmpty()
                    || activeCategoryFilter.equals(presentation.field.category);
            boolean matches = categoryMatches
                    && (!searching || presentation.searchableText.contains(normalized));
            if (matches) {
                matchingFieldKeys.add(presentation.field.key);
                matchingCategories.add(presentation.field.category);
            }
        }

        if (searching) {
            // Search matches are queued; a single fair renderer builds their cards in bounded batches.
            for (String categoryKey : fieldsByCategory.keySet()) {
                if (matchingCategories.contains(categoryKey)) materializeCategory(categoryKey);
            }
        }

        for (String categoryKey : new ArrayList<String>(materializingCategories)) {
            if (searching && !matchingCategories.contains(categoryKey)) {
                cancelCategoryMaterialization(categoryKey);
            } else if (!searching && !Boolean.TRUE.equals(categoryExpanded.get(categoryKey))) {
                cancelCategoryMaterialization(categoryKey);
            }
        }

        for (FieldPresentation presentation : fieldIndex.values()) {
            if (presentation.card != null) {
                boolean matches = !searching || matchingFieldKeys.contains(presentation.field.key);
                presentation.card.setVisibility(matches ? View.VISIBLE : View.GONE);
            }
        }

        for (Map.Entry<String, View> entry : categoryHeaders.entrySet()) {
            String categoryKey = entry.getKey();
            boolean hasMatches = !searching || matchingCategories.contains(categoryKey);
            entry.getValue().setVisibility(hasMatches ? View.VISIBLE : View.GONE);
            LinearLayout content = categoryContents.get(categoryKey);
            if (content != null) {
                boolean expanded = searching || Boolean.TRUE.equals(categoryExpanded.get(categoryKey));
                content.setVisibility(hasMatches && expanded ? View.VISIBLE : View.GONE);
            }
            updateCategoryHeader(categoryKey);
        }

        int matchedCount = matchingFieldKeys.size();
        if (searchEmpty != null) {
            searchEmpty.setVisibility(searching && matchedCount == 0 ? View.VISIBLE : View.GONE);
        }
        updateSearchCount(matchedCount, fieldIndex.size());
        if (!searching) scheduleViewportMaterialization();
    }
    private void updateSearchCount(int visible, int total) {
        if (searchCount == null) return;
        String categoryLabel = activeCategoryFilter == null || activeCategoryFilter.isEmpty()
                ? "" : displayCategory(activeCategoryFilter);
        String countText = fa
                ? "نمایش " + visible + " از " + total + " فیلد"
                : "Showing " + visible + " of " + total + " fields";
        if (!categoryLabel.isEmpty()) {
            countText += fa ? " · دسته: " + categoryLabel : " · Category: " + categoryLabel;
        }
        searchCount.setText(countText);
        searchCount.setContentDescription((fa
                ? "نتایج جست‌وجو: " : "Search results: ") + countText);
    }

    private Map<String, ProfileFieldRegistry.ApplyStatus> displayStatuses(
            Map<String, ProfileDocumentResolver.FieldResult> resolved) {
        Map<String, ProfileFieldRegistry.ApplyStatus> statuses = new LinkedHashMap<>();
        for (ProfileDocumentResolver.FieldResult field : resolved.values()) {
            ProfileFieldRegistry.ApplyStatus status = field.status;
            if (cloneMode && runtimeStatus != null && runtimeStatus.current) {
                ProfileFieldRegistry.ApplyStatus verified = runtimeStatus.statuses.get(field.key);
                if (verified != null) status = verified;
            }
            statuses.put(field.key, status);
        }
        return statuses;
    }

    /** Explains the process boundary without promising that Stop actually terminates a Worker. */
    private String runtimeRefreshLimitation() {
        return fa
                ? "ذخیره پروفایل، Locale/Time Zone را زنده به برنامه‌ای که در حال اجراست منتقل نمی‌کند؛ پردازه فعلی ممکن است مقادیر قبلی را نگه دارد. فقط بازخوانی تازه در چرخه ایجاد Application مقصد می‌تواند تنظیمات جدید را تأیید کند. درخواست Stop موتور نیز پایان واقعی پردازه را ثابت نمی‌کند."
                : "Saving a profile does not hot-apply Locale/Time Zone to an already-running app; its current process may keep the previous values. Only a fresh readback during target Application creation can verify the new settings. An Engine Stop request does not prove process termination.";
    }

    /**
     * Renders only the persisted readback outcome for this exact Clone and field.
     * The status store intentionally does not retain raw observed Locale/Time Zone values,
     * and its timestamp is historical evidence rather than a live-process heartbeat.
     */
    private String observedRuntimeResultSummary(String fieldKey) {
        String label = fa ? "نتیجه بازخوانی: " : "Observed result: ";
        if (runtimeStatusUnavailable) {
            return label + (fa
                    ? "در دسترس نیست؛ وضعیت APPLIED ادعا نمی‌شود. " + runtimeRefreshLimitation()
                    : "UNAVAILABLE; APPLIED is not claimed. " + runtimeRefreshLimitation());
        }
        if (runtimeStatus == null || !runtimeStatus.exists) {
            return label + (fa
                    ? "NOT_TESTED؛ هنوز بازخوانی معتبر از فرایند مقصد ثبت نشده است. " + runtimeRefreshLimitation()
                    : "NOT_TESTED; no verified target-process readback is recorded. " + runtimeRefreshLimitation());
        }
        if (!runtimeStatus.current) {
            return label + (fa
                    ? "STALE / NOT_TESTED؛ سابقه قبلی با پروفایل مؤثر فعلی تطابق ندارد. " + runtimeRefreshLimitation()
                    : "STALE / NOT_TESTED; prior evidence does not match the current effective profile. " + runtimeRefreshLimitation());
        }
        ProfileFieldRegistry.ApplyStatus status = runtimeStatus.statuses.get(fieldKey);
        if (status == null) {
            return label + (fa
                    ? "NOT_TESTED؛ برای این فیلد بازخوانی ثبت نشده است."
                    : "NOT_TESTED; this field has no recorded readback result.");
        }
        String when = DateFormat.getDateTimeInstance(
                DateFormat.SHORT, DateFormat.MEDIUM).format(new Date(runtimeStatus.updatedAt));
        return label + displayStatus(status)
                + " · " + (fa ? "سابقه تاریخی: " : "Historical: ") + when
                + " · " + (fa ? "پردازه: " : "Process: ") + runtimeStatus.processName
                + " · " + (fa ? "شناسه پردازه میزبان: " : "Host Worker PID: ")
                + runtimeStatus.processId
                + " · " + (fa ? "شناسه اتصال: " : "Binding ID: ")
                + runtimeStatus.processBindingToken.substring(0, 8)
                + (fa
                        ? " · زنده‌بودن فعلی پردازه ثابت نیست؛ مقدار خام مشاهده‌شده ذخیره نشده است."
                        : " · Current process liveness is not proven; raw observed values are not stored.");
    }

    private void styleRuntimeStatusCard(TextView view, String message,
                                         int minimumHeightDp, String accessibilityLabel) {
        view.setText(message);
        view.setTextSize(12f);
        view.setTextColor(UiPalette.textPrimary(this));
        view.setPadding(dp(12), dp(10), dp(12), dp(10));
        view.setLineSpacing(dp(3), 1f);
        view.setMinHeight(dp(minimumHeightDp));
        view.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));
        view.setFocusable(true);
        view.setFocusableInTouchMode(true);
        view.setContentDescription(accessibilityLabel + message);
        view.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
    }

    private TextView runtimeStatusSummary() {
        TextView info = new TextView(this);

        String message;
        if (runtimeStatusUnavailable) {
            message = fa
                    ? "وضعیت Readback در دسترس نیست؛ هیچ فیلدی به‌عنوان اعمال‌شده نمایش داده نمی‌شود. " + runtimeRefreshLimitation()
                    : "Runtime readback status is unavailable; no field is presented as applied. " + runtimeRefreshLimitation();
        } else if (runtimeStatus == null || !runtimeStatus.exists) {
            message = fa
                    ? "هنوز Readback معتبر برای این کلون ثبت نشده است. پس از اجرای کلون و تأیید واقعی Locale/Time Zone وضعیت ثبت می‌شود. " + runtimeRefreshLimitation()
                    : "No runtime readback has been recorded for this Clone yet. A result is stored only after the Clone runs and Locale/Time Zone are read back. " + runtimeRefreshLimitation();
        } else if (!runtimeStatus.current) {
            message = fa
                    ? "Readback قبلی با پروفایل مؤثر فعلی تطابق ندارد؛ وضعیت فیلدهای Runtime اکنون NOT_TESTED است. " + runtimeRefreshLimitation()
                    : "The previous readback no longer matches the effective profile; Runtime fields are now NOT_TESTED. " + runtimeRefreshLimitation();
        } else {
            String when = DateFormat.getDateTimeInstance(
                    DateFormat.SHORT, DateFormat.MEDIUM).format(new Date(runtimeStatus.updatedAt));
            message = (fa ? "آخرین Readback تأییدشده: " : "Last verified readback: ")
                    + when + " · " + (fa ? "پردازه: " : "Process: ") + runtimeStatus.processName
                    + " · " + (fa ? "شناسه پردازه میزبان: " : "Host Worker PID: ")
                    + runtimeStatus.processId
                    + " · " + (fa ? "شناسه اتصال: " : "Binding ID: ")
                    + runtimeStatus.processBindingToken.substring(0, 8)
                    + (fa ? " · این سابقه، زنده‌بودن فعلی پردازه را ثابت نمی‌کند."
                            : " · This is historical evidence, not proof that the process is still alive.");
        }
        styleRuntimeStatusCard(info, message, 68,
                fa ? "خلاصه وضعیت بازخوانی Runtime: " : "Runtime readback summary: ");
        return info;
    }

    private TextView locationRuntimeStatusSummary() {
        TextView info = new TextView(this);
        info.setTextSize(11f);
        info.setTextColor(UiPalette.textSecondary(this));
        info.setPadding(dp(12), dp(10), dp(12), dp(10));
        info.setBackgroundResource(com.veyravault.space.R.drawable.bg_card_rounded);
        locationHookStatusView = info;
        updateLocationHookStatusView();
        return info;
    }

    private void updateLocationHookStatusView() {
        if (locationHookStatusView == null) return;
        String message;
        if (!locationHookLoaded) {
            message = fa
                    ? "در حال بررسی وضعیت Hook همین کلون در موتور…"
                    : "Checking this Clone's location hook in the Engine…";
        } else if (locationHookUnavailable || locationHookResult == null
                || !locationHookResult.belongsTo(packageName, userId)) {
            message = fa
                    ? "وضعیت Hook موقعیت مکانی این کلون قابل تأیید نیست؛ هیچ نتیجه‌ای به‌عنوان اعمال‌شده نمایش داده نمی‌شود."
                    : "This Clone's location-hook status could not be verified; no result is presented as applied.";
        } else {
            String status = locationHookResult.status.name();
            String reason;
            if (locationHookResult.status == VirtualHookManager.LocationStatus.APPLIED) {
                reason = fa
                        ? "الگوی OWN_MODE و مختصات از موتور دوباره خوانده و تأیید شدند."
                        : "OWN_MODE and the effective coordinates were read back from the Engine.";
            } else if (locationHookResult.status == VirtualHookManager.LocationStatus.DISABLED) {
                if (locationHookResult.detail != null
                        && locationHookResult.detail.contains("MASTER_MOCK_GPS_KILL_SWITCH_DISABLED")) {
                    reason = fa
                            ? "کلید اصلی Mock GPS خاموش است و بسته‌شدن Hook تأیید شد."
                            : "The Master Mock GPS switch is off and the Hook was confirmed closed.";
                } else {
                    reason = fa
                            ? "Hook برای این پروفایل غیرفعال است و بسته‌شدن آن تأیید شد."
                            : "The Hook is disabled for this effective profile and was confirmed closed.";
                }
            } else if (locationHookResult.status == VirtualHookManager.LocationStatus.UNSUPPORTED) {
                reason = fa
                        ? "نسخه فعلی موتور این عملیات را پشتیبانی نمی‌کند."
                        : "The current Engine version does not support this operation.";
            } else {
                reason = fa
                        ? "اعمال یا Readback ناموفق بود؛ نتیجه به‌عنوان موفق ثبت نشده است."
                        : "Apply or readback failed; this result is not reported as successful.";
            }
            String sources = (fa ? "منبع فعال‌سازی: " : "Enabled source: ")
                    + locationHookResult.enabledSource
                    + (fa ? " · منبع عرض: " : " · Latitude source: ")
                    + locationHookResult.latitudeSource
                    + (fa ? " · منبع طول: " : " · Longitude source: ")
                    + locationHookResult.longitudeSource;
            String when = DateFormat.getDateTimeInstance(
                    DateFormat.SHORT, DateFormat.MEDIUM)
                    .format(new Date(locationHookResult.verifiedAt));
            message = (fa ? "تأیید Hook موقعیت مکانی: " : "Location hook readback: ")
                    + status + "\n" + reason + "\n" + sources
                    + "\n" + (fa ? "آخرین بررسی: " : "Last check: ") + when;
            if (locationHookResult.detail != null && !locationHookResult.detail.trim().isEmpty()) {
                message += "\n" + (fa ? "جزئیات: " : "Detail: ") + locationHookResult.detail;
            }
        }
        styleRuntimeStatusCard(locationHookStatusView, message, 76,
                fa ? "وضعیت Hook موقعیت مکانی همین Clone: " : "This Clone's location Hook status: ");
    }

    private void addSummary(Map<String, ProfileDocumentResolver.FieldResult> resolved,
                            Map<String, ProfileFieldRegistry.ApplyStatus> displayStatuses) {
        int saved = 0;
        int configurable = 0;
        int review = 0;
        for (ProfileFieldRegistry.Field field : ProfileFieldRegistry.all()) {
            ProfileDocument current = cloneMode ? cloneDocument : globalDocument;
            ProfileDocument.FieldState storedState = current == null ? null : current.state(field.key);
            if ((current != null && current.contains(field.key))
                    || (storedState != null && storedState != ProfileDocument.FieldState.INHERIT_GLOBAL)) saved++;
            if (field.editable && !isLocationIdentityField(field.key)) configurable++;
            ProfileFieldRegistry.ApplyStatus status = displayStatuses.get(field.key);
            if (status == ProfileFieldRegistry.ApplyStatus.NOT_TESTED
                    || status == ProfileFieldRegistry.ApplyStatus.UNSUPPORTED
                    || status == ProfileFieldRegistry.ApplyStatus.FAILED) review++;
        }

        LinearLayout summaryPanel = new LinearLayout(this);
        summaryPanel.setOrientation(LinearLayout.VERTICAL);
        summaryPanel.setPadding(dp(12), dp(12), dp(12), dp(12));
        summaryPanel.setBackground(editorSurface(UiPalette.surface(this)));

        TextView summaryTitle = new TextView(this);
        summaryTitle.setText(fa ? "خلاصه تنظیمات پروفایل" : "Profile configuration summary");
        summaryTitle.setTextSize(14f);
        summaryTitle.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        summaryTitle.setTextColor(UiPalette.textPrimary(this));
        summaryPanel.addView(summaryTitle);

        TextView summarySubtitle = new TextView(this);
        summarySubtitle.setText(fa
                ? "نمای کلی مقادیر ذخیره‌شده و فیلدهای قابل تنظیم؛ نه تأیید اعمال Runtime."
                : "Overview of saved values and configurable fields; not Runtime verification.");
        summarySubtitle.setTextSize(11f);
        summarySubtitle.setTextColor(UiPalette.textSecondary(this));
        summarySubtitle.setPadding(0, dp(4), 0, 0);
        summarySubtitle.setLineSpacing(dp(2), 1f);
        summaryPanel.addView(summarySubtitle);

        LinearLayout metrics = new LinearLayout(this);
        android.content.res.Configuration configuration = getResources().getConfiguration();
        boolean stackMetrics = configuration.screenWidthDp <= 360 || configuration.fontScale >= 1.25f;
        metrics.setOrientation(stackMetrics ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        metrics.setGravity(android.view.Gravity.CENTER_VERTICAL);
        metrics.setPadding(0, dp(10), 0, 0);

        View savedMetric = metricCard(saved, fa ? "ذخیره‌شده" : "Saved",
                UiPalette.success(this), UiPalette.successSurface(this),
                fa ? "تعداد فیلدهایی که مقدار یا وضعیت ذخیره‌شده در سند فعلی دارند؛ ذخیره‌شدن به معنی اعمال یا تأیید نیست."
                        : "Fields with a persisted value or state in the current document; saved does not mean applied or verified.");
        View configurableMetric = metricCard(configurable, fa ? "قابل تنظیم" : "Configurable",
                UiPalette.accent(this), UiPalette.accentSurface(this),
                fa ? "فیلدهای قابل ویرایش در فهرست؛ فیلدهای هویتی مکان مستثنا هستند."
                        : "Editable registry fields; location identity fields are excluded.");
        View reviewMetric = metricCard(review, fa ? "نیازمند بررسی" : "Review",
                UiPalette.warning(this), UiPalette.accentSurface(this),
                fa ? "فیلدهای دارای وضعیت NOT_TESTED، UNSUPPORTED یا FAILED؛ این عدد تأیید Runtime نیست."
                        : "Fields with NOT_TESTED, UNSUPPORTED or FAILED status; this is not a Runtime verification count.");

        if (stackMetrics) {
            LinearLayout.LayoutParams savedParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            savedParams.bottomMargin = dp(6);
            metrics.addView(savedMetric, savedParams);
            LinearLayout.LayoutParams configurableParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            configurableParams.bottomMargin = dp(6);
            metrics.addView(configurableMetric, configurableParams);
            metrics.addView(reviewMetric, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        } else {
            LinearLayout.LayoutParams first = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            first.setMargins(0, 0, dp(4), 0);
            LinearLayout.LayoutParams second = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            second.setMargins(dp(2), 0, dp(2), 0);
            LinearLayout.LayoutParams third = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            third.setMargins(dp(4), 0, 0, 0);
            metrics.addView(savedMetric, first);
            metrics.addView(configurableMetric, second);
            metrics.addView(reviewMetric, third);
        }
        summaryPanel.addView(metrics);
        LinearLayout.LayoutParams summaryParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        summaryParams.topMargin = dp(14);
        root.addView(summaryPanel, summaryParams);
    }

    private View metricCard(int count, String label, int foreground, int background,
                            String accessibilityDescription) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(android.view.Gravity.CENTER);
        card.setPadding(dp(8), dp(12), dp(8), dp(12));
        card.setMinimumHeight(dp(76));
        card.setFocusable(true);
        card.setContentDescription(accessibilityDescription);
        android.graphics.drawable.GradientDrawable surface = new android.graphics.drawable.GradientDrawable();
        surface.setColor(background);
        surface.setCornerRadius(dp(14));
        surface.setStroke(dp(1), UiPalette.border(this));
        card.setBackground(surface);
        TextView number = new TextView(this);
        number.setText(String.valueOf(count));
        number.setTextSize(19f);
        number.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        number.setTextColor(foreground);
        number.setGravity(android.view.Gravity.CENTER);
        card.addView(number);
        TextView caption = new TextView(this);
        caption.setText(label);
        caption.setTextSize(11f);
        caption.setTextColor(UiPalette.textPrimary(this));
        caption.setGravity(android.view.Gravity.CENTER);
        card.addView(caption);
        return card;
    }

    private View buildFieldStatusChip(ProfileFieldRegistry.Field field,
                                       ProfileFieldRegistry.ApplyStatus status) {
        TextView chip = new TextView(this);
        String statusText = displayStatus(status);
        chip.setText(statusText);
        chip.setTextSize(11f);
        chip.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        chip.setTextColor(UiPalette.textPrimary(this));
        chip.setPadding(dp(10), dp(6), dp(10), dp(6));
        chip.setLineSpacing(dp(1), 1f);
        chip.setBackground(editorSurface(UiPalette.accentSurface(this)));
        chip.setContentDescription(fa
                ? "وضعیت اعمال فیلد " + displayFieldLabel(field) + ": " + statusText
                : "Apply status for " + displayFieldLabel(field) + ": " + statusText);
        chip.setFocusable(true);
        chip.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return chip;
    }

    private View buildFieldCard(ProfileFieldRegistry.Field field,
                                ProfileDocumentResolver.FieldResult effective,
                                ProfileFieldRegistry.ApplyStatus displayStatus) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(14), dp(14), dp(14), dp(14));
        card.setBackground(editorSurface(UiPalette.surface(this)));
        LinearLayout.LayoutParams cardParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cardParams.bottomMargin = dp(10);
        card.setLayoutParams(cardParams);

        ProfileDocument current = cloneMode ? cloneDocument : globalDocument;
        Object storedValue = current == null ? null : current.get(field.key);
        ProfileDocument.FieldState state = current == null ? null : current.state(field.key);

        LinearLayout headingRow = new LinearLayout(this);
        headingRow.setOrientation(LinearLayout.HORIZONTAL);
        headingRow.setGravity(android.view.Gravity.CENTER_VERTICAL);
        android.widget.ImageView categoryMark = new android.widget.ImageView(this);
        categoryMark.setImageResource(categoryIconResource(field.category));
        categoryMark.setColorFilter(UiPalette.accent(this));
        categoryMark.setPadding(dp(7), dp(7), dp(7), dp(7));
        categoryMark.setBackground(editorSurface(UiPalette.accentSurface(this)));
        categoryMark.setContentDescription(displayCategory(field.category));
        headingRow.addView(categoryMark, new LinearLayout.LayoutParams(dp(36), dp(36)));
        TextView heading = new TextView(this);
        heading.setText(displayFieldLabel(field));
        heading.setTextSize(14.5f);
        heading.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        heading.setTextColor(UiPalette.textPrimary(this));
        heading.setPaddingRelative(dp(10), 0, dp(4), 0);
        headingRow.addView(heading, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        Button help = new Button(this);
        help.setText("?");
        help.setAllCaps(false);
        help.setTextSize(14f);
        help.setMinWidth(dp(48));
        help.setMinHeight(dp(48));
        help.setTextColor(UiPalette.accent(this));
        help.setBackground(editorSurface(UiPalette.accentSurface(this)));
        help.setContentDescription(fa ? "راهنمای فیلد " + displayFieldLabel(field)
                : "Help for " + displayFieldLabel(field));
        help.setOnClickListener(v -> showFieldHelp(field, effective, displayStatus));
        headingRow.addView(help, new LinearLayout.LayoutParams(dp(48), dp(48)));
        headingRow.setContentDescription(fa
                ? "فیلد " + displayFieldLabel(field) + "، دسته " + displayCategory(field.category)
                : "Field " + displayFieldLabel(field) + ", category " + displayCategory(field.category));
        card.addView(headingRow);

        TextView effectiveText = new TextView(this);
        effectiveText.setText((fa ? "مقدار حل‌شده: " : "Resolved: ")
                + valueTextForField(field.key, effective.value));
        effectiveText.setTextSize(12.5f);
        effectiveText.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        effectiveText.setTextColor(UiPalette.textPrimary(this));
        styleProfileValuePanel(effectiveText, true);
        card.addView(effectiveText);

        TextView sourceText = new TextView(this);
        sourceText.setText((fa ? "منبع مقدار: " : "Value source: ")
                + displaySource(effective.source));
        sourceText.setTextSize(11.5f);
        sourceText.setTextColor(UiPalette.textSecondary(this));
        sourceText.setPadding(0, 0, 0, dp(8));
        styleProfileMetadataText(sourceText);
        card.addView(sourceText);

        TextView configuredLayer = new TextView(this);
        configuredLayer.setText(configuredLayerSummary(field, current, storedValue, state));
        configuredLayer.setTextSize(11.5f);
        configuredLayer.setTextColor(UiPalette.textSecondary(this));
        styleProfileValuePanel(configuredLayer, false);
        card.addView(configuredLayer);

        TextView capability = new TextView(this);
        capability.setText(displayCapability(field.capability));
        capability.setTextSize(11.5f);
        capability.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        capability.setTextColor(UiPalette.textPrimary(this));
        capability.setPadding(0, dp(4), 0, dp(6));
        styleProfileMetadataText(capability);
        card.addView(capability);
        if (field.capability != ProfileFieldRegistry.Capability.PROCESS_SCOPED) {
            card.addView(buildFieldStatusChip(field, displayStatus));
        }

        if (cloneMode && field.capability == ProfileFieldRegistry.Capability.PROCESS_SCOPED) {
            TextView observedResult = new TextView(this);
            String observedMessage = observedRuntimeResultSummary(field.key);
            styleRuntimeStatusCard(observedResult, observedMessage, 56,
                    fa ? "نتیجه بازخوانی Runtime برای همین Clone و همین فیلد: "
                            : "Runtime readback for this Clone and this field: ");
            observedResult.setTextSize(11.5f);
            card.addView(observedResult);
        }

        if (state != null) {
            TextView stateText = new TextView(this);
            stateText.setText((fa ? "وضعیت ذخیره‌سازی: " : "Stored state: ") + displayFieldState(state));
            stateText.setTextSize(11f);
            stateText.setTextColor(UiPalette.textSecondary(this));
            styleProfileMetadataText(stateText);
        card.addView(stateText);
        }

        // The editor previews the effective value when this level has no explicit
        // value. This is display-only until the user deliberately saves an override.
        Object editorValue = storedValue != null ? storedValue : effective.value;
        if (cloneMode && storedValue == null) {
            TextView inheritanceHint = new TextView(this);
            inheritanceHint.setText(fa
                    ? "مقدار زیر از پروفایل مؤثر فعلی نمایش داده شده است؛ فقط با زدن «ذخیره Override» برای همین کلون ذخیره می‌شود."
                    : "The value below previews the current effective profile. It becomes a Clone-only override only when you select Save Override.");
            inheritanceHint.setTextSize(11f);
            inheritanceHint.setTextColor(UiPalette.textSecondary(this));
            inheritanceHint.setPadding(0, dp(2), 0, dp(6));
            styleProfileMetadataText(inheritanceHint);
        card.addView(inheritanceHint);
        }

        if (!field.editable || isLocationIdentityField(field.key)) {
            TextView readOnly = new TextView(this);
            readOnly.setText(isLocationIdentityField(field.key)
                    ? (fa ? "برای حفظ هماهنگی موقعیت، این فیلد از انتخاب‌گر شهر مدیریت می‌شود."
                            : "Managed by the curated city selector to keep the location tuple coherent.")
                    : (fa ? "فقط خواندنی — این فیلد قابل تنظیم نیست."
                            : "Read-only — this field cannot be configured."));
            readOnly.setTextSize(12f);
            readOnly.setTextColor(UiPalette.textPrimary(this));
            readOnly.setPadding(dp(10), dp(8), dp(10), dp(8));
            readOnly.setLineSpacing(dp(2), 1f);
            readOnly.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));
            readOnly.setContentDescription(fa
                    ? "توضیح فیلد فقط‌خواندنی " + displayFieldLabel(field) + ": " + readOnly.getText()
                    : "Read-only field note for " + displayFieldLabel(field) + ": " + readOnly.getText());
            readOnly.setLayoutParams(new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            card.addView(readOnly);
            return card;
        }

        View input;
        if (field.type == ProfileFieldRegistry.ValueType.BOOLEAN) {
            CheckBox check = new CheckBox(this);
            check.setText(fa ? "فعال / true" : "Enabled / true");
            check.setChecked(Boolean.TRUE.equals(editorValue));
            check.setContentDescription(fa
                    ? "وضعیت روشن یا خاموش فیلد " + displayFieldLabel(field)
                    : "Enable or disable the " + displayFieldLabel(field) + " field");
            styleProfileCheckBox(check);
            input = check;
        } else {
            EditText edit = new EditText(this);
            edit.setSingleLine(true);
            edit.setHint(displayValidation(field));
            if (field.type == ProfileFieldRegistry.ValueType.INTEGER) {
                edit.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_SIGNED);
            } else if (field.type == ProfileFieldRegistry.ValueType.DECIMAL) {
                edit.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL
                        | InputType.TYPE_NUMBER_FLAG_SIGNED);
            } else {
                edit.setInputType(InputType.TYPE_CLASS_TEXT);
            }
            edit.setText(editorValue == null ? "" : String.valueOf(editorValue));
            edit.setContentDescription(fa
                    ? "ورودی فیلد " + displayFieldLabel(field) + "؛ راهنمای مقدار: " + displayValidation(field)
                    : "Input for " + displayFieldLabel(field) + "; value guidance: " + displayValidation(field));
            edit.addTextChangedListener(new android.text.TextWatcher() {
                @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
                @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                    if (edit.getError() != null) edit.setError(null);
                }
                @Override public void afterTextChanged(android.text.Editable editable) { }
            });
            styleProfileInput(edit);
            input = edit;
        }
        TextView editorValueLabel = new TextView(this);
        editorValueLabel.setText(fa
                ? "مقدار قابل ویرایش — تغییرات تا انتخاب «ذخیره Override» ذخیره نمی‌شوند."
                : "Editable value — changes are not saved until you select Save Override.");
        editorValueLabel.setTextSize(11.5f);
        editorValueLabel.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        editorValueLabel.setTextColor(UiPalette.textPrimary(this));
        editorValueLabel.setPadding(dp(10), dp(8), dp(10), dp(8));
        editorValueLabel.setLineSpacing(dp(2), 1f);
        editorValueLabel.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));
        editorValueLabel.setContentDescription(fa
                ? "مقدار قابل ویرایش فیلد " + displayFieldLabel(field)
                        + "؛ تا انتخاب ذخیره Override هیچ تغییری ذخیره نمی‌شود."
                : "Editable value for " + displayFieldLabel(field)
                        + "; changes remain unsaved until Save Override is selected.");
        LinearLayout.LayoutParams editorLabelParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        editorLabelParams.topMargin = dp(8);
        card.addView(editorValueLabel, editorLabelParams);

        LinearLayout.LayoutParams inputParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        inputParams.topMargin = dp(6);
        inputParams.bottomMargin = dp(8);
        card.addView(input, inputParams);

        android.content.res.Configuration configuration = getResources().getConfiguration();
        boolean stackFieldActions = configuration.screenWidthDp <= 360
                || configuration.fontScale >= 1.25f;
        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(stackFieldActions
                ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        Button save = new Button(this);
        save.setAllCaps(false);
        save.setText(fa ? "ذخیره Override" : "Save Override");
        save.setContentDescription(fa
                ? "ذخیره مقدار به‌صورت Override برای فیلد " + displayFieldLabel(field)
                : "Save an override for the " + displayFieldLabel(field) + " field");
        styleProfileAction(save, ProfileActionStyle.PRIMARY);
        save.setOnClickListener(v -> saveField(field, input, card));
        if (stackFieldActions) {
            actions.addView(save, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        } else {
            LinearLayout.LayoutParams saveParams = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            saveParams.setMargins(dp(2), 0, dp(2), 0);
            actions.addView(save, saveParams);
        }

        Button reset = new Button(this);
        reset.setAllCaps(false);
        reset.setText(cloneMode
                ? (fa ? "استفاده از Global" : "Use Global")
                : (fa ? "پیش‌فرض امن" : "Safe Default"));
        reset.setContentDescription(cloneMode
                ? (fa ? "حذف Override و پیروی از تنظیم Global برای فیلد " + displayFieldLabel(field)
                        : "Remove the Clone override and use the Global setting for "
                                + displayFieldLabel(field))
                : (fa ? "بازنشانی فیلد " + displayFieldLabel(field) + " به Safe Default"
                        : "Reset the " + displayFieldLabel(field) + " field to its Safe Default"));
        styleProfileAction(reset, ProfileActionStyle.SECONDARY);
        reset.setOnClickListener(v -> resetField(field, card));
        if (stackFieldActions) {
            LinearLayout.LayoutParams resetParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            resetParams.topMargin = dp(6);
            actions.addView(reset, resetParams);
        } else {
            LinearLayout.LayoutParams resetRowParams = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            resetRowParams.setMargins(dp(2), 0, dp(2), 0);
            actions.addView(reset, resetRowParams);
        }
        LinearLayout.LayoutParams actionsParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        actionsParams.topMargin = dp(8);
        card.addView(actions, actionsParams);

        if (cloneMode && field.safeDefault != null) {
            Button safeDefault = new Button(this);
            safeDefault.setAllCaps(false);
            safeDefault.setText(fa ? "انتخاب Safe Default برای همین کلون" :
                    "Use Safe Default for this Clone");
            safeDefault.setContentDescription(fa
                    ? "تنظیم Safe Default اختصاصی همین کلون برای فیلد " + displayFieldLabel(field)
                    : "Set the Clone-only Safe Default for the " + displayFieldLabel(field) + " field");
            styleProfileAction(safeDefault, ProfileActionStyle.TERTIARY);
            safeDefault.setOnClickListener(v -> setCloneSafeDefault(field, card));
            LinearLayout.LayoutParams safeDefaultParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            safeDefaultParams.topMargin = dp(6);
            card.addView(safeDefault, safeDefaultParams);
        }
        return card;
    }

    private String configuredLayerSummary(ProfileFieldRegistry.Field field,
                                           ProfileDocument current,
                                           Object storedValue,
                                           ProfileDocument.FieldState state) {
        if (current != null && current.isInvalid(field.key)) {
            if (cloneMode) {
                return fa
                        ? "تنظیم اختصاصی نامعتبر است و نادیده گرفته می‌شود؛ مقدار مؤثر از Global یا Safe Default می‌آید."
                        : "Invalid Clone value is ignored; the effective value falls through to Global or Safe Default.";
            }
            return fa
                    ? "مقدار سراسری نامعتبر است و نادیده گرفته می‌شود؛ مقدار مؤثر از Safe Default می‌آید."
                    : "Invalid Global value is ignored; the effective value falls through to Safe Default.";
        }
        if (cloneMode) {
            if (state == ProfileDocument.FieldState.SAFE_DEFAULT) {
                return fa ? "تنظیم همین کلون: Safe Default صریح" : "This Clone setting: Explicit Safe Default";
            }
            if (state == ProfileDocument.FieldState.INHERIT_GLOBAL || storedValue == null) {
                return fa
                        ? "تنظیم همین کلون: بدون Override؛ پیروی از Global یا Safe Default"
                        : "This Clone setting: No override; inherits Global or Safe Default";
            }
            return (fa ? "تنظیم همین کلون: Override اختصاصی · " : "This Clone setting: Clone override · ")
                    + valueTextForField(field.key, storedValue);
        }
        if (state == ProfileDocument.FieldState.SAFE_DEFAULT) {
            return fa ? "تنظیم سراسری: Safe Default صریح" : "Configured Global setting: Explicit Safe Default";
        }
        if (storedValue == null) {
            return fa ? "تنظیم سراسری: تعریف‌نشده؛ Safe Default استفاده می‌شود."
                    : "Configured Global setting: Not configured; Safe Default is used.";
        }
        return (fa ? "تنظیم سراسری: " : "Configured Global setting: ")
                + valueTextForField(field.key, storedValue);
    }

    private View buildLocationProfileSectionIntro() {
        LinearLayout section = new LinearLayout(this);
        section.setOrientation(LinearLayout.VERTICAL);
        section.setPadding(dp(14), dp(12), dp(14), dp(12));
        section.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));
        TextView title = new TextView(this);
        title.setText(fa ? "پروفایل موقعیت مکانی" : "Location Profile");
        title.setTextSize(14f);
        title.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        title.setTextColor(UiPalette.textPrimary(this));
        title.setContentDescription(fa ? "بخش پروفایل موقعیت مکانی" : "Location profile section");
        section.addView(title, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        TextView note = new TextView(this);
        note.setText(fa
                ? "انتخاب شهر، کشور، منطقه و مختصات را به‌صورت یک مجموعه هماهنگ به‌روزرسانی می‌کند. بازنشانی نیز کل مجموعه موقعیت را تغییر می‌دهد."
                : "Choosing a city updates country, region and coordinates as one coherent profile. Reset also operates on the complete location tuple.");
        note.setTextSize(12f);
        note.setTextColor(UiPalette.textSecondary(this));
        note.setLineSpacing(dp(2), 1f);
        note.setPadding(0, dp(6), 0, 0);
        note.setContentDescription(fa
                ? "راهنمای یکپارچگی مجموعه موقعیت مکانی" : "Location tuple integrity guidance");
        section.addView(note, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(12);
        params.bottomMargin = dp(8);
        section.setLayoutParams(params);
        return section;
    }

    private View buildLocationEffectiveSummary(
            Map<String, ProfileDocumentResolver.FieldResult> resolved) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(14), dp(12), dp(14), dp(12));
        card.setBackground(editorSurface(UiPalette.surfaceSecondary(this)));
        TextView heading = new TextView(this);
        heading.setText(fa ? "خلاصه موقعیت مؤثر" : "Effective Location Summary");
        heading.setTextSize(14f);
        heading.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        heading.setTextColor(UiPalette.textPrimary(this));
        heading.setContentDescription(fa
                ? "خلاصه مقادیر مؤثر پروفایل موقعیت مکانی"
                : "Summary of effective location profile values");
        card.addView(heading, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView explanation = new TextView(this);
        explanation.setText(fa
                ? "این مقادیر پیش‌نمایش پروفایل مؤثر هستند و به‌تنهایی اعمال‌شدن یا تأیید Runtime را ثابت نمی‌کنند."
                : "These values preview the effective profile; they do not prove Runtime application or verification.");
        explanation.setTextSize(11.5f);
        explanation.setTextColor(UiPalette.textSecondary(this));
        explanation.setLineSpacing(dp(2), 1f);
        explanation.setPadding(0, dp(5), 0, dp(8));
        explanation.setContentDescription(fa
                ? "مقادیر پروفایل با وضعیت اعمال و تأیید Runtime متفاوت هستند."
                : "Profile values are distinct from Runtime application and verification.");
        card.addView(explanation, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        addLocationSummaryRow(card, "locationEnabled", fa ? "وضعیت موقعیت" : "Location enabled",
                resolved.get("locationEnabled"), false, true);
        addLocationSummaryRow(card, "countryCode", fa ? "کشور" : "Country",
                resolved.get("countryCode"), false, false);
        addLocationSummaryRow(card, "regionCode", fa ? "منطقه" : "Region",
                resolved.get("regionCode"), false, false);
        addLocationSummaryRow(card, "cityName", fa ? "شهر" : "City",
                resolved.get("cityName"), false, false);
        addLocationSummaryRow(card, "locationResolution", fa ? "روش تعیین موقعیت" : "Location resolution",
                resolved.get("locationResolution"), false, false);
        addLocationSummaryRow(card, "latitude", fa ? "عرض جغرافیایی" : "Latitude",
                resolved.get("latitude"), true, false);
        addLocationSummaryRow(card, "longitude", fa ? "طول جغرافیایی" : "Longitude",
                resolved.get("longitude"), true, false);

        TextView metadataNote = new TextView(this);
        metadataNote.setText(fa
                ? "کشور، منطقه و شهر فقط فرادادهٔ پروفایل هستند؛ این اطلاعات موقعیت GPS، IP، سیم‌کارت یا حساب کاربری را نشان نمی‌دهند."
                : "Country, region and city are profile metadata only; they do not represent GPS, IP, SIM or account geolocation.");
        metadataNote.setTextSize(11f);
        metadataNote.setTextColor(UiPalette.textSecondary(this));
        metadataNote.setLineSpacing(dp(2), 1f);
        metadataNote.setPadding(0, dp(8), 0, 0);
        metadataNote.setContentDescription(fa
                ? "توضیح: اطلاعات شهر و کشور، مکان‌یابی واقعی دستگاه نیست."
                : "Metadata disclaimer: city and country are not device geolocation.");
        card.addView(metadataNote, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(12);
        params.bottomMargin = dp(8);
        card.setLayoutParams(params);
        return card;
    }

    private void addLocationSummaryRow(LinearLayout card, String key, String label,
                                       ProfileDocumentResolver.FieldResult result,
                                       boolean coordinate, boolean enabled) {
        TextView row = new TextView(this);
        String value;
        String source = result == null ? "UNSET" : result.source.name();
        if (result == null || result.value == null) {
            value = fa ? "نامشخص" : "Unavailable";
        } else if (enabled) {
            value = Boolean.TRUE.equals(result.value)
                    ? (fa ? "فعال" : "Enabled")
                    : (fa ? "غیرفعال" : "Disabled");
        } else if (coordinate && result.value instanceof Number) {
            Locale locale = fa ? new Locale("fa", "IR") : Locale.US;
            NumberFormat format = NumberFormat.getNumberInstance(locale);
            format.setGroupingUsed(false);
            format.setMaximumFractionDigits(6);
            value = format.format(((Number) result.value).doubleValue());
        } else {
            value = String.valueOf(result.value);
        }
        String sourceLabel;
        if ("CLONE".equals(source)) sourceLabel = fa ? "منبع: کلون" : "Source: Clone";
        else if ("GLOBAL".equals(source)) sourceLabel = fa ? "منبع: سراسری" : "Source: Global";
        else if ("SAFE_DEFAULT".equals(source)) sourceLabel = fa ? "منبع: پیش‌فرض امن" : "Source: Safe Default";
        else sourceLabel = fa ? "منبع: تنظیم‌نشده" : "Source: Unset";
        row.setText(label + ": " + value + "  ·  " + sourceLabel);
        row.setTextSize(12f);
        row.setTextColor(UiPalette.textPrimary(this));
        row.setPadding(0, dp(5), 0, dp(5));
        row.setLineSpacing(dp(1), 1f);
        row.setContentDescription((fa ? "مقدار مؤثر " : "Effective value for ")
                + label + ": " + value + ". " + sourceLabel);
        card.addView(row, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
    }

    private Button locationPresetButton() {
        Button button = new Button(this);
        button.setAllCaps(false);
        button.setText(fa ? "انتخاب شهر و همگام‌سازی پروفایل موقعیت" :
                "Choose City & Sync Location Profile");
        button.setContentDescription(fa
                ? "انتخاب شهر از فهرست معتبر و ذخیره مجموعه کامل موقعیت"
                : "Choose a curated city and save the complete location profile");
        button.setMinHeight(dp(48));
        styleProfileAction(button, ProfileActionStyle.PRIMARY);
        button.setOnClickListener(v -> {
            List<LocationProfileCatalog.CityProfile> cities = LocationProfileCatalog.all();
            String[] labels = new String[cities.size()];
            for (int i = 0; i < cities.size(); i++) labels[i] = cities.get(i).displayName;
            android.widget.ArrayAdapter<String> adapter =
                    new android.widget.ArrayAdapter<String>(this, android.R.layout.simple_list_item_1, labels) {
                @Override public View getView(int position, View convertView,
                                               android.view.ViewGroup parent) {
                    TextView row = (TextView) super.getView(position, convertView, parent);
                    row.setTextSize(14f);
                    row.setTextColor(UiPalette.textPrimary(ProfileDocumentEditorActivity.this));
                    row.setPadding(dp(14), dp(10), dp(14), dp(10));
                    row.setMinHeight(dp(48));
                    row.setBackground(editorSurface(UiPalette.surfaceSecondary(ProfileDocumentEditorActivity.this)));
                    row.setContentDescription(labels[position]);
                    return row;
                }
            };
            AlertDialog dialog = new AlertDialog.Builder(this)
                    .setTitle(fa ? "انتخاب شهر معتبر" : "Choose a Curated City")
                    .setMessage(fa
                            ? "یک شهر را انتخاب کنید؛ اطلاعات کشور، منطقه و مختصات با هم ذخیره می‌شوند."
                            : "Choose a city. Country, region and coordinates are saved together.")
                    .setAdapter(adapter, (whichDialog, which) -> {
                        if (which >= 0 && which < cities.size()) {
                            saveLocationFields(cities.get(which).fields(), button);
                        }
                    }).create();
            dialog.show();
            android.widget.ListView cityList = dialog.getListView();
            cityList.setDivider(new android.graphics.drawable.ColorDrawable(UiPalette.border(this)));
            cityList.setDividerHeight(dp(1));
            cityList.setPadding(dp(6), dp(4), dp(6), dp(4));
            cityList.setBackground(editorSurface(UiPalette.surface(this)));
            cityList.setContentDescription(fa ? "فهرست شهرهای معتبر" : "Curated city list");
        });
        return button;
    }

    private Button locationResetButton() {
        Button button = new Button(this);
        button.setAllCaps(false);
        button.setText(cloneMode
                ? (fa ? "بازنشانی کامل موقعیت به پروفایل سراسری" : "Reset Complete Location to Global")
                : (fa ? "بازنشانی کامل موقعیت به پیش‌فرض امن" : "Reset Complete Location to Safe Defaults"));
        button.setContentDescription(cloneMode
                ? (fa ? "حذف همه تنظیمات اختصاصی موقعیت و پیروی از پروفایل سراسری"
                        : "Clear all Clone location overrides and inherit the Global profile")
                : (fa ? "بازنشانی مجموعه کامل موقعیت سراسری به پیش‌فرض امن"
                        : "Reset the complete Global location profile to safe defaults"));
        button.setMinHeight(dp(48));
        styleProfileAction(button, ProfileActionStyle.SECONDARY);
        button.setOnClickListener(v -> performMutation(button, callback -> {
            if (cloneMode) repository.clearCloneLocationOverrides(packageName, userId, callback);
            else repository.resetGlobalLocationProfileToSafeDefaults(callback);
        }, true));
        return button;
    }

    private void saveLocationFields(Map<String, ?> fields, View actionView) {
        performMutation(actionView, callback -> {
            if (cloneMode) repository.saveCloneProfileFields(packageName, userId, fields, callback);
            else repository.saveGlobalProfileFields(fields, callback);
        }, true);
    }

    private boolean isLocationIdentityField(String key) {
        return "countryCode".equals(key) || "regionCode".equals(key)
                || "cityName".equals(key) || "locationResolution".equals(key);
    }

    private void saveField(ProfileFieldRegistry.Field field, View input, View card) {
        Object value;
        try {
            if (field.type == ProfileFieldRegistry.ValueType.BOOLEAN) {
                value = ((CheckBox) input).isChecked();
            } else {
                String raw = ((EditText) input).getText().toString().trim();
                if (raw.isEmpty()) throw new IllegalArgumentException("A value is required");
                switch (field.type) {
                    case INTEGER: value = Long.valueOf(raw); break;
                    case DECIMAL: value = Double.valueOf(raw); break;
                    case STRING:
                    default: value = raw; break;
                }
            }
        } catch (RuntimeException invalid) {
            String message = fa ? "مقدار واردشده معتبر نیست." : "The entered value is invalid.";
            if (input instanceof EditText) ((EditText) input).setError(message);
            toast(message);
            return;
        }
        if (!ProfileFieldRegistry.isValidValue(field, value)) {
            String message = (fa ? "اعتبارسنجی ناموفق: " : "Validation failed: ")
                    + displayValidation(field);
            if (input instanceof EditText) ((EditText) input).setError(message);
            toast(message);
            return;
        }
        if (isLocationIdentityField(field.key)) {
            toast(fa ? "برای جلوگیری از ناسازگاری، کشور و شهر را از انتخاب‌گر شهر تغییر دهید."
                    : "Use the curated city selector to keep country and city metadata coherent.");
            return;
        }
        if ("latitude".equals(field.key) || "longitude".equals(field.key)) {
            Map<String, ProfileDocumentResolver.FieldResult> effective =
                    ProfileDocumentResolver.resolveAll(cloneDocument, globalDocument);
            Object currentLatitude = effective.get("latitude").value;
            Object currentLongitude = effective.get("longitude").value;
            if (!(currentLatitude instanceof Number) || !(currentLongitude instanceof Number)) {
                toast(fa ? "برای تغییر مختصات، ابتدا هر دو مختصات معتبر را تنظیم کنید."
                        : "Both effective coordinates are required before editing either coordinate.");
                return;
            }
            double latitude = "latitude".equals(field.key)
                    ? ((Number) value).doubleValue() : ((Number) currentLatitude).doubleValue();
            double longitude = "longitude".equals(field.key)
                    ? ((Number) value).doubleValue() : ((Number) currentLongitude).doubleValue();
            saveLocationFields(LocationProfileCatalog.resolveCoordinates(latitude, longitude), card);
            return;
        }
        if ("locationEnabled".equals(field.key) && Boolean.TRUE.equals(value)) {
            Map<String, ProfileDocumentResolver.FieldResult> effective =
                    ProfileDocumentResolver.resolveAll(cloneDocument, globalDocument);
            Object latitude = effective.get("latitude").value;
            Object longitude = effective.get("longitude").value;
            if (!(latitude instanceof Number) || !(longitude instanceof Number)) {
                toast(fa ? "برای فعال‌سازی موقعیت، مختصات کامل لازم است."
                        : "A complete effective coordinate pair is required to enable location.");
                return;
            }
            saveLocationFields(LocationProfileCatalog.resolveCoordinates(
                    ((Number) latitude).doubleValue(), ((Number) longitude).doubleValue()), card);
            return;
        }
        if ("locationEnabled".equals(field.key) && Boolean.FALSE.equals(value)) {
            Map<String, Object> disabled = new LinkedHashMap<String, Object>();
            disabled.put("locationEnabled", Boolean.FALSE);
            saveLocationFields(disabled, card);
            return;
        }
        performMutation(card, callback -> {
            if (cloneMode) repository.saveCloneProfileField(packageName, userId, field.key, value, callback);
            else repository.saveGlobalProfileField(field.key, value, callback);
        });
    }

    private void resetField(ProfileFieldRegistry.Field field, View card) {
        if (isLocationIdentityField(field.key) || isCoordinateCriticalField(field.key)) {
            toast(fa ? "فیلدهای موقعیت باید به‌صورت یک مجموعه بازنشانی شوند؛ از انتخاب‌گر شهر استفاده کنید."
                    : "Location fields must be reset as a complete tuple; use the location profile controls.");
            return;
        }
        performMutation(card, callback -> {
            if (cloneMode) repository.clearCloneProfileDocumentField(packageName, userId, field.key, callback);
            else repository.clearGlobalProfileDocumentField(field.key, callback);
        });
    }

    private void setCloneSafeDefault(ProfileFieldRegistry.Field field, View card) {
        if (isCoordinateCriticalField(field.key)) {
            toast(fa
                    ? "فیلدهای موقعیت به‌صورت یک مجموعه مدیریت می‌شوند؛ ابتدا پیش‌فرض امن را در تنظیمات سراسری تعیین کنید و سپس Clone را به Global بازنشانی کنید."
                    : "Location fields are managed as one tuple. Set the Global Safe Default first, then reset this Clone location to Global.");
            return;
        }
        performMutation(card, callback ->
                repository.setCloneProfileFieldSafeDefault(packageName, userId, field.key, callback));
    }

    private boolean isCoordinateCriticalField(String key) {
        return "locationEnabled".equals(key) || "latitude".equals(key) || "longitude".equals(key);
    }

    private void showMutationFailureFeedback(View card, String message) {
        if (!(card instanceof LinearLayout)) return;
        LinearLayout container = (LinearLayout) card;
        for (int i = 0; i < container.getChildCount(); i++) {
            View child = container.getChildAt(i);
            if ("veyra_profile_mutation_feedback".equals(child.getTag())) {
                if (child instanceof TextView) ((TextView) child).setText(message);
                return;
            }
        }
        TextView feedback = new TextView(this);
        feedback.setTag("veyra_profile_mutation_feedback");
        feedback.setText(message);
        feedback.setTextSize(12f);
        feedback.setTextColor(UiPalette.textPrimary(this));
        feedback.setPadding(dp(12), dp(10), dp(12), dp(10));
        feedback.setLineSpacing(dp(2), 1f);
        feedback.setBackground(editorSurface(UiPalette.accentSurface(this)));
        feedback.setContentDescription(fa
                ? "جزئیات خطای ذخیره تنظیمات: " + message
                : "Profile save error details: " + message);
        feedback.setFocusable(true);
        feedback.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout.LayoutParams params = (LinearLayout.LayoutParams) feedback.getLayoutParams();
        params.topMargin = dp(10);
        container.addView(feedback, params);
    }

    private void performMutation(View card, Mutation mutation) {
        performMutation(card, mutation, false);
    }

    private void performMutation(View card, Mutation mutation, boolean reconcileGlobalLocationHooks) {
        setCardEnabled(card, false);
        mutation.run(result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess() || !Boolean.TRUE.equals(result.getValue())) {
                setCardEnabled(card, true);
                String detail = result.getMessage() == null ? "" : result.getMessage();
                boolean typedCommitSucceeded = detail.contains("was saved, but")
                        || detail.contains("now inherits Global, but")
                        || detail.contains("now uses Safe Isolated Defaults, but");
                if (typedCommitSucceeded) {
                    toast((fa ? "تنظیمات پروفایل ذخیره شد، اما همگام‌سازی لایه قدیمی Runtime ناموفق بود: "
                            : "Typed profile was saved, but legacy Runtime synchronization failed: ") + detail);
                    showLoading();
                    loadDocuments();
                    return;
                }
                String failureMessage = (fa ? "ذخیره تغییر ناموفق بود: " : "Profile update failed: ") + detail;
                showMutationFailureFeedback(card, failureMessage);
                toast(failureMessage);
                return;
            }
            if (!cloneMode && reconcileGlobalLocationHooks) {
                AsyncLocationHookRepository.getInstance(getApplicationContext())
                        .syncAllCloneLocationHooks((summary, error) -> {
                            if (isFinishing() || isDestroyed()) return;
                            showGlobalLocationHookSyncResult(summary, error);
                            showLoading();
                            loadDocuments();
                        });
                return;
            }
            showLoading();
            loadDocuments();
        });
    }

    private void showGlobalLocationHookSyncResult(
            VirtualHookManager.SyncSummary summary, String error) {
        if (error != null || summary == null) {
            toast((fa ? "پروفایل موقعیت سراسری ذخیره شد، اما همگام‌سازی Hook کلون‌ها انجام نشد: "
                    : "Global location profile was saved, but Clone Hook synchronization could not run: ")
                    + (error == null ? "No hook summary" : error));
            return;
        }

        String counts = (fa ? "اعمال: " : "Applied: ") + summary.applied
                + (fa ? "، غیرفعال: " : ", disabled: ") + summary.disabled
                + (fa ? "، پشتیبانی‌نشده: " : ", unsupported: ") + summary.unsupported
                + (fa ? "، ناموفق: " : ", failed: ") + summary.failed;
        if (!summary.registryReadable) {
            toast((fa ? "پروفایل ذخیره شد، اما فهرست کلون‌ها خوانده نشد؛ نتیجه Hook تأیید نیست: "
                    : "Profile was saved, but the Clone registry was unreadable; Hook results are unverified: ")
                    + summary.detail + " (" + counts + ")");
        } else if (summary.unsupported > 0 || summary.failed > 0) {
            toast((fa ? "پروفایل ذخیره شد؛ همگام‌سازی Hookها ناقص است: "
                    : "Profile was saved; Clone Hook synchronization is partial: ") + counts);
        } else {
            toast((fa ? "پروفایل موقعیت سراسری ذخیره شد؛ نتیجه Hook کلون‌ها: "
                    : "Global location profile saved; Clone Hook results: ") + counts);
        }
    }

    private void setCardEnabled(View view, boolean enabled) {
        view.setEnabled(enabled);
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) setCardEnabled(group.getChildAt(i), enabled);
        }
    }

    private void failLoad(String message) {
        loadFailed = true;
        if (!isFinishing() && !isDestroyed()) {
            showLoading();
            toast(message);
        }
    }


    // Presentation-only translations. Stable field keys, enum values and persisted data stay unchanged.
    /** Returns the canonical English explanation or its reviewed Persian equivalent. */
    private String displayFieldNote(ProfileFieldRegistry.Field field) {
        if (field == null) return "";
        if (!fa) return field.note;
        switch (field.note) {
            case "Applied to virtual app process; runtime readback required.":
                return "این مقدار در فرایند برنامه مجازی اعمال می‌شود؛ تأیید آن به بازخوانی واقعی از همان فرایند نیاز دارد.";
            case "Package/user-scoped Engine location gate.":
                return "فعال‌سازی موقعیت از مسیر Engine و در محدوده دقیق بسته و کاربر مجازی انجام می‌شود.";
            case "Requires a valid explicit coordinate pair.":
                return "برای معتبر بودن، هر دو مختصات عرض و طول جغرافیایی باید صریحاً ثبت و اعتبارسنجی شوند.";
            case "Preference metadata only; not IP/SIM/account country.":
                return "فقط فراداده ترجیح کشور است؛ کشور IP، سیم‌کارت یا حساب کاربری را تعیین یا تغییر نمی‌دهد.";
            case "Preference metadata only.":
                return "صرفاً فراداده ترجیحی است و به‌تنهایی موجب تغییر APIهای سیستم یا محیط واقعی نمی‌شود.";
            case "Preference metadata only; not GPS or IP geolocation.":
                return "فقط فراداده ترجیح شهر است؛ موقعیت GPS یا مکان‌یابی مبتنی بر IP را تعیین یا تغییر نمی‌دهد.";
            case "CURATED_CITY or CUSTOM_UNRESOLVED; metadata only, never IP geolocation.":
                return "وضعیت باید CURATED_CITY یا CUSTOM_UNRESOLVED باشد؛ این فقط فراداده است و مکان‌یابی IP محسوب نمی‌شود.";
            case "Locale preference metadata only.":
                return "فقط فراداده ترجیح زبان و منطقه است؛ این توضیح به‌تنهایی اثبات‌کننده اعمال سیستمی آن نیست.";
            case "No verified package/user-scoped Engine adapter yet.":
                return "هنوز آداپتور تأییدشده Engine در محدوده بسته و کاربر مجازی برای این فیلد وجود ندارد.";
            case "No verified virtual display adapter yet.":
                return "هنوز آداپتور تأییدشده‌ای برای شبیه‌سازی یا اعمال نمایشگر مجازی وجود ندارد.";
            case "No verified per-Clone WebView adapter yet.":
                return "هنوز آداپتور تأییدشده WebView به‌صورت اختصاصی برای هر Clone وجود ندارد.";
            case "Requires verified Engine-owned per-Clone WebView/storage isolation.":
                return "نیازمند جداسازی WebView و فضای ذخیره‌سازی تحت مدیریت Engine و آزمون اختصاصی هر Clone است.";
            case "Requires enforced package/user-scoped permission hooks.":
                return "نیازمند Hookهای اجرایی و آزموده‌شده برای اعمال مجوزها در محدوده دقیق بسته و کاربر است.";
            case "Requires verified package/user-scoped sensor adapters.":
                return "نیازمند آداپتورهای حسگر تأییدشده در محدوده بسته و کاربر مجازی و آزمون عملی است.";
            case "VeyraVault-owned internal per-Clone ID; must be generated internally, never user-entered. Generation is not yet wired.":
                return "شناسه داخلی متعلق به VeyraVault و مختص هر Clone است؛ باید فقط داخل برنامه تولید شود و کاربر نباید آن را وارد کند. تولید آن هنوز به جریان اجرایی متصل نشده است.";
            case "Requires a compliant app-scoped identifier adapter.":
                return "نیازمند آداپتور شناسه‌گذاری سازگار با سیاست‌ها و محدود به همان برنامه است.";
            case "Requires a real per-Clone traffic-routing provider.":
                return "نیازمند ارائه‌دهنده واقعی مسیریابی ترافیک به‌صورت اختصاصی برای هر Clone است.";
            case "Requires a real network adapter and leak tests.":
                return "نیازمند آداپتور واقعی شبکه و آزمون‌های مستقل نشت اطلاعات است.";
            case "Observed egress result, never a manually asserted profile value.":
                return "نتیجه مشاهده‌شده خروجی شبکه است و هرگز نباید به‌صورت دستی به‌عنوان مقدار پروفایل ادعا شود.";
            case "Host OS/build identity is not an editable profile input.":
                return "هویت سیستم‌عامل و Build دستگاه میزبان ورودی قابل ویرایش پروفایل Clone نیست.";
            case "Native ABI must match the actual host process and packaged libraries.":
                return "ABI بومی باید با فرایند واقعی میزبان و کتابخانه‌های بسته‌بندی‌شده سازگار باشد؛ جعل آن مجاز نیست.";
            case "Restricted hardware identifier; never configurable.":
                return "شناسه سخت‌افزاری محدودشده است و نباید قابل تنظیم، جعل یا بازنویسی باشد.";
            case "Restricted SIM identifier; never configurable.":
                return "شناسه محدودشده سیم‌کارت است و نباید قابل تنظیم، جعل یا بازنویسی باشد.";
            case "OS/app-scoped identifier; no generic editable hardware override.":
                return "شناسه تحت کنترل سیستم‌عامل یا محدوده برنامه است؛ امکان Override عمومی سخت‌افزاری برای آن وجود ندارد.";
            case "OS-controlled identifier; never configurable.":
                return "این شناسه تحت کنترل سیستم‌عامل است و نباید به‌صورت دستی تنظیم یا جعل شود.";
            case "OS/network-controlled value; never configurable.":
                return "این مقدار تحت کنترل سیستم‌عامل یا شبکه است و نباید به‌صورت دستی تنظیم یا جعل شود.";
            case "SIM/account/provider-owned data, not a VeyraVault profile field.":
                return "این داده متعلق به سیم‌کارت، حساب یا ارائه‌دهنده سرویس است و فیلد قابل کنترل در پروفایل VeyraVault نیست.";
            case "Third-party service account identity is not controlled by this profile.":
                return "هویت حساب سرویس شخص ثالث تحت کنترل این پروفایل نیست و نباید با تنظیمات Clone تغییر داده شود.";
            case "Security verdict is platform/service-owned and must remain truthful.":
                return "نتیجه ارزیابی امنیتی متعلق به پلتفرم یا سرویس است و باید بدون جعل یا تغییر، صادقانه نمایش داده شود.";
            case "Calendar formatting preference only; no verified Android adapter.":
                return "فقط ترجیح قالب تقویم است؛ آداپتور اندرویدی تأییدشده برای اعمال آن هنوز وجود ندارد.";
            case "Number formatting preference only; no verified Android adapter.":
                return "فقط ترجیح قالب نمایش اعداد است؛ آداپتور اندرویدی تأییدشده برای اعمال آن هنوز وجود ندارد.";
            case "Authorized test-location metadata only; no verified altitude adapter.":
                return "فقط فراداده ارتفاع برای موقعیت آزمایشی مجاز است؛ آداپتور تأییدشده ارتفاع وجود ندارد.";
            case "Authorized test-location metadata only; no verified accuracy adapter.":
                return "فقط فراداده دقت موقعیت آزمایشی مجاز است؛ آداپتور تأییدشده‌ای برای اعمال دقت وجود ندارد.";
            case "Authorized test-location metadata only; no verified bearing adapter.":
                return "فقط فراداده جهت موقعیت آزمایشی مجاز است؛ آداپتور تأییدشده جهت حرکت وجود ندارد.";
            case "Authorized test-location metadata only; no verified speed adapter.":
                return "فقط فراداده سرعت موقعیت آزمایشی مجاز است؛ آداپتور تأییدشده سرعت وجود ندارد.";
            case "Authorized test-location metadata only; timestamp is not a live location readback.":
                return "فقط فراداده زمان موقعیت آزمایشی مجاز است؛ این زمان، بازخوانی زنده موقعیت مکانی محسوب نمی‌شود.";
            case "Effective permission state must be observed from the platform; not user-asserted.":
                return "وضعیت مؤثر مجوز باید از خود پلتفرم مشاهده شود و نباید صرفاً بر اساس ادعای کاربر ثبت شود.";
            case "Provider availability must be measured from the actual runtime.":
                return "در دسترس بودن ارائه‌دهنده باید از محیط اجرایی واقعی اندازه‌گیری شود.";
            case "Actual display metrics are observed compatibility data; no virtual display adapter.":
                return "ابعاد واقعی نمایشگر فقط داده مشاهده‌ای سازگاری است؛ آداپتور نمایشگر مجازی وجود ندارد.";
            case "Actual display density is observed compatibility data.":
                return "تراکم واقعی نمایشگر داده مشاهده‌ای برای بررسی سازگاری است و مقدار ساختگی محسوب نمی‌شود.";
            case "Actual hardware feature availability must not be fabricated.":
                return "وجود یا نبود قابلیت سخت‌افزاری باید واقعی مشاهده شود و نباید جعل یا شبیه‌سازی ادعایی شود.";
            case "Battery telemetry is measured, not a profile override.":
                return "اطلاعات باتری از دستگاه اندازه‌گیری می‌شود و مقدار قابل Override در پروفایل نیست.";
            case "Memory telemetry is measured, not a profile override.":
                return "اطلاعات حافظه از محیط واقعی اندازه‌گیری می‌شود و مقدار قابل Override در پروفایل نیست.";
            case "Storage telemetry is measured, not a profile override.":
                return "اطلاعات فضای ذخیره‌سازی از محیط واقعی اندازه‌گیری می‌شود و مقدار قابل Override در پروفایل نیست.";
            case "Sensor availability is observed; no synthetic safety-critical readings.":
                return "دسترسی‌پذیری حسگرها باید مشاهده شود؛ برای داده‌های حساس به ایمنی نباید قرائت مصنوعی ساخته شود.";
            case "IPv4 route status requires live route observation.":
                return "وضعیت مسیر IPv4 فقط با مشاهده زنده مسیر شبکه قابل تأیید است.";
            case "IPv6 route status requires live route observation.":
                return "وضعیت مسیر IPv6 فقط با مشاهده زنده مسیر شبکه قابل تأیید است.";
            case "Network transport/type is measured from the active route.":
                return "نوع انتقال شبکه باید از مسیر فعال و واقعی شبکه اندازه‌گیری شود.";
            case "VPN route status requires verified route observation.":
                return "وضعیت مسیر VPN فقط با مشاهده و تأیید واقعی مسیر شبکه قابل اعلام است.";
            case "Proxy state is observed from the actual network path.":
                return "وضعیت پراکسی از مسیر واقعی شبکه مشاهده می‌شود و نباید از روی تنظیمات مکانی حدس زده شود.";
            case "DNS leak result requires an external leak test.":
                return "نتیجه نشت DNS به آزمون مستقل و خارجی نشت نیاز دارد.";
            case "IPv4 leak result requires external egress verification.":
                return "نتیجه نشت IPv4 به بررسی خارجی و تأیید خروجی واقعی شبکه نیاز دارد.";
            case "IPv6 leak result requires external egress verification.":
                return "نتیجه نشت IPv6 به بررسی خارجی و تأیید خروجی واقعی شبکه نیاز دارد.";
            case "Latency is a measured observation, never a configured value.":
                return "تأخیر شبکه یک مقدار اندازه‌گیری‌شده است و هرگز نباید به‌عنوان مقدار تنظیمی وارد شود.";
            case "Ping is a measured observation, never a configured value.":
                return "زمان Ping یک مشاهده اندازه‌گیری‌شده است و مقدار قابل تنظیم در پروفایل نیست.";
            case "Throughput is a measured observation, never a configured value.":
                return "سرعت انتقال داده باید اندازه‌گیری شود و نباید به‌عنوان مقدار تنظیمی ادعا شود.";
            case "Google Play services-owned identifier; never fabricate or configure.":
                return "این شناسه متعلق به Google Play services است و نباید جعل یا به‌صورت دستی تنظیم شود.";
            case "Firebase service-owned installation identifier.":
                return "این شناسه نصب متعلق به سرویس Firebase است و کنترل آن در اختیار پروفایل Clone نیست.";
            case "Android app-scoped SSAID is OS-controlled; never fabricate or configure.":
                return "شناسه SSAID در محدوده برنامه و تحت کنترل اندروید است؛ نباید جعل یا دستی تنظیم شود.";
            case "Attestation result is platform/service-owned and must remain truthful.":
                return "نتیجه Attestation متعلق به پلتفرم یا سرویس است و باید دقیق و بدون دست‌کاری باقی بماند.";
            case "Carrier/SIM operator identity is service-owned and cannot be asserted as a profile override.":
                return "هویت اپراتور سیم‌کارت متعلق به سرویس مخابراتی است و نمی‌توان آن را به‌عنوان Override پروفایل ادعا کرد.";
            case "Purchase entitlement is store/service-owned and must remain truthful.":
                return "وضعیت حق خرید یا اشتراک متعلق به فروشگاه یا سرویس است و باید واقعی و بدون جعل نمایش داده شود.";
            case "Google Services Framework ID is platform/service-owned; never fabricate, configure or expose as a Clone override.":
                return "شناسه Google Services Framework متعلق به پلتفرم یا سرویس است؛ نباید جعل، تنظیم یا به‌عنوان Override کلون افشا شود.";
            case "Push token is provider-owned and sensitive; never fabricate or configure. Registration isolation requires provider-specific tests.":
                return "توکن Push داده‌ای حساس و متعلق به ارائه‌دهنده است؛ نباید جعل یا تنظیم شود. جداسازی ثبت‌نام آن به آزمون اختصاصی همان ارائه‌دهنده نیاز دارد.";
            case "Requires per-Clone private-directory isolation tests.":
                return "برای تأیید، جداسازی پوشه خصوصی هر Clone باید به‌صورت مستقل آزموده شود.";
            case "Requires per-Clone database isolation tests.":
                return "برای تأیید، جداسازی پایگاه داده هر Clone باید به‌صورت مستقل آزموده شود.";
            case "Requires per-Clone preferences isolation tests.":
                return "برای تأیید، جداسازی فایل‌ها و فضای تنظیمات هر Clone باید به‌صورت مستقل آزموده شود.";
            case "Requires URI/media/document isolation tests.":
                return "برای تأیید، جداسازی URIها، رسانه‌ها و اسناد باید با آزمون‌های مستقل بررسی شود.";
            case "Requires explicit provider/permission isolation tests.":
                return "نیازمند آزمون‌های مشخص برای جداسازی ارائه‌دهنده محتوا و مجوزهای دسترسی است.";
            case "Requires account-provider isolation; cannot imply independent Android accounts.":
                return "نیازمند جداسازی ارائه‌دهنده حساب است؛ این مورد به معنی وجود حساب‌های مستقل اندروید نیست.";
            case "Requires verified per-Clone session-state isolation across process death and relaunch; stored setting does not clear or reset existing sessions.":
                return "نیازمند آزمون جداسازی وضعیت نشست هر Clone پس از مرگ فرایند و اجرای مجدد است؛ ذخیره این تنظیم، نشست‌های موجود را پاک یا بازنشانی نمی‌کند.";
            case "Requires verified package/user-scoped clipboard adapter.":
                return "نیازمند آداپتور کلیپ‌بورد تأییدشده در محدوده بسته و کاربر مجازی است.";
            case "Requires notification and listener isolation tests.":
                return "نیازمند آزمون جداسازی اعلان‌ها و شنونده‌های دریافت آن‌ها است.";
            case "Requires verified package/user-scoped camera permission adapter.":
                return "نیازمند آداپتور تأییدشده مجوز دوربین در محدوده بسته و کاربر مجازی است.";
            case "Requires verified package/user-scoped microphone permission adapter.":
                return "نیازمند آداپتور تأییدشده مجوز میکروفون در محدوده بسته و کاربر مجازی است.";
            case "Requires lifecycle and background execution isolation tests.":
                return "نیازمند آزمون جداسازی چرخه حیات و اجرای پس‌زمینه هر Clone است.";
            case "Requires package visibility enforcement and tests.":
                return "نیازمند اعمال واقعی سیاست مشاهده بسته‌ها و آزمون‌های مرتبط است.";
            case "Push tokens and service registrations remain provider-owned until isolated.":
                return "توکن‌های Push و ثبت‌نام سرویس‌ها تا زمان اثبات جداسازی، متعلق به ارائه‌دهنده باقی می‌مانند.";
            case "Requires per-Clone WebView local-storage isolation tests.":
                return "نیازمند آزمون جداسازی Local Storage در WebView برای هر Clone است.";
            case "Requires per-Clone WebView cache isolation tests.":
                return "نیازمند آزمون جداسازی Cache در WebView برای هر Clone است.";
            case "Requires per-Clone Service Worker isolation tests.":
                return "نیازمند آزمون جداسازی Service Worker برای هر Clone است.";
            case "Requires WebView JavaScript API readback; User-Agent alone is insufficient.":
                return "نیازمند بازخوانی APIهای JavaScript در WebView است؛ تغییر User-Agent به‌تنهایی کافی نیست.";
            case "Requires verified screen-surface adapter; no fingerprint evasion.":
                return "نیازمند آداپتور تأییدشده برای سطح نمایشگر است؛ این قابلیت نباید برای دور زدن اثرانگشت‌گیری استفاده شود.";
            case "Requires verified font-surface adapter; no fingerprint evasion.":
                return "نیازمند آداپتور تأییدشده برای سطح فونت است؛ این قابلیت نباید برای دور زدن اثرانگشت‌گیری استفاده شود.";
            case "Requires verified canvas-surface adapter; no fingerprint evasion.":
                return "نیازمند آداپتور تأییدشده برای سطح Canvas است؛ این قابلیت نباید برای دور زدن اثرانگشت‌گیری استفاده شود.";
            case "Requires verified WebGL-surface adapter; no fingerprint evasion.":
                return "نیازمند آداپتور تأییدشده برای سطح WebGL است؛ این قابلیت نباید برای دور زدن اثرانگشت‌گیری استفاده شود.";
            case "TLS/network stack is not a cosmetic profile; requires supported engine routing and security review.":
                return "پشته TLS و شبکه یک ظاهر نمایشی نیست؛ به مسیریابی پشتیبانی‌شده Engine و بازبینی امنیتی نیاز دارد.";
            default:
                return "توضیح فارسی این فیلد هنوز در واژه‌نامه تأییدشده ثبت نشده است.";
        }
    }

    private String displayFieldLabel(ProfileFieldRegistry.Field field) {
        if (!fa) return field.label;
        switch (field.key) {
            case "localeTag": return "زبان برنامه";
            case "timeZoneId": return "منطقه زمانی";
            case "locationEnabled": return "فعال‌سازی موقعیت مکانی";
            case "latitude": return "عرض جغرافیایی";
            case "longitude": return "طول جغرافیایی";
            case "countryCode": return "کد کشور";
            case "regionCode": return "کد منطقه";
            case "cityName": return "نام شهر";
            case "locationResolution": return "وضعیت شناسایی موقعیت";
            case "currencyCode": return "کد ارز";
            case "dateFormat": return "قالب تاریخ";
            case "timeFormat": return "قالب ساعت";
            case "measurementSystem": return "سیستم اندازه‌گیری";
            case "distanceUnit": return "واحد فاصله";
            case "temperatureUnit": return "واحد دما";
            case "weightUnit": return "واحد وزن";
            case "lengthUnit": return "واحد طول";
            case "weekStart": return "روز آغاز هفته";
            case "deviceLabel": return "نام نمایشی دستگاه";
            case "manufacturer": return "سازنده دستگاه";
            case "deviceModel": return "مدل دستگاه";
            case "androidRelease": return "نسخه اندروید";
            case "screenProfile": return "پروفایل صفحه‌نمایش";
            case "webViewUserAgentProfile": return "پروفایل User-Agent مرورگر";
            case "cookieStorageIsolation": return "جداسازی کوکی و فضای ذخیره‌سازی";
            case "permissionPolicy": return "سیاست مجوزها";
            case "sensorPolicy": return "سیاست حسگرها";
            case "appInstallInstanceId": return "شناسه داخلی نمونه نصب";
            case "advertisingIdPolicy": return "سیاست شناسه تبلیغاتی";
            case "networkRouteProfileId": return "شناسه پروفایل مسیر شبکه";
            case "dnsMode": return "حالت DNS";
            case "dnsServers": return "سرورهای DNS";
            case "publicIpAddress": return "نشانی IP عمومی";
            case "buildFingerprint": return "اثر انگشت ساخت سیستم";
            case "cpuAbiProfile": return "پروفایل معماری پردازنده";
            case "imei": return "شناسه IMEI";
            case "meid": return "شناسه MEID";
            case "imsi": return "شناسه IMSI";
            case "serialNumber": return "شماره سریال";
            case "androidId": return "شناسه Android";
            case "wifiMac": return "نشانی MAC وای‌فای";
            case "wifiBssid": return "شناسه BSSID وای‌فای";
            case "phoneNumber": return "شماره تلفن";
            case "accountId": return "شناسه حساب";
            case "playIntegrityVerdict": return "نتیجه Play Integrity";
            case "calendarFormat": return "قالب تقویم";
            case "numberFormat": return "قالب نمایش اعداد";
            case "altitude": return "ارتفاع";
            case "locationAccuracy": return "دقت موقعیت";
            case "locationBearing": return "جهت حرکت";
            case "locationSpeed": return "سرعت حرکت";
            case "locationTimestamp": return "زمان ثبت موقعیت";
            case "locationPermissionState": return "وضعیت مجوز موقعیت";
            case "locationProviderState": return "وضعیت ارائه‌دهنده موقعیت";
            case "screenMetrics": return "ابعاد صفحه‌نمایش";
            case "screenDensity": return "تراکم صفحه‌نمایش";
            case "hardwareFeatures": return "ویژگی‌های سخت‌افزاری";
            case "batteryState": return "وضعیت باتری";
            case "memoryState": return "وضعیت حافظه RAM";
            case "storageState": return "وضعیت فضای ذخیره‌سازی";
            case "sensorAvailability": return "دسترسی‌پذیری حسگرها";
            case "ipv4RoutingStatus": return "وضعیت مسیریابی IPv4";
            case "ipv6RoutingStatus": return "وضعیت مسیریابی IPv6";
            case "networkTransport": return "نوع انتقال شبکه";
            case "vpnRouteStatus": return "وضعیت مسیر VPN";
            case "proxyStatus": return "وضعیت پراکسی";
            case "dnsLeakStatus": return "وضعیت نشت DNS";
            case "ipv4LeakStatus": return "وضعیت نشت IPv4";
            case "ipv6LeakStatus": return "وضعیت نشت IPv6";
            case "latencyMs": return "تأخیر شبکه (میلی‌ثانیه)";
            case "pingMs": return "زمان Ping (میلی‌ثانیه)";
            case "throughputMbps": return "سرعت انتقال (Mbps)";
            case "appSetId": return "شناسه App Set";
            case "firebaseInstallationId": return "شناسه نصب Firebase";
            case "iccid": return "شناسه ICCID";
            case "androidIdSsaid": return "شناسه Android SSAID";
            case "safetyNetAttestation": return "گواهی SafetyNet";
            case "simOperatorIdentity": return "هویت اپراتور سیم‌کارت";
            case "purchaseState": return "وضعیت خرید";
            case "gsfId": return "شناسه GSF";
            case "pushToken": return "توکن اعلان Push";
            case "privateFilesIsolation": return "جداسازی فایل‌های خصوصی";
            case "databaseIsolation": return "جداسازی پایگاه داده";
            case "sharedPreferencesIsolation": return "جداسازی تنظیمات برنامه";
            case "downloadsMediaDocumentsIsolation": return "جداسازی دانلودها و رسانه‌ها";
            case "contactsIsolation": return "جداسازی مخاطبان";
            case "calendarDataIsolation": return "جداسازی داده‌های تقویم";
            case "accountsIsolation": return "جداسازی حساب‌ها";
            case "sessionDataIsolation": return "جداسازی داده‌های نشست";
            case "clipboardPolicy": return "سیاست کلیپ‌بورد";
            case "notificationPolicy": return "سیاست اعلان‌ها";
            case "cameraPolicy": return "سیاست دوربین";
            case "microphonePolicy": return "سیاست میکروفون";
            case "backgroundExecutionPolicy": return "سیاست اجرای پس‌زمینه";
            case "packageVisibilityPolicy": return "سیاست مشاهده بسته‌ها";
            case "pushRegistrationPolicy": return "سیاست ثبت اعلان Push";
            case "webViewLocalStorageIsolation": return "جداسازی ذخیره‌سازی محلی WebView";
            case "webViewCacheIsolation": return "جداسازی حافظه موقت WebView";
            case "serviceWorkerIsolation": return "جداسازی Service Worker";
            case "javascriptLocaleTimeZone": return "زبان و منطقه زمانی JavaScript";
            case "screenSurfaceProfile": return "پروفایل سطح نمایشگر";
            case "fontSurfaceProfile": return "پروفایل فونت";
            case "canvasSurfaceProfile": return "پروفایل Canvas";
            case "webGlSurfaceProfile": return "پروفایل WebGL";
            case "tlsNetworkStackProfile": return "پروفایل پشته شبکه TLS";
            default: return field.label;
        }
    }

    private String displayCapability(ProfileFieldRegistry.Capability capability) {
        if (!fa) return capability.name();
        switch (capability) {
            case PROCESS_SCOPED: return "محدوده پردازه";
            case ENGINE_SCOPED: return "محدوده Engine";
            case LOCAL_PREFERENCE_ONLY: return "فقط ترجیح محلی";
            case NETWORK_PROVIDER_REQUIRED: return "نیازمند ارائه‌دهنده شبکه";
            case PLATFORM_RESTRICTED: return "محدود به پلتفرم";
            case SERVICE_OWNED: return "متعلق به سرویس";
            case NOT_IMPLEMENTED: return "پیاده‌سازی‌نشده";
            case OBSERVED_ONLY: return "فقط مشاهده‌ای";
            default: return capability.name();
        }
    }

    private String displaySource(ProfileDocumentResolver.Source source) {
        if (!fa) return source.name();
        switch (source) {
            case CLONE: return "تنظیم اختصاصی کلون";
            case GLOBAL: return "تنظیم سراسری";
            case SAFE_DEFAULT: return "پیش‌فرض ایزوله امن";
            case UNSET: return "تعریف‌نشده";
            default: return source.name();
        }
    }

    private String displayStatus(ProfileFieldRegistry.ApplyStatus status) {
        if (!fa) return status.name();
        switch (status) {
            case APPLIED: return "اعمال‌شده و تأییدشده";
            case STORED_ONLY: return "فقط ذخیره‌شده";
            case UNSUPPORTED: return "پشتیبانی‌نشده";
            case NOT_TESTED: return "آزمون‌نشده";
            case FAILED: return "ناموفق";
            case NOT_APPLICABLE: return "قابل‌اعمال نیست";
            default: return status.name();
        }
    }

    private String displayFieldState(ProfileDocument.FieldState state) {
        if (!fa) return state.name();
        switch (state) {
            case INHERIT_GLOBAL: return "پیروی از تنظیم سراسری";
            case SAFE_DEFAULT: return "پیش‌فرض امن اختصاصی کلون";
            default: return state.name();
        }
    }

    private String displayValidation(ProfileFieldRegistry.Field field) {
        if (!fa) return field.validationRule;
        switch (field.key) {
            case "localeTag": return "برچسب زبان استاندارد BCP-47؛ نمونه: en-US";
            case "timeZoneId": return "شناسه منطقه زمانی IANA؛ نمونه: UTC";
            case "countryCode": return "کد دوحرفی کشور طبق ISO 3166-1";
            case "currencyCode": return "کد سه‌حرفی ارز طبق ISO 4217";
            case "latitude": return "عدد محدود بین ۹۰- تا ۹۰+";
            case "longitude": return "عدد محدود بین ۱۸۰- تا ۱۸۰+";
            case "altitude": return "عدد محدود بر حسب متر";
            case "locationAccuracy": return "عدد محدود؛ صفر یا بیشتر، بر حسب متر";
            case "locationBearing": return "عدد محدود بین صفر تا ۳۶۰ درجه";
            case "locationSpeed": return "عدد محدود؛ صفر یا بیشتر، متر بر ثانیه";
            case "locationTimestamp": return "زمان Epoch غیرمنفی";
            default:
                switch (field.type) {
                    case BOOLEAN: return "مقدار درست یا نادرست";
                    case INTEGER: return "عدد صحیح";
                    case DECIMAL: return "عدد اعشاری محدود و معتبر";
                    case STRING: default: return "متن غیرخالی، حداکثر ۲۵۶ نویسه";
                }
        }
    }

    private String displayAdapter(String adapterId) {
        if (!fa) return adapterId;
        if ("profile-runtime-process".equals(adapterId)) return "آداپتور محیط پردازه مجازی";
        if ("blackbox-engine".equals(adapterId)) return "آداپتور Engine";
        if ("per-clone-network-provider".equals(adapterId)) return "ارائه‌دهنده شبکه اختصاصی کلون";
        if ("none".equals(adapterId)) return "بدون آداپتور اجرایی";
        return adapterId;
    }

    private String displayApiSupport(String apiSupport) {
        if (!fa) return apiSupport;
        if ("API-gated; verify on each supported Android API".equals(apiSupport))
            return "وابسته به نسخه API؛ نیازمند آزمون روی هر نسخه پشتیبانی‌شده اندروید";
        if ("Pinned Engine API; per-field readback required".equals(apiSupport))
            return "API نسخه ثابت Engine؛ بازخوانی جداگانه هر فیلد الزامی است";
        if ("Requires a real network provider and external leak tests".equals(apiSupport))
            return "نیازمند ارائه‌دهنده واقعی شبکه و آزمون خارجی نشت اطلاعات";
        if ("NOT_VERIFIED".equals(apiSupport)) return "هنوز تأیید نشده";
        return apiSupport;
    }

    private String displayPrivacyClass(String privacyClass) {
        if (!fa) return privacyClass;
        if ("restricted-sensitive".equals(privacyClass)) return "داده حساس محدودشده";
        if ("observed-telemetry".equals(privacyClass)) return "داده تله‌متری مشاهده‌ای";
        if ("pseudonymous-internal".equals(privacyClass)) return "شناسه مستعار داخلی";
        if ("sensitive-location".equals(privacyClass)) return "داده حساس موقعیت";
        if ("sensitive-network".equals(privacyClass)) return "داده حساس شبکه";
        if ("private-app-data".equals(privacyClass)) return "داده خصوصی برنامه";
        if ("profile-preference".equals(privacyClass)) return "ترجیح پروفایل";
        return privacyClass;
    }

    private String displayReadbackMethod(String method) {
        if (!fa) return method;
        if ("NOT_VERIFIED".equals(method)) return "هنوز تأیید نشده";
        if ("Locale.getDefault + Resources.Configuration".equals(method))
            return "بازخوانی Locale پیش‌فرض و پیکربندی منابع";
        if ("TimeZone.getDefault".equals(method)) return "بازخوانی منطقه زمانی پیش‌فرض";
        if (method.startsWith("Engine package/user scoped API"))
            return "بازخوانی از API محدوده بسته/کاربر Engine";
        return method;
    }

    private String displayUnsupportedReason(ProfileFieldRegistry.Field field) {
        if (!fa) return field.unsupportedReason;
        switch (field.capability) {
            case PROCESS_SCOPED:
            case ENGINE_SCOPED:
                return "برای اعلام اعمال‌شدن، شواهد بازخوانی واقعی این فیلد لازم است.";
            case NETWORK_PROVIDER_REQUIRED:
                return "اعمال واقعی به ارائه‌دهنده شبکه اختصاصی کلون و آزمون نشت خارجی نیاز دارد.";
            case OBSERVED_ONLY:
                return "این فیلد فقط برای مشاهده است و امکان نوشتن مقدار پروفایل ندارد.";
            case PLATFORM_RESTRICTED:
                return "این مقدار تحت کنترل پلتفرم است؛ مقدار ساختگی یا دورزدن محدودیت مجاز نیست.";
            case SERVICE_OWNED:
                return "مالک این مقدار سرویس یا پلتفرم ثالث است و از اینجا قابل تنظیم نیست.";
            case LOCAL_PREFERENCE_ONLY:
                return "این مقدار فقط فراداده ترجیحی است و آداپتور اعمال در زمان اجرا ندارد.";
            case NOT_IMPLEMENTED:
            default:
                return "آداپتور این قابلیت هنوز پیاده‌سازی یا تأیید نشده است.";
        }
    }

    private String displayCategory(String category) {
        if (!fa) return category;
        if ("Locale & Formatting".equals(category)) return "زبان و قالب‌بندی";
        if ("Location".equals(category)) return "موقعیت مکانی";
        if ("Device & OS".equals(category)) return "دستگاه و سیستم‌عامل";
        if ("Network".equals(category)) return "شبکه";
        if ("Identifiers & Services".equals(category)) return "شناسه‌ها و سرویس‌ها";
        if ("Browser & WebView".equals(category)) return "مرورگر و WebView";
        if ("App Data & Privacy".equals(category)) return "داده و حریم خصوصی برنامه";
        return category;
    }

    private String valueText(Object value) {
        return value == null ? (fa ? "بدون مقدار / تعریف‌نشده" : "Not configured") : String.valueOf(value);
    }

    private String valueTextForField(String key, Object value) {
        if ("locationResolution".equals(key) && value instanceof String) {
            if ("CURATED_CITY".equals(value)) return fa ? "شهر معتبر از فهرست" : "Curated city match";
            if ("CUSTOM_UNRESOLVED".equals(value)) return fa ? "موقعیت سفارشی / شناسایی‌نشده" : "Custom / unresolved location";
        }
        return valueText(value);
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
