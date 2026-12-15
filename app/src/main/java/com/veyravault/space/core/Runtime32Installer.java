package com.veyravault.space.core;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import androidx.core.content.FileProvider;

import top.niunaijun.blackbox.utils.FileUtils;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.HashSet;
import java.util.Set;

/**
 * Installs the separately signed ARMv7 companion Engine through Android's own
 * package installer. The user must approve both unknown-source access (when
 * required by Android) and the package installation itself.
 */
public final class Runtime32Installer {
    public static final int REQUEST_SOURCE_PERMISSION = 0x3210;
    public static final int REQUEST_PACKAGE_INSTALL = 0x3211;

    private static final String ASSET_PATH = "runtime32/companion.apk";
    private static final String AUTHORITY_SUFFIX = ".runtime32-files";
    private static final String APK_MIME_TYPE = "application/vnd.android.package-archive";
    private static final int BUFFER_SIZE = 64 * 1024;
    private static final long MAX_COMPANION_BYTES = 512L * 1024L * 1024L;

    private Runtime32Installer() { }

    /**
     * Starts the complete consent flow. Returns false only when preparation or
     * launching the required system UI failed before the user could respond.
     */
    public static boolean startInstallFlow(Activity activity) {
        if (!isUsable(activity)) return false;
        final File apk;
        try {
            apk = extractAndValidateCompanion(activity);
        } catch (Exception invalidAsset) {
            return false;
        }

        if (Build.VERSION.SDK_INT >= 26 && !activity.getPackageManager().canRequestPackageInstalls()) {
            Intent settings = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + activity.getPackageName()));
            if (settings.resolveActivity(activity.getPackageManager()) == null) return false;
            activity.startActivityForResult(settings, REQUEST_SOURCE_PERMISSION);
            return true;
        }
        return launchPackageInstaller(activity, apk);
    }

    /** Called only after returning from Android's per-app unknown-source settings page. */
    public static boolean resumeAfterSourcePermission(Activity activity) {
        if (!isUsable(activity)) return false;
        if (Build.VERSION.SDK_INT >= 26 && !activity.getPackageManager().canRequestPackageInstalls()) {
            return false;
        }
        try {
            return launchPackageInstaller(activity, extractAndValidateCompanion(activity));
        } catch (Exception invalidAsset) {
            return false;
        }
    }

    private static boolean launchPackageInstaller(Activity activity, File apk) {
        try {
            Uri contentUri = FileProvider.getUriForFile(
                    activity, activity.getPackageName() + AUTHORITY_SUFFIX, apk);
            Intent install = new Intent(Intent.ACTION_INSTALL_PACKAGE);
            install.setDataAndType(contentUri, APK_MIME_TYPE);
            install.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            install.putExtra(Intent.EXTRA_RETURN_RESULT, true);
            if (install.resolveActivity(activity.getPackageManager()) == null) return false;
            activity.startActivityForResult(install, REQUEST_PACKAGE_INSTALL);
            return true;
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    private static File extractAndValidateCompanion(Activity activity) throws IOException {
        File cacheRoot = activity.getCacheDir().getCanonicalFile();
        File runtimeDirectory = new File(cacheRoot, "runtime32");
        if (!runtimeDirectory.exists() && !runtimeDirectory.mkdirs()) {
            throw new IOException("RUNTIME32_CACHE_DIRECTORY_UNAVAILABLE");
        }
        if (FileUtils.isSymlink(runtimeDirectory)) {
            throw new IOException("RUNTIME32_CACHE_DIRECTORY_REDIRECTED");
        }

        File canonicalRuntimeDirectory = runtimeDirectory.getCanonicalFile();
        String expectedPrefix = cacheRoot.getPath() + File.separator;
        if (!canonicalRuntimeDirectory.getPath().startsWith(expectedPrefix)
                || !canonicalRuntimeDirectory.isDirectory()) {
            throw new IOException("RUNTIME32_CACHE_PATH_INVALID");
        }

        File temporary = new File(canonicalRuntimeDirectory, "companion.apk.tmp");
        File destination = new File(canonicalRuntimeDirectory, "companion.apk");
        if (FileUtils.isSymlink(temporary) || FileUtils.isSymlink(destination)) {
            throw new IOException("RUNTIME32_APK_CACHE_FILE_REDIRECTED");
        }

        long copied = 0L;
        try (InputStream input = activity.getAssets().open(ASSET_PATH);
             FileOutputStream output = new FileOutputStream(temporary, false)) {
            byte[] buffer = new byte[BUFFER_SIZE];
            int count;
            while ((count = input.read(buffer)) != -1) {
                copied += count;
                if (copied > MAX_COMPANION_BYTES) {
                    throw new IOException("RUNTIME32_COMPANION_EXCEEDS_SIZE_LIMIT");
                }
                output.write(buffer, 0, count);
            }
            output.flush();
            output.getFD().sync();
        } catch (IOException failure) {
            temporary.delete();
            throw failure;
        }

        if (copied <= 0L || !temporary.isFile() || temporary.length() != copied) {
            temporary.delete();
            throw new IOException("RUNTIME32_COMPANION_COPY_INCOMPLETE");
        }
        if (destination.exists() && !destination.delete()) {
            temporary.delete();
            throw new IOException("RUNTIME32_OLD_COMPANION_CACHE_NOT_REPLACED");
        }
        if (!temporary.renameTo(destination)) {
            temporary.delete();
            throw new IOException("RUNTIME32_COMPANION_CACHE_PUBLISH_FAILED");
        }

        PackageManager manager = activity.getPackageManager();
        PackageInfo archive = getPackageArchiveInfo(manager, destination.getAbsolutePath(),
                signatureQueryFlags());
        if (archive == null || !Runtime32EngineClient.COMPANION_PACKAGE.equals(archive.packageName)) {
            destination.delete();
            throw new IOException("RUNTIME32_COMPANION_PACKAGE_ID_MISMATCH");
        }
        PackageInfo host = getPackageInfo(manager, activity.getPackageName(), signatureQueryFlags());
        if (host == null || !hasSameCurrentSigningCertificates(host, archive)) {
            destination.delete();
            throw new IOException("RUNTIME32_COMPANION_SIGNING_CERTIFICATE_MISMATCH");
        }
        return destination;
    }

    private static int signatureQueryFlags() {
        return Build.VERSION.SDK_INT >= 28
                ? PackageManager.GET_SIGNING_CERTIFICATES
                : PackageManager.GET_SIGNATURES;
    }

    private static PackageInfo getPackageInfo(PackageManager manager, String packageName, int flags) {
        try {
            if (Build.VERSION.SDK_INT >= 33) {
                return manager.getPackageInfo(packageName, PackageManager.PackageInfoFlags.of(flags));
            }
            return manager.getPackageInfo(packageName, flags);
        } catch (PackageManager.NameNotFoundException missing) {
            return null;
        }
    }

    private static PackageInfo getPackageArchiveInfo(PackageManager manager, String path, int flags) {
        if (Build.VERSION.SDK_INT >= 33) {
            return manager.getPackageArchiveInfo(path, PackageManager.PackageInfoFlags.of(flags));
        }
        return manager.getPackageArchiveInfo(path, flags);
    }

    private static boolean hasSameCurrentSigningCertificates(PackageInfo left, PackageInfo right) {
        Set<String> leftSigners = currentSignerSet(left);
        Set<String> rightSigners = currentSignerSet(right);
        return !leftSigners.isEmpty() && leftSigners.equals(rightSigners);
    }

    private static Set<String> currentSignerSet(PackageInfo info) {
        Set<String> signers = new HashSet<String>();
        if (info == null) return signers;
        Signature[] signatures = null;
        if (Build.VERSION.SDK_INT >= 28 && info.signingInfo != null) {
            signatures = info.signingInfo.getApkContentsSigners();
        }
        if (signatures == null || signatures.length == 0) signatures = info.signatures;
        if (signatures != null) {
            for (Signature signature : signatures) {
                if (signature == null) return new HashSet<String>();
                signers.add(signature.toCharsString());
            }
        }
        return signers;
    }

    private static boolean isUsable(Activity activity) {
        return activity != null && !activity.isFinishing()
                && (Build.VERSION.SDK_INT < 17 || !activity.isDestroyed());
    }
}
