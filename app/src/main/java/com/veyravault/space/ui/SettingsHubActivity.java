package com.veyravault.space.ui;

import android.content.Intent;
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
        return getResources().getDrawable(com.veyravault.space.R.drawable.bg_settings_wave);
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
        addSectionTitle(root, fa ? "شخصی‌سازی" : "Personalize", "");
        addAppearanceSection(root, fa);
        addRow(root, com.veyravault.space.R.drawable.ic_vv_settings_launcher, fa ? "آیکون و نام لانچر" : "Launcher Icon & Label",
                fa ? "انتخاب از میان گزینه‌های واقعی بسته‌بندی‌شده در برنامه"
                   : "Choose from launcher options bundled in this app",
                AppIconNameActivity.class);

        addSectionTitle(root, fa ? "پروفایل‌های محیط" : "Environment Profiles", "");
        addRow(root, com.veyravault.space.R.drawable.ic_vv_settings_global, fa ? "تنظیمات اصلی VeyraVault" : "Global App Settings",
                fa ? "مقادیر پایه مشترک برای Cloneهایی که Override معتبر ندارند"
                   : "Shared defaults for Clones without valid overrides",
                ProfileDocumentEditorActivity.class, true);
        addRow(root, com.veyravault.space.R.drawable.ic_vv_settings_clone, fa ? "تنظیمات Cloneها" : "Clone Settings",
                fa ? "پروفایل مستقل برای هر برنامه و شماره فضا؛ از بخش فضاها انتخاب کنید"
                   : "Independent profile for each app and space; choose a Clone in Spaces",
                MainActivity.class);
        addRow(root, com.veyravault.space.R.drawable.ic_vv_settings_location, fa ? "موقعیت مکانی و کنترل‌های سازگاری" : "Advanced Location & Legacy Controls",
                fa ? "مدیریت Master GPS و تنظیمات سازگاری قدیمی؛ مستقل از پروفایل کامل"
                   : "Manage Master GPS and legacy-compatible controls separately",
                GlobalEnvironmentActivity.class);

        addSectionTitle(root, fa ? "امنیت و حریم خصوصی" : "Security & Privacy", "");
        addRow(root, com.veyravault.space.R.drawable.ic_vv_settings_security, fa ? "امنیت و قفل برنامه" : "Security & App Lock",
                fa ? "مدیریت PIN، الگو و سیاست قفل برنامه"
                   : "Manage PIN, Pattern and app-lock policy",
                SecuritySettingsActivity.class);
        addRow(root, com.veyravault.space.R.drawable.ic_vv_settings_permissions, fa ? "مجوزها و شفافیت" : "Permissions & Transparency",
                fa ? "مشاهده وضعیت واقعی مجوزهای برنامه"
                   : "Review the app's reported permission status",
                PermissionsActivity.class);

        addSectionTitle(root, fa ? "ابزارها و عیب‌یابی" : "Tools & Diagnostics", "");
        addRow(root, com.veyravault.space.R.drawable.ic_vv_settings_about, fa ? "درباره برنامه و گزارش سازگاری" : "About & Compatibility",
                fa ? "اطلاعات نسخه و عیب‌یابی خواندنی"
                   : "Version information and read-only diagnostics",
                AboutActivity.class);
        addRow(root, com.veyravault.space.R.drawable.ic_vv_settings_pending, fa ? "بررسی رزروهای شناسه معلق" : "Pending Clone ID Reservations",
                fa ? "بررسی وضعیت موتور و آزادسازی دستی فقط برای موارد تأییدشده"
                   : "Inspect Engine state; manually release only confirmed-absent reservations",
                PendingReservationsActivity.class);
        addRow(root, com.veyravault.space.R.drawable.ic_vv_settings_audit, fa ? "گزارش هم‌پوشانی شناسه Clone" : "Clone Identity Overlap Audit",
                fa ? "گزارش فقط‌خواندنی شناسه‌های مجازی مشترک بین بسته‌ها"
                   : "Read-only report of virtual user IDs shared across packages",
                CloneIdentityDiagnosticsActivity.class);
        addFutureBackupSection(root, fa);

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
        brandText.setPadding(dp(12), 0, dp(8), 0);
        TextView name = new TextView(this);
        name.setText("VeyraVault");
        name.setTextSize(20f);
        name.setTypeface(Typeface.DEFAULT_BOLD);
        name.setTextColor(UiPalette.textPrimary(this));
        brandText.addView(name);
        TextView tagline = new TextView(this);
        tagline.setText(fa ? "امن · ایزوله · نامحدود" : "Secure · Isolated · Unlimited");
        tagline.setTextSize(11f);
        tagline.setTextColor(UiPalette.textSecondary(this));
        brandText.addView(tagline);
        brandLine.addView(brandText, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        header.addView(brandLine);

        LinearLayout actions = new LinearLayout(this);
        actions.setGravity(Gravity.CENTER_VERTICAL);
        actions.setPadding(0, dp(16), 0, 0);
        View language = createLanguageAction(fa);
        actions.addView(language);
        LinearLayout lockColumn = new LinearLayout(this);
        lockColumn.setOrientation(LinearLayout.VERTICAL);
        lockColumn.setGravity(Gravity.CENTER);
        lockColumn.setPadding(dp(14), 0, 0, 0);
        lockColumn.addView(createImmediateLockSwitch(fa));
        ImageView lockIcon = new ImageView(this);
        lockIcon.setImageResource(com.veyravault.space.R.drawable.ic_vv_nav_lock);
        lockIcon.setColorFilter(UiPalette.accent(this));
        lockIcon.setContentDescription(fa ? "نماد قفل فوری" : "Instant Lock icon");
        lockColumn.addView(lockIcon, new LinearLayout.LayoutParams(dp(22), dp(22)));
        TextView lockLabel = new TextView(this);
        lockLabel.setText(fa ? "قفل فوری" : "Instant Lock");
        lockLabel.setTextSize(11f);
        lockLabel.setTypeface(Typeface.DEFAULT_BOLD);
        lockLabel.setGravity(Gravity.CENTER);
        lockLabel.setTextColor(UiPalette.textPrimary(this));
        lockColumn.addView(lockLabel, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        actions.addView(lockColumn);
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
        title.setPadding(dp(10), 0, 0, 0);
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
        choices.setOrientation(RadioGroup.HORIZONTAL);
        RadioButton system = makeRadio(fa ? "سیستم" : "System");
        RadioButton light = makeRadio(fa ? "روشن" : "Light");
        RadioButton dark = makeRadio(fa ? "تاریک" : "Dark");
        choices.addView(system, new RadioGroup.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        choices.addView(light, new RadioGroup.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        choices.addView(dark, new RadioGroup.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        String saved = AppearanceManager.getThemeMode(this);
        if (AppearanceManager.MODE_LIGHT.equals(saved)) choices.check(light.getId());
        else if (AppearanceManager.MODE_DARK.equals(saved)) choices.check(dark.getId());
        else choices.check(system.getId());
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
        card.addView(choices);
        root.addView(card);
    }

    private RadioButton makeRadio(String text) {
        RadioButton button = new RadioButton(this);
        button.setId(View.generateViewId());
        button.setText(text);
        button.setTextSize(12f);
        button.setTextColor(UiPalette.textPrimary(this));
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
        copy.setPadding(dp(12), 0, 0, 0);
        copy.addView(cardTitle(fa ? "پشتیبان‌گیری و بازیابی داده‌ها" : "Backup & Restore"));
        copy.addView(bodyText(fa
                ? "جایگاه این قابلیت برای نسخه آینده رزرو شده است. هنوز هیچ پشتیبان‌گیری یا بازیابی انجام نمی‌شود و داده‌ای تغییر نمی‌کند."
                : "Reserved for a future release. Backup and restore are not active yet; no data is read, written, exported or restored."));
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
        copy.setPadding(dp(12), 0, dp(8), 0);
        TextView title = cardTitle(heading);
        title.setTextSize(14f);
        copy.addView(title);
        TextView description = bodyText(detail);
        description.setTextSize(11f);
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
        if (featured) {
            card.setBackgroundResource(com.veyravault.space.R.drawable.bg_pill_lightblue);
        }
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
        LinearLayout nav = new LinearLayout(this);
        nav.setGravity(Gravity.CENTER);
        nav.setPadding(dp(6), dp(8), dp(6), dp(8));
        nav.setBackgroundColor(UiPalette.surface(this));
        addNavItem(nav, com.veyravault.space.R.drawable.ic_vv_nav_dashboard, fa ? "داشبورد" : "Dashboard", DashboardActivity.class, false);
        addNavItem(nav, com.veyravault.space.R.drawable.ic_vv_nav_spaces, fa ? "فضاها" : "Spaces", MainActivity.class, false);
        addNavItem(nav, com.veyravault.space.R.drawable.ic_vv_nav_add, fa ? "افزودن" : "Add", AddAppActivity.class, false);
        addNavItem(nav, com.veyravault.space.R.drawable.ic_vv_nav_vpn, "VPN", VpnStatusActivity.class, false);
        addNavItem(nav, com.veyravault.space.R.drawable.ic_vv_nav_settings, fa ? "تنظیمات" : "Settings", SettingsHubActivity.class, true);
        return nav;
    }

    private void addNavItem(LinearLayout nav, int iconResource, String label,
                            Class<?> target, boolean selected) {
        LinearLayout item = new LinearLayout(this);
        item.setOrientation(LinearLayout.VERTICAL);
        item.setGravity(Gravity.CENTER);
        item.setPadding(dp(5), dp(7), dp(5), dp(7));
        item.setMinimumHeight(dp(56));
        item.setContentDescription(label);
        if (selected) item.setBackground(roundFill(UiPalette.accentSurface(this), dp(18)));
        ImageView icon = new ImageView(this);
        icon.setImageResource(iconResource);
        icon.setColorFilter(selected ? UiPalette.accent(this) : UiPalette.textSecondary(this));
        icon.setContentDescription(label);
        item.addView(icon, new LinearLayout.LayoutParams(dp(22), dp(22)));
        TextView text = new TextView(this);
        text.setText(label);
        text.setTextSize(10f);
        text.setTypeface(selected ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        text.setTextColor(selected ? UiPalette.accent(this) : UiPalette.textSecondary(this));
        item.addView(text);
        nav.addView(item, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        if (!selected) item.setOnClickListener(v -> startActivity(new Intent(this, target)));
    }
}
