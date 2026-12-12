package com.veyravault.space.ui;

import android.app.AlertDialog;
import android.content.DialogInterface;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.GridLayout;
import android.widget.ProgressBar;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import com.google.android.material.bottomsheet.BottomSheetDialog;
import com.veyravault.space.R;
import com.veyravault.space.core.AsyncCloneRepository;
import com.veyravault.space.core.AsyncCloneLaunchRepository;
import com.veyravault.space.core.CloneStore;
import com.veyravault.space.core.Engine;
import com.veyravault.space.core.LocaleHelper;
import com.veyravault.space.core.ProfileDocument;
import com.veyravault.space.core.ProfileDocumentResolver;
import com.veyravault.space.core.AsyncCloneProvisionRepository;
import com.veyravault.space.core.EngineOperationQueue;
import com.veyravault.space.core.ShortcutHelper;
import com.veyravault.space.core.VirtualHookManager;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

public class MainActivity extends BaseActivity {

    private LinearLayout spacesContainer;
    private ScrollView spacesScrollView;
    private View spacesInitialPlaceholder;
    private TextView spacesInitialStatus;
    private TextView spacesInitialRetry;
    private ProgressBar spacesInitialProgress;
    private final Handler spacesRenderHandler = new Handler(Looper.getMainLooper());
    private boolean fa;
    private AsyncCloneRepository repository;
    private AsyncCloneLaunchRepository launchRepository;
    private AsyncCloneProvisionRepository provisionRepository;
    private long refreshGeneration;
    private View toggleAllButton;
    private TextView globalProfileSummary;
    private Set<String> cloneProfileConfiguredIdentities = java.util.Collections.emptySet();
    private Map<String, CloneStore.CleanupStage> cloneCleanupStages = java.util.Collections.emptyMap();
    private boolean cleanupJournalUnavailable = true;
    private List<CloneStore.CloneEntry> latestSpaceClones = java.util.Collections.emptyList();
    private Map<String, TextView> notificationBadgeViews = new LinkedHashMap<String, TextView>();
    private Map<String, TextView> buildingNotificationBadgeViews = new LinkedHashMap<String, TextView>();
    private boolean notificationQueryInFlight;
    private boolean spacesActivityResumed;
    private final Runnable notificationRefreshRunnable = new Runnable() {
        @Override public void run() {
            if (!spacesActivityResumed || isFinishing() || isDestroyed()) return;
            refreshNotificationBadges(refreshGeneration);
            spacesRenderHandler.postDelayed(this, 4000L);
        }
    };

    private static final int SPACE_CARDS_PER_BATCH = 1;
    private static final int CLONE_TILES_PER_BATCH = 8;
    private static final long SPACES_RENDER_FRAME_DELAY_MS = 16L;

    private enum CloneUninstallDispatch {
        ALREADY_ABSENT,
        UNINSTALLED,
        ENGINE_UNKNOWN,
        ENGINE_FAILED
    }

    private static final class SpaceCardRender {
        final View card;
        final GridLayout grid;
        final List<CloneStore.CloneEntry> clones;
        final int cellWidth;

        SpaceCardRender(View card, GridLayout grid, List<CloneStore.CloneEntry> clones,
                        int cellWidth) {
            this.card = card;
            this.grid = grid;
            this.clones = clones;
            this.cellWidth = cellWidth;
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        fa = LocaleHelper.isPersian(this);
        repository = AsyncCloneRepository.getInstance(getApplicationContext());
        launchRepository = AsyncCloneLaunchRepository.getInstance(getApplicationContext());
        provisionRepository = AsyncCloneProvisionRepository.getInstance(getApplicationContext());
        buildDashboardUi();
        handleShortcutLaunch(getIntent());
    }

    @Override
    protected void onDestroy() {
        refreshGeneration++;
        spacesRenderHandler.removeCallbacksAndMessages(null);
        super.onDestroy();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        handleShortcutLaunch(intent);
    }

    private void handleShortcutLaunch(Intent intent) {
        if (intent != null && intent.hasExtra("shortcut_pkg")) {
            // MainActivity is exported for launcher compatibility. Never infer Space 1
            // when an external or stale intent omits the virtual-user identity.
            if (!intent.hasExtra("shortcut_uid")) {
                Toast.makeText(this, fa ? "شناسه فضای میانبر ارسال نشده است." : "Shortcut Space identity is missing.",
                        Toast.LENGTH_LONG).show();
                return;
            }
            String pkg = intent.getStringExtra("shortcut_pkg");
            int uid = intent.getIntExtra("shortcut_uid", -1);
            if (pkg == null || pkg.trim().isEmpty() || uid < 0) {
                Toast.makeText(this, fa ? "اطلاعات میانبر معتبر نیست." : "Shortcut identity is invalid.",
                        Toast.LENGTH_LONG).show();
                return;
            }
            launchRepository.launchClone(pkg, uid, outcome -> {
                if (isFinishing() || isDestroyed()) return;
                if (outcome == null || !outcome.isLaunched()) {
                    String detail = outcome == null ? "UNKNOWN_LAUNCH_FAILURE"
                            : (outcome.error != null ? outcome.error
                            : outcome.launchResult == null ? "UNKNOWN_LAUNCH_FAILURE"
                            : outcome.launchResult.failure);
                    Toast.makeText(this, (fa ? "اجرای میانبر ناموفق بود: " : "Shortcut launch failed: ")
                            + detail, Toast.LENGTH_LONG).show();
                    return;
                }
                showCloneLaunchFeedback(outcome, outcome.clone.displayName);
            });
        }
    }

    private void showCloneLaunchFeedback(AsyncCloneLaunchRepository.Outcome outcome, String displayName) {
        VirtualHookManager.LocationApplyResult hook = outcome.launchResult.locationResult;
        boolean locationWarning = hook != null
                && (hook.status == VirtualHookManager.LocationStatus.FAILED
                || hook.status == VirtualHookManager.LocationStatus.UNSUPPORTED);
        String markerFailure = outcome.launchResult.failure;
        boolean markerWarning = markerFailure != null
                && markerFailure.startsWith("ACTIVE_LAUNCH_MARKER_WRITE_FAILED:");
        if (locationWarning || markerWarning) {
            StringBuilder message = new StringBuilder(fa
                    ? "درخواست اجرای کلون پذیرفته شد؛ "
                    : "Clone launch request was accepted; ");
            if (locationWarning) {
                message.append(fa
                        ? "اعمال موقعیت تأیید نشد: " + hook.status + " (" + hook.detail + "). "
                        : "location was not verified: " + hook.status + " (" + hook.detail + "). ");
            }
            if (markerWarning) {
                message.append(fa
                        ? "ذخیرهٔ نشانگر آخرین کلون فعال ناموفق بود."
                        : "the active-Clone marker could not be saved.");
            }
            Toast.makeText(this, message.toString(), Toast.LENGTH_LONG).show();
            return;
        }
        Toast.makeText(this, (fa ? "در حال اجرای " : "Launching ") + displayName + "...",
                Toast.LENGTH_SHORT).show();
    }

    @Override
    protected void onResume() {
        super.onResume();
        spacesActivityResumed = true;
        loadGlobalProfileSummary();
        refreshSpaces();
        spacesRenderHandler.removeCallbacks(notificationRefreshRunnable);
        spacesRenderHandler.postDelayed(notificationRefreshRunnable, 4000L);
    }

    @Override
    protected void onPause() {
        spacesActivityResumed = false;
        spacesRenderHandler.removeCallbacks(notificationRefreshRunnable);
        super.onPause();
    }

    private void buildDashboardUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(UiPalette.page(this));

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.VERTICAL);
        header.setPadding(dp(16), dp(12), dp(16), dp(8));

        LinearLayout brandLine = new LinearLayout(this);
        brandLine.setOrientation(LinearLayout.HORIZONTAL);
        brandLine.setGravity(Gravity.CENTER_VERTICAL);

        ImageView shield = new ImageView(this);
        shield.setImageResource(R.drawable.ic_veyra_shield_mark);
        shield.setScaleType(ImageView.ScaleType.FIT_CENTER);
        shield.setContentDescription(fa ? "نشان سپر VeyraVault" : "VeyraVault shield");
        brandLine.addView(shield, new LinearLayout.LayoutParams(dp(42), dp(46)));

