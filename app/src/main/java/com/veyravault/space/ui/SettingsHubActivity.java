package com.veyravault.space.ui;

import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import com.veyravault.space.core.AppearanceManager;
import com.veyravault.space.core.LocaleHelper;

/** Polished, bilingual Settings hub. Existing destinations and preference behavior are preserved. */
public class SettingsHubActivity extends BaseActivity {

    private android.graphics.drawable.GradientDrawable roundFill(int color, int radius) {
        android.graphics.drawable.GradientDrawable d = new android.graphics.drawable.GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(radius);
        return d;
    }

    private android.graphics.drawable.GradientDrawable roundStroke(int color, int stroke, int radius) {
        android.graphics.drawable.GradientDrawable d = roundFill(color, radius);
        d.setStroke(dp(1), stroke);
        return d;
    }

    private android.graphics.drawable.Drawable headerBackdrop() {
        android.graphics.drawable.GradientDrawable backdrop =
                new android.graphics.drawable.GradientDrawable(
                        android.graphics.drawable.GradientDrawable.Orientation.BL_TR,
                        new int[] {
                                UiPalette.accentSurface(this),
                                UiPalette.surface(this),
                                UiPalette.surfaceSecondary(this)
                        });
        backdrop.setCornerRadius(dp(22));
        backdrop.setStroke(dp(1), UiPalette.border(this));
        return backdrop;
    }

    private android.graphics.drawable.Drawable rowSurface(boolean featured) {
        android.graphics.drawable.GradientDrawable content = roundStroke(
                featured ? UiPalette.accentSurface(this) : UiPalette.surface(this),
                featured ? UiPalette.accent(this) : UiPalette.border(this),
                dp(18));
        // RippleDrawable uses the mask's alpha only; its white fill is never drawn as card content.
        android.graphics.drawable.GradientDrawable mask =
                roundFill(android.graphics.Color.WHITE, dp(18));
        return new android.graphics.drawable.RippleDrawable(
                ColorStateList.valueOf(UiPalette.accentSurface(this)), content, mask);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        final boolean fa = LocaleHelper.isPersian(this);

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(UiPalette.page(this));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(false);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(18), dp(20), dp(24));
        scroll.addView(root, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        addBrandHeader(root, fa);
        addCollapsibleSection(root, fa ? "شخصی‌سازی" : "Personalization",
                com.veyravault.space.R.drawable.ic_vv_settings_launcher, true, fa, section -> {
                    addAppearanceSection(section, fa);
                    addRow(section, com.veyravault.space.R.drawable.ic_vv_settings_launcher,
                            fa ? "آیکون و نام لانچر" : "Launcher Icon & Label",
                            fa ? "انتخاب از میان گزینه‌های واقعی بسته‌بندی‌شده در برنامه"
                                    : "Choose from launcher options bundled in this app", AppIconNameActivity.class);
                });
        addCollapsibleSection(root, fa ? "پروفایل‌های محیط" : "Environment Profiles",
                com.veyravault.space.R.drawable.ic_vv_settings_global, true, fa, section -> {
                    addRow(section, com.veyravault.space.R.drawable.ic_vv_settings_global,
                            fa ? "تنظیمات اصلی VeyraVault" : "Global App Settings",
                            fa ? "مقادیر پایه مشترک برای Cloneهایی که Override معتبر ندارند"
                                    : "Shared defaults for Clones without valid overrides",
                            ProfileDocumentEditorActivity.class, true);
                    addRow(section, com.veyravault.space.R.drawable.ic_vv_settings_clone,
                            fa ? "تنظیمات Cloneها" : "Clone Settings",
                            fa ? "پروفایل مستقل برای هر برنامه و شماره فضا؛ از بخش فضاها انتخاب کنید"
                                    : "Independent profile for each app and space; choose a Clone in Spaces",
                            MainActivity.class);
                    addRow(section, com.veyravault.space.R.drawable.ic_vv_settings_location,
                            fa ? "موقعیت مکانی و کنترل‌های سازگاری" : "Advanced Location & Legacy Controls",
                            fa ? "مدیریت Master GPS و تنظیمات سازگاری قدیمی؛ مستقل از پروفایل کامل"
                                    : "Manage Master GPS and legacy-compatible controls separately",
                            GlobalEnvironmentActivity.class);
                });
        addCollapsibleSection(root, fa ? "امنیت و حریم خصوصی" : "Security & Privacy",
                com.veyravault.space.R.drawable.ic_vv_settings_security, false, fa, section -> {
                    addRow(section, com.veyravault.space.R.drawable.ic_vv_settings_security,
                            fa ? "امنیت و قفل برنامه" : "Security & App Lock",
                            fa ? "مدیریت PIN، الگو و سیاست قفل برنامه" : "Manage PIN, Pattern and app-lock policy",
                            SecuritySettingsActivity.class);
                    addRow(section, com.veyravault.space.R.drawable.ic_vv_settings_permissions,
                            fa ? "مجوزها و شفافیت" : "Permissions & Transparency",
                            fa ? "مشاهده وضعیت واقعی مجوزهای برنامه" : "Review the app's reported permission status",
                            PermissionsActivity.class);
                });
        addCollapsibleSection(root, fa ? "ابزارها و عیب‌یابی" : "Tools & Diagnostics",
                com.veyravault.space.R.drawable.ic_vv_settings_audit, false, fa, section -> {
                    addRow(section, com.veyravault.space.R.drawable.ic_vv_settings_about,
                            fa ? "درباره برنامه و گزارش سازگاری" : "About & Compatibility",
                            fa ? "اطلاعات نسخه و عیب‌یابی خواندنی" : "Version information and read-only diagnostics",
                            AboutActivity.class);
                    addRow(section, com.veyravault.space.R.drawable.ic_vv_settings_pending,
                            fa ? "بررسی رزروهای شناسه معلق" : "Pending Clone ID Reservations",
                            fa ? "بررسی وضعیت موتور و آزادسازی دستی فقط برای موارد تأییدشده"
                                    : "Inspect Engine state; manually release only confirmed-absent reservations",
                            PendingReservationsActivity.class);
                    addRow(section, com.veyravault.space.R.drawable.ic_vv_settings_audit,
                            fa ? "گزارش هم‌پوشانی شناسه Clone" : "Clone Identity Overlap Audit",
                            fa ? "گزارش فقط‌خواندنی شناسه‌های مجازی مشترک بین بسته‌ها"
                                    : "Read-only report of virtual user IDs shared across packages",
                            CloneIdentityDiagnosticsActivity.class);
                    addFutureBackupSection(section, fa);
                });

        page.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        page.addView(createBottomNavigation(fa));
        setContentView(page);
    }

