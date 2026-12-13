package com.veyravault.space.core;

import android.content.Context;
import android.net.Uri;
import android.os.Bundle;
import android.os.Process;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/** Resolves immutable per-Clone profile snapshots through the default-process provider. */
public final class ProfileRuntimeClient {
    private static volatile String lastRuntimeBindingFailureCode = "NOT_ATTEMPTED";

    /** Bounded diagnostic code for the most recent beginRuntimeBinding attempt in this process. */
    public static String getLastRuntimeBindingFailureCode() {
        return lastRuntimeBindingFailureCode;
    }

    private static String safeBindingFailureCode(String code) {
        if (code == null || code.isEmpty() || code.length() > 64) return "PROVIDER_REJECTED";
        for (int i = 0; i < code.length(); i++) {
            char value = code.charAt(i);
            if (!((value >= 'A' && value <= 'Z') || (value >= '0' && value <= '9')
                    || value == '_')) return "PROVIDER_REJECTED";
        }
        return code;
    }

    public static final class ResolvedField {
        public final String key;
        public final Object value;
        public final ProfileDocumentResolver.Source source;
        public final ProfileFieldRegistry.ApplyStatus status;
        public final ProfileFieldRegistry.Capability capability;
        public final ProfileFieldRegistry.ValueType type;
        public final String scope;
        public final String label;
        public final String adapterId;
        public final String apiSupport;
        public final String privacyClass;
        public final boolean editable;
        public final String readbackMethod;
        public final String unsupportedReason;

        private ResolvedField(String key, Object value,
                              ProfileDocumentResolver.Source source,
                              ProfileFieldRegistry.ApplyStatus status,
                              ProfileFieldRegistry.Field definition) {
            this.key = key;
            this.value = value;
            this.source = source;
            this.status = status;
            this.capability = definition.capability;
            this.type = definition.type;
            this.scope = definition.scope;
            this.label = definition.label;
            this.adapterId = definition.adapterId;
            this.apiSupport = definition.apiSupport;
            this.privacyClass = definition.privacyClass;
            this.editable = definition.editable;
            this.readbackMethod = definition.readbackMethod;
            this.unsupportedReason = definition.unsupportedReason;
        }

        private ResolvedField withStatus(ProfileFieldRegistry.ApplyStatus verifiedStatus) {
            return new ResolvedField(this, verifiedStatus);
        }

        private ResolvedField(ResolvedField original,
                              ProfileFieldRegistry.ApplyStatus verifiedStatus) {
            this.key = original.key;
            this.value = original.value;
            this.source = original.source;
            this.status = verifiedStatus;
            this.capability = original.capability;
            this.type = original.type;
            this.scope = original.scope;
            this.label = original.label;
            this.adapterId = original.adapterId;
            this.apiSupport = original.apiSupport;
            this.privacyClass = original.privacyClass;
            this.editable = original.editable;
            this.readbackMethod = original.readbackMethod;
            this.unsupportedReason = original.unsupportedReason;
        }
    }

    public static final class ResolvedDocument {
        public final String packageName;
        public final int userId;
        public final long revision;
        /** SHA-256 of the effective Locale/Time Zone values resolved in this same snapshot. */
        public final String runtimeFingerprint;
        private final Map<String, ResolvedField> fields;

        private ResolvedDocument(String packageName, int userId, long revision,
                                 Map<String, ResolvedField> fields) {
            this.packageName = packageName;
            this.userId = userId;
            this.revision = revision;
            this.fields = Collections.unmodifiableMap(new LinkedHashMap<>(fields));
            ResolvedField locale = this.fields.get("localeTag");
            ResolvedField zone = this.fields.get("timeZoneId");
            this.runtimeFingerprint = ProfileRuntimeFingerprint.compute(
                    locale != null && locale.value instanceof String ? (String) locale.value : null,
                    zone != null && zone.value instanceof String ? (String) zone.value : null);
        }

        public Map<String, ResolvedField> fields() { return fields; }
        public ResolvedField field(String key) { return fields.get(key); }

