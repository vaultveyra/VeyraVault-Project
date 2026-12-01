package com.veyravault.space.ui;

import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import com.veyravault.space.R;
import com.veyravault.space.core.LocaleHelper;
import com.veyravault.space.security.SecurityManager;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class SecurityLockActivity extends BaseActivity {
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private ExecutorService credentialExecutor;
    private int credentialGeneration;
    private TextView operationStatus;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        credentialExecutor = Executors.newSingleThreadExecutor(runnable -> {
            Thread thread = new Thread(runnable, "Veyra-LockCredential");
            thread.setDaemon(true);
            return thread;
        });

        final boolean fa = LocaleHelper.isPersian(this);
        final int setupMode = getIntent().getIntExtra("setup_mode", -1);
        final int mode = setupMode != -1 ? setupMode : SecurityManager.getLockMode(this);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        root.setPadding(dp(20), dp(28), dp(20), dp(28));
        root.setBackgroundColor(UiPalette.page(this));
        scroll.addView(root, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        LinearLayout securityCard = new LinearLayout(this);
        securityCard.setOrientation(LinearLayout.VERTICAL);
        securityCard.setGravity(Gravity.CENTER_HORIZONTAL);
        securityCard.setPadding(dp(20), dp(24), dp(20), dp(24));
        GradientDrawable cardSurface = new GradientDrawable();
        cardSurface.setColor(UiPalette.surfaceElevated(this));
        cardSurface.setCornerRadius(dp(24));
        cardSurface.setStroke(dp(1), UiPalette.border(this));
        securityCard.setBackground(cardSurface);
        securityCard.setElevation(dp(3));
        root.addView(securityCard, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        ImageView shield = new ImageView(this);
        shield.setImageResource(R.drawable.ic_veyra_shield_mark);
        shield.setScaleType(ImageView.ScaleType.FIT_CENTER);
        shield.setColorFilter(UiPalette.accent(this));
        shield.setContentDescription(fa ? "نشان امنیتی VeyraVault" : "VeyraVault security shield");
        securityCard.addView(shield, new LinearLayout.LayoutParams(dp(64), dp(70)));

        TextView brand = new TextView(this);
        brand.setText("VeyraVault");
        brand.setTextColor(UiPalette.textPrimary(this));
        brand.setTextSize(23f);
        brand.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        brand.setGravity(Gravity.CENTER);
        brand.setPadding(0, dp(8), 0, 0);
        securityCard.addView(brand);

        TextView title = new TextView(this);
        title.setText(setupMode != -1
                ? (fa ? "ثبت قفل امنیتی جدید" : "Set New Security Lock")
                : (fa ? "قفل امنیتی VeyraVault" : "VeyraVault Security Lock"));
        title.setTextColor(UiPalette.textPrimary(this));
        title.setTextSize(19f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setGravity(Gravity.CENTER);
        title.setPadding(0, dp(18), 0, 0);
        securityCard.addView(title);

        final TextView sub = new TextView(this);
        sub.setTextColor(UiPalette.textSecondary(this));
        sub.setTextSize(13f);
        sub.setGravity(Gravity.CENTER);
        sub.setLineSpacing(dp(2), 1f);
        sub.setPadding(dp(4), dp(8), dp(4), dp(22));
        sub.setText(mode == SecurityManager.MODE_PATTERN
                ? (fa ? "الگوی امنیتی خود را رسم کنید (حداقل ۴ نقطه)" : "Draw your security pattern (min 4 dots)")
                : (fa ? "رمز پین عددی خود را وارد کنید" : "Enter your numeric PIN code"));
        securityCard.addView(sub);

        operationStatus = new TextView(this);
        operationStatus.setTextColor(UiPalette.accent(this));
        operationStatus.setTextSize(12f);
        operationStatus.setGravity(Gravity.CENTER);
        operationStatus.setPadding(dp(12), dp(8), dp(12), dp(8));
        GradientDrawable statusSurface = new GradientDrawable();
        statusSurface.setColor(UiPalette.accentSurface(this));
        statusSurface.setCornerRadius(dp(12));
        statusSurface.setStroke(dp(1), UiPalette.border(this));
        operationStatus.setBackground(statusSurface);
        operationStatus.setVisibility(TextView.GONE);
        if (android.os.Build.VERSION.SDK_INT >= 19) {
            operationStatus.setAccessibilityLiveRegion(TextView.ACCESSIBILITY_LIVE_REGION_POLITE);
        }
        securityCard.addView(operationStatus);

        if (mode == SecurityManager.MODE_PATTERN) {
            final PatternLockView patternView = new PatternLockView(this);
            int availableWidth = getResources().getDisplayMetrics().widthPixels - dp(88);
            int patternSize = Math.max(dp(1), Math.min(dp(320), availableWidth));
            patternView.setContentDescription(fa
                    ? "الگوی قفل؛ اتصال حداقل چهار نقطه"
                    : "Pattern lock; connect at least four dots");
            LinearLayout.LayoutParams patternParams = new LinearLayout.LayoutParams(
                    patternSize, patternSize);
            patternParams.gravity = Gravity.CENTER_HORIZONTAL;
            securityCard.addView(patternView, patternParams);
            securityCard.addOnLayoutChangeListener((view, left, top, right, bottom,
                                                    oldLeft, oldTop, oldRight, oldBottom) -> {
                if ((right - left) == (oldRight - oldLeft)) return;
                int measuredAvailableWidth = securityCard.getWidth()
                        - securityCard.getPaddingLeft() - securityCard.getPaddingRight();
                if (measuredAvailableWidth <= 0) return;
                int desiredPatternSize = Math.max(dp(1),
                        Math.min(dp(320), measuredAvailableWidth));
                ViewGroup.LayoutParams currentParams = patternView.getLayoutParams();
                if (currentParams == null
                        || (currentParams.width == desiredPatternSize
                        && currentParams.height == desiredPatternSize)) return;
                currentParams.width = desiredPatternSize;
                currentParams.height = desiredPatternSize;
                patternView.setLayoutParams(currentParams);
            });
            patternView.setOnPatternListener(new PatternLockView.OnPatternListener() {
                @Override
                public void onPatternComplete(String patternString) {
                    if (patternString.length() < 4) {
                        Toast.makeText(SecurityLockActivity.this,
                                fa ? "حداقل ۴ نقطه را وصل کنید" : "Connect at least 4 dots",
                                Toast.LENGTH_SHORT).show();
                        patternView.clearPattern();
                        return;
                    }
                    submitCredential(mode, setupMode, patternString, fa,
                            null, null, patternView);
                }
            });
        } else {
            final EditText pinInput = new EditText(this);
            pinInput.setInputType(InputType.TYPE_CLASS_NUMBER
                    | InputType.TYPE_NUMBER_VARIATION_PASSWORD);
            pinInput.setTextColor(UiPalette.textPrimary(this));
            pinInput.setHintTextColor(UiPalette.muted(this));
            pinInput.setHint("••••");
            pinInput.setGravity(Gravity.CENTER);
            pinInput.setTextSize(25f);
            pinInput.setSingleLine(true);
            pinInput.setPadding(dp(16), dp(10), dp(16), dp(10));
            pinInput.setMinHeight(dp(60));
            GradientDrawable inputSurface = new GradientDrawable();
            inputSurface.setColor(UiPalette.surfaceSecondary(this));
            inputSurface.setCornerRadius(dp(16));
            inputSurface.setStroke(dp(1), UiPalette.border(this));
            pinInput.setBackground(inputSurface);
            pinInput.setContentDescription(fa ? "ورودی رمز PIN" : "PIN credential input");
            securityCard.addView(pinInput, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

            Button btn = new Button(this);
            btn.setText(setupMode != -1
                    ? (fa ? "ذخیره رمز پین" : "Save PIN")
                    : (fa ? "بازگشایی قفل" : "Unlock"));
            styleVeyraPrimaryAction(btn);
            btn.setMinHeight(dp(50));
            LinearLayout.LayoutParams buttonParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            buttonParams.topMargin = dp(20);
            securityCard.addView(btn, buttonParams);

            btn.setOnClickListener(v -> {
                String pin = pinInput.getText().toString().trim();
                if (pin.length() < 4) {
                    Toast.makeText(SecurityLockActivity.this,
                            fa ? "حداقل ۴ رقم وارد کنید" : "Enter at least 4 digits",
                            Toast.LENGTH_SHORT).show();
                    return;
                }
                submitCredential(mode, setupMode, pin, fa, pinInput, btn, null);
            });
        }
        setContentView(scroll);
    }

    private void submitCredential(int mode, int setupMode, String rawSecret, boolean fa,
                                  EditText pinInput, Button submitButton,
                                  PatternLockView patternView) {
        if (credentialExecutor == null || credentialExecutor.isShutdown()) return;
        final int generation = ++credentialGeneration;
        if (pinInput != null) pinInput.setEnabled(false);
        if (submitButton != null) submitButton.setEnabled(false);
        if (patternView != null) patternView.setEnabled(false);
        operationStatus.setText(setupMode != -1
                ? (fa ? "در حال ذخیرهٔ امن…" : "Saving securely…")
                : (fa ? "در حال بررسی رمز…" : "Verifying credential…"));
        operationStatus.setVisibility(TextView.VISIBLE);

        final Context appContext = getApplicationContext();
        credentialExecutor.execute(() -> {
            boolean verified = false;
            long remainingLockout = 0L;
            try {
                verified = setupMode != -1
                        ? SecurityManager.setLockCredential(appContext, mode, rawSecret)
                        : SecurityManager.verifyCredential(appContext, rawSecret);
                if (!verified && setupMode == -1) {
                    remainingLockout =
                            SecurityManager.getCredentialLockoutRemainingMillis(appContext);
                }
            } catch (RuntimeException ignored) {
                // A failed worker operation never unlocks the session.
            }

            final boolean success = verified;
            final long lockoutRemaining = remainingLockout;
            mainHandler.post(() -> {
                if (isFinishing() || isDestroyed() || generation != credentialGeneration) return;
                if (success) {
                    if (setupMode != -1) {
                        Toast.makeText(this,
                                mode == SecurityManager.MODE_PATTERN
                                        ? (fa ? "الگوی امنیتی ذخیره شد" : "Pattern lock saved")
                                        : (fa ? "رمز پین فعال شد" : "PIN lock enabled"),
                                Toast.LENGTH_SHORT).show();
                    }
                    finish();
                    return;
                }

                if (pinInput != null) {
                    pinInput.setEnabled(true);
                    pinInput.setText("");
                }
                if (submitButton != null) submitButton.setEnabled(true);
                if (patternView != null) {
                    patternView.setEnabled(true);
                    patternView.clearPattern();
                }
                operationStatus.setVisibility(TextView.GONE);

                if (setupMode != -1) {
                    Toast.makeText(this,
                            mode == SecurityManager.MODE_PATTERN
                                    ? (fa ? "ذخیره امن قفل ناموفق بود؛ دوباره تلاش کنید."
                                            : "Secure lock storage failed. Please try again.")
                                    : (fa ? "ذخیره امن رمز ناموفق بود؛ دوباره تلاش کنید."
                                            : "Secure PIN storage failed. Please try again."),
                            Toast.LENGTH_LONG).show();
                } else {
                    showCredentialFailure(fa, lockoutRemaining);
                }
            });
        });
    }

    private void showCredentialFailure(boolean fa, long remaining) {
        if (remaining > 0L) {
            long seconds = (remaining + 999L) / 1000L;
            String message = fa
                    ? "تلاش‌های ناموفق زیاد است؛ " + seconds + " ثانیه دیگر دوباره امتحان کنید."
                    : "Too many incorrect attempts. Try again in " + seconds + " seconds.";
            Toast.makeText(this, message, Toast.LENGTH_LONG).show();
            return;
        }
        Toast.makeText(this,
                fa ? "رمز یا الگو اشتباه است." : "Incorrect PIN or pattern.",
                Toast.LENGTH_SHORT).show();
    }

    @Override
    protected void onDestroy() {
        credentialGeneration++;
        if (credentialExecutor != null) credentialExecutor.shutdownNow();
        mainHandler.removeCallbacksAndMessages(null);
        super.onDestroy();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    public void onBackPressed() {
        if (getIntent().getIntExtra("setup_mode", -1) != -1) {
            super.onBackPressed();
        } else {
            moveTaskToBack(true);
        }
    }
}
