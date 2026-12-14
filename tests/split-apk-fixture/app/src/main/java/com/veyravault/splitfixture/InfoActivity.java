package com.veyravault.splitfixture;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;

/** Diagnostic entry that must never win over the normal launcher Activity. */
public final class InfoActivity extends Activity {
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        TextView view = new TextView(this);
        view.setText("INFO_DIAGNOSTIC_SHOULD_NOT_LAUNCH");
        setContentView(view);
    }
}
