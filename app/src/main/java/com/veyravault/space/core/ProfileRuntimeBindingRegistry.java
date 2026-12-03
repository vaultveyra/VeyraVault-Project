package com.veyravault.space.core;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/**
 * Process-local registry of the latest Clone/Application binding for each authenticated
 * BlackBox Worker PID. The Provider owns this registry in the default host process.
 *
 * A Worker PID may be reused for another virtual package or a later Application binding.
 * Replacing its entry invalidates every older token for that PID. Different PIDs remain
 * independently bound, including multiple processes belonging to the same Clone.
 */
public final class ProfileRuntimeBindingRegistry {
    private static final Map<Integer, Binding> ACTIVE_BY_PID = new HashMap<Integer, Binding>();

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

    /** Registers/replaces the latest exact binding for a verified positive Worker PID. */
    public static synchronized boolean begin(int processId, String packageName, int userId,
                                             String processName, String bindingToken) {
        if (processId <= 0 || !validIdentity(packageName, userId)
                || processName == null || processName.trim().isEmpty()
                || processName.length() > 255 || !isValidBindingToken(bindingToken)) {
            return false;
        }
        ACTIVE_BY_PID.put(processId,
                new Binding(packageName, userId, processName, bindingToken));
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
    static synchronized void clearForTest() {
        ACTIVE_BY_PID.clear();
    }
}
