package com.veyravault.space.ui;

import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.View;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.CompoundButton;
import android.widget.LinearLayout;
import android.widget.ImageView;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import com.veyravault.space.R;
import com.veyravault.space.core.LocaleHelper;
import com.veyravault.space.security.AppLockPolicy;
import com.veyravault.space.security.SecurityManager;
import com.veyravault.space.security.VaultDeviceAdminReceiver;

public class SecuritySettingsActivity extends BaseActivity {

    private CheckBox antiUninstallSwitch;
    private RadioGroup backgroundTimeoutChoices;
    private final int[] backgroundTimeoutValues = {
            AppLockPolicy.TIMEOUT_IMMEDIATELY,
            AppLockPolicy.TIMEOUT_30_SECONDS,
            AppLockPolicy.TIMEOUT_1_MINUTE,
            AppLockPolicy.TIMEOUT_5_MINUTES
    };
    private final int[] backgroundTimeoutIds = new int[4];
    private boolean updatingBackgroundTimeoutChoices;
    private boolean fa;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        fa = LocaleHelper.isPersian(this);

        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(UiPalette.page(this));
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(UiPalette.page(this));
        root.setPadding(dp(16), dp(12), dp(16), dp(28));
        sv.addView(root);

        root.addView(createVeyraDetailHeader(fa,
                fa ? "امنیت و حریم خصوصی" : "Security & Privacy",
                fa ? "مدیریت قفل برنامه، زمان قفل خودکار و محافظت مدیر دستگاه"
                        : "Manage app lock, automatic-lock policy and Android Device Admin"));

        LinearLayout cardAnti = makeCard();
        cardAnti.addView(makeSectionTitle(
                R.drawable.ic_vv_settings_security, getString(R.string.anti_uninstall_title)));

        TextView antiDesc = new TextView(this);
        antiDesc.setText(getString(R.string.anti_uninstall_desc));
        antiDesc.setTextSize(13f);
        antiDesc.setTextColor(UiPalette.textSecondary(getApplicationContext()));
        antiDesc.setPadding(0, dp(10), 0, dp(16));
        cardAnti.addView(antiDesc);

