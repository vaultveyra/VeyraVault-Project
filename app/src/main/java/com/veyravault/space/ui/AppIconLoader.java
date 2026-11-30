package com.veyravault.space.ui;

import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.drawable.Drawable;
import android.os.Handler;
import android.os.Looper;
import android.util.LruCache;
import android.widget.ImageView;

import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/**
 * Bounded, process-wide asynchronous loader for icons of explicitly requested Clone packages.
 * It never enumerates packages and never performs PackageManager icon work on the UI thread.
 */
public final class AppIconLoader {
    private static final int CACHE_CAPACITY = 96;
    private static final LruCache<String, Drawable.ConstantState> CACHE =
            new LruCache<String, Drawable.ConstantState>(CACHE_CAPACITY);
    private static final Map<String, List<WeakReference<ImageView>>> IN_FLIGHT =
            new HashMap<String, List<WeakReference<ImageView>>>();
    private static final Object LOCK = new Object();
    private static final int WORKER_COUNT = 2;
    private static final int QUEUE_CAPACITY = 96;
    private static final ThreadPoolExecutor WORKERS = new ThreadPoolExecutor(
            WORKER_COUNT,
            WORKER_COUNT,
            30L,
            TimeUnit.SECONDS,
            new ArrayBlockingQueue<Runnable>(QUEUE_CAPACITY),
            runnable -> {
                Thread thread = new Thread(runnable, "Veyra-AppIcon");
                thread.setDaemon(true);
                return thread;
            },
            new ThreadPoolExecutor.AbortPolicy()
    );
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    private AppIconLoader() { }

    /**
     * Shows the bundled fallback immediately, then replaces it only if the target still
     * represents the same exact package when the asynchronous result returns.
     */
    public static void load(Context context, String packageName, ImageView target,
                            int fallbackDrawableResource) {
        if (context == null || target == null) return;
        target.setTag(packageName);
        target.setImageResource(fallbackDrawableResource);
        if (packageName == null || packageName.trim().isEmpty()) return;

        Context appContext = context.getApplicationContext();
        if (appContext == null) appContext = context;

        Drawable.ConstantState cached;
        synchronized (LOCK) {
            cached = CACHE.get(packageName);
            if (cached != null) {
                target.setImageDrawable(newDrawable(cached, target));
                return;
            }

            List<WeakReference<ImageView>> targets = IN_FLIGHT.get(packageName);
            if (targets != null) {
                targets.add(new WeakReference<ImageView>(target));
                return;
            }
            targets = new ArrayList<WeakReference<ImageView>>();
            targets.add(new WeakReference<ImageView>(target));
            IN_FLIGHT.put(packageName, targets);
        }

        final Context workerContext = appContext;
        final String requestedPackage = packageName;
        try {
            WORKERS.execute(() -> {
            Drawable.ConstantState loadedState = null;
            try {
                PackageManager manager = workerContext.getPackageManager();
                Drawable drawable = manager.getApplicationIcon(requestedPackage);
                if (drawable != null) loadedState = drawable.getConstantState();
            } catch (PackageManager.NameNotFoundException | RuntimeException ignored) {
                // Keep the immediate bundled fallback; an icon failure is not an install-state claim.
            }

            final Drawable.ConstantState result = loadedState;
            if (result != null) {
                synchronized (LOCK) {
                    CACHE.put(requestedPackage, result);
                }
            }

            MAIN.post(() -> {
                List<WeakReference<ImageView>> pending;
                synchronized (LOCK) {
                    pending = IN_FLIGHT.remove(requestedPackage);
                }
                if (pending == null || result == null) return;
                for (WeakReference<ImageView> reference : pending) {
                    ImageView image = reference.get();
                    if (image == null) continue;
                    Object tag = image.getTag();
                    if (requestedPackage.equals(tag)) {
                        image.setImageDrawable(newDrawable(result, image));
                    }
                }
            });
            });
        } catch (RejectedExecutionException queueFull) {
            // Load shedding is non-blocking: keep the bundled fallback and allow a later retry.
            synchronized (LOCK) {
                IN_FLIGHT.remove(requestedPackage);
            }
        }
    }

    private static Drawable newDrawable(Drawable.ConstantState state, ImageView target) {
        return state.newDrawable(target.getResources()).mutate();
    }
}
