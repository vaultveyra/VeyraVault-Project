package com.veyravault.space.ui;

import android.app.AlertDialog;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import com.veyravault.space.R;
import com.veyravault.space.core.AsyncCloneRepository;
import com.veyravault.space.core.CloneStore;
import com.veyravault.space.core.LocaleHelper;
import com.veyravault.space.core.ProfileSettings;
import com.veyravault.space.core.ProfileResolver;
import com.veyravault.space.core.ProfileRuntimeApplier;
import com.veyravault.space.core.VirtualHookManager;

public class GlobalEnvironmentActivity extends BaseActivity {
    private AsyncCloneRepository repository;
    private com.veyravault.space.core.AsyncLocationHookRepository hookRepository;
    private boolean fa;
    private boolean profileLoaded;
    private boolean locationProfileLoaded;
    private boolean masterGpsLoaded;
    private boolean loadFailed;
    private CloneStore.GlobalEnvConfig config;
    private ProfileSettings globalProfile;
    private CheckBox globalLocationInherit;
    private CheckBox globalLocationEnabled;
    private EditText globalLatitudeEt;
    private EditText globalLongitudeEt;
    private EditText globalLocaleEt;
    private EditText globalTimeZoneEt;
    private TextView globalLocaleEffective;
    private TextView globalTimeZoneEffective;
    private Button saveGlobalLocaleButton;
    private Button resetGlobalLocaleButton;
    private Button saveGlobalTimeZoneButton;
    private Button resetGlobalTimeZoneButton;
    private boolean globalProfileFieldsBusy;
    private TextView resetGlobalLocationButton;
    private CheckBox enableGlobal;
    private EditText brandEt;
    private EditText modelEt;
    private EditText countryEt;
    private EditText simOpEt;
    private CheckBox masterGps;
    private Button saveButton;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        fa = LocaleHelper.isPersian(this);
        repository = AsyncCloneRepository.getInstance(getApplicationContext());
        hookRepository = com.veyravault.space.core.AsyncLocationHookRepository.getInstance(getApplicationContext());
        config = new CloneStore.GlobalEnvConfig();
        buildContent();
        setContentView(contentView);
        setControlsEnabled(false);
        loadSettings();
    }


    private void buildContent() {
        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(UiPalette.page(this));
        sv.setClipToPadding(false);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(UiPalette.page(this));
        root.setPadding(dp(16), dp(12), dp(16), dp(28));
        sv.addView(root);

        String pageDescription = fa
                ? "این صفحه فقط برای کلید اصلی موقعیت و تنظیمات قدیمی سازگار است؛ تمام فیلدهای پروفایل سراسری را از گزینه «پروفایل کامل محیط» مدیریت کنید. مدل دستگاه، کشور و اپراتور در این نسخه فقط اطلاعات ذخیره‌شده‌اند و توسط موتور روی کلون‌ها اعمال نمی‌شوند. موقعیت هر کلون جداگانه و با API محدود به بسته و کاربر مجازی تنظیم می‌شود. این گزینه محدودیت منطقه‌ای سرویس‌های دیگر را دور نمی‌زند."
                : "This page is limited to the Master Location switch and legacy-compatible controls; use Complete Environment Profile for the full Global field registry. Device model, country and operator are stored metadata only and are not applied to clones. Clone locations use the Engine's package- and virtual-user-scoped API. This setting does not bypass third-party regional restrictions.";
        root.addView(createVeyraDetailHeader(fa,
                fa ? "کنترل پیشرفته موقعیت و اطلاعات قدیمی" : "Advanced Location & Legacy Metadata",
                pageDescription));

        // The canonical locale/time-zone profile section retains its two field-level transactions.
        root.addView(buildGlobalLocaleTimeZoneSection());

        LinearLayout metadataCard = createEnvironmentCard();
        addEnvironmentCardHeading(metadataCard,
                fa ? "اطلاعات ذخیره‌شده دستگاه" : "Saved Device Metadata",
                fa ? "این مقادیر فقط Metadata هستند و در این نسخه روی برنامه‌های Clone اعمال نمی‌شوند."
                   : "These values are metadata only; this release does not apply them inside cloned apps.");

        enableGlobal = new CheckBox(this);
        enableGlobal.setText(fa ? "ذخیره پروفایل سراسری دستگاه (فقط اطلاعات)"
                : "Save Global Device Profile (Metadata Only)");
        enableGlobal.setTextColor(UiPalette.textPrimary(this));
        enableGlobal.setButtonTintList(veyraSelectionTint());
        enableGlobal.setChecked(config.enabled);
        metadataCard.addView(enableGlobal);

        brandEt = new EditText(this);
        brandEt.setHint(fa ? "برند (مثلاً samsung)" : "Brand (e.g. samsung)");
        brandEt.setText(config.brand);
        styleEnvironmentInput(brandEt);
        metadataCard.addView(brandEt, environmentInputParams());

        modelEt = new EditText(this);
        modelEt.setHint(fa ? "مدل دستگاه (مثلاً SM-S928B)" : "Model (e.g. SM-S928B)");
        modelEt.setText(config.model);
        styleEnvironmentInput(modelEt);
        metadataCard.addView(modelEt, environmentInputParams());

        countryEt = new EditText(this);
        countryEt.setHint(fa ? "کد کشور ISO (us, de, ae, tr, gb)" : "Country ISO (us, de, ae, tr, gb)");
        countryEt.setText(config.countryIso);
        styleEnvironmentInput(countryEt);
        metadataCard.addView(countryEt, environmentInputParams());

        simOpEt = new EditText(this);
        simOpEt.setHint(fa ? "کد اپراتور سیم‌کارت MCC/MNC (مثلاً 310260)" : "SIM MCC/MNC (e.g. 310260 for US T-Mobile)");
        simOpEt.setText(config.simOperator);
        styleEnvironmentInput(simOpEt);
        metadataCard.addView(simOpEt, environmentInputParams());

        TextView presetTitle = new TextView(this);
        presetTitle.setText(fa ? "پروفایل‌های آماده جهانی" : "One-Tap Global Presets");
        presetTitle.setTypeface(Typeface.DEFAULT_BOLD);
        presetTitle.setTextSize(14f);
        presetTitle.setTextColor(UiPalette.textSecondary(this));
        presetTitle.setPadding(0, dp(18), 0, dp(8));
        metadataCard.addView(presetTitle);

        String[][] presets = {
                {"🇺🇸 Samsung Galaxy S24 Ultra (USA / T-Mobile)", "samsung", "SM-S928B", "us", "310260"},
                {"🇩🇪 Google Pixel 8 Pro (Germany / Telekom)", "google", "Pixel 8 Pro", "de", "26201"},
                {"🇦🇪 Samsung Galaxy S23 Ultra (UAE / Etisalat)", "samsung", "SM-S918B", "ae", "42402"},
                {"🇹🇷 Xiaomi 14 Pro (Turkey / Turkcell)", "Xiaomi", "23116PN5BC", "tr", "28601"}
        };
        for (final String[] preset : presets) {
            Button button = new Button(this);
            button.setAllCaps(false);
            button.setText(preset[0]);
            styleVeyraSecondaryAction(button);
            LinearLayout.LayoutParams presetParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            presetParams.topMargin = dp(6);
            button.setOnClickListener(v -> {
                brandEt.setText(preset[1]);
                modelEt.setText(preset[2]);
                countryEt.setText(preset[3]);
                simOpEt.setText(preset[4]);
            });
            metadataCard.addView(button, presetParams);
        }
        root.addView(metadataCard);

        LinearLayout masterCard = createEnvironmentCard();
        addEnvironmentCardHeading(masterCard,
                fa ? "کلید اصلی موقعیت مجازی" : "Master Mock GPS",
                fa ? "این کلید، کنترل اصلی و مستقل فعال‌سازی موقعیت مجازی است."
                   : "This is the existing global master switch for virtual location.");
        masterGps = new CheckBox(this);
        masterGps.setText(fa ? "فعال‌سازی موقعیت مکانی مجازی (Master Mock GPS)"
                : "Enable Master Mock GPS");
        masterGps.setTextColor(UiPalette.textPrimary(this));
        masterGps.setButtonTintList(veyraSelectionTint());
        masterGps.setMinHeight(dp(48));
        masterGps.setPadding(0, dp(8), 0, dp(8));
        masterCard.addView(masterGps);
        root.addView(masterCard);

        LinearLayout locationCard = createEnvironmentCard();
        addEnvironmentCardHeading(locationCard,
                fa ? "پیش‌فرض موقعیت مکانی سراسری" : "Global Location Defaults",
                fa ? "اولویت هر فیلد: تنظیم اختصاصی کلون، سپس این پروفایل سراسری، سپس مقدار امن سیستم. Master Mock GPS کلید قطع‌کننده اصلی است."
                   : "Per-field priority: Clone override, then this Global profile, then the safe system default. Master Mock GPS remains the global kill switch.");

        globalLocationInherit = new CheckBox(this);
        globalLocationInherit.setText(fa
                ? "استفاده از پیش‌فرض امن سیستم (بدون Override سراسری)"
                : "Inherit Safe Isolated Default (no Global override)");
        globalLocationInherit.setTextColor(UiPalette.textPrimary(this));
        globalLocationInherit.setButtonTintList(veyraSelectionTint());
        globalLocationInherit.setMinHeight(dp(48));
        globalLocationInherit.setOnCheckedChangeListener(
                (button, checked) -> updateGlobalLocationControls());
        locationCard.addView(globalLocationInherit);

        globalLocationEnabled = new CheckBox(this);
        globalLocationEnabled.setText(fa
                ? "فعال‌سازی پیش‌فرض موقعیت برای کلون‌های بدون Override"
                : "Enable location by default for clones without an override");
        globalLocationEnabled.setTextColor(UiPalette.textPrimary(this));
        globalLocationEnabled.setButtonTintList(veyraSelectionTint());
        globalLocationEnabled.setMinHeight(dp(48));
        globalLocationEnabled.setOnCheckedChangeListener((button, checked) -> {
            if (checked && globalLocationInherit.isChecked()) {
                globalLocationInherit.setChecked(false);
            }
        });
        locationCard.addView(globalLocationEnabled);

        globalLatitudeEt = new EditText(this);
        globalLatitudeEt.setSingleLine(true);
        globalLatitudeEt.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL
                | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED);
        globalLatitudeEt.setHint(fa ? "عرض جغرافیایی سراسری (از ‎-90 تا 90)" : "Global latitude (-90 to 90)");
        styleEnvironmentInput(globalLatitudeEt);
        locationCard.addView(globalLatitudeEt, environmentInputParams());

        globalLongitudeEt = new EditText(this);
        globalLongitudeEt.setSingleLine(true);
        globalLongitudeEt.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL
                | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED);
        globalLongitudeEt.setHint(fa ? "طول جغرافیایی سراسری (از ‎-180 تا 180)" : "Global longitude (-180 to 180)");
        styleEnvironmentInput(globalLongitudeEt);
        locationCard.addView(globalLongitudeEt, environmentInputParams());

        resetGlobalLocationButton = new TextView(this);
        resetGlobalLocationButton.setText(fa
                ? "پاک‌کردن پیش‌فرض‌های موقعیت سراسری و بازگشت به سیستم"
                : "Clear Global location defaults (inherit Safe Isolated Default)");
        resetGlobalLocationButton.setTextColor(UiPalette.accent(this));
        resetGlobalLocationButton.setTextSize(13f);
        resetGlobalLocationButton.setGravity(android.view.Gravity.CENTER);
        resetGlobalLocationButton.setMinHeight(dp(48));
        resetGlobalLocationButton.setPadding(dp(10), dp(8), dp(10), dp(8));
        resetGlobalLocationButton.setBackground(roundEnvironmentSurface(
                UiPalette.accentSurface(this), UiPalette.border(this)));
        resetGlobalLocationButton.setOnClickListener(v -> resetGlobalLocation());
        LinearLayout.LayoutParams resetParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        resetParams.topMargin = dp(10);
        locationCard.addView(resetGlobalLocationButton, resetParams);

        saveButton = new Button(this);
        saveButton.setText(fa ? "ذخیره پروفایل و همگام‌سازی موقعیت کلون‌ها"
                : "Save Profile & Sync Clone Locations");
        styleVeyraPrimaryAction(saveButton);
        saveButton.setOnClickListener(v -> saveSettings());
        LinearLayout.LayoutParams saveParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        saveParams.topMargin = dp(14);
        locationCard.addView(saveButton, saveParams);
        root.addView(locationCard);

        contentView = sv;
    }

    private LinearLayout createEnvironmentCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(18), dp(16), dp(18), dp(18));
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(UiPalette.surfaceElevated(this));
        surface.setCornerRadius(dp(20));
        surface.setStroke(dp(1), UiPalette.border(this));
        card.setBackground(surface);
        card.setElevation(dp(2));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.bottomMargin = dp(14);
        card.setLayoutParams(params);
        return card;
    }

    private void addEnvironmentCardHeading(LinearLayout card, String titleText, String subtitleText) {
        TextView title = new TextView(this);
        title.setText(titleText);
        title.setTextSize(16f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(UiPalette.textPrimary(this));
        card.addView(title);

        TextView subtitle = new TextView(this);
        subtitle.setText(subtitleText);
        subtitle.setTextSize(12f);
        subtitle.setTextColor(UiPalette.textSecondary(this));
        subtitle.setLineSpacing(dp(2), 1f);
        subtitle.setPadding(0, dp(5), 0, dp(12));
        card.addView(subtitle);
    }

    private void styleEnvironmentInput(EditText input) {
        input.setTextColor(UiPalette.textPrimary(this));
        input.setHintTextColor(UiPalette.muted(this));
        input.setSingleLine(true);
        input.setTextSize(14f);
        input.setPadding(dp(14), dp(10), dp(14), dp(10));
        input.setMinHeight(dp(48));
        input.setBackground(roundEnvironmentSurface(
                UiPalette.surfaceSecondary(this), UiPalette.border(this)));
    }

    private LinearLayout.LayoutParams environmentInputParams() {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(8);
        return params;
    }

    private android.graphics.drawable.GradientDrawable roundEnvironmentSurface(
            int fill, int stroke) {
        android.graphics.drawable.GradientDrawable shape =
                new android.graphics.drawable.GradientDrawable();
        shape.setColor(fill);
        shape.setCornerRadius(dp(14));
        shape.setStroke(dp(1), stroke);
        return shape;
    }

    private View buildGlobalLocaleTimeZoneSection() {
        LinearLayout section = new LinearLayout(this);
        section.setOrientation(LinearLayout.VERTICAL);
        section.setPadding(0, 0, 0, dp(16));

        TextView title = new TextView(this);
        title.setText(fa ? "پیش‌فرض‌های زبان و منطقه زمانی سراسری"
                : "Global Locale & Time Zone Defaults");
        title.setTextSize(18f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(UiPalette.textPrimary(getApplicationContext()));
        section.addView(title);

        TextView description = new TextView(this);
        description.setTextSize(13f);
        description.setTextColor(UiPalette.textSecondary(getApplicationContext()));
        description.setPadding(0, dp(8), 0, dp(12));
        description.setText(fa
                ? "این مقادیر برای کلون‌هایی استفاده می‌شوند که Override اختصاصی ندارند. مقدار اختصاصی هر کلون همیشه اولویت دارد. پاک‌کردن یک فیلد سراسری فقط همان پیش‌فرض را حذف می‌کند و مقدار سیستم جایگزین می‌شود."
                : "These defaults apply only when a clone has no per-clone override. Clone-specific values always take precedence. Reset clears only the selected Global default and reveals the Safe Isolated Default value.");
        section.addView(description);

        section.addView(buildGlobalProfileField(true));
        section.addView(buildGlobalProfileField(false));
        return section;
    }

    private View buildGlobalProfileField(boolean locale) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(12), dp(16), dp(16));
        card.setBackgroundResource(R.drawable.bg_card_rounded);
        LinearLayout.LayoutParams cardParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cardParams.bottomMargin = dp(12);
        card.setLayoutParams(cardParams);

        TextView heading = new TextView(this);
        heading.setText(locale ? (fa ? "زبان پیش‌فرض (Locale)" : "Default Locale")
                : (fa ? "منطقه زمانی پیش‌فرض (Time Zone)" : "Default Time Zone"));
        heading.setTextSize(16f);
        heading.setTypeface(Typeface.DEFAULT_BOLD);
        heading.setTextColor(UiPalette.textPrimary(getApplicationContext()));
        card.addView(heading);

        TextView effective = new TextView(this);
        effective.setTextSize(12f);
        effective.setTextColor(UiPalette.textSecondary(getApplicationContext()));
        effective.setPadding(0, dp(6), 0, dp(8));
        card.addView(effective);
        if (locale) globalLocaleEffective = effective;
        else globalTimeZoneEffective = effective;

        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setTextSize(15f);
        input.setHint(locale
                ? (fa ? "نمونه برچسب زبان: en-US، fa-IR، de-DE" : "e.g. en-US, fa-IR, de-DE")
                : (fa ? "نمونه منطقه زمانی IANA: America/New_York، Asia/Tehran، UTC"
                      : "e.g. America/New_York, Asia/Tehran, UTC"));
        styleEnvironmentInput(input);
        card.addView(input);
        if (locale) globalLocaleEt = input;
        else globalTimeZoneEt = input;

        Button presets = new Button(this);
        presets.setAllCaps(false);
        presets.setText(fa ? "انتخاب مقدار آماده" : "Choose a preset");
        styleVeyraSecondaryAction(presets);
        presets.setOnClickListener(v -> showGlobalProfilePresets(locale));
        card.addView(presets);

        LinearLayout actions = new LinearLayout(this);
        actions.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        Button save = new Button(this);
        save.setAllCaps(false);
        save.setText(fa ? "ذخیره پیش‌فرض" : "Save Global default");
        styleVeyraPrimaryAction(save);
        save.setOnClickListener(v -> saveGlobalProfileField(locale));

        Button reset = new Button(this);
        reset.setAllCaps(false);
        reset.setText(fa ? "بازگشت به سیستم" : "Reset to Safe Default");
        styleVeyraSecondaryAction(reset);
        reset.setOnClickListener(v -> resetGlobalProfileField(locale));

        applyGlobalProfileActionLayout(actions, save, reset,
                getResources().getConfiguration().fontScale >= 1.25f);
        actions.addOnLayoutChangeListener((view, left, top, right, bottom,
                                           oldLeft, oldTop, oldRight, oldBottom) -> {
            if ((right - left) == (oldRight - oldLeft)) return;
            int availableWidth = actions.getWidth()
                    - actions.getPaddingLeft() - actions.getPaddingRight();
            if (availableWidth <= 0) return;
            boolean compact = availableWidth <= dp(360)
                    || getResources().getConfiguration().fontScale >= 1.25f;
            boolean currentlyCompact = actions.getOrientation() == LinearLayout.VERTICAL;
            if (compact != currentlyCompact) {
                applyGlobalProfileActionLayout(actions, save, reset, compact);
            }
        });

        card.addView(actions);
        if (locale) {
            saveGlobalLocaleButton = save;
            resetGlobalLocaleButton = reset;
        } else {
            saveGlobalTimeZoneButton = save;
            resetGlobalTimeZoneButton = reset;
        }
        return card;
    }

    private void applyGlobalProfileActionLayout(LinearLayout actions,
                                                 Button save,
                                                 Button reset,
                                                 boolean compact) {
        int wantedOrientation = compact ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL;
        if (actions.getOrientation() == wantedOrientation && actions.getChildCount() == 2) return;
        actions.removeAllViews();
        actions.setOrientation(wantedOrientation);
        if (compact) {
            actions.addView(save, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            LinearLayout.LayoutParams resetParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            resetParams.topMargin = dp(8);
            actions.addView(reset, resetParams);
        } else {
            actions.addView(save, new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
            LinearLayout.LayoutParams resetParams = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            resetParams.setMarginStart(dp(8));
            actions.addView(reset, resetParams);
        }
    }

    private void setGlobalProfileControlsEnabled(boolean enabled) {
        boolean ready = enabled && profileLoaded && locationProfileLoaded
                && masterGpsLoaded && !loadFailed && !globalProfileFieldsBusy
                && globalProfile != null;
        if (globalLocaleEt != null) globalLocaleEt.setEnabled(ready);
        if (globalTimeZoneEt != null) globalTimeZoneEt.setEnabled(ready);
        if (saveGlobalLocaleButton != null) saveGlobalLocaleButton.setEnabled(ready);
        if (saveGlobalTimeZoneButton != null) saveGlobalTimeZoneButton.setEnabled(ready);
        if (resetGlobalLocaleButton != null) {
            resetGlobalLocaleButton.setEnabled(ready && globalProfile.localeTag != null);
        }
        if (resetGlobalTimeZoneButton != null) {
            resetGlobalTimeZoneButton.setEnabled(ready && globalProfile.timeZoneId != null);
        }
    }

    private void updateGlobalProfileEffectiveValues() {
        if (globalProfile == null) return;
        ProfileResolver.ResolvedProfile effective = ProfileResolver.resolve(
                new ProfileSettings(), globalProfile, ProfileRuntimeApplier.systemFallback());
        String localeValue = effective.localeTag == null ? "UNSET" : effective.localeTag;
        String timeZoneValue = effective.timeZoneId == null ? "UNSET" : effective.timeZoneId;
        globalLocaleEffective.setText((fa ? "مقدار مؤثر: " : "Effective: ") + localeValue
                + "  |  " + (fa ? "منبع: " : "Source: ") + effective.localeSource);
        globalTimeZoneEffective.setText((fa ? "مقدار مؤثر: " : "Effective: ") + timeZoneValue
                + "  |  " + (fa ? "منبع: " : "Source: ") + effective.timeZoneSource);
        setGlobalProfileControlsEnabled(!loadFailed);
    }

    private void saveGlobalProfileField(boolean locale) {
        if (loadFailed || !locationProfileLoaded || globalProfile == null || globalProfileFieldsBusy) return;
        String value = (locale ? globalLocaleEt : globalTimeZoneEt).getText().toString().trim();
        if (value.isEmpty()) {
            showSaveFailure(fa ? "برای حذف پیش‌فرض از دکمه بازگشت به سیستم استفاده کنید."
                    : "Use Reset to Safe Default to clear this Global default.");
            return;
        }
        if (locale && !ProfileSettings.isLocaleTagValid(value)) {
            showSaveFailure(fa ? "Locale معتبر نیست؛ نمونه: fa-IR یا en-US."
                    : "Invalid BCP-47 locale tag; examples: en-US or fa-IR.");
            return;
        }
        if (!locale && !ProfileSettings.isTimeZoneIdValid(value)) {
            showSaveFailure(fa ? "شناسه منطقه زمانی معتبر نیست؛ از شناسه‌های IANA استفاده کنید."
                    : "Invalid time-zone ID; use an IANA time-zone identifier.");
            return;
        }

        ProfileSettings update = new ProfileSettings();
        if (locale) update.localeTag = value;
        else update.timeZoneId = value;

        globalProfileFieldsBusy = true;
        setGlobalProfileControlsEnabled(false);
        repository.saveGlobalProfile(update, result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess()) {
                globalProfileFieldsBusy = false;
                setGlobalProfileControlsEnabled(true);
                showSaveFailure((fa ? "ذخیره پیش‌فرض سراسری ناموفق بود: "
                        : "Could not save Global default: ") + result.getMessage());
                return;
            }
            reloadGlobalProfileAfterFieldMutation(locale, false);
        });
    }

    private void resetGlobalProfileField(boolean locale) {
        if (loadFailed || !locationProfileLoaded || globalProfile == null || globalProfileFieldsBusy) return;
        String field = locale ? "localeTag" : "timeZoneId";
        globalProfileFieldsBusy = true;
        setGlobalProfileControlsEnabled(false);
        repository.clearGlobalProfileField(field, result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess()) {
                globalProfileFieldsBusy = false;
                setGlobalProfileControlsEnabled(true);
                showSaveFailure((fa ? "بازنشانی پیش‌فرض سراسری ناموفق بود: "
                        : "Could not reset Global default: ") + result.getMessage());
                return;
            }
            reloadGlobalProfileAfterFieldMutation(locale, true);
        });
    }

    private void reloadGlobalProfileAfterFieldMutation(boolean locale, boolean reset) {
        repository.loadGlobalProfile(result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess() || result.getValue() == null) {
                failLoading((fa ? "تغییر ذخیره شد اما بازخوانی پروفایل ناموفق بود: "
                        : "The change was saved, but reloading the Global profile failed: ")
                        + result.getMessage());
                return;
            }
            globalProfile = result.getValue().copy();
            globalLocaleEt.setText(globalProfile.localeTag == null ? "" : globalProfile.localeTag);
            globalTimeZoneEt.setText(globalProfile.timeZoneId == null ? "" : globalProfile.timeZoneId);
            updateGlobalProfileEffectiveValues();
            globalProfileFieldsBusy = false;
            setGlobalProfileControlsEnabled(true);
            Toast.makeText(this, reset
                    ? (fa ? "فقط پیش‌فرض همین فیلد حذف شد؛ مقدار سیستم مؤثر است و Override کلون‌ها حفظ شد."
                            : "Only this Global field was cleared. Safe Isolated Default now applies; clone overrides are unchanged.")
                    : (fa ? "پیش‌فرض سراسری ذخیره شد؛ Overrideهای کلون حفظ شدند و در اجرای بعدی اعمال می‌شود."
                            : "Global default saved. Clone overrides are preserved; the default applies on the next clone launch."),
                    Toast.LENGTH_LONG).show();
        });
    }

    private void showGlobalProfilePresets(boolean locale) {
        final String[] values = locale
                ? new String[]{"en-US", "en-GB", "fa-IR", "de-DE", "fr-FR", "tr-TR", "ar-AE", "ja-JP"}
                : new String[]{"UTC", "Asia/Tehran", "America/New_York", "Europe/London",
                        "Europe/Berlin", "Europe/Istanbul", "Asia/Dubai", "Asia/Tokyo"};
        new AlertDialog.Builder(this)
                .setTitle(locale ? (fa ? "انتخاب زبان پیش‌فرض" : "Choose Default Locale")
                        : (fa ? "انتخاب منطقه زمانی پیش‌فرض" : "Choose Default Time Zone"))
                .setItems(values, (dialog, which) ->
                        (locale ? globalLocaleEt : globalTimeZoneEt).setText(values[which]))
                .show();
    }

    private View contentView;

    private void setControlsEnabled(boolean enabled) {
        if (saveButton != null) saveButton.setEnabled(enabled && !loadFailed);
        if (enableGlobal != null) enableGlobal.setEnabled(enabled);
        if (brandEt != null) brandEt.setEnabled(enabled);
        if (modelEt != null) modelEt.setEnabled(enabled);
        if (countryEt != null) countryEt.setEnabled(enabled);
        if (simOpEt != null) simOpEt.setEnabled(enabled);
        if (masterGps != null) masterGps.setEnabled(enabled);
        if (globalLocationEnabled != null) globalLocationEnabled.setEnabled(enabled);
        if (globalLatitudeEt != null) globalLatitudeEt.setEnabled(enabled);
        if (globalLongitudeEt != null) globalLongitudeEt.setEnabled(enabled);
        if (resetGlobalLocationButton != null) resetGlobalLocationButton.setEnabled(enabled);
        setGlobalProfileControlsEnabled(enabled);
    }

    private void loadSettings() {
        repository.loadGlobalEnvironment(result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess()) {
                failLoading((fa ? "خواندن پروفایل ناموفق بود: " : "Could not read global profile: ") + result.getMessage());
                return;
            }
            config = result.getValue();
            enableGlobal.setChecked(config.enabled);
            brandEt.setText(config.brand);
            modelEt.setText(config.model);
            countryEt.setText(config.countryIso);
            simOpEt.setText(config.simOperator);
            profileLoaded = true;
            finishLoadingIfReady();
        });
        repository.loadGlobalProfile(result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess()) {
                failLoading((fa ? "خواندن تنظیمات موقعیت سراسری ناموفق بود: " :
                        "Could not read Global location profile: ") + result.getMessage());
                return;
            }
            globalProfile = result.getValue().copy();
            globalLocaleEt.setText(globalProfile.localeTag == null ? "" : globalProfile.localeTag);
            globalTimeZoneEt.setText(globalProfile.timeZoneId == null ? "" : globalProfile.timeZoneId);
            updateGlobalProfileEffectiveValues();
            globalLocationInherit.setChecked(globalProfile.locationEnabled == null);
            globalLocationEnabled.setChecked(Boolean.TRUE.equals(globalProfile.locationEnabled));
            globalLatitudeEt.setText(globalProfile.latitude == null ? "" : String.valueOf(globalProfile.latitude));
            globalLongitudeEt.setText(globalProfile.longitude == null ? "" : String.valueOf(globalProfile.longitude));
            updateGlobalLocationControls();
            locationProfileLoaded = true;
            finishLoadingIfReady();
        });
        repository.loadMasterMockGpsEnabled(result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess()) {
                failLoading((fa ? "خواندن وضعیت Master GPS ناموفق بود: " : "Could not read Master GPS: ") + result.getMessage());
                return;
            }
            masterGps.setChecked(Boolean.TRUE.equals(result.getValue()));
            masterGpsLoaded = true;
            finishLoadingIfReady();
        });
    }

    private void finishLoadingIfReady() {
        if (profileLoaded && locationProfileLoaded && masterGpsLoaded && !loadFailed) setControlsEnabled(true);
    }

    private void failLoading(String message) {
        loadFailed = true;
        setControlsEnabled(false);
        if (!isFinishing() && !isDestroyed())
            Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    private void saveSettings() {
        if (!profileLoaded || !locationProfileLoaded || !masterGpsLoaded || loadFailed) return;
        saveButton.setEnabled(false);
        final CloneStore.GlobalEnvConfig updated = new CloneStore.GlobalEnvConfig();
        updated.enabled = enableGlobal.isChecked();
        updated.brand = brandEt.getText().toString().trim();
        updated.manufacturer = updated.brand;
        updated.model = modelEt.getText().toString().trim();
        updated.device = config.device;
        updated.countryIso = countryEt.getText().toString().trim().toLowerCase(java.util.Locale.ROOT);
        updated.simOperator = simOpEt.getText().toString().trim();
        updated.simOperatorName = config.simOperatorName;
        final boolean masterGpsEnabled = masterGps.isChecked();
        final Boolean locationEnabled = globalLocationInherit.isChecked()
                ? null : Boolean.valueOf(globalLocationEnabled.isChecked());
        final Double latitude;
        final Double longitude;
        try {
            latitude = globalLocationInherit.isChecked() ? null
                    : parseOptionalCoordinate(globalLatitudeEt.getText().toString(), -90.0d, 90.0d);
            longitude = globalLocationInherit.isChecked() ? null
                    : parseOptionalCoordinate(globalLongitudeEt.getText().toString(), -180.0d, 180.0d);
        } catch (IllegalArgumentException invalid) {
            saveButton.setEnabled(true);
            showSaveFailure(invalid.getMessage());
            return;
        }
        if (Boolean.TRUE.equals(locationEnabled) && (latitude == null || longitude == null)) {
            saveButton.setEnabled(true);
            showSaveFailure(fa ? "برای فعال‌سازی پیش‌فرض موقعیت، هر دو مختصات لازم است." :
                    "Both global coordinates are required when global location is enabled.");
            return;
        }

        repository.saveGlobalEnvironment(updated, profileResult -> {
            if (isFinishing() || isDestroyed()) return;
            if (!profileResult.isSuccess()) {
                saveButton.setEnabled(true);
                showSaveFailure((fa ? "پروفایل ذخیره نشد: " : "Profile was not saved: ")
                        + profileResult.getMessage());
                return;
            }
            repository.saveGlobalLocationProfile(locationEnabled, latitude, longitude, locationResult -> {
                if (isFinishing() || isDestroyed()) return;
                if (!locationResult.isSuccess()) {
                    saveButton.setEnabled(true);
                    showSaveFailure(fa
                            ? "اطلاعات دستگاه ذخیره شد، اما پروفایل موقعیت سراسری ذخیره نشد: " + locationResult.getMessage()
                            : "Device metadata was saved, but Global location profile was not: " + locationResult.getMessage());
                    return;
                }
                repository.setMasterMockGpsEnabled(masterGpsEnabled, gpsResult -> {
                    if (isFinishing() || isDestroyed()) return;
                    if (!gpsResult.isSuccess()) {
                        saveButton.setEnabled(true);
                        showSaveFailure(fa
                                ? "اطلاعات و پروفایل موقعیت ذخیره شدند، اما Master GPS ذخیره نشد؛ همگام‌سازی انجام نشد: " + gpsResult.getMessage()
                                : "Metadata and Global location profile were saved, but Master GPS was not; hooks were not synchronized: "
                                        + gpsResult.getMessage());
                        return;
                    }
                    // All three independent commits are confirmed before requesting hook synchronization.
                    hookRepository.syncAllCloneLocationHooks((summary, error) -> {
                        if (isFinishing() || isDestroyed()) return;
                        if (error != null || summary == null) {
                            saveButton.setEnabled(true);
                            showSaveFailure(fa
                                    ? "تنظیمات ذخیره شدند اما همگام‌سازی کلون‌ها اجرا نشد: "
                                            + (error == null ? "No hook summary" : error)
                                    : "Settings were saved, but clone hook synchronization could not run: "
                                            + (error == null ? "No hook summary" : error));
                            return;
                        }
                        Toast.makeText(this, fa
                                ? "اطلاعات و تنظیمات ذخیره شدند. نتیجه Hookها: " + formatSyncSummary(summary)
                                        + " مشخصات دستگاه/سیم‌کارت فقط اطلاعات هستند."
                                : "Metadata and Global location settings were saved. Hook outcomes: "
                                        + formatSyncSummary(summary) + " Device/SIM values remain metadata only.",
                                Toast.LENGTH_LONG).show();
                        finish();
                    });
                });
            });
        });
    }

    private void updateGlobalLocationControls() {
        boolean editable = profileLoaded && locationProfileLoaded && masterGpsLoaded
                && !loadFailed && !globalLocationInherit.isChecked();
        if (globalLocationEnabled != null) globalLocationEnabled.setEnabled(editable && !loadFailed);
        if (globalLatitudeEt != null) globalLatitudeEt.setEnabled(editable && !loadFailed);
        if (globalLongitudeEt != null) globalLongitudeEt.setEnabled(editable && !loadFailed);
    }

    private String formatSyncSummary(VirtualHookManager.SyncSummary summary) {
        if (summary == null) return fa ? "نتیجه‌ای دریافت نشد." : "No sync summary was returned.";
        if (!summary.registryReadable) return fa
                ? "همگام‌سازی انجام نشد؛ فهرست کلون‌ها قابل خواندن نیست: " + summary.detail
                : "No hooks synchronized; clone registry is unreadable: " + summary.detail;
        return fa
                ? "اعمال‌شده=" + summary.applied + "، غیرفعال=" + summary.disabled
                        + "، پشتیبانی‌نشده=" + summary.unsupported + "، ناموفق=" + summary.failed
                : "applied=" + summary.applied + ", disabled=" + summary.disabled
                        + ", unsupported=" + summary.unsupported + ", failed=" + summary.failed;
    }

    private Double parseOptionalCoordinate(String raw, double min, double max) {
        String value = raw == null ? "" : raw.trim();
        if (value.isEmpty()) return null;
        final double parsed;
        try {
            parsed = Double.parseDouble(value);
        } catch (NumberFormatException invalid) {
            throw new IllegalArgumentException(fa ? "مختصات باید عدد معتبر باشد." :
                    "Coordinates must be valid numbers.");
        }
        if (Double.isNaN(parsed) || Double.isInfinite(parsed) || parsed < min || parsed > max) {
            throw new IllegalArgumentException(fa ? "مختصات خارج از محدوده مجاز است." :
                    "Coordinates are outside the allowed range.");
        }
        return parsed;
    }

    private void resetGlobalLocation() {
        if (loadFailed || !locationProfileLoaded) return;
        resetGlobalLocationButton.setEnabled(false);
        saveButton.setEnabled(false);
        repository.clearGlobalLocationOverrides(result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess()) {
                resetGlobalLocationButton.setEnabled(true);
                saveButton.setEnabled(true);
                showSaveFailure((fa ? "پاک‌کردن پیش‌فرض‌های موقعیت ناموفق بود: " :
                        "Could not clear Global location defaults: ") + result.getMessage());
                return;
            }
            if (globalProfile == null) globalProfile = new ProfileSettings();
            globalProfile.locationEnabled = null;
            globalProfile.latitude = null;
            globalProfile.longitude = null;
            globalLocationInherit.setChecked(true);
            globalLocationEnabled.setChecked(false);
            globalLatitudeEt.setText("");
            globalLongitudeEt.setText("");
            updateGlobalLocationControls();
            hookRepository.syncAllCloneLocationHooks((summary, error) -> {
                if (isFinishing() || isDestroyed()) return;
                if (error != null || summary == null) {
                    resetGlobalLocationButton.setEnabled(true);
                    saveButton.setEnabled(true);
                    showSaveFailure((fa ? "پیش‌فرض‌ها پاک شدند اما همگام‌سازی اجرا نشد: " :
                            "Global defaults were cleared, but hook synchronization could not run: ")
                            + (error == null ? "No hook summary" : error));
                    return;
                }
                Toast.makeText(this, fa
                        ? "پیش‌فرض‌های موقعیت سراسری پاک شدند. نتیجه Hookها: " + formatSyncSummary(summary)
                        : "Global location defaults cleared. Hook outcomes: " + formatSyncSummary(summary),
                        Toast.LENGTH_LONG).show();
                resetGlobalLocationButton.setEnabled(true);
                saveButton.setEnabled(true);
            });
        });
    }

    private void showSaveFailure(String message) {
        if (!isFinishing() && !isDestroyed())
            Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
