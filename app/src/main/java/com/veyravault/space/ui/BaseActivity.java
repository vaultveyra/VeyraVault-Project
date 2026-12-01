package com.veyravault.space.ui;

import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.widget.TextView;
import android.widget.Button;
import android.widget.Toast;
import androidx.appcompat.app.AppCompatActivity;
import androidx.appcompat.widget.SwitchCompat;
import com.veyravault.space.core.LocaleHelper;
import com.veyravault.space.core.AppearanceManager;
import com.veyravault.space.security.SecurityManager;

public abstract class BaseActivity extends AppCompatActivity {
    private SwitchCompat immediateLockSwitch;
    private boolean updatingImmediateLockSwitch;
    @Override
    protected void attachBaseContext(Context newBase) {
        super.attachBaseContext(LocaleHelper.applyLocale(newBase));
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        AppearanceManager.apply(this);
        LocaleHelper.applyLocale(this);
        super.onCreate(savedInstanceState);
        if (Build.VERSION.SDK_INT >= 17) {
            getWindow().getDecorView().setLayoutDirection(
                    LocaleHelper.isPersian(this) ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR
            );
        }
    }


    /** Language action shared by primary screen headers. */
    protected TextView createLanguageAction(boolean fa) {
        TextView action = new TextView(this);
        action.setText(fa ? "فارسی  /  English" : "English  /  فارسی");
        action.setTextSize(12f);
        action.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        action.setTextColor(UiPalette.textPrimary(this));
        action.setGravity(Gravity.CENTER);
        action.setMinimumHeight(lockActionDp(48));
        action.setMinimumWidth(lockActionDp(112));
        action.setPadding(lockActionDp(14), lockActionDp(8), lockActionDp(14), lockActionDp(8));
        GradientDrawable surface = new GradientDrawable();
        surface.setColor(UiPalette.accentSurface(this));
        surface.setCornerRadius(lockActionDp(16));
        surface.setStroke(lockActionDp(1), UiPalette.border(this));
        action.setBackground(surface);
        action.setContentDescription(fa ? "تغییر زبان؛ فارسی و انگلیسی" : "Change language; Persian and English");
        action.setOnClickListener(view -> {
            LocaleHelper.toggleLanguage(BaseActivity.this);
            recreate();
        });
        return action;
    }

/**
     * A real, stateful lock switch. ON means the app session is locked; OFF means
     * the authenticated session is open. Turning it OFF never authenticates or
     * bypasses PIN/Pattern verification.
     */
    protected SwitchCompat createImmediateLockSwitch(boolean fa) {
        SwitchCompat toggle = new SwitchCompat(this);
        toggle.setTextOn(fa ? "قفل" : "Locked");
        toggle.setTextOff(fa ? "باز" : "Open");
        toggle.setShowText(false);
        toggle.setTextSize(12f);
        toggle.setTextColor(UiPalette.textPrimary(this));
        toggle.setContentDescription(fa
                ? "قفل فوری؛ روشن کردن برای قفل کردن برنامه"
                : "Quick Lock; turn on to lock the app");
        toggle.setMinimumHeight(lockActionDp(48));
        toggle.setChecked(SecurityManager.isLockEnabled(this)
                && !SecurityManager.isSessionUnlocked(this));
        toggle.setTrackTintList(new ColorStateList(
                new int[][] { new int[] { android.R.attr.state_checked }, new int[] {} },
                new int[] { UiPalette.accent(this), UiPalette.border(this) }));
        toggle.setThumbTintList(new ColorStateList(
                new int[][] { new int[] { android.R.attr.state_checked }, new int[] {} },
                new int[] { UiPalette.onAccent(this), UiPalette.surface(this) }));
        immediateLockSwitch = toggle;
        toggle.setOnCheckedChangeListener((buttonView, isChecked) -> {
            if (updatingImmediateLockSwitch) return;
            if (!isChecked) {
                setImmediateLockSwitchChecked(SecurityManager.isLockEnabled(BaseActivity.this)
                        && !SecurityManager.isSessionUnlocked(BaseActivity.this));
                if (!SecurityManager.isSessionUnlocked(BaseActivity.this)) {
                    Toast.makeText(BaseActivity.this,
                            fa ? "برای باز کردن قفل، PIN یا Pattern را وارد کنید."
                               : "Enter your PIN or Pattern to unlock.",
                            Toast.LENGTH_LONG).show();
                }
                return;
            }
            if (!SecurityManager.isLockEnabled(BaseActivity.this)) {
                setImmediateLockSwitchChecked(false);
                Toast.makeText(BaseActivity.this,
                        fa ? "ابتدا PIN یا Pattern را در بخش امنیت تنظیم کنید."
                           : "Set a PIN or Pattern in Security Settings before locking.",
                        Toast.LENGTH_LONG).show();
                startActivity(new Intent(BaseActivity.this, SecuritySettingsActivity.class));
                return;
            }
            SecurityManager.lockSession();
            setImmediateLockSwitchChecked(true);
            Intent lock = new Intent(BaseActivity.this, SecurityLockActivity.class);
            lock.addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
            startActivity(lock);
        });
        return toggle;
    }

private void setImmediateLockSwitchChecked(boolean checked) {
        if (immediateLockSwitch == null) return;
        updatingImmediateLockSwitch = true;
        immediateLockSwitch.setChecked(checked);
        updatingImmediateLockSwitch = false;
    }