    private void addBrandHeader(LinearLayout root, boolean fa) {
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.VERTICAL);
        header.setPadding(dp(4), dp(4), dp(4), dp(18));
        header.setBackground(headerBackdrop());

        LinearLayout brandLine = new LinearLayout(this);
        brandLine.setGravity(Gravity.CENTER_VERTICAL);
        ImageView shield = new ImageView(this);
        shield.setImageResource(com.veyravault.space.R.drawable.ic_veyra_shield_mark);
        shield.setScaleType(ImageView.ScaleType.FIT_CENTER);
        shield.setContentDescription(fa ? "نشان سپر VeyraVault" : "VeyraVault shield mark");
        brandLine.addView(shield, new LinearLayout.LayoutParams(dp(54), dp(58)));

        LinearLayout brandText = new LinearLayout(this);
        brandText.setOrientation(LinearLayout.VERTICAL);
        brandText.setPaddingRelative(dp(12), 0, dp(8), 0);
        TextView name = new TextView(this);
        name.setText("VeyraVault");
        name.setTextSize(20f);
        name.setTypeface(Typeface.DEFAULT_BOLD);
        name.setTextColor(UiPalette.textPrimary(this));
        brandText.addView(name);
        TextView tagline = new TextView(this);
        tagline.setText(fa ? "مدیریت چندفضایی · حریم خصوصی · کنترل" : "Multi-space · privacy · control");
        tagline.setTextSize(11f);
        tagline.setTextColor(UiPalette.textSecondary(this));
        brandText.addView(tagline);
        brandLine.addView(brandText, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        header.addView(brandLine);

        LinearLayout actions = new LinearLayout(this);
        actions.setPadding(0, dp(16), 0, 0);
        populateResponsiveHeaderActions(actions, fa);
        header.addView(actions);

        TextView title = new TextView(this);
        title.setText(fa ? "تنظیمات" : "Settings");
        title.setTextSize(23f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(UiPalette.textPrimary(this));
        title.setPadding(0, dp(20), 0, dp(3));
        header.addView(title);
        TextView subtitle = new TextView(this);
        subtitle.setText(fa ? "شخصی‌سازی تجربه VeyraVault"
                : "Customize your VeyraVault experience");
        subtitle.setTextSize(12f);
        subtitle.setTextColor(UiPalette.textSecondary(this));
        header.addView(subtitle);
        root.addView(header);
    }

    private interface SectionContentBuilder {
        void build(LinearLayout content);
    }

    private void addCollapsibleSection(LinearLayout root, String label, int iconResource,
                                       boolean initiallyExpanded, boolean fa,
                                       SectionContentBuilder builder) {
        LinearLayout group = new LinearLayout(this);
        group.setOrientation(LinearLayout.VERTICAL);
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setMinimumHeight(dp(56));
        header.setPadding(dp(14), dp(10), dp(14), dp(10));
        header.setBackground(roundStroke(UiPalette.surface(this), UiPalette.border(this), dp(17)));
        header.setClickable(true);
        header.setFocusable(true);
        ImageView glyph = new ImageView(this);
        glyph.setImageResource(iconResource);
        glyph.setColorFilter(UiPalette.accent(this));
        glyph.setPadding(dp(8), dp(8), dp(8), dp(8));
        glyph.setBackground(roundFill(UiPalette.accentSurface(this), dp(13)));
        header.addView(glyph, new LinearLayout.LayoutParams(dp(42), dp(42)));
        TextView title = cardTitle(label);
        title.setTextSize(14f);
        title.setPaddingRelative(dp(11), 0, 0, 0);
        header.addView(title, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        ImageView chevron = new ImageView(this);
        chevron.setImageResource(com.veyravault.space.R.drawable.ic_vv_nav_chevron_right);
        chevron.setColorFilter(UiPalette.textSecondary(this));
        header.addView(chevron, new LinearLayout.LayoutParams(dp(22), dp(22)));
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(2), dp(5), dp(2), dp(6));
        builder.build(content);
        content.setVisibility(initiallyExpanded ? View.VISIBLE : View.GONE);
        content.setImportantForAccessibility(initiallyExpanded
                ? View.IMPORTANT_FOR_ACCESSIBILITY_AUTO
                : View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        chevron.setRotation(fa ? (initiallyExpanded ? 270f : 180f)
                : (initiallyExpanded ? 90f : 0f));
        header.setSelected(initiallyExpanded);
        header.setContentDescription(label + (initiallyExpanded
                ? (fa ? "؛ برای بستن لمس کنید" : "; tap to collapse")
                : (fa ? "؛ برای نمایش زیرشاخه‌ها لمس کنید" : "; tap to expand")));
        header.setOnClickListener(v -> {
            boolean expanded = content.getVisibility() != View.VISIBLE;
            content.setVisibility(expanded ? View.VISIBLE : View.GONE);
            content.setImportantForAccessibility(expanded
                    ? View.IMPORTANT_FOR_ACCESSIBILITY_AUTO
                    : View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            chevron.setRotation(fa ? (expanded ? 270f : 180f) : (expanded ? 90f : 0f));
            header.setSelected(expanded);
            header.setContentDescription(label + (expanded
                    ? (fa ? "؛ برای بستن لمس کنید" : "; tap to collapse")
                    : (fa ? "؛ برای نمایش زیرشاخه‌ها لمس کنید" : "; tap to expand")));
        });
        group.addView(header);
        group.addView(content);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(10);
        root.addView(group, params);
    }

    private void addSectionTitle(LinearLayout root, String label, String icon) {
        LinearLayout line = new LinearLayout(this);
        line.setGravity(Gravity.CENTER_VERTICAL);
        line.setPadding(0, dp(18), 0, dp(9));
        View accent = new View(this);
        accent.setBackground(roundFill(UiPalette.accent(this), dp(3)));
        line.addView(accent, new LinearLayout.LayoutParams(dp(4), dp(23)));
        TextView title = new TextView(this);
        title.setText(label);
        title.setTextSize(15f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(UiPalette.textPrimary(this));
        title.setPaddingRelative(dp(10), 0, 0, 0);
        line.addView(title);
        root.addView(line);
    }

    private void addAppearanceSection(LinearLayout root, boolean fa) {
        LinearLayout card = createCard();
        TextView heading = cardTitle(fa ? "ظاهر برنامه" : "Appearance");
        card.addView(heading);
        TextView detail = bodyText(fa
                ? "تم سیستم، روشن یا تاریک را انتخاب کنید. انتخاب شما در برنامه ذخیره و اعمال می‌شود."
                : "Choose System, Light or Dark. Your selection is saved and applied across the app.");
        detail.setPadding(0, dp(5), 0, dp(10));
        card.addView(detail);

        RadioGroup choices = new RadioGroup(this);
        choices.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        RadioButton system = makeRadio(fa ? "سیستم" : "System");
        RadioButton light = makeRadio(fa ? "روشن" : "Light");
        RadioButton dark = makeRadio(fa ? "تاریک" : "Dark");
        RadioButton[] options = new RadioButton[] {system, light, dark};
        choices.addView(system, new RadioGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        choices.addView(light, new RadioGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        choices.addView(dark, new RadioGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        String saved = AppearanceManager.getThemeMode(this);
        if (AppearanceManager.MODE_LIGHT.equals(saved)) choices.check(light.getId());
        else if (AppearanceManager.MODE_DARK.equals(saved)) choices.check(dark.getId());
        else choices.check(system.getId());

        applyAppearanceChoiceLayout(choices, options,
                getResources().getConfiguration().fontScale >= 1.25f);
        choices.addOnLayoutChangeListener((view, left, top, right, bottom,
                                           oldLeft, oldTop, oldRight, oldBottom) -> {
            int availableWidth = right - left
                    - choices.getPaddingLeft() - choices.getPaddingRight();
            if (availableWidth <= 0) return;
            boolean compact = availableWidth <= dp(300)
                    || getResources().getConfiguration().fontScale >= 1.25f;
            boolean currentlyCompact = choices.getOrientation() == RadioGroup.VERTICAL;
            if (compact != currentlyCompact) {
                applyAppearanceChoiceLayout(choices, options, compact);
            }
        });

        choices.setOnCheckedChangeListener((group, checkedId) -> {
            String mode = checkedId == light.getId() ? AppearanceManager.MODE_LIGHT
                    : checkedId == dark.getId() ? AppearanceManager.MODE_DARK
                    : AppearanceManager.MODE_SYSTEM;
            if (!AppearanceManager.setThemeMode(SettingsHubActivity.this, mode)) {
                Toast.makeText(SettingsHubActivity.this,
                        fa ? "ذخیره تنظیم ظاهر ناموفق بود." : "Could not save the appearance setting.",
                        Toast.LENGTH_LONG).show();
            }
        });
        card.addView(choices, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(card, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
    }

    private void applyAppearanceChoiceLayout(RadioGroup choices,
                                             RadioButton[] options,
                                             boolean compact) {
        choices.setOrientation(compact ? RadioGroup.VERTICAL : RadioGroup.HORIZONTAL);
        for (RadioButton option : options) {
            option.setLayoutParams(compact
                    ? new RadioGroup.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT,
                            ViewGroup.LayoutParams.WRAP_CONTENT)
                    : new RadioGroup.LayoutParams(
                            0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        }
    }

    private RadioButton makeRadio(String text) {
        RadioButton button = new RadioButton(this);
        button.setId(View.generateViewId());
        button.setText(text);
        button.setTextSize(12f);
        button.setTextColor(UiPalette.textPrimary(this));
        button.setButtonTintList(veyraSelectionTint());
        button.setMinHeight(dp(48));
        return button;
    }

    private void addFutureBackupSection(LinearLayout root, boolean fa) {
        LinearLayout card = createCard();
        card.setOrientation(LinearLayout.HORIZONTAL);
        card.setGravity(Gravity.CENTER_VERTICAL);
        ImageView icon = new ImageView(this);
        icon.setImageResource(com.veyravault.space.R.drawable.ic_vv_settings_backup);
        icon.setColorFilter(UiPalette.accent(this));
        icon.setPadding(dp(9), dp(9), dp(9), dp(9));
        icon.setBackground(roundFill(UiPalette.accentSurface(this), dp(14)));
        icon.setContentDescription(fa ? "نماد پشتیبان‌گیری" : "Backup and restore icon");
        card.addView(icon, new LinearLayout.LayoutParams(dp(44), dp(44)));
        LinearLayout copy = new LinearLayout(this);
        copy.setOrientation(LinearLayout.VERTICAL);
        copy.setPaddingRelative(dp(12), 0, 0, 0);
        copy.addView(cardTitle(fa ? "پشتیبان‌گیری و بازیابی داده‌ها" : "Backup & Restore"));
        copy.addView(bodyText(fa
                ? "جایگاه این قابلیت برای نسخه آینده رزرو شده است. هنوز هیچ پشتیبان‌گیری یا بازیابی انجام نمی‌شود و داده‌ای تغییر نمی‌کند."
                : "Reserved for a future release. Backup and restore are not active yet; no data is read, written, exported or restored."));
        TextView futureStatus = new TextView(this);
        futureStatus.setText(fa ? "به‌زودی" : "Coming soon");
        futureStatus.setTextSize(10f);
        futureStatus.setTypeface(Typeface.DEFAULT_BOLD);
        futureStatus.setTextColor(UiPalette.textSecondary(this));
        futureStatus.setGravity(Gravity.CENTER);
        futureStatus.setPadding(dp(9), dp(4), dp(9), dp(4));
        futureStatus.setBackground(roundFill(UiPalette.surfaceSecondary(this), dp(10)));
        futureStatus.setClickable(false);
        futureStatus.setFocusable(false);
        LinearLayout.LayoutParams statusParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        statusParams.topMargin = dp(8);
        copy.addView(futureStatus, statusParams);
        card.addView(copy, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        card.setContentDescription(fa ? "پشتیبان‌گیری و بازیابی؛ قابلیت آینده و غیرفعال"
                : "Backup & Restore; future-only and currently inactive");
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(8);
        root.addView(card, params);
    }

    private void addRow(LinearLayout root, int iconResource, String heading, String detail,
                       Class<?> target) {
        addRow(root, iconResource, heading, detail, target, false);
    }

    private void addRow(LinearLayout root, int iconResource, String heading, String detail,
                       Class<?> target, boolean featured) {
        LinearLayout card = createCard();
        card.setOrientation(LinearLayout.HORIZONTAL);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setBackground(rowSurface(featured));
        card.setClickable(true);
        card.setFocusable(true);
        card.setMinimumHeight(dp(76));
        ImageView glyph = new ImageView(this);
        glyph.setImageResource(iconResource);
        glyph.setColorFilter(UiPalette.accent(this));
        glyph.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        glyph.setPadding(dp(10), dp(10), dp(10), dp(10));
        glyph.setBackground(roundFill(UiPalette.accentSurface(this), dp(15)));
        glyph.setContentDescription(heading);
        card.addView(glyph, new LinearLayout.LayoutParams(dp(48), dp(48)));

        LinearLayout copy = new LinearLayout(this);
        copy.setOrientation(LinearLayout.VERTICAL);
        copy.setPaddingRelative(dp(12), 0, dp(8), 0);
        TextView title = cardTitle(heading);
        title.setTextSize(14f);
        copy.addView(title);
        TextView description = bodyText(detail);
        description.setTextSize(12f);
        description.setLineSpacing(dp(2), 1f);
        description.setPadding(0, dp(4), 0, 0);
        copy.addView(description);
        card.addView(copy, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        ImageView arrow = new ImageView(this);
        arrow.setImageResource(com.veyravault.space.R.drawable.ic_vv_nav_chevron_right);
        arrow.setColorFilter(UiPalette.textSecondary(this));
        arrow.setRotation(LocaleHelper.isPersian(this) ? 180f : 0f);
        arrow.setContentDescription(LocaleHelper.isPersian(this) ? "باز کردن بخش" : "Open section");
        card.addView(arrow, new LinearLayout.LayoutParams(dp(22), dp(22)));
        card.setContentDescription(heading + ". " + detail);
        card.setOnClickListener(v -> startActivity(new Intent(SettingsHubActivity.this, target)));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(8);
        root.addView(card, params);
    }

    private LinearLayout createCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(14), dp(16), dp(14));
        card.setBackground(roundStroke(UiPalette.surface(this), UiPalette.border(this), dp(18)));
        return card;
    }

    private TextView cardTitle(String value) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(15f);
        view.setTypeface(Typeface.DEFAULT_BOLD);
        view.setTextColor(UiPalette.textPrimary(this));
        return view;
    }

    private TextView bodyText(String value) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(12f);
        view.setTextColor(UiPalette.textSecondary(this));
        return view;
    }

    private View createBottomNavigation(boolean fa) {
        return createVeyraBottomNavigation(fa, "settings");
    }



}