        /**
         * Promotes only the two fields whose same-process readback is returned by the
         * existing runtime applier. The result object cannot be constructed outside
         * ProfileRuntimeApplier, so a save/resolve operation cannot claim APPLIED.
         */
        ResolvedDocument withRuntimeVerification(ProfileRuntimeApplier.RuntimeApplyResult result) {
            if (result == null || !result.targetIdentityMatches) return this;
            Map<String, ResolvedField> verified = new LinkedHashMap<>(fields);
            promoteRuntimeField(verified, "localeTag", result.localeStatus);
            promoteRuntimeField(verified, "timeZoneId", result.timeZoneStatus);
            return new ResolvedDocument(packageName, userId, revision, verified);
        }

        private static void promoteRuntimeField(Map<String, ResolvedField> target, String key,
                                                ProfileFieldRegistry.ApplyStatus status) {
            ResolvedField field = target.get(key);
            if (field == null || field.capability != ProfileFieldRegistry.Capability.PROCESS_SCOPED) return;
            if (status != ProfileFieldRegistry.ApplyStatus.APPLIED
                    && status != ProfileFieldRegistry.ApplyStatus.FAILED
                    && status != ProfileFieldRegistry.ApplyStatus.NOT_TESTED) return;
            target.put(key, field.withStatus(status));
        }

        /** Legacy runtime adapter view; only its verified supported fields are consumed. */
        public ProfileResolver.ResolvedProfile toRuntimeProfile() {
            return ProfileResolver.fromResolvedValues(
                    string("localeTag"), runtimeSource("localeTag"),
                    string("timeZoneId"), runtimeSource("timeZoneId"),
                    bool("locationEnabled"), runtimeSource("locationEnabled"),
                    decimal("latitude"), runtimeSource("latitude"),
                    decimal("longitude"), runtimeSource("longitude"));
        }

        private String string(String key) {
            Object value = required(key).value;
            if (value == null) return null;
            if (!(value instanceof String)) throw new IllegalStateException("PROFILE_VALUE_TYPE:" + key);
            return (String) value;
        }

        private Boolean bool(String key) {
            Object value = required(key).value;
            if (value == null) return null;
            if (!(value instanceof Boolean)) throw new IllegalStateException("PROFILE_VALUE_TYPE:" + key);
            return (Boolean) value;
        }

        private Double decimal(String key) {
            Object value = required(key).value;
            if (value == null) return null;
            if (!(value instanceof Number)) throw new IllegalStateException("PROFILE_VALUE_TYPE:" + key);
            return ((Number) value).doubleValue();
        }

        private ResolvedField required(String key) {
            ResolvedField field = fields.get(key);
            if (field == null) throw new IllegalStateException("PROFILE_FIELD_MISSING:" + key);
            return field;
        }

        private ProfileResolver.Source runtimeSource(String key) {
            switch (required(key).source) {
                case CLONE: return ProfileResolver.Source.CLONE;
                case GLOBAL: return ProfileResolver.Source.GLOBAL;
                case SAFE_DEFAULT: return ProfileResolver.Source.SAFE_DEFAULT;
                case UNSET:
                default: return ProfileResolver.Source.UNSET;
            }
        }
    }

    private ProfileRuntimeClient() { }

    /** Returns the complete immutable field snapshot, not merely the five legacy runtime fields. */
    public static ResolvedDocument resolveDocument(
            Context context, String packageName, int userId) throws Exception {
        if (context == null || packageName == null || packageName.trim().isEmpty() || userId < 0) {
            throw new IllegalArgumentException("Clone identity is invalid");
        }
        Bundle request = new Bundle();
        request.putString("packageName", packageName);
        request.putInt("userId", userId);
        Uri endpoint = Uri.parse("content://" + context.getPackageName() + ".profile-runtime");
        Bundle response = context.getContentResolver().call(
                endpoint, ProfileRuntimeProvider.METHOD_RESOLVE_CLONE_PROFILE_DOCUMENT, null, request);
        if (response == null || !response.getBoolean("ok", false)) {
            String error = response == null ? "NO_RESPONSE" : response.getString("error", "UNKNOWN");
            throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:" + error);
        }
        Bundle bundles = response.getBundle("fields");
        if (bundles == null) throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:MISSING_FIELDS");

        Map<String, ResolvedField> decoded = new LinkedHashMap<>();
        for (ProfileFieldRegistry.Field definition : ProfileFieldRegistry.all()) {
            Bundle item = bundles.getBundle(definition.key);
            if (item == null) {
                throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:MISSING_FIELD:" + definition.key);
            }
            Object value = item.containsKey("value") ? item.get("value") : null;
            if (value != null && !ProfileFieldRegistry.isValidValue(definition, value)) {
                throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:INVALID_VALUE:" + definition.key);
            }
            ProfileDocumentResolver.Source source = enumValue(
                    item.getString("source"), ProfileDocumentResolver.Source.class, definition.key, "SOURCE");
            ProfileFieldRegistry.ApplyStatus status = enumValue(
                    item.getString("status"), ProfileFieldRegistry.ApplyStatus.class, definition.key, "STATUS");
            verifyMetadata(item, definition);
            validateStatus(definition, value, source, status);
            decoded.put(definition.key, new ResolvedField(
                    definition.key, value, source, status, definition));
        }
        if (bundles.size() != ProfileFieldRegistry.all().size()) {
            throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:FIELD_COUNT_MISMATCH");
        }
        return new ResolvedDocument(packageName, userId,
                response.getLong("revision", -1L), decoded);
    }

