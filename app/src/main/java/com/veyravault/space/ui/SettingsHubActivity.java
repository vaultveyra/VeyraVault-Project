package com.veyravault.space.ui;

import android.content.Intent;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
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
        addSectionTitle(root, fa ? "شخصی‌سازی" : "Personalize", "✦");
        addAppearanceSection(root, fa);
        addRow(root, "◈", fa ? "آیکون و نام لانچر" : "Launcher Icon & Label",
                fa ? "انتخاب از میان گزینه‌های واقعی بسته‌بندی‌شده در برنامه"
                   : "Choose from launcher options bundled in this app",
                AppIconNameActivity.class);

        addSectionTitle(root, fa ? "پروفایل‌های محیط" : "Environment Profiles", "◉");
        addRow(root, "◎", fa ? "تنظیمات اصلی VeyraVault" : "VeyraVault Global App Settings",
                fa ? "مقادیر پایه مشترک برای Cloneهایی که Override معتبر ندارند"
                   : "Complete Environment Profile (All Fields): shared baseline values for Clones without valid overrides",
                ProfileDocumentEditorActivity.class, true);
        addRow(root, "⌖", fa ? "موقعیت مکانی و کنترل‌های سازگاری" : "Advanced Location & Legacy Controls",
                fa ? "مدیریت Master GPS و تنظیمات سازگاری قدیمی؛ مستقل از پروفایل کامل"
                   : "Manage Master GPS and legacy-compatible controls separately",
                GlobalEnvironmentActivity.class);

        addSectionTitle(root, fa ? "امنیت و حریم خصوصی" : "Security & Privacy", "⬡");
        addRow(root, "⛨", fa ? "امنیت و قفل برنامه" : "Security & App Lock",
                fa ? "مدیریت PIN، الگو و سیاست قفل برنامه"
                   : "Manage PIN, Pattern and app-lock policy",
                SecuritySettingsActivity.class);
        addRow(root, "▣", fa ? "مجوزها و شفافیت" : "Permissions & Transparency",
                fa ? "مشاهده وضعیت واقعی مجوزهای برنامه"
                   : "Review the app's reported permission status",
                PermissionsActivity.class);

        addSectionTitle(root, fa ? "ابزارها و عیب‌یابی" : "Tools & Diagnostics", "⌁");
        addRow(root, "ⓘ", fa ? "درباره برنامه و گزارش سازگاری" : "About & Compatibility",
                fa ? "اطلاعات نسخه و عیب‌یابی خواندنی"
                   : "Version information and read-only diagnostics",
                AboutActivity.class);
        addRow(root, "◷", fa ? "بررسی رزروهای شناسه معلق" : "Pending Clone ID Reservations",
                fa ? "بررسی وضعیت موتور و آزادسازی دستی فقط برای موارد تأییدشده"
                   : "Inspect Engine state; manually release only confirmed-absent reservations",
                PendingReservationsActivity.class);
        addRow(root, "⌘", fa ? "گزارش هم‌پوشانی شناسه Clone" : "Clone Identity Overlap Audit",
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

        LinearLayout brandLine = new LinearLayout(this);
        brandLine.setGravity(Gravity.CENTER_VERTICAL);
        TextView shield = new TextView(this);
        shield.setText("V");
        shield.setTextSize(25f);
        shield.setTypeface(Typeface.DEFAULT_BOLD);
        shield.setTextColor(0xFFFFFFFF);
        shield.setGravity(Gravity.CENTER);
        shield.setBackgroundResource(com.veyravault.space.R.drawable.bg_pill_blue);
        brandLine.addView(shield, new LinearLayout.LayoutParams(dp(48), dp(48)));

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
        TextView lockIcon = new TextView(this);
        lockIcon.setText("ϟ");
        lockIcon.setTextSize(22f);
        lockIcon.setTypeface(Typeface.DEFAULT_BOLD);
        lockIcon.setTextColor(UiPalette.accent(this));
        lockIcon.setGravity(Gravity.CENTER);
        lockColumn.addView(lockIcon, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(24)));
        TextView lockLabel = new TextView(this);
        lockLabel.setText(fa ? "قفل فوری" : "Quick Lock");
        lockLabel.setTextSize(11f);
        lockLabel.setTypeface(Typeface.DEFAULT_BOLD);
        lockLabel.setTextColor(UiPalette.textPrimary(this));
        lockColumn.addView(lockLabel);
        lockColumn.addView(createImmediateLockSwitch(fa));
        actions.addView(lockColumn);
        header.addView(actions);

        TextView title = new TextView(this);
        title.setText(fa ? "تنظیمات اصلی برنامه" : "App Settings");
        title.setTextSize(23f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(UiPalette.textPrimary(this));
        title.setPadding(0, dp(20), 0, dp(3));
        header.addView(title);
        TextView subtitle = new TextView(this);
        subtitle.setText(fa ? "تنظیمات عمومی و مدیریت محیط اپ‌ها"
                : "General settings and app environment management");
        subtitle.setTextSize(12f);
        subtitle.setTextColor(UiPalette.textSecondary(this));
        header.addView(subtitle);
        root.addView(header);
    }

    private void addSectionTitle(LinearLayout root, String label, String icon) {
        LinearLayout line = new LinearLayout(this);
        line.setGravity(Gravity.CENTER_VERTICAL);
        line.setPadding(dp(2), dp(16), dp(2), dp(8));
        TextView glyph = new TextView(this);
        glyph.setText(icon);
        glyph.setTextSize(19f);
        glyph.setTextColor(UiPalette.accent(this));
        line.addView(glyph);
        TextView title = new TextView(this);
        title.setText(label);
        title.setTextSize(15f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(UiPalette.textPrimary(this));
        title.setPadding(dp(9), 0, 0, 0);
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
        card.addView(cardTitle(fa ? "پشتیبان‌گیری و بازیابی داده‌ها" : "Backup & Restore"));
        card.addView(bodyText(fa
                ? "جایگاه این قابلیت برای نسخه آینده رزرو شده است. هنوز هیچ پشتیبان‌گیری یا بازیابی انجام نمی‌شود و داده‌ای تغییر نمی‌کند."
                : "Reserved for a future release. Backup and restore are not active yet; no data is read, written, exported or restored."));
        root.addView(card);
    }

    private void addRow(LinearLayout root, String icon, String heading, String detail,
                       Class<?> target) {
        addRow(root, icon, heading, detail, target, false);
    }

    private void addRow(LinearLayout root, String icon, String heading, String detail,
                       Class<?> target, boolean featured) {
        LinearLayout card = createCard();
        card.setOrientation(LinearLayout.HORIZONTAL);
        card.setGravity(Gravity.CENTER_VERTICAL);
        TextView glyph = new TextView(this);
        glyph.setText(icon);
        glyph.setTextSize(21f);
        glyph.setTextColor(UiPalette.accent(this));
        glyph.setGravity(Gravity.CENTER);
        glyph.setBackgroundResource(com.veyravault.space.R.drawable.bg_pill_lightblue);
        card.addView(glyph, new LinearLayout.LayoutParams(dp(44), dp(44)));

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

        TextView arrow = new TextView(this);
        arrow.setText(LocaleHelper.isPersian(this) ? "‹" : "›");
        arrow.setTextSize(27f);
        arrow.setTextColor(UiPalette.textSecondary(this));
        card.addView(arrow);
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
        card.setBackgroundResource(com.veyravault.space.R.drawable.bg_card_rounded);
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
        nav.setBackgroundColor(0xFFF9FAFF);
        addNavItem(nav, "⌂", fa ? "داشبورد" : "Dashboard", DashboardActivity.class, false);
        addNavItem(nav, "▦", fa ? "فضاها" : "Spaces", MainActivity.class, false);
        addNavItem(nav, "+", fa ? "افزودن" : "Add", AddAppActivity.class, false);
        addNavItem(nav, "⬡", "VPN", VpnStatusActivity.class, false);
        addNavItem(nav, "⚙", fa ? "تنظیمات" : "Settings", SettingsHubActivity.class, true);
        return nav;
    }

    private void addNavItem(LinearLayout nav, String icon, String label,
                            Class<?> target, boolean selected) {
        LinearLayout item = new LinearLayout(this);
        item.setOrientation(LinearLayout.VERTICAL);
        item.setGravity(Gravity.CENTER);
        item.setPadding(dp(5), dp(5), dp(5), dp(5));
        TextView glyph = new TextView(this);
        glyph.setText(icon);
        glyph.setTextSize(20f);
        glyph.setTypeface(Typeface.DEFAULT_BOLD);
        glyph.setTextColor(selected ? UiPalette.accent(this) : UiPalette.textSecondary(this));
        glyph.setGravity(Gravity.CENTER);
        item.addView(glyph);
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
