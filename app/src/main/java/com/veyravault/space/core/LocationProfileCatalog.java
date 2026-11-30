package com.veyravault.space.core;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Reviewed offline city profiles. This catalog is profile metadata only; it does not
 * geolocate IP addresses or alter the host device's location/network configuration.
 */
public final class LocationProfileCatalog {
    public static final double MAX_REVERSE_MATCH_KM = 25.0d;

    public static final class CityProfile {
        public final String id;
        public final String displayName;
        public final double latitude;
        public final double longitude;
        private final Map<String, Object> fields;

        private CityProfile(String id, String displayName, double latitude, double longitude,
                             String country, String region, String city, String timeZone,
                             String locale, String currency, String dateFormat, String timeFormat,
                             String measurement, String distance, String temperature,
                             String weight, String length, String weekStart) {
            this.id = id;
            this.displayName = displayName;
            this.latitude = latitude;
            this.longitude = longitude;
            Map<String, Object> values = new LinkedHashMap<String, Object>();
            values.put("locationEnabled", Boolean.TRUE);
            values.put("latitude", Double.valueOf(latitude));
            values.put("longitude", Double.valueOf(longitude));
            values.put("countryCode", country);
            values.put("regionCode", region);
            values.put("cityName", city);
            values.put("locationResolution", "CURATED_CITY");
            values.put("timeZoneId", timeZone);
            values.put("localeTag", locale);
            values.put("currencyCode", currency);
            values.put("dateFormat", dateFormat);
            values.put("timeFormat", timeFormat);
            values.put("measurementSystem", measurement);
            values.put("distanceUnit", distance);
            values.put("temperatureUnit", temperature);
            values.put("weightUnit", weight);
            values.put("lengthUnit", length);
            values.put("weekStart", weekStart);
            this.fields = Collections.unmodifiableMap(values);
            for (Map.Entry<String, Object> entry : values.entrySet()) {
                ProfileFieldRegistry.Field field = ProfileFieldRegistry.get(entry.getKey());
                if (field == null || !ProfileFieldRegistry.isValidValue(field, entry.getValue())) {
                    throw new IllegalStateException("Invalid curated location field: " + entry.getKey());
                }
            }
        }

        public Map<String, Object> fields() {
            return fields;
        }
    }

    private static final List<CityProfile> CITIES;
    static {
        List<CityProfile> cities = new ArrayList<CityProfile>();
        cities.add(new CityProfile("singapore", "Singapore", 1.3588d, 103.8742d,
                "SG", "SG", "Singapore", "Asia/Singapore", "en-SG", "SGD",
                "dd/MM/yyyy", "h:mm a", "Metric", "km", "C", "kg", "cm", "Monday"));
        cities.add(new CityProfile("new-york", "New York, USA", 40.7128d, -74.0060d,
                "US", "NY", "New York", "America/New_York", "en-US", "USD",
                "MM/dd/yyyy", "h:mm a", "US", "mi", "F", "lb", "in", "Sunday"));
        cities.add(new CityProfile("london", "London, UK", 51.5074d, -0.1278d,
                "GB", "ENG", "London", "Europe/London", "en-GB", "GBP",
                "dd/MM/yyyy", "HH:mm", "Metric", "mi", "C", "kg", "cm", "Monday"));
        cities.add(new CityProfile("frankfurt", "Frankfurt, Germany", 50.1109d, 8.6821d,
                "DE", "HE", "Frankfurt", "Europe/Berlin", "de-DE", "EUR",
                "dd.MM.yyyy", "HH:mm", "Metric", "km", "C", "kg", "cm", "Monday"));
        cities.add(new CityProfile("dubai", "Dubai, UAE", 25.2048d, 55.2708d,
                "AE", "DU", "Dubai", "Asia/Dubai", "ar-AE", "AED",
                "dd/MM/yyyy", "HH:mm", "Metric", "km", "C", "kg", "cm", "Sunday"));
        cities.add(new CityProfile("istanbul", "Istanbul, Turkey", 41.0082d, 28.9784d,
                "TR", "34", "Istanbul", "Europe/Istanbul", "tr-TR", "TRY",
                "dd.MM.yyyy", "HH:mm", "Metric", "km", "C", "kg", "cm", "Monday"));
        cities.add(new CityProfile("tehran", "Tehran, Iran", 35.6892d, 51.3890d,
                "IR", "THR", "Tehran", "Asia/Tehran", "fa-IR", "IRR",
                "yyyy/MM/dd", "HH:mm", "Metric", "km", "C", "kg", "cm", "Saturday"));
        cities.add(new CityProfile("tokyo", "Tokyo, Japan", 35.6762d, 139.6503d,
                "JP", "13", "Tokyo", "Asia/Tokyo", "ja-JP", "JPY",
                "yyyy/MM/dd", "HH:mm", "Metric", "km", "C", "kg", "cm", "Monday"));
        CITIES = Collections.unmodifiableList(cities);
    }

