package com.veyravault.securitycaller;

import android.app.Activity;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ProviderInfo;
import android.os.Bundle;
import android.os.Process;
import android.util.Log;
import android.widget.TextView;

public final class CallerPreflightActivity extends Activity {
    private static final String TAG = "SecurityCallerPreflight";
    private static final int[] SLOTS = new int[] {0, 25, 49};

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);

        String hostPackage = getIntent().getStringExtra("host_package");
        StringBuilder report = new StringBuilder();
        boolean passed = true;

        int processUid = Process.myUid();
        report.append("callerPackage=").append(getPackageName())
                .append(";callerProcessUid=").append(processUid);

        try {
            PackageManager pm = getPackageManager();
            ApplicationInfo callerInfo = pm.getApplicationInfo(getPackageName(), 0);
            report.append(";callerPackageUid=").append(callerInfo.uid);
            if (callerInfo.uid != processUid) {
                passed = false;
                report.append(";callerUidMismatch=true");
            }

            if (hostPackage == null || hostPackage.trim().isEmpty()) {
                passed = false;
                report.append(";hostPackage=MISSING");
            } else {
                ApplicationInfo hostInfo = pm.getApplicationInfo(hostPackage, 0);
                int hostUid = hostInfo.uid;
                report.append(";hostPackage=").append(hostPackage)
                        .append(";hostPackageUid=").append(hostUid)
                        .append(";differentUid=").append(hostUid != processUid);

                if (hostUid == processUid) {
                    passed = false;
                }

                for (int slot : SLOTS) {
                    String authority = hostPackage + ".proxy_content_provider_" + slot;
                    ProviderInfo provider = pm.resolveContentProvider(authority, 0);
                    if (provider == null) {
                        passed = false;
                        report.append(";p").append(slot).append("=NOT_RESOLVED");
                        continue;
                    }

                    String expectedProcess = hostPackage + ":p" + slot;
                    boolean metadataMatches =
                            hostPackage.equals(provider.packageName)
                            && expectedProcess.equals(provider.processName)
                            && authority.equals(provider.authority)
                            && provider.exported
                            && provider.applicationInfo != null
                            && provider.applicationInfo.uid == hostUid
                            && provider.permission == null
                            && provider.readPermission == null
                            && provider.writePermission == null;

                    report.append(";p").append(slot)
                            .append("=RESOLVED")
                            .append(",package=").append(provider.packageName)
                            .append(",process=").append(provider.processName)
                            .append(",exported=").append(provider.exported)
                            .append(",providerUid=")
                            .append(provider.applicationInfo == null ? -1 : provider.applicationInfo.uid)
                            .append(",metadataMatches=").append(metadataMatches);

                    if (!metadataMatches) {
                        passed = false;
                    }
                }
            }
        } catch (PackageManager.NameNotFoundException | SecurityException error) {
            passed = false;
            report.append(";queryError=").append(error.getClass().getSimpleName());
        } catch (RuntimeException error) {
            passed = false;
            report.append(";runtimeError=").append(error.getClass().getSimpleName());
        }

        String status = passed ? "PASS" : "FAIL";
        Log.i(TAG, "FIXTURE_PREFLIGHT=" + status + ";" + report);
        TextView view = new TextView(this);
        view.setText("Provider caller fixture preflight: " + status + "\n\n" + report);
        view.setTextIsSelectable(true);
        setContentView(view);
    }
}