    private int lockActionDp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void styleVeyraActionButton(Button button, int fill, int foreground, int stroke) {
        if (button == null) return;
        GradientDrawable surface = new GradientDrawable();
        surface.setColor(fill);
        surface.setCornerRadius(lockActionDp(16));
        surface.setStroke(lockActionDp(1), stroke);
        button.setBackground(surface);
        button.setTextColor(foreground);
        button.setTextSize(13f);
        button.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        button.setAllCaps(false);
        button.setMinHeight(lockActionDp(48));
        button.setPadding(lockActionDp(14), lockActionDp(8),
                lockActionDp(14), lockActionDp(8));
    }

    /** Strong primary action using the active theme's contrast-safe accent foreground. */
    protected void styleVeyraPrimaryAction(Button button) {
        styleVeyraActionButton(button, UiPalette.accent(this),
                UiPalette.onAccent(this), UiPalette.accent(this));
    }

    /** Secondary action for navigation, reset or non-destructive alternatives. */
    protected void styleVeyraSecondaryAction(Button button) {
        styleVeyraActionButton(button, UiPalette.accentSurface(this),
                UiPalette.textPrimary(this), UiPalette.border(this));
    }

    /** Destructive/disable action, clearly distinguished from ordinary navigation. */
    protected void styleVeyraWarningAction(Button button) {
        styleVeyraActionButton(button, UiPalette.errorSurface(this),
                UiPalette.error(this), UiPalette.error(this));
    }

    /** Shared semantic tint for CheckBox/RadioButton selection affordances. */
    protected ColorStateList veyraSelectionTint() {
        return new ColorStateList(
                new int[][] {
                        new int[] { -android.R.attr.state_enabled },
                        new int[] { android.R.attr.state_checked },
                        new int[] {}
                },
                new int[] {
                        UiPalette.muted(this),
                        UiPalette.accent(this),
                        UiPalette.border(this)
                });
    }