    private LocationProfileCatalog() { }

    public static List<CityProfile> all() { return CITIES; }

    public static CityProfile findById(String id) {
        if (id == null) return null;
        for (CityProfile city : CITIES) if (city.id.equals(id)) return city;
        return null;
    }

    /** Returns a curated match only when the nearest city is within 25 km. */
    public static CityProfile findNearest(double latitude, double longitude) {
        if (!validCoordinates(latitude, longitude)) return null;
        CityProfile nearest = null;
        double nearestKm = Double.MAX_VALUE;
        for (CityProfile city : CITIES) {
            double distance = distanceKm(latitude, longitude, city.latitude, city.longitude);
            if (distance < nearestKm) {
                nearestKm = distance;
                nearest = city;
            }
        }
        return nearestKm <= MAX_REVERSE_MATCH_KM ? nearest : null;
    }

    /** Explicitly labels unknown coordinates without inventing country or city. */
    public static Map<String, Object> customCoordinates(double latitude, double longitude) {
        if (!validCoordinates(latitude, longitude)) {
            throw new IllegalArgumentException("Coordinates are invalid");
        }
        Map<String, Object> values = new LinkedHashMap<String, Object>();
        values.put("locationEnabled", Boolean.TRUE);
        values.put("latitude", Double.valueOf(latitude));
        values.put("longitude", Double.valueOf(longitude));
        values.put("countryCode", "ZZ");
        values.put("regionCode", "CUSTOM");
        values.put("cityName", "Custom location");
        values.put("locationResolution", "CUSTOM_UNRESOLVED");
        return Collections.unmodifiableMap(values);
    }

    public static Map<String, Object> resolveCoordinates(double latitude, double longitude) {
        if (!validCoordinates(latitude, longitude)) {
            throw new IllegalArgumentException("Coordinates are invalid");
        }
        CityProfile match = findNearest(latitude, longitude);
        if (match == null) return customCoordinates(latitude, longitude);
        // Keep the exact selected point; the curated city contributes metadata only.
        Map<String, Object> values = new LinkedHashMap<String, Object>(match.fields());
        values.put("latitude", Double.valueOf(latitude));
        values.put("longitude", Double.valueOf(longitude));
        return Collections.unmodifiableMap(values);
    }

    private static boolean validCoordinates(double latitude, double longitude) {
        return !Double.isNaN(latitude) && !Double.isInfinite(latitude)
                && !Double.isNaN(longitude) && !Double.isInfinite(longitude)
                && latitude >= -90.0d && latitude <= 90.0d
                && longitude >= -180.0d && longitude <= 180.0d;
    }

    private static double distanceKm(double lat1, double lon1, double lat2, double lon2) {
        double earthRadiusKm = 6371.0088d;
        double dLat = Math.toRadians(lat2 - lat1);
        double dLon = Math.toRadians(lon2 - lon1);
        double a = Math.sin(dLat / 2.0d) * Math.sin(dLat / 2.0d)
                + Math.cos(Math.toRadians(lat1)) * Math.cos(Math.toRadians(lat2))
                * Math.sin(dLon / 2.0d) * Math.sin(dLon / 2.0d);
        double bounded = Math.max(0.0d, Math.min(1.0d, a));
        return earthRadiusKm * 2.0d * Math.atan2(Math.sqrt(bounded), Math.sqrt(1.0d - bounded));
    }
}