    /**
     * Registers this exact target Application binding with the authoritative Provider.
     * The Provider obtains PID from Binder and binds it to this fresh per-bind UUID.
     */
    public static boolean beginRuntimeBinding(Context context, String packageName, int userId,
                                              String processName, String processBindingToken) {
        lastRuntimeBindingFailureCode = "NOT_ATTEMPTED";
        if (context == null || packageName == null || packageName.trim().isEmpty()
                || userId < 0 || processName == null || processName.trim().isEmpty()
                || !ProfileRuntimeBindingRegistry.isValidBindingToken(processBindingToken)) {
            lastRuntimeBindingFailureCode = "INVALID_REQUEST";
            return false;
        }
        try {
            Bundle request = new Bundle();
            request.putString("packageName", packageName);
            request.putInt("userId", userId);
            request.putString("processName", processName);
            request.putString("processBindingToken", processBindingToken);
            Uri endpoint = Uri.parse("content://" + context.getPackageName() + ".profile-runtime");
            Bundle response = context.getContentResolver().call(
                    endpoint, ProfileRuntimeProvider.METHOD_BEGIN_CLONE_PROFILE_BINDING, null, request);
            if (response == null) {
                lastRuntimeBindingFailureCode = "NO_RESPONSE";
                return false;
            }
            if (!response.getBoolean("ok", false)) {
                lastRuntimeBindingFailureCode = safeBindingFailureCode(
                        response.getString("error", "PROVIDER_REJECTED"));
                return false;
            }
            if (response.getInt("processId", -1) != Process.myPid()) {
                lastRuntimeBindingFailureCode = "PID_MISMATCH";
                return false;
            }
            lastRuntimeBindingFailureCode = "NONE";
            return true;
        } catch (SecurityException failure) {
            lastRuntimeBindingFailureCode = "IPC_SECURITY_EXCEPTION";
            return false;
        } catch (IllegalArgumentException failure) {
            lastRuntimeBindingFailureCode = "IPC_ILLEGAL_ARGUMENT";
            return false;
        } catch (IllegalStateException failure) {
            lastRuntimeBindingFailureCode = "IPC_ILLEGAL_STATE";
            return false;
        } catch (RuntimeException failure) {
            lastRuntimeBindingFailureCode = "IPC_RUNTIME_EXCEPTION";
            return false;
        }
    }

    /** Persists readback only for the same authenticated Worker PID and binding token. */
    public static boolean recordRuntimeVerification(Context context, String packageName, int userId,
                                                    long revision, String profileFingerprint,
                                                    String processName, String processBindingToken,
                                                    ProfileRuntimeApplier.RuntimeApplyResult result) {
        if (context == null || packageName == null || packageName.trim().isEmpty()
                || userId < 0 || revision < 0 || !ProfileRuntimeFingerprint.isValid(profileFingerprint)
                || processName == null || !ProfileRuntimeBindingRegistry.isValidBindingToken(processBindingToken)
                || result == null || !result.targetIdentityMatches
                || !packageName.equals(result.targetPackageName)) return false;
        try {
            Bundle request = new Bundle();
            request.putString("packageName", packageName);
            request.putInt("userId", userId);
            request.putLong("revision", revision);
            request.putString("profileFingerprint", profileFingerprint);
            request.putString("processName", processName);
            request.putString("processBindingToken", processBindingToken);
            Bundle statuses = new Bundle();
            statuses.putString("localeTag", result.localeStatus.name());
            statuses.putString("timeZoneId", result.timeZoneStatus.name());
            request.putBundle("statuses", statuses);
            Uri endpoint = Uri.parse("content://" + context.getPackageName() + ".profile-runtime");
            Bundle response = context.getContentResolver().call(
                    endpoint, ProfileRuntimeProvider.METHOD_RECORD_CLONE_PROFILE_STATUS, null, request);
            return response != null && response.getBoolean("ok", false)
                    && response.getLong("revision", -1L) == revision
                    && response.getInt("processId", -1) == Process.myPid();
        } catch (RuntimeException failure) {
            return false;
        }
    }