        LinearLayout brandCopy = new LinearLayout(this);
        brandCopy.setOrientation(LinearLayout.VERTICAL);
        brandCopy.setPaddingRelative(dp(9), 0, dp(8), 0);
        TextView brandTitle = new TextView(this);
        brandTitle.setText("VeyraVault");
        brandTitle.setTextSize(20f);
        brandTitle.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        brandTitle.setTextColor(UiPalette.textPrimary(this));
        brandCopy.addView(brandTitle);
        TextView subtitle = new TextView(this);
        subtitle.setText(fa ? "مدیریت فضاها و برنامه‌های مستقل" : "Manage your independent app spaces");
        subtitle.setTextSize(11f);
        subtitle.setTextColor(UiPalette.muted(this));
        brandCopy.addView(subtitle);
        brandLine.addView(brandCopy, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        header.addView(brandLine);

        LinearLayout actions = new LinearLayout(this);
        actions.setPadding(0, dp(12), 0, 0);
        populateResponsiveHeaderActions(actions, fa);
        header.addView(actions);
        root.addView(header);

        // One clickable route to the canonical Global Profile document, never a duplicate store.
        LinearLayout banner = new LinearLayout(this);
        banner.setOrientation(LinearLayout.HORIZONTAL);
        banner.setGravity(Gravity.CENTER_VERTICAL);
        banner.setPadding(dp(14), dp(14), dp(14), dp(14));
        banner.setBackground(globalProfileCardBackground());
        banner.setElevation(dp(2));
        LinearLayout.LayoutParams bannerLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        bannerLp.setMargins(dp(16), dp(4), dp(16), dp(10));

        ImageView globalIcon = new ImageView(this);
        globalIcon.setImageResource(R.drawable.ic_vv_settings_global);
        globalIcon.setColorFilter(UiPalette.accent(this));
        globalIcon.setPadding(dp(8), dp(8), dp(8), dp(8));
        android.graphics.drawable.GradientDrawable iconSurface =
                new android.graphics.drawable.GradientDrawable();
        iconSurface.setColor(UiPalette.accentSurface(this));
        iconSurface.setCornerRadius(dp(14));
        globalIcon.setBackground(iconSurface);
        globalIcon.setContentDescription(fa ? "تنظیمات اصلی VeyraVault" : "VeyraVault Global App Settings");
        banner.addView(globalIcon, new LinearLayout.LayoutParams(dp(48), dp(48)));

        LinearLayout globalCopy = new LinearLayout(this);
        globalCopy.setOrientation(LinearLayout.VERTICAL);
        globalCopy.setPaddingRelative(dp(12), 0, dp(8), 0);
        TextView globalTitle = new TextView(this);
        globalTitle.setText(fa ? "تنظیمات اصلی VeyraVault" : "Global App Settings");
        globalTitle.setTextSize(14f);
        globalTitle.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        globalTitle.setTextColor(UiPalette.textPrimary(this));
        globalCopy.addView(globalTitle);

        TextView bSub = new TextView(this);
        bSub.setText(fa ? "در حال خواندن پروفایل سراسری…" : "Loading the canonical Global profile…");
        bSub.setTextSize(12f);
        bSub.setTextColor(UiPalette.textSecondary(this));
        bSub.setLineSpacing(dp(2), 1f);
        bSub.setPadding(0, dp(4), 0, 0);
        globalProfileSummary = bSub;
        globalCopy.addView(bSub);
        banner.addView(globalCopy, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        ImageView globalArrow = new ImageView(this);
        globalArrow.setImageResource(R.drawable.ic_vv_nav_chevron_right);
        globalArrow.setColorFilter(UiPalette.accentSecondary(this));
        globalArrow.setScaleType(ImageView.ScaleType.CENTER);
        globalArrow.setRotation(fa ? 180f : 0f);
        banner.addView(globalArrow, new LinearLayout.LayoutParams(dp(24), dp(24)));
        banner.setClickable(true);
        banner.setFocusable(true);
        banner.setContentDescription(fa
                ? "تنظیمات اصلی VeyraVault؛ باز کردن پروفایل سراسری"
                : "Global App Settings; open the canonical Global profile");
        banner.setOnClickListener(v ->
                startActivity(new Intent(MainActivity.this, ProfileDocumentEditorActivity.class)));
        root.addView(banner, bannerLp);

        LinearLayout sectionRow = new LinearLayout(this);
        sectionRow.setOrientation(LinearLayout.HORIZONTAL);
        sectionRow.setGravity(Gravity.CENTER_VERTICAL);
        sectionRow.setPadding(dp(18), dp(5), dp(18), dp(10));

        TextView spacesTitle = new TextView(this);
        spacesTitle.setText(fa ? "فضاهای من" : "My Spaces");
        spacesTitle.setTextSize(19f);
        spacesTitle.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        spacesTitle.setTextColor(UiPalette.textPrimary(this));
        sectionRow.addView(spacesTitle, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView btnToggleAll = makePillChip(
                fa ? "جمع / باز کردن همه" : "Collapse / Expand all",
                "#E4E9FF", "#111B5E");
        btnToggleAll.setMinHeight(dp(48));
        btnToggleAll.setPadding(dp(13), dp(9), dp(13), dp(9));
        btnToggleAll.setContentDescription(fa
                ? "تغییر وضعیت باز یا بسته همه فضاها"
                : "Collapse or expand all Spaces");
        toggleAllButton = btnToggleAll;
        btnToggleAll.setOnClickListener(v -> toggleAllSpaces());
        sectionRow.addView(btnToggleAll);
        root.addView(sectionRow);

        ScrollView sv = new ScrollView(this);
        spacesScrollView = sv;
        sv.setFillViewport(false);
        sv.setClipToPadding(false);
        spacesContainer = new LinearLayout(this);
        spacesContainer.setOrientation(LinearLayout.VERTICAL);
        spacesContainer.setPadding(dp(16), dp(4), dp(16), dp(18));
        spacesInitialPlaceholder = createInitialSpacesPlaceholder();
        spacesContainer.addView(spacesInitialPlaceholder);
        sv.addView(spacesContainer);
        root.addView(sv, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        root.addView(createVeyraBottomNavigation(fa, "spaces"));
        setContentView(root);
    }

    private View createInitialSpacesPlaceholder() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        card.setPadding(dp(20), dp(22), dp(20), dp(22));
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(UiPalette.surfaceElevated(this));
        surface.setCornerRadius(dp(20));
        surface.setStroke(dp(1), UiPalette.border(this));
        card.setBackground(surface);
        card.setElevation(dp(1));

        spacesInitialProgress = new ProgressBar(this);
        spacesInitialProgress.setIndeterminate(true);
        card.addView(spacesInitialProgress, new LinearLayout.LayoutParams(dp(28), dp(28)));

        spacesInitialStatus = new TextView(this);
        spacesInitialStatus.setText(fa ? "در حال بارگذاری فضاهای شما…" : "Loading your Spaces…");
        spacesInitialStatus.setTextColor(UiPalette.textSecondary(this));
        spacesInitialStatus.setTextSize(13f);
        spacesInitialStatus.setGravity(Gravity.CENTER);
        spacesInitialStatus.setPadding(0, dp(12), 0, dp(4));
        card.addView(spacesInitialStatus);

        spacesInitialRetry = new TextView(this);
        spacesInitialRetry.setText(fa ? "تلاش مجدد" : "Try again");
        spacesInitialRetry.setTextColor(UiPalette.onAccent(this));
        spacesInitialRetry.setTextSize(13f);
        spacesInitialRetry.setTypeface(Typeface.DEFAULT_BOLD);
        spacesInitialRetry.setGravity(Gravity.CENTER);
        spacesInitialRetry.setMinHeight(dp(48));
        spacesInitialRetry.setPadding(dp(18), dp(8), dp(18), dp(8));
        android.graphics.drawable.GradientDrawable retrySurface =
                new android.graphics.drawable.GradientDrawable();
        retrySurface.setColor(UiPalette.accent(this));
        retrySurface.setCornerRadius(dp(14));
        spacesInitialRetry.setBackground(retrySurface);
        spacesInitialRetry.setVisibility(View.GONE);
        spacesInitialRetry.setContentDescription(fa ? "تلاش مجدد برای بارگذاری فضاها"
                : "Retry loading Spaces");
        spacesInitialRetry.setOnClickListener(v -> {
            spacesInitialRetry.setEnabled(false);
            spacesInitialRetry.setVisibility(View.GONE);
            spacesInitialProgress.setVisibility(View.VISIBLE);
            spacesInitialStatus.setText(fa
                    ? "در حال بارگذاری دوباره فضاها…"
                    : "Retrying Spaces…");
            refreshSpaces();
        });
        LinearLayout.LayoutParams retryParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        retryParams.topMargin = dp(12);
        card.addView(spacesInitialRetry, retryParams);
        return card;
    }

    private boolean isInitialSpacesPlaceholderVisible() {
        return spacesContainer != null && spacesInitialPlaceholder != null
                && spacesInitialPlaceholder.getParent() == spacesContainer
                && spacesContainer.getChildCount() == 1;
    }

    private android.graphics.drawable.GradientDrawable globalProfileCardBackground() {
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(UiPalette.surfaceElevated(this));
        surface.setCornerRadius(dp(18));
        surface.setStroke(dp(1), UiPalette.border(this));
        return surface;
    }


    private android.graphics.drawable.Drawable createSpacesInteractionRipple(int cornerRadiusDp) {
        android.graphics.drawable.GradientDrawable mask =
                new android.graphics.drawable.GradientDrawable();
        mask.setColor(android.graphics.Color.WHITE);
        mask.setCornerRadius(dp(cornerRadiusDp));
        return new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(UiPalette.accentSurface(this)),
                new android.graphics.drawable.ColorDrawable(android.graphics.Color.TRANSPARENT),
                mask);
    }

    private android.graphics.drawable.GradientDrawable spaceCardBackground() {
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(UiPalette.surfaceElevated(this));
        surface.setCornerRadius(dp(18));
        surface.setStroke(dp(1), UiPalette.border(this));
        return surface;
    }

        private void loadGlobalProfileSummary() {
        repository.loadGlobalProfileDocument(result -> {
            if (isFinishing() || isDestroyed() || globalProfileSummary == null) return;
            if (!result.isSuccess() || result.getValue() == null) {
                globalProfileSummary.setText(fa
                        ? "پروفایل سراسری در دسترس نیست"
                        : "Global profile is unavailable");
                return;
            }
            ProfileDocument global = result.getValue();
            Map<String, ProfileDocumentResolver.FieldResult> fields =
                    ProfileDocumentResolver.resolveAll(new ProfileDocument(), global);
            int configured = global.values().size() + global.fieldStates().size();
            int storedOnly = 0, unsupported = 0, notTested = 0;
            for (ProfileDocumentResolver.FieldResult field : fields.values()) {
                if (field.status == com.veyravault.space.core.ProfileFieldRegistry.ApplyStatus.STORED_ONLY) storedOnly++;
                else if (field.status == com.veyravault.space.core.ProfileFieldRegistry.ApplyStatus.UNSUPPORTED) unsupported++;
                else if (field.status == com.veyravault.space.core.ProfileFieldRegistry.ApplyStatus.NOT_TESTED) notTested++;
            }
            globalProfileSummary.setText(fa
                    ? ("پروفایل سراسری: " + configured + " فیلد پیکربندی‌شده از "
                            + fields.size() + " | فقط ذخیره‌شده: " + storedOnly
                            + " | پشتیبانی‌نشده: " + unsupported + " | نیازمند آزمون: " + notTested)
                    : ("Global Profile: " + configured + " configured / " + fields.size()
                            + " fields | Stored only: " + storedOnly
                            + " | Unsupported: " + unsupported + " | Not tested: " + notTested));
        });
    }

    private void refreshSpaces() {
        if (spacesContainer == null) return;
        cleanupJournalUnavailable = true;
        cloneCleanupStages = java.util.Collections.emptyMap();
        final long request = ++refreshGeneration;
        repository.loadClones(cloneResult -> {
            if (!isCurrentRefresh(request)) return;
            if (!cloneResult.isSuccess()) {
                showSpaceLoadFailure(cloneResult.getMessage());
                return; // Preserve the last known UI; never render corrupt data as an empty registry.
            }
            repository.loadCollapsedSpaces(collapsedResult -> {
                if (!isCurrentRefresh(request)) return;
                if (!collapsedResult.isSuccess() || collapsedResult.getValue() == null) {
                    showSpaceLoadFailure(collapsedResult.getMessage());
                    return; // Do not silently expand every Space when collapsed-state data is unreadable.
                }
                repository.loadCloneCleanupStages(cleanupResult -> {
                    if (!isCurrentRefresh(request)) return;
                    cleanupJournalUnavailable = !cleanupResult.isSuccess()
                            || cleanupResult.getValue() == null;
                    cloneCleanupStages = cleanupJournalUnavailable
                            ? java.util.Collections.<String, CloneStore.CleanupStage>emptyMap()
                            : cleanupResult.getValue();
                    repository.loadCloneProfileConfiguredIdentities(cloneResult.getValue(), profileResult -> {
                        if (!isCurrentRefresh(request)) return;
                        // A corrupt/unknown per-Clone profile must never create a false-positive marker.
                        cloneProfileConfiguredIdentities = profileResult.isSuccess()
                                && profileResult.getValue() != null
                                ? profileResult.getValue() : java.util.Collections.<String>emptySet();
                        latestSpaceClones = new ArrayList<CloneStore.CloneEntry>(cloneResult.getValue());
                        Map<Integer, List<CloneStore.CloneEntry>> grouped =
                                groupClonesBySpace(cloneResult.getValue());
                        Set<Integer> collapsedSpaces = new HashSet<Integer>(collapsedResult.getValue());
                        stageSpacesSnapshot(grouped, collapsedSpaces, request);
                    });
                });
            });
        });
    }

    private boolean isCurrentRefresh(long request) {
        return request == refreshGeneration && !isFinishing() && !isDestroyed();
    }


    /**
     * Build the next validated Space tree beside the currently visible tree. The old list
     * remains interactive until the staged replacement is fully built and still current.
     */
    private void stageSpacesSnapshot(
            Map<Integer, List<CloneStore.CloneEntry>> grouped,
            Set<Integer> collapsedSpaces, long request) {
        if (!isCurrentRefresh(request) || spacesScrollView == null) return;
        buildingNotificationBadgeViews = new LinkedHashMap<String, TextView>();
        LinearLayout staged = new LinearLayout(this);
        staged.setOrientation(LinearLayout.VERTICAL);
        staged.setPadding(dp(16), dp(4), dp(16), dp(18));
        List<Map.Entry<Integer, List<CloneStore.CloneEntry>>> entries =
                new ArrayList<Map.Entry<Integer, List<CloneStore.CloneEntry>>>(grouped.entrySet());
        renderSpaceCardsBatch(entries, collapsedSpaces, staged, 0, request);
    }

    private void renderSpaceCardsBatch(
            List<Map.Entry<Integer, List<CloneStore.CloneEntry>>> entries,
            Set<Integer> collapsedSpaces, LinearLayout staged, int startIndex, long request) {
        if (!isCurrentRefresh(request)) return;
        if (startIndex >= entries.size()) {
            commitStagedSpaces(staged, request);
            return;
        }

        // One Space card per UI turn; this remains within the two-card upper bound.
        int endIndex = Math.min(startIndex + SPACE_CARDS_PER_BATCH, entries.size());
        for (int i = startIndex; i < endIndex; i++) {
            if (!isCurrentRefresh(request)) return;
            Map.Entry<Integer, List<CloneStore.CloneEntry>> entry = entries.get(i);
            boolean collapsed = collapsedSpaces.contains(entry.getKey());
            SpaceCardRender rendered = buildSpaceCard(
                    entry.getKey(), entry.getValue(), collapsed);
            staged.addView(rendered.card);
            if (rendered.grid != null && !rendered.clones.isEmpty()) {
                renderCloneTilesBatch(rendered, 0, request, () ->
                        spacesRenderHandler.postDelayed(() ->
                                renderSpaceCardsBatch(entries, collapsedSpaces, staged,
                                        endIndex, request), SPACES_RENDER_FRAME_DELAY_MS));
                return;
            }
        }
        spacesRenderHandler.postDelayed(() ->
                renderSpaceCardsBatch(entries, collapsedSpaces, staged, endIndex, request),
                SPACES_RENDER_FRAME_DELAY_MS);
    }

    private void renderCloneTilesBatch(SpaceCardRender rendered, int startIndex,
                                       long request, Runnable onComplete) {
        if (!isCurrentRefresh(request)) return;
        int endIndex = Math.min(startIndex + CLONE_TILES_PER_BATCH, rendered.clones.size());
        for (int i = startIndex; i < endIndex; i++) {
            if (!isCurrentRefresh(request)) return;
            CloneStore.CloneEntry clone = rendered.clones.get(i);
            rendered.grid.addView(buildCloneCell(clone, rendered.cellWidth));
        }
        if (endIndex < rendered.clones.size()) {
            spacesRenderHandler.postDelayed(() ->
                    renderCloneTilesBatch(rendered, endIndex, request, onComplete),
                    SPACES_RENDER_FRAME_DELAY_MS);
        } else if (onComplete != null) {
            onComplete.run();
        }
    }

    private void commitStagedSpaces(LinearLayout staged, long request) {
        if (!isCurrentRefresh(request) || spacesScrollView == null || spacesContainer == null) return;
        int previousScrollY = spacesScrollView.getScrollY();
        spacesScrollView.removeView(spacesContainer);
        spacesScrollView.addView(staged);
        spacesContainer = staged;
        notificationBadgeViews = buildingNotificationBadgeViews;
        buildingNotificationBadgeViews = new LinkedHashMap<String, TextView>();
        spacesInitialPlaceholder = null;
        spacesInitialStatus = null;
        spacesInitialRetry = null;
        spacesInitialProgress = null;
        spacesScrollView.post(() -> {
            if (isCurrentRefresh(request) && spacesScrollView != null) {
                spacesScrollView.scrollTo(0, Math.max(0, previousScrollY));
            }
        });
        refreshNotificationBadges(request);
    }

    private void refreshNotificationBadges(final long request) {
        if (!isCurrentRefresh(request) || notificationQueryInFlight || latestSpaceClones.isEmpty()) return;
        final List<CloneStore.CloneEntry> snapshot =
                new ArrayList<CloneStore.CloneEntry>(latestSpaceClones);
        notificationQueryInFlight = true;
        EngineOperationQueue.submit(() -> {
            Map<String, int[]> counts = new LinkedHashMap<String, int[]>();
            for (CloneStore.CloneEntry clone : snapshot) {
                try {
                    int[] value = Engine.getCloneNotificationCounts(clone.packageName, clone.userId);
                    if (value != null && value.length == 2 && value[0] >= 0 && value[1] >= 0) {
                        counts.put(clone.packageName + "#" + clone.userId, value.clone());
                    }
                } catch (Throwable unavailable) {
                    // Unknown is intentionally omitted; never render it as a false zero.
                }
            }
            return counts;
        }, (counts, failure) -> {
            notificationQueryInFlight = false;
            if (!isCurrentRefresh(request) || failure != null || counts == null) return;
            for (Map.Entry<String, int[]> entry : counts.entrySet()) {
                TextView badge = notificationBadgeViews.get(entry.getKey());
                if (badge == null) continue;
                int messages = entry.getValue()[0];
                int other = entry.getValue()[1];
                int total = messages + other;
                if (total <= 0) {
                    badge.setText("");
                    badge.setVisibility(View.GONE);
                    badge.setContentDescription(null);
                } else {
                    badge.setText(total > 99 ? "∞" : String.valueOf(total));
                    badge.setVisibility(View.VISIBLE);
                    badge.setContentDescription(fa
                            ? ("پیام فعال: " + messages + "؛ اعلان دیگر: " + other)
                            : ("Active messages: " + messages + "; other notifications: " + other));
                }
            }
        });
    }

    private void showSpaceLoadFailure(String detail) {
        if (isFinishing() || isDestroyed()) return;
        String message = fa ? "خواندن فهرست فضاها ناموفق بود؛ اطلاعات قبلی نمایش‌داده‌شده حفظ شد."
                : "Could not read Spaces; the previously displayed data was preserved.";
        if (detail != null && !detail.trim().isEmpty()) message += " " + detail;
        if (isInitialSpacesPlaceholderVisible()) {
            spacesInitialProgress.setVisibility(View.GONE);
            spacesInitialStatus.setText(fa
                    ? "فضاها بارگذاری نشدند. اتصال یا وضعیت ذخیره‌سازی را بررسی و دوباره تلاش کنید."
                    : "Spaces could not be loaded. Check storage availability and try again.");
            spacesInitialRetry.setEnabled(true);
            spacesInitialRetry.setVisibility(View.VISIBLE);
        } else {
            Toast.makeText(this, message, Toast.LENGTH_LONG).show();
        }
    }

    private Map<Integer, List<CloneStore.CloneEntry>> groupClonesBySpace(List<CloneStore.CloneEntry> clones) {
        Map<Integer, List<CloneStore.CloneEntry>> grouped = new LinkedHashMap<Integer, List<CloneStore.CloneEntry>>();
        for (CloneStore.CloneEntry clone : clones) {
            int spaceNumber = clone.getSpaceNumber();
            if (!grouped.containsKey(spaceNumber)) grouped.put(spaceNumber, new ArrayList<CloneStore.CloneEntry>());
            grouped.get(spaceNumber).add(clone);
        }
        if (grouped.isEmpty()) grouped.put(1, new ArrayList<CloneStore.CloneEntry>());
        return grouped;
    }

    private void toggleAllSpaces() {
        if (toggleAllButton != null) toggleAllButton.setEnabled(false);
        repository.loadClones(cloneResult -> {
            if (isFinishing() || isDestroyed()) return;
            if (!cloneResult.isSuccess()) {
                finishToggleAllWithFailure(cloneResult.getMessage());
                return;
            }
            repository.loadCollapsedSpaces(collapsedResult -> {
                if (isFinishing() || isDestroyed()) return;
                if (!collapsedResult.isSuccess() || collapsedResult.getValue() == null) {
                    finishToggleAllWithFailure(collapsedResult.getMessage());
                    return;
                }
                Map<Integer, List<CloneStore.CloneEntry>> grouped = groupClonesBySpace(cloneResult.getValue());
                Set<Integer> collapsed = new HashSet<Integer>(collapsedResult.getValue());
                boolean allCollapsed = true;
                List<Integer> spaceNumbers = new ArrayList<Integer>(grouped.keySet());
                for (Integer number : spaceNumbers) {
                    if (!collapsed.contains(number)) { allCollapsed = false; break; }
                }
                setAllSpacesCollapsed(spaceNumbers, !allCollapsed, 0);
            });
        });
    }

    private void setAllSpacesCollapsed(final List<Integer> spaceNumbers, final boolean collapsed, final int index) {
        if (isFinishing() || isDestroyed()) return;
        if (index >= spaceNumbers.size()) {
            if (toggleAllButton != null) toggleAllButton.setEnabled(true);
            refreshSpaces();
            return;
        }
        repository.setSpaceCollapsed(spaceNumbers.get(index), collapsed, result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess()) {
                finishToggleAllWithFailure(result.getMessage());
                return; // Earlier commits may have succeeded; reload and report the partial outcome.
            }
            setAllSpacesCollapsed(spaceNumbers, collapsed, index + 1);
        });
    }

    private void finishToggleAllWithFailure(String detail) {
        if (toggleAllButton != null) toggleAllButton.setEnabled(true);
        if (isFinishing() || isDestroyed()) return;
        String message = fa ? "تغییر همه فضاها کامل نشد؛ ممکن است بخشی از تغییرات ذخیره شده باشد."
                : "Could not update every Space; some earlier changes may already be saved.";
        if (detail != null && !detail.trim().isEmpty()) message += " " + detail;
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
        refreshSpaces();
    }

    private SpaceCardRender buildSpaceCard(final int spaceNum,
                                           final List<CloneStore.CloneEntry> clones,
                                           final boolean collapsed) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(spaceCardBackground());
        card.setPadding(dp(18), dp(16), dp(18), dp(16));
        card.setElevation(dp(2));
        LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cardLp.bottomMargin = dp(14);
        card.setLayoutParams(cardLp);

        final boolean compactHeader = getAvailableSpacesContentWidth(68) <= dp(320)
                || getResources().getConfiguration().fontScale >= 1.25f;

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);

        FrameLayout chevronTarget = new FrameLayout(this);
        chevronTarget.setMinimumWidth(dp(48));
        chevronTarget.setMinimumHeight(dp(48));
        ImageView chevron = new ImageView(this);
        chevron.setImageResource(R.drawable.ic_vv_nav_chevron_down);
        chevron.setColorFilter(UiPalette.muted(getApplicationContext()));
        chevron.setScaleType(ImageView.ScaleType.CENTER);
        chevron.setRotation(collapsed ? 0f : 180f);
        chevron.setContentDescription(null);
        chevronTarget.addView(chevron, new FrameLayout.LayoutParams(dp(20), dp(20), Gravity.CENTER));
        header.addView(chevronTarget, new LinearLayout.LayoutParams(dp(48), dp(48)));

        LinearLayout previewBox = new LinearLayout(this);
        previewBox.setOrientation(LinearLayout.HORIZONTAL);
        previewBox.setGravity(Gravity.CENTER_VERTICAL);
        if (collapsed && !clones.isEmpty()) {
            if (!compactHeader) {
                int maxIcons = Math.min(3, clones.size());
                for (int i = 0; i < maxIcons; i++) {
                    ImageView mini = new ImageView(this);
                    AppIconLoader.load(this, clones.get(i).packageName, mini, R.drawable.ic_launcher_vault);
                    LinearLayout.LayoutParams mlp = new LinearLayout.LayoutParams(dp(28), dp(28));
                    if (i > 0) {
                        mlp.setMarginStart(-dp(18));
                        mlp.setMarginEnd(0);
                    }
                    previewBox.addView(mini, mlp);
                }
            }
            TextView countPill = makePillChip(clones.size() + "+", "#E5E7EB", "#4B5563");
            if (compactHeader) {
                countPill.setTextSize(11f);
                countPill.setPadding(dp(6), dp(4), dp(6), dp(4));
            }
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            int countMargin = compactHeader ? dp(2) : dp(8);
            clp.setMarginStart(countMargin);
            clp.setMarginEnd(countMargin);
            previewBox.addView(countPill, clp);
        }
        header.addView(previewBox, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        final int uid = spaceNum - 1;
        final TextView gmsChip = makePillChip("GMS …", "#F3F4F6", "#6B7280");
        gmsChip.setMinWidth(dp(48));
        gmsChip.setMinHeight(dp(48));
        gmsChip.setGravity(Gravity.CENTER);
        applyGmsChipAppearance(gmsChip, -1);
        if (compactHeader) {
            gmsChip.setTextSize(11f);
            gmsChip.setPadding(dp(6), dp(4), dp(6), dp(4));
        }
        gmsChip.setEnabled(false);
        EngineOperationQueue.submit(() -> Engine.isGmsInstalled(uid), (gmsOn, failure) -> {
            if (isFinishing() || isDestroyed()) return;
            if (failure != null || gmsOn == null) {
                gmsChip.setText("GMS ?");
                return;
            }
            gmsChip.setText(gmsOn ? "GMS ✓" : "GMS +");
            applyGmsChipAppearance(gmsChip, gmsOn ? 1 : 0);
            gmsChip.setEnabled(true);
        });
        gmsChip.setOnClickListener(v -> {
            gmsChip.setEnabled(false);
            EngineOperationQueue.submit(() -> {
                boolean next = !Engine.isGmsInstalled(uid);
                boolean changed = Engine.setGmsEnabled(uid, next);
                return new boolean[]{changed, Engine.isGmsInstalled(uid)};
            }, (result, failure) -> {
                if (isFinishing() || isDestroyed()) return;
                if (failure != null || result == null || !result[0]) {
                    Toast.makeText(MainActivity.this,
                            fa ? "تغییر وضعیت GMS تأیید نشد." : "The GMS state change was not confirmed.",
                            Toast.LENGTH_LONG).show();
                    EngineOperationQueue.submit(() -> Engine.isGmsInstalled(uid), (actual, queryFailure) -> {
                        if (isFinishing() || isDestroyed()) return;
                        if (queryFailure == null && actual != null) {
                            gmsChip.setText(actual ? "GMS ✓" : "GMS +");
                            applyGmsChipAppearance(gmsChip, actual ? 1 : 0);
                            gmsChip.setEnabled(true);
                        }
                    });
                    return;
                }
                gmsChip.setText(result[1] ? "GMS ✓" : "GMS +");
                applyGmsChipAppearance(gmsChip, result[1] ? 1 : 0);
                gmsChip.setEnabled(true);
                Toast.makeText(MainActivity.this,
                        fa ? ("وضعیت سرویس گوگل‌پلی برای فضای " + spaceNum + " به‌روزرسانی شد.")
                           : ("Google Play Services state updated for Space " + spaceNum + "."),
                        Toast.LENGTH_SHORT).show();
            });
        });
        LinearLayout.LayoutParams gmlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        int gmsMargin = compactHeader ? dp(4) : dp(8);
        gmlp.setMarginStart(gmsMargin);
        gmlp.setMarginEnd(gmsMargin);
        header.addView(gmsChip, gmlp);

        TextView badge = makePillChip(String.valueOf(spaceNum), "#2563EB", "#FFFFFF");
        badge.setTextColor(UiPalette.onAccent(this));
        if (compactHeader) {
            badge.setTextSize(11f);
            badge.setPadding(dp(6), dp(4), dp(6), dp(4));
        }
        header.addView(badge);

        TextView spaceTitle = new TextView(this);
        spaceTitle.setText(getString(R.string.space_label));
        spaceTitle.setTextSize(compactHeader ? 15f : 17f);
        spaceTitle.setSingleLine(true);
        spaceTitle.setEllipsize(TextUtils.TruncateAt.END);
        spaceTitle.setTypeface(Typeface.DEFAULT_BOLD);
        spaceTitle.setTextColor(UiPalette.textPrimary(getApplicationContext()));
        LinearLayout.LayoutParams spaceTitleLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        spaceTitleLp.setMarginStart(dp(compactHeader ? 6 : 8));
        header.addView(spaceTitle, spaceTitleLp);

        header.setMinimumHeight(dp(48));
        header.setBackground(createSpacesInteractionRipple(12));
        header.setFocusable(true);
        header.setContentDescription(fa
                ? ("فضای " + spaceNum + "؛ برای " + (collapsed ? "باز کردن" : "بستن") + " لمس کنید")
                : ("Space " + spaceNum + "; tap to " + (collapsed ? "expand" : "collapse")));
        header.setOnClickListener(v -> {
            header.setEnabled(false);
            repository.setSpaceCollapsed(spaceNum, !collapsed, result -> {
                if (isFinishing() || isDestroyed()) return;
                header.setEnabled(true);
                if (result.isSuccess()) {
                    refreshSpaces();
                } else {
                    Toast.makeText(MainActivity.this,
                            (fa ? "وضعیت باز/بسته ذخیره نشد: " : "Space collapse state was not saved: ")
                                    + result.getMessage(),
                            Toast.LENGTH_LONG).show();
                }
            });
        });
        card.addView(header);

        if (!collapsed) {
            if (clones.isEmpty()) {
                TextView emptyTv = new TextView(this);
                emptyTv.setText(fa ? "هنوز برنامه‌ای در این فضا نیست. دکمه + پایین را بزنید." : "No apps in this space yet. Tap + below to add.");
                emptyTv.setTextColor(UiPalette.muted(getApplicationContext()));
                emptyTv.setPadding(dp(16), dp(32), dp(16), dp(16));
                card.addView(emptyTv);
            } else {
                GridLayout grid = new GridLayout(this);
                int availableWidth = getAvailableSpacesContentWidth(68);
                int minimumTileWidth = dp(60);
                int columnCount = Math.max(1, Math.min(4, availableWidth / minimumTileWidth));
                grid.setColumnCount(columnCount);
                grid.setPadding(0, dp(16), 0, 0);
                grid.setLayoutParams(new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
                int cellWidth = Math.max(dp(1), availableWidth / columnCount);
                card.addView(grid);
                return new SpaceCardRender(card, grid,
                        new ArrayList<CloneStore.CloneEntry>(clones), cellWidth);
            }
        }
        return new SpaceCardRender(card, null, new ArrayList<CloneStore.CloneEntry>(), 0);
    }

    /**
     * Resolve the actual app content-window width for responsive Space grids.
     * Display metrics are only a fallback before the ScrollView has been measured.
     */
    /**
     * Render GMS status with semantic palette roles: -1 unknown, 0 disabled, 1 enabled.
     * Text labels remain present so status is never conveyed by color alone.
     */
    private void applyGmsChipAppearance(TextView chip, int state) {
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setShape(android.graphics.drawable.GradientDrawable.RECTANGLE);
        surface.setCornerRadius(dp(12));
        surface.setStroke(dp(1), UiPalette.border(this));
        if (state > 0) {
            surface.setColor(UiPalette.successSurface(this));
            chip.setTextColor(UiPalette.success(this));
        } else if (state == 0) {
            surface.setColor(UiPalette.surfaceSecondary(this));
            chip.setTextColor(UiPalette.textSecondary(this));
        } else {
            surface.setColor(UiPalette.warningSurface(this));
            chip.setTextColor(UiPalette.warning(this));
        }
        chip.setBackground(surface);
    }

    private int getAvailableSpacesContentWidth(int horizontalInsetDp) {
        int windowWidth = spacesScrollView == null ? 0 : spacesScrollView.getWidth();
        if (windowWidth <= 0) {
            windowWidth = getResources().getDisplayMetrics().widthPixels;
        }
        return Math.max(dp(1), windowWidth - dp(horizontalInsetDp));
    }

    private String cloneCleanupIdentity(CloneStore.CloneEntry item) {
        return item.packageName + "#" + item.userId;
    }

    private CloneStore.CleanupStage getCloneCleanupStage(CloneStore.CloneEntry item) {
        return cloneCleanupStages.get(cloneCleanupIdentity(item));
    }

    private String cleanupStageLabel(CloneStore.CleanupStage stage) {
        if (stage == null) return "";
        switch (stage) {
            case REQUESTED: return fa ? "درخواست حذف ثبت شده" : "Removal requested";
            case ENGINE_ABSENCE_CONFIRMED: return fa ? "حذف موتور تأیید شده" : "Engine absence confirmed";
            case TYPED_PROFILE_REMOVED: return fa ? "پروفایل ساختاری حذف شده" : "Typed profile removed";
            case LEGACY_PROFILE_REMOVED: return fa ? "پروفایل قدیمی حذف شده" : "Legacy profile removed";
            case RUNTIME_STATUS_REMOVED: return fa ? "وضعیت اجرا پاک شده" : "Runtime status removed";
            case REGISTRY_RETIRED: return fa ? "ثبت کلون بازنشسته شده" : "Clone registry retired";
            case COMPLETE: return fa ? "حذف کامل شده" : "Cleanup complete";
            default: return fa ? "وضعیت حذف نامشخص" : "Cleanup state unknown";
        }
    }

    private void showCleanupJournalUnavailable(CloneStore.CloneEntry item) {
        new AlertDialog.Builder(this)
                .setTitle(fa ? "وضعیت حذف قابل خواندن نیست" : "Cleanup status unavailable")
                .setMessage(fa
                        ? ("وضعیت Journal برای این کلون قابل تأیید نیست. برای جلوگیری از تغییر اشتباه، اجرای برنامه و تنظیمات این کلون موقتاً مسدود است. ابتدا فهرست فضاها را دوباره بارگذاری کنید.\n\n"
                                + formatCloneTargetIdentity(item))
                        : ("The cleanup journal cannot be verified. Launch and Clone actions are temporarily blocked to avoid changing the wrong state. Reload Spaces before retrying.\n\n"
                                + formatCloneTargetIdentity(item)))
                .setPositiveButton(fa ? "بارگذاری دوباره" : "Reload Spaces",
                        (dialog, which) -> refreshSpaces())
                .setNegativeButton(fa ? "بستن" : "Close", null)
                .show();
    }

    private void showPendingCleanupDialog(CloneStore.CloneEntry item,
                                          CloneStore.CleanupStage stage) {
        new AlertDialog.Builder(this)
                .setTitle(fa ? "حذف نیمه‌تمام این کلون" : "Clone removal is incomplete")
                .setMessage(fa
                        ? (formatCloneTargetIdentity(item) + "\nمرحلهٔ ثبت‌شده: "
                                + cleanupStageLabel(stage)
                                + "\n\nبرای ادامه، وضعیت Engine و مسیرهای دادهٔ همین کلون دوباره بررسی می‌شود. اگر وضعیت نامشخص باشد، رکورد و شناسه حفظ خواهند شد.")
                        : (formatCloneTargetIdentity(item) + "\nRecorded stage: "
                                + cleanupStageLabel(stage)
                                + "\n\nContinuing rechecks Engine and managed data paths for this exact Clone. If the state is unknown, its registry row and ID remain reserved."))
                .setPositiveButton(fa ? "ادامهٔ حذف" : "Continue uninstall",
                        (dialog, which) -> executeCloneUninstall(item))
                .setNegativeButton(fa ? "انصراف" : "Cancel", null)
                .show();
    }

    private View buildCloneCell(final CloneStore.CloneEntry item, int width) {
        LinearLayout cell = new LinearLayout(this);
        cell.setOrientation(LinearLayout.VERTICAL);
        cell.setGravity(Gravity.CENTER_HORIZONTAL);
        cell.setPadding(dp(2), dp(10), dp(2), dp(10));
        final String cloneIdentity = cloneCleanupIdentity(item);
        final CloneStore.CleanupStage cleanupStage = getCloneCleanupStage(item);
        final boolean cleanupStatusUnknown = cleanupJournalUnavailable;
        final boolean cleanupPending = cleanupStage != null;
        final boolean hasCustomProfile = cloneProfileConfiguredIdentities.contains(cloneIdentity);
        cell.setContentDescription(fa
                ? (item.displayName + "؛ فضای " + item.getSpaceNumber()
                        + (hasCustomProfile ? "؛ پروفایل اختصاصی تنظیم شده" : "؛ بدون تنظیمات اختصاصی"))
                : (item.displayName + "; Space " + item.getSpaceNumber()
                        + (hasCustomProfile ? "; custom profile configured" : "; no custom profile overrides")));
        cell.setLayoutParams(new ViewGroup.LayoutParams(width, ViewGroup.LayoutParams.WRAP_CONTENT));

        FrameLayout iconFrame = new FrameLayout(this);
        iconFrame.setBackground(createSpacesInteractionRipple(16));
        ImageView iconIv = new ImageView(this);
        AppIconLoader.load(this, item.packageName, iconIv, R.drawable.ic_launcher_vault);
        iconIv.setContentDescription(fa
                ? ("اجرای " + item.displayName + " در فضای " + item.getSpaceNumber())
                : ("Launch " + item.displayName + " in Space " + item.getSpaceNumber()));
        FrameLayout.LayoutParams iconLp = new FrameLayout.LayoutParams(dp(56), dp(56), Gravity.CENTER);
        iconFrame.addView(iconIv, iconLp);

        // Physical top-left: Space number, independent of Persian/English layout direction.
        TextView spaceBadge = new TextView(this);
        spaceBadge.setText(String.valueOf(item.getSpaceNumber()));
        spaceBadge.setTextColor(UiPalette.onAccent(this));
        spaceBadge.setTextSize(11f);
        spaceBadge.setTypeface(Typeface.DEFAULT_BOLD);
        spaceBadge.setBackgroundResource(R.drawable.bg_pill_blue);
        spaceBadge.setPadding(dp(8), dp(3), dp(8), dp(3));
        FrameLayout.LayoutParams spaceBadgeLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.TOP | Gravity.LEFT);
        iconFrame.addView(spaceBadge, spaceBadgeLp);

        // Physical top-right: notification/message count for this exact Clone.
        // It stays absent until a complete, exact packageName+userId snapshot is available.
        final TextView notificationBadge = new TextView(this);
        notificationBadge.setText("");
        notificationBadge.setTextColor(UiPalette.onAccent(this));
        notificationBadge.setTextSize(11f);
        notificationBadge.setTypeface(Typeface.DEFAULT_BOLD);
        notificationBadge.setGravity(Gravity.CENTER);
        notificationBadge.setBackgroundResource(R.drawable.bg_pill_blue);
        notificationBadge.setPadding(dp(7), dp(3), dp(7), dp(3));
        notificationBadge.setVisibility(View.GONE);
        notificationBadge.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        notificationBadge.setContentDescription(null);
        FrameLayout.LayoutParams notificationBadgeLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.TOP | Gravity.RIGHT);
        iconFrame.addView(notificationBadge, notificationBadgeLp);
        buildingNotificationBadgeViews.put(cloneIdentity, notificationBadge);

        // Passive custom-profile marker: the location-pin glyph is visual only, not GPS or location status.
        if (hasCustomProfile) {
            ImageView profileBadge = new ImageView(this);
            profileBadge.setImageResource(R.drawable.ic_vv_settings_location);
            profileBadge.setColorFilter(UiPalette.onAccent(this));
            profileBadge.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
            profileBadge.setPadding(dp(3), dp(3), dp(3), dp(3));
            profileBadge.setBackgroundResource(R.drawable.bg_pill_blue);
            profileBadge.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            profileBadge.setClickable(false);
            profileBadge.setFocusable(false);
            profileBadge.setContentDescription(null);
            FrameLayout.LayoutParams profileLp = new FrameLayout.LayoutParams(
                    dp(20), dp(20), Gravity.BOTTOM | Gravity.RIGHT);
            iconFrame.addView(profileBadge, profileLp);
        }

        iconFrame.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (cleanupJournalUnavailable) {
                    showCleanupJournalUnavailable(item);
                    return;
                }
                CloneStore.CleanupStage currentCleanupStage = getCloneCleanupStage(item);
                if (currentCleanupStage != null) {
                    showPendingCleanupDialog(item, currentCleanupStage);
                    return;
                }
                iconFrame.setEnabled(false);
                launchRepository.launchClone(item.packageName, item.userId, outcome -> {
                    if (isFinishing() || isDestroyed()) return;
                    iconFrame.setEnabled(true);
                    if (outcome == null || !outcome.isLaunched()) {
                        String detail = outcome == null ? "UNKNOWN_LAUNCH_FAILURE"
                                : (outcome.error != null ? outcome.error
                                : outcome.launchResult == null ? "UNKNOWN_LAUNCH_FAILURE"
                                : outcome.launchResult.failure);
                        Toast.makeText(MainActivity.this,
                                (fa ? "اجرای کلون ناموفق بود: " : "Clone launch failed: ") + detail,
                                Toast.LENGTH_LONG).show();
                        return;
                    }
                    showCloneLaunchFeedback(outcome, item.displayName);
                });
            }
        });
        cell.addView(iconFrame);

        LinearLayout labelRow = new LinearLayout(this);
        labelRow.setOrientation(LinearLayout.HORIZONTAL);
        labelRow.setGravity(Gravity.CENTER_VERTICAL);
        labelRow.setPadding(0, dp(4), 0, 0);

        FrameLayout overflowTarget = new FrameLayout(this);
        overflowTarget.setBackground(createSpacesInteractionRipple(14));
        overflowTarget.setMinimumWidth(dp(32));
        overflowTarget.setMinimumHeight(dp(48));
        overflowTarget.setFocusable(true);
        ImageView overflowIcon = new ImageView(this);
        overflowIcon.setImageResource(R.drawable.ic_vv_nav_more_vertical);
        overflowIcon.setColorFilter(UiPalette.muted(getApplicationContext()));
        overflowIcon.setScaleType(ImageView.ScaleType.CENTER);
        overflowIcon.setContentDescription(null);
        overflowTarget.addView(overflowIcon,
                new FrameLayout.LayoutParams(dp(24), dp(24), Gravity.CENTER));
        overflowTarget.setContentDescription(fa
                ? ("تنظیمات " + item.displayName + "، فضای " + item.getSpaceNumber())
                : ("Options for " + item.displayName + ", Space " + item.getSpaceNumber()));
        overflowTarget.setOnClickListener(v -> {
            if (cleanupJournalUnavailable) showCleanupJournalUnavailable(item);
            else {
                CloneStore.CleanupStage currentCleanupStage = getCloneCleanupStage(item);
                if (currentCleanupStage != null) showPendingCleanupDialog(item, currentCleanupStage);
                else showCloneConfigBottomSheet(item);
            }
        });
        labelRow.addView(overflowTarget, new LinearLayout.LayoutParams(dp(32), dp(48)));

        TextView nameTv = new TextView(this);
        nameTv.setText(item.displayName);
        nameTv.setTextSize(11.5f);
        nameTv.setTextColor(UiPalette.textPrimary(getApplicationContext()));
        nameTv.setLineSpacing(dp(2), 1f);
        nameTv.setMinWidth(0);
        nameTv.setMaxLines(2);
        nameTv.setEllipsize(TextUtils.TruncateAt.END);
        nameTv.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        LinearLayout.LayoutParams nameParams = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        labelRow.addView(nameTv, nameParams);

        labelRow.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (cleanupJournalUnavailable) showCleanupJournalUnavailable(item);
                else {
                    CloneStore.CleanupStage currentCleanupStage = getCloneCleanupStage(item);
                    if (currentCleanupStage != null) showPendingCleanupDialog(item, currentCleanupStage);
                    else showCloneConfigBottomSheet(item);
                }
            }
        });
        cell.addView(labelRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        if (cleanupStatusUnknown || cleanupPending) {
            TextView cleanupLabel = new TextView(this);
            cleanupLabel.setText(cleanupStatusUnknown
                    ? (fa ? "وضعیت حذف نامشخص؛ اقدامات مسدود" : "Cleanup state unknown; actions blocked")
                    : (fa ? "حذف نیمه‌تمام · " + cleanupStageLabel(cleanupStage)
                            : "Removal pending · " + cleanupStageLabel(cleanupStage)));
            cleanupLabel.setTextSize(10f);
            cleanupLabel.setTypeface(Typeface.DEFAULT_BOLD);
            cleanupLabel.setTextColor(cleanupStatusUnknown
                    ? UiPalette.error(this) : UiPalette.warning(this));
            cleanupLabel.setGravity(Gravity.CENTER);
            cleanupLabel.setMaxLines(2);
            cleanupLabel.setPadding(dp(3), dp(3), dp(3), dp(3));
            cell.addView(cleanupLabel, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            cell.setContentDescription(cell.getContentDescription() + (cleanupStatusUnknown
                    ? (fa ? "؛ وضعیت حذف نامشخص و اقدامات مسدود" : "; cleanup state unknown and actions blocked")
                    : (fa ? "؛ حذف نیمه‌تمام: " + cleanupStageLabel(cleanupStage)
                            : "; removal pending: " + cleanupStageLabel(cleanupStage))));
        }
        return cell;
    }

    private void showCloneConfigBottomSheet(final CloneStore.CloneEntry item) {
        if (cleanupJournalUnavailable) {
            showCleanupJournalUnavailable(item);
            return;
        }
        CloneStore.CleanupStage pending = getCloneCleanupStage(item);
        if (pending != null) {
            showPendingCleanupDialog(item, pending);
            return;
        }
        final BottomSheetDialog sheet = new BottomSheetDialog(this);
        ScrollView sheetScroll = new ScrollView(this);
        sheetScroll.setFillViewport(true);
        sheetScroll.setClipToPadding(false);
        sheetScroll.setVerticalScrollBarEnabled(false);
        sheetScroll.setLayoutDirection(fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setLayoutDirection(fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);
        root.setBackgroundResource(R.drawable.bg_card_rounded);
        root.setPadding(dp(20), dp(16), dp(20), dp(24));

        LinearLayout identityRow = new LinearLayout(this);
        identityRow.setOrientation(LinearLayout.HORIZONTAL);
        identityRow.setGravity(Gravity.CENTER_VERTICAL);
        identityRow.setLayoutDirection(fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);

        ImageView iconIv = new ImageView(this);
        AppIconLoader.load(this, item.packageName, iconIv, R.drawable.ic_launcher_vault);
        iconIv.setScaleType(ImageView.ScaleType.FIT_CENTER);
        iconIv.setContentDescription(fa ? "نشان برنامه " + item.displayName : item.displayName + " app icon");
        identityRow.addView(iconIv, new LinearLayout.LayoutParams(dp(64), dp(64)));

        LinearLayout infoCol = new LinearLayout(this);
        infoCol.setOrientation(LinearLayout.VERTICAL);
        infoCol.setGravity(fa ? Gravity.RIGHT : Gravity.LEFT);
        infoCol.setPaddingRelative(dp(12), 0, dp(8), 0);

        TextView titleTv = new TextView(this);
        titleTv.setText(item.displayName);
        titleTv.setTextSize(17f);
        titleTv.setTypeface(Typeface.DEFAULT_BOLD);
        titleTv.setTextColor(UiPalette.textPrimary(this));
        titleTv.setLineSpacing(dp(1), 1f);
        titleTv.setGravity(fa ? Gravity.RIGHT : Gravity.LEFT);
        infoCol.addView(titleTv);

        TextView spaceTv = new TextView(this);
        spaceTv.setText(getString(R.string.space_label) + " " + item.getSpaceNumber());
        spaceTv.setTextSize(12f);
        spaceTv.setTextColor(UiPalette.muted(this));
        spaceTv.setPadding(0, dp(3), 0, 0);
        infoCol.addView(spaceTv);

        TextView locSub = new TextView(this);
        locSub.setTextSize(12f);
        locSub.setTextColor(item.mockGpsEnabled
                ? UiPalette.accent(this) : UiPalette.muted(this));
        String savedLocationValue = item.mockGpsEnabled
                ? String.format(java.util.Locale.US, "%.4f, %.4f", item.latitude, item.longitude)
                : getString(R.string.no_location_set);
        locSub.setText(getString(R.string.clone_saved_location, savedLocationValue));
        locSub.setLineSpacing(dp(2), 1f);
        locSub.setPadding(0, dp(3), 0, 0);
        infoCol.addView(locSub);

        if (item.customDeviceEnabled && item.deviceModel != null && !item.deviceModel.isEmpty()) {
            TextView devSub = new TextView(this);
            devSub.setTextSize(12f);
            devSub.setTextColor(UiPalette.success(this));
            devSub.setLineSpacing(dp(2), 1f);
            devSub.setText(getString(R.string.clone_saved_device_identity,
                    item.deviceBrand + " " + item.deviceModel));
            devSub.setLineSpacing(dp(2), 1f);
            devSub.setPadding(0, dp(3), 0, 0);
            infoCol.addView(devSub);
        }

        identityRow.addView(infoCol, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        root.addView(identityRow);

        TextView btnSetLoc = new TextView(this);
        btnSetLoc.setText(getString(R.string.set_location));
        btnSetLoc.setTextColor(UiPalette.onAccent(this));
        btnSetLoc.setTextSize(14f);
        btnSetLoc.setTypeface(Typeface.DEFAULT_BOLD);
        btnSetLoc.setGravity(Gravity.CENTER);
        btnSetLoc.setBackgroundResource(R.drawable.bg_pill_blue);
        btnSetLoc.setPadding(dp(16), dp(10), dp(16), dp(10));
        btnSetLoc.setMinHeight(dp(48));
        btnSetLoc.setMinWidth(dp(48));
        btnSetLoc.setFocusable(true);
        btnSetLoc.setContentDescription(fa
                ? "تنظیم موقعیت برای " + item.displayName
                : "Set location for " + item.displayName);
        LinearLayout.LayoutParams locationLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        locationLp.topMargin = dp(14);
        root.addView(btnSetLoc, locationLp);
        btnSetLoc.setOnClickListener(v -> {
            sheet.dismiss();
            Intent i = new Intent(MainActivity.this, SetLocationActivity.class);
            i.putExtra("pkg", item.packageName);
            i.putExtra("uid", item.userId);
            startActivity(i);
        });

        addSheetActionSection(root, R.string.clone_options_management,
                makeSheetActionBtn(item, R.drawable.ic_vv_action_home, getString(R.string.add_to_home), 0,
                        v -> { sheet.dismiss(); ShortcutHelper.addCloneToHome(MainActivity.this, item); }),
                makeSheetActionBtn(item, R.drawable.ic_vv_action_edit, getString(R.string.rename), 0,
                        v -> { sheet.dismiss(); showRenameDialog(item); }),
                makeSheetActionBtn(item, R.drawable.ic_vv_action_duplicate, getString(R.string.duplicate), 0,
                        v -> { sheet.dismiss(); duplicateCloneWithPreflight(item); }));

        addSheetActionSection(root, R.string.clone_options_profile_access,
                makeSheetActionBtn(item, R.drawable.ic_vv_action_device, getString(R.string.device_identity), 0,
                        v -> { sheet.dismiss(); showPerCloneDeviceIdentityDialog(item); }),
                makeSheetActionBtn(item, R.drawable.ic_vv_action_environment,
                        fa ? "محیط کلون" : "Clone Environment", 0, v -> {
                            sheet.dismiss();
                            Intent intent = new Intent(MainActivity.this, CloneEnvironmentProfileActivity.class);
                            intent.putExtra("pkg", item.packageName);
                            intent.putExtra("uid", item.userId);
                            startActivity(intent);
                        }),
                makeSheetActionBtn(item, R.drawable.ic_vv_action_permissions, getString(R.string.permissions), 0,
                        v -> {
                            sheet.dismiss();
                            Intent i = new Intent(MainActivity.this, PermissionsActivity.class);
                            i.putExtra("pkg", item.packageName);
                            i.putExtra("uid", item.userId);
                            startActivity(i);
                        }));

        addSheetActionSection(root, R.string.clone_options_caution,
                makeSheetActionBtn(item, R.drawable.ic_vv_action_stop, getString(R.string.stop_app), 0, v -> {
                    sheet.dismiss();
                    EngineOperationQueue.submit(
                            () -> {
                                // A previously opened options sheet is not authorization.
                                // Recheck the exact identity inside the shared FIFO immediately
                                // before Engine IPC so a later Stop cannot cross REQUESTED.
                                CloneStore.requireCloneOperational(getApplicationContext(),
                                        item.packageName, item.userId);
                                return Engine.stopClone(item.packageName, item.userId);
                            },
                            (dispatched, failure) -> {
                                if (isFinishing() || isDestroyed()) return;
                                boolean accepted = failure == null && Boolean.TRUE.equals(dispatched);
                                Toast.makeText(MainActivity.this,
                                        accepted
                                                ? (fa ? "درخواست توقف به موتور تحویل شد؛ پایان فرایند قابل تأیید نیست."
                                                      : "The stop request reached the Engine; process termination is not verified.")
                                                : (fa ? "ارسال درخواست توقف ناموفق بود."
                                                      : "Clone stop request could not be submitted."),
                                        Toast.LENGTH_LONG).show();
                            });
                }, true),
                makeSheetActionBtn(item, R.drawable.ic_vv_action_clear, getString(R.string.clear_data), 0,
                        v -> { sheet.dismiss(); confirmClearCloneData(item); }, true),
                makeSheetActionBtn(item, R.drawable.ic_vv_action_delete, getString(R.string.uninstall), 0,
                        v -> { sheet.dismiss(); confirmUninstallClone(item); }, true),
                makeSheetActionBtn(item, R.drawable.ic_vv_action_batch_delete, getString(R.string.batch_uninstall), 0,
                        v -> { sheet.dismiss(); showBatchUninstallDialog(); }, true));

        sheetScroll.addView(root, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        sheet.setContentView(sheetScroll);
        sheet.show();
    }

    private void addSheetActionSection(LinearLayout parent, int titleResource, View... actions) {
        TextView heading = new TextView(this);
        heading.setText(getString(titleResource));
        heading.setTextSize(14f);
        heading.setTypeface(Typeface.DEFAULT_BOLD);
        heading.setTextColor(UiPalette.textPrimary(this));
        heading.setPadding(0, dp(18), 0, dp(8));
        heading.setGravity(fa ? Gravity.RIGHT : Gravity.LEFT);
        heading.setLayoutDirection(fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);
        parent.addView(heading, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        int availableWidth = Math.max(dp(1), getAvailableSpacesContentWidth(48));
        int minimumActionTileWidth = dp(136);
        int columns = Math.max(1, Math.min(3, availableWidth / minimumActionTileWidth));
        int tileWidth = Math.max(dp(112), availableWidth / columns);

        GridLayout grid = new GridLayout(this);
        grid.setColumnCount(columns);
        grid.setUseDefaultMargins(false);
        grid.setLayoutDirection(fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);
        for (View action : actions) {
            if (action == null) continue;
            ViewGroup.LayoutParams raw = action.getLayoutParams();
            if (raw instanceof GridLayout.LayoutParams) {
                ((GridLayout.LayoutParams) raw).width = Math.max(dp(1), tileWidth - dp(8));
            }
            grid.addView(action);
        }
        parent.addView(grid, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
    }

    private View makeSheetActionBtn(CloneStore.CloneEntry item, int iconResource, String label,
                                    int width, View.OnClickListener listener) {
        return makeSheetActionBtn(item, iconResource, label, width, listener, false);
    }

    private View makeSheetActionBtn(CloneStore.CloneEntry item, int iconResource, String label,
                                    int width, View.OnClickListener listener, boolean warning) {
        LinearLayout wrap = new LinearLayout(this);
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setGravity(Gravity.CENTER);
        wrap.setPadding(dp(6), dp(8), dp(6), dp(8));
        wrap.setMinimumHeight(dp(112));
        wrap.setMinimumWidth(dp(48));
        android.graphics.drawable.GradientDrawable tileSurface =
                new android.graphics.drawable.GradientDrawable();
        tileSurface.setColor(warning ? UiPalette.errorSurface(this) : UiPalette.surfaceElevated(this));
        tileSurface.setCornerRadius(dp(18));
        tileSurface.setStroke(dp(1), warning ? UiPalette.error(this) : UiPalette.border(this));
        wrap.setBackground(tileSurface);
        wrap.setElevation(dp(1));
        wrap.setClickable(true);
        wrap.setFocusable(true);
        GridLayout.LayoutParams tileParams = new GridLayout.LayoutParams(
                GridLayout.spec(GridLayout.UNDEFINED),
                GridLayout.spec(GridLayout.UNDEFINED, 1f));
        tileParams.width = Math.max(dp(1), width - dp(8));
        tileParams.height = ViewGroup.LayoutParams.WRAP_CONTENT;
        tileParams.setMargins(dp(4), dp(4), dp(4), dp(4));
        wrap.setLayoutParams(tileParams);

        android.graphics.drawable.GradientDrawable iconSurface =
                new android.graphics.drawable.GradientDrawable();
        iconSurface.setColor(warning ? UiPalette.warningSurface(this) : UiPalette.accentSurface(this));
        iconSurface.setCornerRadius(dp(15));
        iconSurface.setStroke(dp(1), warning ? UiPalette.error(this) : UiPalette.border(this));

        ImageView icon = new ImageView(this);
        icon.setImageResource(iconResource);
        icon.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        icon.setColorFilter(warning ? UiPalette.error(this) : UiPalette.accent(this));
        icon.setPadding(dp(13), dp(13), dp(13), dp(13));
        icon.setBackground(iconSurface);
        wrap.addView(icon, new LinearLayout.LayoutParams(dp(54), dp(54)));

        TextView tv = new TextView(this);
        tv.setText(label);
        tv.setTextSize(12f);
        tv.setTypeface(Typeface.DEFAULT_BOLD);
        tv.setTextColor(warning ? UiPalette.error(this) : UiPalette.textPrimary(this));
        tv.setGravity(Gravity.CENTER);
        tv.setMinHeight(dp(36));
        tv.setPadding(dp(3), dp(6), dp(3), 0);
        wrap.addView(tv);

        String cloneName = item == null || item.displayName == null
                ? (fa ? "Clone" : "Clone") : item.displayName;
        String space = item == null ? "—" : String.valueOf(item.getSpaceNumber());
        wrap.setContentDescription(label + " — " + cloneName + " — "
                + (fa ? "فضای " : "Space ") + space);
        wrap.setOnClickListener(listener);
        return wrap;
    }

    private void duplicateCloneWithPreflight(final CloneStore.CloneEntry item) {
        if (item == null || item.packageName == null || item.packageName.trim().isEmpty()) {
            if (!isFinishing() && !isDestroyed()) {
                Toast.makeText(MainActivity.this,
                        fa ? "مشخصات کلون برای تکثیر معتبر نیست." : "Clone identity is invalid.",
                        Toast.LENGTH_LONG).show();
            }
            return;
        }
        // The app-scoped coordinator completes the transaction even if this Activity closes.
        provisionRepository.createClone(item.packageName, item.displayName, fa, outcome -> {
            if (isFinishing() || isDestroyed()) return;
            if (outcome == null || !outcome.success) {
                Toast.makeText(MainActivity.this,
                        outcome == null
                                ? (fa ? "نتیجهٔ تکثیر مشخص نشد؛ رزروهای معلق را بررسی کنید."
                                      : "The duplication result is unknown; inspect pending reservations.")
                                : outcome.message,
                        Toast.LENGTH_LONG).show();
                return;
            }
            refreshSpaces();
            Toast.makeText(MainActivity.this,
                    fa ? ("کلون در فضای " + outcome.clone.getSpaceNumber() + " تکثیر شد.")
                       : ("Clone duplicated into Space " + outcome.clone.getSpaceNumber() + "."),
                    Toast.LENGTH_SHORT).show();
        });
    }

    private void showRenameDialog(final CloneStore.CloneEntry item) {
        LinearLayout inputSurface = new LinearLayout(this);
        inputSurface.setOrientation(LinearLayout.VERTICAL);
        inputSurface.setPadding(dp(20), dp(12), dp(20), dp(8));
        inputSurface.setBackgroundColor(UiPalette.surface(this));
        inputSurface.setLayoutDirection(fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);

        final EditText et = new EditText(this);
        et.setHint(fa ? "نام جدید Clone" : "New Clone name");
        et.setSingleLine(true);
        et.setMinHeight(dp(48));
        et.setPadding(dp(12), dp(10), dp(12), dp(10));
        et.setTextColor(UiPalette.textPrimary(this));
        et.setHintTextColor(UiPalette.muted(this));
        et.setBackgroundTintList(android.content.res.ColorStateList.valueOf(UiPalette.accent(this)));
        et.setText(item.displayName);
        et.setSelectAllOnFocus(true);
        inputSurface.addView(et, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(getString(R.string.rename))
                .setView(inputSurface)
                .setPositiveButton(fa ? "ذخیره نام" : "Save name", new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int w) {
                        String n = et.getText().toString().trim();
                        if (n.isEmpty()) return;
                        final String previousName = item.displayName;
                        item.displayName = n;
                        repository.upsertClone(item, result -> {
                            if (isFinishing() || isDestroyed()) return;
                            if (!result.isSuccess()) {
                                item.displayName = previousName;
                                Toast.makeText(MainActivity.this,
                                        (fa ? "ذخیره ناموفق بود: " : "Name was not saved: ") + result.getMessage(),
                                        Toast.LENGTH_LONG).show();
                                return;
                            }
                            refreshSpaces();
                        });
                    }
                })
                .setNegativeButton(fa ? "انصراف" : "Cancel", null)
                .create();
        dialog.show();
        if (dialog.getWindow() != null) {
            dialog.getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(
                    UiPalette.surface(this)));
        }
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(UiPalette.accent(this));
        dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setTextColor(UiPalette.textSecondary(this));
        et.requestFocus();
    }

    private void showPerCloneDeviceIdentityDialog(final CloneStore.CloneEntry item) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(16), dp(20), dp(12));

        final String[] presets = {
            fa ? "سفارشی" : "Custom",
            "Samsung | SM-S928B (Galaxy S24 Ultra)",
            "Samsung | SM-A546E (Galaxy A54 5G)",
            "Xiaomi | 23078PND5G (Xiaomi 13T Pro)",
            "Google | Pixel 8 Pro",
            "OnePlus | CPH2449 (OnePlus 11)",
            "Desktop | Web Browser Session"
        };

        final EditText brandEt = new EditText(this);
        brandEt.setHint(fa ? "برند (مثلاً Samsung)" : "Brand (e.g. Samsung)");
        brandEt.setSingleLine(true);
        brandEt.setMinHeight(dp(48));
        brandEt.setText(item.deviceBrand.isEmpty() ? "Samsung" : item.deviceBrand);
        box.addView(brandEt);

        final EditText modelEt = new EditText(this);
        modelEt.setHint(fa ? "مدل دستگاه در نشست‌ها (مثلاً Galaxy S24 Ultra)" : "Session Device Model (e.g. Galaxy S24 Ultra)");
        modelEt.setSingleLine(true);
        modelEt.setMinHeight(dp(48));
        modelEt.setText(item.deviceModel);
        box.addView(modelEt);

        for (int i = 1; i < presets.length; i++) {
            final String p = presets[i];
            TextView chip = makePillChip(p, "#F3F4F6", "#1F2937");
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            lp.topMargin = dp(10);
            chip.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    String[] parts = p.split("\\|");
                    brandEt.setText(parts[0].trim());
                    modelEt.setText(parts[1].trim());
                }
            });
            box.addView(chip, lp);
        }

        new AlertDialog.Builder(this)
                .setTitle(fa ? ("پروفایل دستگاه برای " + item.displayName + " (فضای " + item.getSpaceNumber() + ")")
                             : ("Device profile for " + item.displayName))
                .setView(box)
                .setPositiveButton(fa ? "ذخیره اطلاعات پروفایل" : "Save Profile Metadata", new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int w) {
                        final boolean previousEnabled = item.customDeviceEnabled;
                        final String previousBrand = item.deviceBrand;
                        final String previousModel = item.deviceModel;
                        item.customDeviceEnabled = true;
                        item.deviceBrand = brandEt.getText().toString().trim();
                        item.deviceModel = modelEt.getText().toString().trim();
                        repository.upsertClone(item, result -> {
                            if (isFinishing() || isDestroyed()) return;
                            if (!result.isSuccess()) {
                                item.customDeviceEnabled = previousEnabled;
                                item.deviceBrand = previousBrand;
                                item.deviceModel = previousModel;
                                Toast.makeText(MainActivity.this,
                                        (fa ? "ذخیره پروفایل ناموفق بود: " : "Profile metadata was not saved: ")
                                                + result.getMessage(),
                                        Toast.LENGTH_LONG).show();
                                return;
                            }
                            refreshSpaces();
                            Toast.makeText(MainActivity.this,
                                    fa ? "اطلاعات پروفایل ذخیره شد؛ موتور فعلی آن را روی کلون اعمال نمی‌کند."
                                       : "Profile metadata saved; the current engine does not apply it to this clone.",
                                    Toast.LENGTH_SHORT).show();
                        });
                    }
                })
                .setNeutralButton(fa ? "استفاده از پروفایل سراسری ذخیره‌شده" : "Use Saved Global Profile", new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int w) {
                        final boolean previousEnabled = item.customDeviceEnabled;
                        item.customDeviceEnabled = false;
                        repository.upsertClone(item, result -> {
                            if (isFinishing() || isDestroyed()) return;
                            if (!result.isSuccess()) {
                                item.customDeviceEnabled = previousEnabled;
                                Toast.makeText(MainActivity.this,
                                        (fa ? "ذخیره تنظیمات ناموفق بود: " : "Settings were not saved: ")
                                                + result.getMessage(),
                                        Toast.LENGTH_LONG).show();
                            } else {
                                refreshSpaces();
                            }
                        });
                    }
                })
                .setNegativeButton(fa ? "بستن" : "Close", null)
                .show();
    }

    private void showConfirmationDialog(AlertDialog dialog, boolean destructive) {
        dialog.show();
        if (dialog.getWindow() != null) {
            dialog.getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(
                    UiPalette.surface(this)));
            dialog.getWindow().getDecorView().setLayoutDirection(
                    fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);
        }
        int alertTitleId = getResources().getIdentifier("alertTitle", "id", "android");
        TextView title = alertTitleId == 0 ? null : dialog.findViewById(alertTitleId);
        if (title != null) title.setTextColor(UiPalette.textPrimary(this));
        TextView message = dialog.findViewById(android.R.id.message);
        if (message != null) {
            message.setTextColor(UiPalette.textSecondary(this));
            message.setLineSpacing(dp(2), 1f);
        }
        android.widget.Button positive = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
        if (positive != null) {
            positive.setMinHeight(dp(48));
            positive.setAllCaps(false);
            positive.setTextColor(destructive ? UiPalette.error(this) : UiPalette.accent(this));
        }
        android.widget.Button negative = dialog.getButton(AlertDialog.BUTTON_NEGATIVE);
        if (negative != null) {
            negative.setMinHeight(dp(48));
            negative.setAllCaps(false);
            negative.setTextColor(UiPalette.textSecondary(this));
        }
        android.widget.Button neutral = dialog.getButton(AlertDialog.BUTTON_NEUTRAL);
        if (neutral != null) {
            neutral.setMinHeight(dp(48));
            neutral.setAllCaps(false);
            neutral.setTextColor(UiPalette.textSecondary(this));
        }
    }

    private void showBatchUninstallDialog() {
        if (cleanupJournalUnavailable) {
            Toast.makeText(this,
                    fa ? "وضعیت Journal حذف قابل تأیید نیست؛ حذف گروهی مسدود شد."
                       : "Cleanup journal state is unavailable; batch uninstall is blocked.",
                    Toast.LENGTH_LONG).show();
            return;
        }
        repository.loadClones(result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess() || result.getValue() == null) {
                Toast.makeText(this, fa ? "فهرست کلون‌ها قابل خواندن نیست؛ حذف گروهی متوقف شد."
                        : "Clone registry could not be read; batch uninstall was stopped.", Toast.LENGTH_LONG).show();
                return;
            }
            final List<CloneStore.CloneEntry> all = result.getValue();
            if (all.isEmpty()) return;
            String[] labels = new String[all.size()];
            final boolean[] checked = new boolean[all.size()];
            for (int i = 0; i < all.size(); i++) {
                CloneStore.CloneEntry e = all.get(i);
                labels[i] = e.displayName + " (" + getString(R.string.space_label) + " " + e.getSpaceNumber() + ")";
            }
            AlertDialog dialog = new AlertDialog.Builder(this)
                    .setTitle(getString(R.string.batch_uninstall))
                    .setMultiChoiceItems(labels, checked, (d, which, isChecked) -> checked[which] = isChecked)
                    .setPositiveButton(getString(R.string.uninstall), (d, w) -> {
                        int selected = 0;
                        for (boolean value : checked) if (value) selected++;
                        if (selected == 0) return;
                        confirmBatchUninstall(all, checked, selected);
                    })
                    .setNegativeButton(fa ? "انصراف" : "Cancel", null)
                    .create();
        showConfirmationDialog(dialog, false);
        });
    }

    // Counts: [completed, Engine UNKNOWN (no uninstall dispatched), Engine uninstall failures,
    //          cleanup-intent/journal failures (no uninstall dispatched), profile/registry failures].
    private void runBatchUninstall(List<CloneStore.CloneEntry> all, boolean[] checked,
                                   int index, int[] counts) {
        if (isFinishing() || isDestroyed()) return;
        int next = index;
        while (next < all.size() && !checked[next]) next++;
        if (next >= all.size()) {
            String summary = fa
                    ? ("حذف گروهی پایان یافت. حذف کامل: " + counts[0] + "، وضعیت نامشخص موتور (بدون اجرای حذف): "
                            + counts[1] + "، خطای حذف موتور: " + counts[2]
                            + "، خطای ثبت درخواست حذف (بدون اجرای حذف): " + counts[3]
                            + "، خطای پاک‌سازی پروفایل/ثبت فهرست: " + counts[4])
                    : ("Batch uninstall finished. Completed: " + counts[0]
                            + ", unknown Engine state (no uninstall dispatched): " + counts[1]
                            + ", Engine uninstall failures: " + counts[2]
                            + ", cleanup-intent/journal failures (no uninstall dispatched): " + counts[3]
                            + ", profile/registry cleanup failures: " + counts[4]);
            if (counts[2] > 0) {
                summary += fa
                        ? " در تلاش‌های ناموفق موتور ممکن است بخشی از داده‌ها حذف شده باشد؛ پیش از تلاش دوباره همان Clone را بررسی کنید."
                        : " A failed Engine uninstall may have partially removed data; inspect that exact Clone before retrying.";
            }
            Toast.makeText(this, summary, Toast.LENGTH_LONG).show();
            refreshSpaces();
            return;
        }
        CloneStore.CloneEntry entry = all.get(next);
        final int nextIndex = next + 1;
        EngineOperationQueue.submit(
                () -> requestExactCloneUninstall(entry),
                (removed, engineFailure) -> {
                    if (engineFailure != null || removed == null
                            || removed == CloneUninstallDispatch.ENGINE_UNKNOWN
                            || removed == CloneUninstallDispatch.ENGINE_FAILED) {
                        if (isFinishing() || isDestroyed()) return;
                        if (engineFailure != null || removed == null) counts[3]++;
                        else if (removed == CloneUninstallDispatch.ENGINE_UNKNOWN) counts[1]++;
                        else counts[2]++;
                        runBatchUninstall(all, checked, nextIndex, counts);
                        return;
                    }
                    // Persist Engine-confirmed removal before checking Activity lifecycle.
                    repository.resumeCloneCleanup(entry.packageName, entry.userId, result -> {
                        if (result.isSuccess()) counts[0]++;
                        else counts[4]++;
                        if (isFinishing() || isDestroyed()) return;
                        runBatchUninstall(all, checked, nextIndex, counts);
                    });
                });
    }

    private CloneUninstallDispatch requestExactCloneUninstall(CloneStore.CloneEntry item)
            throws Exception {
        // Persist the exact identity before any Engine operation; this is also idempotent on retry.
        CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId);
        Engine.CloneInstallState state = Engine.getCloneInstallState(item.packageName, item.userId);
        if (state == Engine.CloneInstallState.UNKNOWN) return CloneUninstallDispatch.ENGINE_UNKNOWN;
        if (state == Engine.CloneInstallState.ABSENT) return CloneUninstallDispatch.ALREADY_ABSENT;
        return Engine.uninstallClone(item.packageName, item.userId)
                ? CloneUninstallDispatch.UNINSTALLED : CloneUninstallDispatch.ENGINE_FAILED;
    }

    private String formatCloneTargetIdentity(CloneStore.CloneEntry item) {
        String displayName = item.displayName == null || item.displayName.trim().isEmpty()
                ? item.packageName : item.displayName.trim();
        return fa
                ? ("برنامه: " + displayName + "\nشناسه بسته: " + item.packageName
                        + "\nشماره فضا: " + item.getSpaceNumber())
                : ("App: " + displayName + "\nPackage: " + item.packageName
                        + "\nSpace: " + item.getSpaceNumber());
    }

    private void confirmClearCloneData(final CloneStore.CloneEntry item) {
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(fa ? "پاک‌سازی دائمی داده‌های Clone؟" : "Permanently clear Clone data?")
                .setMessage(fa
                        ? (formatCloneTargetIdentity(item) + "\n\nاین عملیات قابل بازگشت نیست. داده‌های داخلی برنامه، پایگاه‌های داده، تنظیمات، فایل‌های اختصاصی و مسیرهای Android/data و Android/obb برای همین برنامه و همین Space حذف یا بازنشانی می‌شوند. اطلاعات ورود، نشست‌ها و فایل‌های توسعه‌ای ذخیره‌شده در این مسیرها ممکن است از بین بروند. این عملیات APK و رکورد فهرست Clone را حذف نمی‌کند. موتور نبودن پوشه‌های دادهٔ مدیریت‌شده را بررسی می‌کند، اما این بررسی تضمین پاک‌سازی امن و غیرقابل‌بازیابی نیست؛ پیش از ادامه از داده‌های ضروری نسخهٔ پشتیبان مستقل تهیه کنید.")
                        : (formatCloneTargetIdentity(item) + "\n\nThis action cannot be undone. It clears this app's private data, databases, preferences, app-specific files, and the package/user-scoped Android/data and potential Android/obb locations for this Space. Saved sign-ins and sessions, as well as expansion files stored there, may be lost. It does not uninstall the APK or remove the Clone registry entry. The Engine checks the managed data directories for absence, but this is not a forensic secure-erasure guarantee; make an independent backup of anything important before continuing."))
                .setNegativeButton(fa ? "انصراف" : "Cancel", null)
                .setPositiveButton(fa ? "پاک‌سازی داده‌ها" : "Clear Clone data", (ignoredDialog, which) -> {
                    EngineOperationQueue.submit(
                            () -> {
                                CloneStore.requireCloneOperational(getApplicationContext(),
                                        item.packageName, item.userId);
                                return Engine.clearCloneData(item.packageName, item.userId);
                            },
                            (dispatched, failure) -> {
                                if (isFinishing() || isDestroyed()) return;
                                boolean accepted = failure == null && Boolean.TRUE.equals(dispatched);
                                Toast.makeText(MainActivity.this,
                                        accepted
                                                ? (fa ? "موتور بازنشانی داده‌ها و ساخت پوشه‌های لازم را موفق گزارش کرد؛ پاک‌سازی امن و غیرقابل‌بازیابی مستقلاً تأیید نشده است."
                                                      : "The Engine reported the data reset and required directories recreated; forensic erasure is not independently verified.")
                                                : (fa ? "بازنشانی کامل تأیید نشد؛ ممکن است بخشی از داده‌های Clone قبلاً حذف شده باشد. پیش از تلاش دوباره وضعیت آن را بررسی کنید."
                                                       : "A complete reset was not confirmed; some Clone data may already have been removed. Inspect the Clone before retrying."),
                                        Toast.LENGTH_LONG).show();
                            });
                })
                .create();
        showConfirmationDialog(dialog, true);
    }

    private void confirmUninstallClone(final CloneStore.CloneEntry item) {
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(fa ? "حذف دائمی Clone؟" : "Permanently uninstall this Clone?")
                .setMessage(fa
                        ? (formatCloneTargetIdentity(item) + "\n\nبرنامهٔ مجازی از این Space حذف می‌شود و داده‌های اختصاصی آن، از جمله اطلاعات ورود، نشست‌ها، پایگاه‌های داده و فایل‌های مسیرهای Android/data و Android/obb ممکن است برای همیشه از دست بروند. نبودن پوشه‌های دادهٔ مدیریت‌شده بررسی می‌شود، اما این بررسی تضمین پاک‌سازی امن و غیرقابل‌بازیابی نیست. این عملیات قابل بازگشت نیست؛ پیش از ادامه از اطلاعات ضروری نسخهٔ پشتیبان مستقل تهیه کنید.")
                        : (formatCloneTargetIdentity(item) + "\n\nThe virtual app will be removed from this Space. Its private data, including sign-ins, sessions, databases, Android/data files, and potential Android/obb expansion files, may be permanently lost. The Engine checks the managed data directories but does not provide a forensic secure-erasure guarantee. This cannot be undone; independently back up important information before continuing."))
                .setNegativeButton(fa ? "انصراف" : "Cancel", null)
                .setPositiveButton(fa ? "حذف Clone" : "Uninstall Clone",
                        (ignoredDialog, which) -> executeCloneUninstall(item))
                .create();
        showConfirmationDialog(dialog, true);
    }

    private void executeCloneUninstall(final CloneStore.CloneEntry item) {
        EngineOperationQueue.submit(
                () -> requestExactCloneUninstall(item),
                (dispatch, engineFailure) -> {
                    if (engineFailure != null || dispatch == null
                            || dispatch == CloneUninstallDispatch.ENGINE_UNKNOWN
                            || dispatch == CloneUninstallDispatch.ENGINE_FAILED) {
                        if (!isFinishing() && !isDestroyed()) {
                            String message;
                            if (engineFailure != null || dispatch == null) {
                                message = fa
                                        ? "ثبت یا خواندن درخواست حذف ناموفق بود؛ هیچ درخواست حذف تازه‌ای به Engine ارسال نشد و رکورد کلون حفظ شد."
                                        : "The cleanup intent could not be persisted/read; no new Engine uninstall was dispatched and the Clone record was preserved.";
                            } else if (dispatch == CloneUninstallDispatch.ENGINE_UNKNOWN) {
                                message = fa
                                        ? "وضعیت Engine نامشخص است؛ هیچ حذف جدیدی اجرا نشد و رکورد کلون و شناسه حفظ شدند."
                                        : "Engine state is unknown; no uninstall was dispatched and the Clone record and ID were preserved.";
                            } else {
                                message = fa
                                        ? "حذف از موتور تأیید نشد؛ رکورد کلون حفظ شد. ممکن است بخشی از داده‌ها قبلاً حذف شده باشد."
                                        : "Engine uninstall was not confirmed; the Clone record was preserved. Some data may already have been removed.";
                            }
                            Toast.makeText(MainActivity.this, message, Toast.LENGTH_LONG).show();
                        }
                        refreshSpaces();
                        return;
                    }
                    // Complete the Registry transaction even if the Activity has closed.
                    repository.resumeCloneCleanup(item.packageName, item.userId, result -> {
                        if (isFinishing() || isDestroyed()) return;
                        if (!result.isSuccess()) {
                            boolean engineUnconfirmed = result.getFailure()
                                    == AsyncCloneRepository.Failure.ENGINE_STATE_UNCONFIRMED;
                            Toast.makeText(MainActivity.this,
                                    engineUnconfirmed
                                            ? (fa ? "وضعیت Engine و نبودن همهٔ مسیرهای داده دوباره تأیید نشد؛ رکورد کلون و شناسه حفظ شده‌اند. پس از بررسی وضعیت، حذف را دوباره امتحان کنید."
                                                  : "Engine absence and all managed data paths could not be re-confirmed; the Clone record and ID remain reserved. Inspect the state, then retry uninstall.")
                                            : (fa ? "پاک‌سازی تنظیمات اختصاصی یا ثبت نهایی حذف کامل نشد؛ رکورد کلون برای جلوگیری از تخصیص دوباره شناسه حفظ شده است."
                                                  : "Clone profile/readback cleanup or final retirement is incomplete; the Clone record remains reserved to prevent ID reuse."),
                                    Toast.LENGTH_LONG).show();
                        }
                        refreshSpaces();
                    });
                });
    }

    private void confirmBatchUninstall(final List<CloneStore.CloneEntry> all,
                                       final boolean[] checked, int selectedCount) {
        StringBuilder targets = new StringBuilder();
        for (int i = 0; i < all.size(); i++) {
            if (!checked[i]) continue;
            CloneStore.CloneEntry entry = all.get(i);
            if (targets.length() > 0) targets.append("\n");
            String displayName = entry.displayName == null || entry.displayName.trim().isEmpty()
                    ? entry.packageName : entry.displayName.trim();
            targets.append("• ").append(displayName)
                    .append(" — ").append(fa ? "بسته: " : "Package: ").append(entry.packageName)
                    .append(" — ").append(fa ? "فضای " : "Space ").append(entry.getSpaceNumber());
        }
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(fa ? "تأیید نهایی حذف گروهی" : "Final confirmation for batch uninstall")
                .setMessage((fa
                        ? ("تعداد " + selectedCount + " کلون انتخاب شده است. حذف برنامه‌ها و داده‌های اختصاصی آن‌ها از جمله ورودها، نشست‌ها، پایگاه‌های داده و فایل‌های مسیرهای Android/data و Android/obb ممکن است دائمی باشد. موتور پوشه‌های دادهٔ مدیریت‌شده را بررسی می‌کند، اما پاک‌سازی امن و غیرقابل‌بازیابی را تضمین نمی‌کند. این عملیات قابل بازگشت نیست.\n\n")
                        : (selectedCount + " Clones are selected. Their app data, including sign-ins, sessions, databases, Android/data files, and potential Android/obb expansion files, may be permanently lost. The Engine checks managed data directories but does not provide a forensic secure-erasure guarantee. This action cannot be undone.\n\n"))
                        + targets)
                .setNegativeButton(fa ? "انصراف" : "Cancel", null)
                .setPositiveButton(fa ? "تأیید حذف همه" : "Confirm uninstall", (ignoredDialog, which) -> {
                    Toast.makeText(this, fa ? "حذف گروهی آغاز شد..." : "Batch uninstall started...",
                            Toast.LENGTH_SHORT).show();
                    runBatchUninstall(all, checked, 0, new int[]{0, 0, 0, 0, 0});
                })
                .create();
        showConfirmationDialog(dialog, true);
    }

    private TextView makePillChip(String text, String bgHex, String fgHex) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextSize(12f);
        tv.setTypeface(Typeface.DEFAULT_BOLD);
        tv.setTextColor(UiPalette.fromLegacyHex(getApplicationContext(), fgHex));
        tv.setBackgroundResource(R.drawable.bg_pill_lightblue);
        tv.getBackground().setTint(UiPalette.fromLegacyHex(getApplicationContext(), bgHex));
        tv.setPadding(dp(12), dp(7), dp(12), dp(7));
        return tv;
    }

    

private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
