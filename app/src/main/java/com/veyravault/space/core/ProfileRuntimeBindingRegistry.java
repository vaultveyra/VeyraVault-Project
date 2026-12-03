package com.veyravault.space.core;

import java.util.HashMap;
import java.util.Iterator;
import java.util.Map;
import java.util.UUID;

/**
 * Process-local registry of the latest Clone/Application binding for each authenticated
 * BlackBox Worker PID. The Provider owns this registry in the default host process.
 *
 * A Worker PID may be reused for another virtual package or a later Application binding.
 * Replacing its entry invalidates every older token for that PID. Different PIDs remain
 * independently bound, including multiple processes belonging to the same Clone; a separate
 * latest-per-Clone pointer decides which binding may authoritatively update the single status row.
 */
public final class ProfileRuntimeBindingRegistry {
    private static final Map<Integer, Binding> ACTIVE_BY_PID = new HashMap<Integer, Binding>();
    /** The one Worker binding currently authorized to represent the per-Clone status summary. */
    private static final Map<String, PidBinding> LATEST_BY_CLONE = new HashMap<String, PidBinding>();

    private ProfileRuntimeBindingRegistry() { }

    private static final class Binding {
        final String packageName;
        final int userId;
        final String processName;
        final String token;

        Binding(String packageName, int userId, String processName, String token) {
            this.packageName = packageName;
            this.userId = userId;
            this.processName = processName;
            this.token = token;
        }

        boolean matches(String requestedPackage, int requestedUserId,
                        String requestedProcessName, String requestedToken) {
            return packageName.equals(requestedPackage)
                    && userId == requestedUserId
                    && processName.equals(requestedProcessName)
                    && token.equals(requestedToken);
        }
    }

    private static final class PidBinding {
        final int processId;
        final Binding binding;

        PidBinding(int processId, Binding binding) {
            this.processId = processId;
            this.binding = binding;
        }
    }

    /** Registers/replaces a PID binding and atomically makes it the latest status authority for its Clone. */
    public static synchronized boolean begin(int processId, String packageName, int userId,
                                             String processName, String bindingToken) {
        if (processId <= 0 || !validIdentity(packageName, userId)
                || processName == null || processName.trim().isEmpty()
                || processName.length() > 255 || !isValidBindingToken(bindingToken)) {
            return false;
        }
        Binding previous = ACTIVE_BY_PID.get(processId);
        if (previous != null) {
            String previousCloneKey = cloneKey(previous.packageName, previous.userId);
            PidBinding previousLatest = LATEST_BY_CLONE.get(previousCloneKey);
            // Retire only this PID's latest pointer. Never promote another older PID implicitly.
            if (previousLatest != null && previousLatest.processId == processId
                    && previousLatest.binding == previous) {
                LATEST_BY_CLONE.remove(previousCloneKey);
            }
        }

        Binding binding = new Binding(packageName, userId, processName, bindingToken);
        ACTIVE_BY_PID.put(processId, binding);
        // Provider serializes begin-binding with Status writes under CloneStore.class.
        LATEST_BY_CLONE.put(cloneKey(packageName, userId), new PidBinding(processId, binding));
        return true;
    }

    /** Matches only the latest binding for this exact PID and composite Clone identity. */
    public static synchronized boolean matches(int processId, String packageName, int userId,
                                                String processName, String bindingToken) {
        if (processId <= 0 || !validIdentity(packageName, userId)
                || processName == null || !isValidBindingToken(bindingToken)) return false;
        Binding binding = ACTIVE_BY_PID.get(processId);
        return binding != null
                && binding.matches(packageName, userId, processName, bindingToken);
    }

    /**
     * Matches the exact PID binding and the latest accepted binding for that Clone.
     * Older PIDs remain independently active and matchable, but cannot update the single per-Clone status row.
     */
    public static synchronized boolean matchesLatestForClone(
            int processId, String packageName, int userId,
            String processName, String bindingToken) {
        if (!matches(processId, packageName, userId, processName, bindingToken)) return false;
        PidBinding latest = LATEST_BY_CLONE.get(cloneKey(packageName, userId));
        Binding active = ACTIVE_BY_PID.get(processId);
        return latest != null && latest.processId == processId
                && latest.binding == active
                && latest.binding.matches(packageName, userId, processName, bindingToken);
    }

    /**
     * Retires every in-memory Worker binding for one exact Clone identity.
     * The caller coordinates this with durable cleanup under CloneStore.class.
     * Older PIDs are removed, not promoted; sibling composite identities are untouched.
     *
     * @return number of PID bindings removed, or -1 when the identity is invalid
     */
    static synchronized int retireClone(String packageName, int userId) {
        if (!validIdentity(packageName, userId)) return -1;
        int removed = 0;
        Iterator<Map.Entry<Integer, Binding>> iterator = ACTIVE_BY_PID.entrySet().iterator();
        while (iterator.hasNext()) {
            Binding binding = iterator.next().getValue();
            if (binding.packageName.equals(packageName) && binding.userId == userId) {
                iterator.remove();
                removed++;
            }
        }
        // Never promote an older PID after the exact Clone's authority is retired.
        LATEST_BY_CLONE.remove(cloneKey(packageName, userId));
        return removed;
    }

    /** Strict canonical UUID validation prevents ambiguous or oversized caller metadata. */
    public static boolean isValidBindingToken(String bindingToken) {
        if (bindingToken == null || bindingToken.length() != 36) return false;
        try {
            UUID parsed = UUID.fromString(bindingToken);
            return parsed.toString().equals(bindingToken);
        } catch (IllegalArgumentException invalid) {
            return false;
        }
    }

    private static boolean validIdentity(String packageName, int userId) {
        if (packageName == null || packageName.trim().isEmpty()
                || packageName.length() > 255 || userId < 0) return false;
        for (int i = 0; i < packageName.length(); i++) {
            char value = packageName.charAt(i);
            if (!((value >= 'a' && value <= 'z') || (value >= 'A' && value <= 'Z')
                    || (value >= '0' && value <= '9') || value == '.' || value == '_')) return false;
        }
        return true;
    }

    /** Test-only reset; not used by the production Provider. */
    private static String cloneKey(String packageName, int userId) {
        return packageName + "#" + userId;
    }

    static synchronized void clearForTest() {
        ACTIVE_BY_PID.clear();
        LATEST_BY_CLONE.clear();
    }
}