    /** Compatibility facade for the existing Locale/Time Zone/Location runtime adapters. */
    public static ProfileResolver.ResolvedProfile resolve(
            Context context, String packageName, int userId) throws Exception {
        return resolveDocument(context, packageName, userId).toRuntimeProfile();
    }

    private static void validateStatus(ProfileFieldRegistry.Field field, Object value,
                                        ProfileDocumentResolver.Source source,
                                        ProfileFieldRegistry.ApplyStatus status) {
        if (value != null && source == ProfileDocumentResolver.Source.UNSET) {
            throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:VALUE_WITHOUT_SOURCE:" + field.key);
        }
        switch (field.capability) {
            case OBSERVED_ONLY:
                if (status != ProfileFieldRegistry.ApplyStatus.NOT_APPLICABLE || value != null
                        || source != ProfileDocumentResolver.Source.UNSET) {
                    throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:OBSERVED_ONLY_POLICY:" + field.key);
                }
                break;
            case PLATFORM_RESTRICTED:
            case SERVICE_OWNED:
            case NETWORK_PROVIDER_REQUIRED:
                if (status != ProfileFieldRegistry.ApplyStatus.UNSUPPORTED) {
                    throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:UNSUPPORTED_POLICY:" + field.key);
                }
                break;
            case LOCAL_PREFERENCE_ONLY:
            case NOT_IMPLEMENTED:
                if (status != (value == null ? ProfileFieldRegistry.ApplyStatus.NOT_TESTED
                        : ProfileFieldRegistry.ApplyStatus.STORED_ONLY)) {
                    throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:STORAGE_STATUS:" + field.key);
                }
                break;
            case PROCESS_SCOPED:
            case ENGINE_SCOPED:
                if (status != ProfileFieldRegistry.ApplyStatus.NOT_TESTED
                        && status != ProfileFieldRegistry.ApplyStatus.APPLIED
                        && status != ProfileFieldRegistry.ApplyStatus.FAILED) {
                    throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:RUNTIME_STATUS:" + field.key);
                }
                break;
            default:
                throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:UNKNOWN_CAPABILITY:" + field.key);
        }
    }

    private static void verifyMetadata(Bundle item, ProfileFieldRegistry.Field field) {
        if (!field.capability.name().equals(item.getString("capability"))
                || !field.type.name().equals(item.getString("type"))
                || !field.scope.equals(item.getString("scope"))
                || !field.adapterId.equals(item.getString("adapterId"))
                || !field.apiSupport.equals(item.getString("apiSupport"))
                || !field.privacyClass.equals(item.getString("privacyClass"))
                || field.editable != item.getBoolean("editable", !field.editable)
                || !field.label.equals(item.getString("label"))
                || !field.category.equals(item.getString("category"))
                || !field.validationRule.equals(item.getString("validationRule"))
                || !field.readbackMethod.equals(item.getString("readbackMethod"))
                || !field.unsupportedReason.equals(item.getString("unsupportedReason"))) {
            throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:METADATA_MISMATCH:" + field.key);
        }
    }

    private static <T extends Enum<T>> T enumValue(String value, Class<T> type,
                                                   String key, String label) {
        if (value == null) throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:MISSING_" + label + ":" + key);
        try {
            return Enum.valueOf(type, value);
        } catch (IllegalArgumentException invalid) {
            throw new IllegalStateException("PROFILE_PROVIDER_FAILURE:INVALID_" + label + ":" + key);
        }
    }
}