        antiUninstallSwitch = new CheckBox(this);
        antiUninstallSwitch.setText(fa ? "فعال‌سازی دسترسی مدیر دستگاه اندروید" : "Enable Android Device Admin");
        antiUninstallSwitch.setTextColor(UiPalette.textPrimary(this));
        antiUninstallSwitch.setButtonTintList(veyraSelectionTint());
        antiUninstallSwitch.setMinHeight(dp(48));
        antiUninstallSwitch.setChecked(VaultDeviceAdminReceiver.isAntiUninstallActive(this));
        antiUninstallSwitch.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(CompoundButton buttonView, boolean isChecked) {
                VaultDeviceAdminReceiver.setAntiUninstallEnabled(SecuritySettingsActivity.this, isChecked, 901);
                if (!isChecked) {
                    Toast.makeText(SecuritySettingsActivity.this,
                            fa ? "محافظت حذف غیرفعال شد. اکنون برنامه قابل حذف است." : "Uninstall protection disabled.",
                            Toast.LENGTH_SHORT).show();
                }
            }
        });
        cardAnti.addView(antiUninstallSwitch);
        root.addView(cardAnti);

        LinearLayout cardLock = makeCard();
        cardLock.addView(makeSectionTitle(
                R.drawable.ic_vv_nav_lock,
                fa ? "قفل امنیتی برنامه (الگو یا پین)" : "App Lock (Pattern or PIN)"));

        Button btnPattern = new Button(this);
        btnPattern.setAllCaps(false);
        btnPattern.setText(fa ? "تنظیم قفل الگو (Pattern Lock)" : "Set Pattern Lock");
        styleVeyraPrimaryAction(btnPattern);
        btnPattern.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                Intent i = new Intent(SecuritySettingsActivity.this, SecurityLockActivity.class);
                i.putExtra("setup_mode", SecurityManager.MODE_PATTERN);
                startActivity(i);
            }
        });
        cardLock.addView(btnPattern);

        Button btnPin = new Button(this);
        btnPin.setAllCaps(false);
        btnPin.setText(fa ? "تنظیم رمز پین عددی (PIN Code)" : "Set Numeric PIN Lock");
        styleVeyraSecondaryAction(btnPin);
        btnPin.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                Intent i = new Intent(SecuritySettingsActivity.this, SecurityLockActivity.class);
                i.putExtra("setup_mode", SecurityManager.MODE_PIN);
                startActivity(i);
            }
        });
        cardLock.addView(btnPin);

        Button btnDisableLock = new Button(this);
        btnDisableLock.setAllCaps(false);
        btnDisableLock.setText(fa ? "غیرفعال کردن قفل برنامه" : "Disable App Lock");
        styleVeyraWarningAction(btnDisableLock);
        btnDisableLock.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (SecurityManager.setLockCredential(SecuritySettingsActivity.this, SecurityManager.MODE_NONE, "")) {
                    Toast.makeText(SecuritySettingsActivity.this, fa ? "قفل برنامه غیرفعال شد" : "App lock disabled", Toast.LENGTH_SHORT).show();
                } else {
                    Toast.makeText(SecuritySettingsActivity.this, fa ? "ذخیره تغییرات ناموفق بود." : "Could not save the change.", Toast.LENGTH_LONG).show();
                }
            }
        });
        cardLock.addView(btnDisableLock);

        TextView timeoutTitle = new TextView(this);
        timeoutTitle.setText(fa ? "قفل خودکار هنگام خروج از برنامه" : "Automatic lock when leaving the app");
        timeoutTitle.setTextSize(15f);
        timeoutTitle.setTypeface(Typeface.DEFAULT_BOLD);
        timeoutTitle.setTextColor(UiPalette.textPrimary(this));
        timeoutTitle.setPadding(0, dp(18), 0, dp(4));
        cardLock.addView(timeoutTitle);

        TextView timeoutDescription = new TextView(this);
        timeoutDescription.setText(fa
                ? "زمان از وقتی شروع می‌شود که آخرین صفحهٔ VeyraVault از پیش‌زمینه خارج شود. با بازگشت پیش از پایان زمان، شمارش متوقف می‌شود. این گزینه فقط با PIN یا Pattern فعال اثر قفل دارد."
                : "The timer starts when the last VeyraVault screen leaves the foreground. Returning before it expires cancels the timer. Locking takes effect only when a PIN or Pattern is configured.");
        timeoutDescription.setTextSize(12f);
        timeoutDescription.setTextColor(UiPalette.textSecondary(this));
        timeoutDescription.setPadding(0, 0, 0, dp(8));
        cardLock.addView(timeoutDescription);

        backgroundTimeoutChoices = new RadioGroup(this);
        backgroundTimeoutChoices.setOrientation(RadioGroup.VERTICAL);
        String[] timeoutLabels = fa
                ? new String[] {"بلافاصله", "پس از ۳۰ ثانیه", "پس از ۱ دقیقه", "پس از ۵ دقیقه"}
                : new String[] {"Immediately", "After 30 seconds", "After 1 minute", "After 5 minutes"};
        for (int i = 0; i < backgroundTimeoutValues.length; i++) {
            RadioButton option = new RadioButton(this);
            backgroundTimeoutIds[i] = View.generateViewId();
            option.setId(backgroundTimeoutIds[i]);
            option.setText(timeoutLabels[i]);
            option.setTextSize(13f);
            option.setTextColor(UiPalette.textPrimary(this));
            option.setButtonTintList(veyraSelectionTint());
            option.setMinHeight(dp(52));
            option.setPadding(dp(12), dp(6), dp(12), dp(6));
            LinearLayout.LayoutParams optionParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            optionParams.bottomMargin = dp(6);
            backgroundTimeoutChoices.addView(option, optionParams);
        }
        backgroundTimeoutChoices.setOnCheckedChangeListener((group, checkedId) -> {
            if (updatingBackgroundTimeoutChoices) return;
            int selectedIndex = -1;
            for (int i = 0; i < backgroundTimeoutIds.length; i++) {
                if (backgroundTimeoutIds[i] == checkedId) {
                    selectedIndex = i;
                    break;
                }
            }
            if (selectedIndex < 0) return;
            styleTimeoutOptionBackgrounds();
            if (!AppLockPolicy.setBackgroundTimeoutSeconds(
                    SecuritySettingsActivity.this, backgroundTimeoutValues[selectedIndex])) {
                Toast.makeText(SecuritySettingsActivity.this,
                        fa ? "ذخیره زمان قفل خودکار ناموفق بود."
                           : "Could not save the automatic lock timeout.",
                        Toast.LENGTH_LONG).show();
                refreshBackgroundTimeoutChoices();
            }
        });
        refreshBackgroundTimeoutChoices();
        cardLock.addView(backgroundTimeoutChoices);
        root.addView(cardLock);

        LinearLayout cardDisguise = makeCard();
        TextView disTitle = new TextView(this);
        disTitle.setText(fa ? "آیکون و نام لانچر" : "Launcher Icon & Label");
        disTitle.setTypeface(Typeface.DEFAULT_BOLD);
        disTitle.setTextSize(16f);
        disTitle.setTextColor(UiPalette.textPrimary(getApplicationContext()));
        cardDisguise.addView(disTitle);

        TextView disDescription = new TextView(this);
        disDescription.setText(fa
                ? "مدیریت گزینه‌های آیکون و نام موجود در صفحه مستقل تنظیمات."
                : "Manage the available launcher icon and label options in the dedicated settings screen.");
        disDescription.setTextSize(12f);
        disDescription.setTextColor(UiPalette.textSecondary(getApplicationContext()));
        disDescription.setPadding(0, dp(6), 0, dp(10));
        cardDisguise.addView(disDescription);

        Button openLauncherOptions = new Button(this);
        openLauncherOptions.setAllCaps(false);
        openLauncherOptions.setText(fa ? "انتخاب آیکون و نام" : "Choose Icon & Label");
        styleVeyraSecondaryAction(openLauncherOptions);
        openLauncherOptions.setOnClickListener(v ->
                startActivity(new Intent(SecuritySettingsActivity.this, AppIconNameActivity.class)));
        cardDisguise.addView(openLauncherOptions);
        root.addView(cardDisguise);

        setContentView(sv);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (antiUninstallSwitch != null) {
            antiUninstallSwitch.setChecked(VaultDeviceAdminReceiver.isAntiUninstallActive(this));
        }
        refreshBackgroundTimeoutChoices();
    }

    private void refreshBackgroundTimeoutChoices() {
        if (backgroundTimeoutChoices == null) return;
        int saved = AppLockPolicy.getBackgroundTimeoutSeconds(this);
        int selectedId = backgroundTimeoutIds[0];
        for (int i = 0; i < backgroundTimeoutValues.length; i++) {
            if (backgroundTimeoutValues[i] == saved) {
                selectedId = backgroundTimeoutIds[i];
                break;
            }
        }
        updatingBackgroundTimeoutChoices = true;
        backgroundTimeoutChoices.check(selectedId);
        updatingBackgroundTimeoutChoices = false;
        styleTimeoutOptionBackgrounds();
    }

    private void styleTimeoutOptionBackgrounds() {
        if (backgroundTimeoutChoices == null) return;
        for (int i = 0; i < backgroundTimeoutChoices.getChildCount(); i++) {
            View child = backgroundTimeoutChoices.getChildAt(i);
            if (child instanceof RadioButton) {
                child.setBackground(timeoutOptionBackground(((RadioButton) child).isChecked()));
            }
        }
    }

    private RippleDrawable timeoutOptionBackground(boolean selected) {
        GradientDrawable surface = new GradientDrawable();
        surface.setColor(selected ? UiPalette.accentSurface(this)
                : UiPalette.surfaceSecondary(this));
        surface.setCornerRadius(dp(13));
        surface.setStroke(dp(1), selected ? UiPalette.accent(this) : UiPalette.border(this));

        GradientDrawable mask = new GradientDrawable();
        mask.setColor(Color.WHITE);
        mask.setCornerRadius(dp(13));
        return new RippleDrawable(
                ColorStateList.valueOf(UiPalette.accentSurface(this)), surface, mask);
    }

    private LinearLayout makeSectionTitle(int iconResource, String titleText) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(dp(48));
        row.setContentDescription(titleText);

        ImageView icon = new ImageView(this);
        icon.setImageResource(iconResource);
        icon.setColorFilter(UiPalette.accent(this));
        icon.setContentDescription(null);
        LinearLayout.LayoutParams iconParams = new LinearLayout.LayoutParams(dp(24), dp(24));
        iconParams.setMarginEnd(dp(10));
        row.addView(icon, iconParams);

        TextView title = new TextView(this);
        title.setText(titleText);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextSize(16f);
        title.setTextColor(UiPalette.textPrimary(this));
        row.addView(title, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        return row;
    }

    private LinearLayout makeCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(UiPalette.surfaceElevated(this));
        surface.setCornerRadius(dp(18));
        surface.setStroke(dp(1), UiPalette.border(this));
        card.setBackground(surface);
        card.setPadding(dp(16), dp(16), dp(16), dp(16));
        card.setElevation(dp(2));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(12);
        card.setLayoutParams(lp);
        return card;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

}