    protected View createQuickLockControl(boolean fa) {
        LinearLayout control = new LinearLayout(this);
        control.setOrientation(LinearLayout.HORIZONTAL);
        control.setGravity(Gravity.CENTER_VERTICAL);
        control.setPadding(lockActionDp(10), lockActionDp(6), lockActionDp(10), lockActionDp(6));
        GradientDrawable surface = new GradientDrawable();
        surface.setColor(UiPalette.accentSurface(this));
        surface.setCornerRadius(lockActionDp(15));
        surface.setStroke(lockActionDp(1), UiPalette.border(this));
        control.setBackground(surface);
        ImageView icon = new ImageView(this);
        icon.setImageResource(com.veyravault.space.R.drawable.ic_vv_nav_lock);
        icon.setColorFilter(UiPalette.accent(this));
        icon.setContentDescription(fa ? "نماد قفل فوری" : "Quick Lock icon");
        control.addView(icon, new LinearLayout.LayoutParams(lockActionDp(20), lockActionDp(20)));
        TextView label = new TextView(this);
        label.setText(fa ? "قفل فوری" : "Instant Lock");
        label.setTextSize(12f);
        label.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        label.setTextColor(UiPalette.textPrimary(this));
        label.setPadding(lockActionDp(8), 0, lockActionDp(8), 0);
        // This header control is wrap-content; give the localized label its intrinsic width.
        // A zero-width weighted child has no guaranteed extra width to receive here.
        control.addView(label, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        control.addView(createImmediateLockSwitch(fa));
        return control;
    }

    protected View createVeyraBottomNavigation(boolean fa, String selectedTab) {
        LinearLayout nav = new LinearLayout(this);
        nav.setOrientation(LinearLayout.HORIZONTAL);
        nav.setGravity(Gravity.CENTER);
        nav.setPadding(lockActionDp(6), lockActionDp(6), lockActionDp(6), lockActionDp(6));
        nav.setMinimumHeight(lockActionDp(74));
        GradientDrawable background = new GradientDrawable();
        background.setColor(UiPalette.surface(this));
        background.setCornerRadius(lockActionDp(19));
        background.setStroke(lockActionDp(1), UiPalette.border(this));
        nav.setBackground(background);
        nav.setElevation(lockActionDp(5));
        LinearLayout.LayoutParams outerParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        outerParams.setMargins(lockActionDp(12), lockActionDp(5), lockActionDp(12), lockActionDp(9));
        nav.setLayoutParams(outerParams);
        addVeyraNavItem(nav, fa ? "داشبورد" : "Dashboard",
                com.veyravault.space.R.drawable.ic_vv_nav_dashboard, DashboardActivity.class,
                "dashboard".equals(selectedTab), false, fa);
        addVeyraNavItem(nav, fa ? "فضاها" : "Spaces",
                com.veyravault.space.R.drawable.ic_vv_nav_spaces, MainActivity.class,
                "spaces".equals(selectedTab), false, fa);
        addVeyraNavItem(nav, fa ? "افزودن" : "Add",
                com.veyravault.space.R.drawable.ic_vv_nav_add, AddAppActivity.class,
                "add".equals(selectedTab), true, fa);
        addVeyraNavItem(nav, "VPN",
                com.veyravault.space.R.drawable.ic_vv_nav_vpn, VpnStatusActivity.class,
                "vpn".equals(selectedTab), false, fa);
        addVeyraNavItem(nav, fa ? "تنظیمات" : "Settings",
                com.veyravault.space.R.drawable.ic_vv_nav_settings, SettingsHubActivity.class,
                "settings".equals(selectedTab), false, fa);
        return nav;
    }

    private void addVeyraNavItem(LinearLayout nav, String label, int iconResource,
                                Class<?> target, boolean selected, boolean addAction, boolean fa) {
        LinearLayout item = new LinearLayout(this);
        item.setOrientation(LinearLayout.VERTICAL);
        item.setGravity(Gravity.CENTER);
        item.setPadding(lockActionDp(2), lockActionDp(4), lockActionDp(2), lockActionDp(4));
        item.setMinimumHeight(lockActionDp(60));
        item.setClickable(true);
        item.setFocusable(true);
        item.setSelected(selected);
        item.setContentDescription(label + (selected ? (fa ? "، انتخاب‌شده" : ", selected") : ""));
        if (selected && !addAction) {
            GradientDrawable active = new GradientDrawable();
            active.setColor(UiPalette.accentSurface(this));
            active.setCornerRadius(lockActionDp(14));
            active.setStroke(lockActionDp(1), UiPalette.border(this));
            item.setBackground(active);
        }
        ImageView icon = new ImageView(this);
        icon.setImageResource(iconResource);
        icon.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        if (addAction) {
            GradientDrawable circle = new GradientDrawable();
            circle.setShape(GradientDrawable.OVAL);
            circle.setColor(UiPalette.accent(this));
            icon.setBackground(circle);
            icon.setPadding(lockActionDp(10), lockActionDp(10), lockActionDp(10), lockActionDp(10));
            icon.setColorFilter(UiPalette.onAccent(this));
            icon.setContentDescription(fa ? "افزودن برنامه" : "Add app");
            item.addView(icon, new LinearLayout.LayoutParams(lockActionDp(42), lockActionDp(42)));
        } else {
            icon.setColorFilter(selected ? UiPalette.accent(this) : UiPalette.textSecondary(this));
            icon.setContentDescription(label);
            item.addView(icon, new LinearLayout.LayoutParams(lockActionDp(22), lockActionDp(22)));
        }
        TextView text = new TextView(this);
        text.setText(label);
        text.setGravity(Gravity.CENTER);
        text.setTextSize(11f);
        text.setSingleLine(true);
        text.setTypeface(selected ? android.graphics.Typeface.DEFAULT_BOLD : android.graphics.Typeface.DEFAULT);
        text.setTextColor(selected ? UiPalette.accent(this) : UiPalette.textSecondary(this));
        text.setPadding(0, lockActionDp(3), 0, 0);
        text.setEllipsize(android.text.TextUtils.TruncateAt.END);
        item.addView(text, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        nav.addView(item, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        if (!selected) item.setOnClickListener(v -> startActivity(new Intent(BaseActivity.this, target)));
    }

    /**
     * Shared language/quick-lock actions that reflow when the available header width
     * is constrained or the system font is enlarged. The same View instances are
     * moved between layouts so the authenticated switch state/listener is retained.
     */
    protected void populateResponsiveHeaderActions(LinearLayout actions, boolean fa) {
        if (actions == null) return;
        final View language = createLanguageAction(fa);
        final LinearLayout quickLock = (LinearLayout) createQuickLockControl(fa);
        actions.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        Runnable useHorizontalLayout = () -> {
            actions.removeAllViews();
            actions.setOrientation(LinearLayout.HORIZONTAL);
            actions.setGravity(Gravity.CENTER_VERTICAL);
            quickLock.setGravity(Gravity.CENTER);
            actions.addView(language, new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
            LinearLayout.LayoutParams lockParams = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.15f);
            lockParams.setMarginStart(lockActionDp(8));
            actions.addView(quickLock, lockParams);
        };

        Runnable useCompactLayout = () -> {
            actions.removeAllViews();
            actions.setOrientation(LinearLayout.VERTICAL);
            actions.setGravity(Gravity.CENTER_HORIZONTAL);
            quickLock.setGravity(Gravity.CENTER);
            actions.addView(language, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            LinearLayout.LayoutParams lockParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            lockParams.topMargin = lockActionDp(8);
            actions.addView(quickLock, lockParams);
        };

        useHorizontalLayout.run();
        actions.addOnLayoutChangeListener((view, left, top, right, bottom,
                                           oldLeft, oldTop, oldRight, oldBottom) -> {
            int availableWidth = right - left
                    - actions.getPaddingLeft() - actions.getPaddingRight();
            if (availableWidth <= 0) return;
            boolean compact = availableWidth <= lockActionDp(320)
                    || getResources().getConfiguration().fontScale >= 1.25f;
            boolean currentlyCompact = actions.getOrientation() == LinearLayout.VERTICAL;
            if (compact != currentlyCompact) {
                if (compact) useCompactLayout.run();
                else useHorizontalLayout.run();
            }
        });
    }

    /**
     * Shared, theme-aware header for settings/detail destinations.
     * The page keeps its own content hierarchy; this shell only supplies identity,
     * locale, authenticated quick-lock and a safe back affordance.
     */
    protected View createVeyraDetailHeader(boolean fa, String titleText, String subtitleText) {
        LinearLayout container = new LinearLayout(this);
        container.setOrientation(LinearLayout.VERTICAL);
        container.setPadding(lockActionDp(14), lockActionDp(12),
                lockActionDp(14), lockActionDp(14));

        GradientDrawable surface = new GradientDrawable();
        surface.setColor(UiPalette.surfaceElevated(this));
        surface.setCornerRadius(lockActionDp(20));
        surface.setStroke(lockActionDp(1), UiPalette.border(this));
        container.setBackground(surface);
        container.setElevation(lockActionDp(2));

        LinearLayout brandLine = new LinearLayout(this);
        brandLine.setOrientation(LinearLayout.HORIZONTAL);
        brandLine.setGravity(Gravity.CENTER_VERTICAL);

        ImageView shield = new ImageView(this);
        shield.setImageResource(com.veyravault.space.R.drawable.ic_veyra_shield_mark);
        shield.setScaleType(ImageView.ScaleType.FIT_CENTER);
        shield.setContentDescription(fa ? "نشان سپر VeyraVault" : "VeyraVault shield");
        brandLine.addView(shield, new LinearLayout.LayoutParams(
                lockActionDp(38), lockActionDp(42)));

        LinearLayout identity = new LinearLayout(this);
        identity.setOrientation(LinearLayout.VERTICAL);
        identity.setPaddingRelative(lockActionDp(9), 0, lockActionDp(8), 0);
        TextView brand = new TextView(this);
        brand.setText("VeyraVault");
        brand.setTextSize(17f);
        brand.setTypeface(android.graphics.Typeface.create(
                "sans-serif", android.graphics.Typeface.BOLD));
        brand.setTextColor(UiPalette.textPrimary(this));
        identity.addView(brand);

        TextView brandTagline = new TextView(this);
        brandTagline.setText(fa ? "امن · مستقل · سریع" : "Secure · Independent · Responsive");
        brandTagline.setTextSize(10f);
        brandTagline.setTextColor(UiPalette.muted(this));
        identity.addView(brandTagline);
        brandLine.addView(identity, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        ImageView back = new ImageView(this);
        back.setImageResource(com.veyravault.space.R.drawable.ic_vv_nav_chevron_right);
        back.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        back.setColorFilter(UiPalette.textPrimary(this));
        back.setRotation(fa ? 0f : 180f);
        back.setMinimumWidth(lockActionDp(48));
        back.setMinimumHeight(lockActionDp(48));
        back.setContentDescription(fa ? "بازگشت به صفحه قبل" : "Back to previous screen");
        back.setClickable(true);
        back.setFocusable(true);
        back.setOnClickListener(v -> finish());
        brandLine.addView(back, new LinearLayout.LayoutParams(
                lockActionDp(48), lockActionDp(48)));
        container.addView(brandLine);

        LinearLayout controls = new LinearLayout(this);
        controls.setPadding(0, lockActionDp(10), 0, lockActionDp(10));
        populateResponsiveHeaderActions(controls, fa);
        container.addView(controls);

        TextView title = new TextView(this);
        title.setText(titleText == null ? "" : titleText);
        title.setTextSize(19f);
        title.setTypeface(android.graphics.Typeface.create(
                "sans-serif", android.graphics.Typeface.BOLD));
        title.setTextColor(UiPalette.textPrimary(this));
        title.setPadding(0, lockActionDp(4), 0, 0);
        container.addView(title);

        if (subtitleText != null && !subtitleText.trim().isEmpty()) {
            TextView subtitle = new TextView(this);
            subtitle.setText(subtitleText);
            subtitle.setTextSize(11.5f);
            subtitle.setTextColor(UiPalette.textSecondary(this));
            subtitle.setLineSpacing(lockActionDp(2), 1f);
            subtitle.setPadding(0, lockActionDp(5), 0, 0);
            container.addView(subtitle);
        }
        container.setContentDescription("VeyraVault " + (titleText == null ? "" : titleText));
        return container;
    }

    @Override
    protected void onResume() {
        super.onResume();
        setImmediateLockSwitchChecked(SecurityManager.isLockEnabled(this)
                && !SecurityManager.isSessionUnlocked(this));
        if (!(this instanceof SecurityLockActivity) && !SecurityManager.isSessionUnlocked(this)) {
            startActivity(new Intent(this, SecurityLockActivity.class));
        }
    }
}
