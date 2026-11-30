package com.veyravault.space.ui;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;

import com.veyravault.space.core.LocationProfileCatalog;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.util.Map;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;

@RunWith(AndroidJUnit4.class)
public class SetLocationActivityInitialMapInstrumentationTest {

    @Test
    public void initialMapPointUsesCanonicalNewYorkCityWithoutPersistingAnything() {
        Context context = ApplicationProvider.getApplicationContext();
        SharedPreferences profiles = context.getSharedPreferences(
                "veyravault_profiles_v1", Context.MODE_PRIVATE);
        Map<String, ?> before = profiles.getAll();

        LocationProfileCatalog.CityProfile city = SetLocationActivity.initialMapCity();

        assertNotNull("Canonical New York safe-default city must exist", city);
        assertEquals("new-york", city.id);
        assertEquals("New York, USA", city.displayName);
        assertEquals(Double.valueOf(40.7128d), Double.valueOf(city.latitude));
        assertEquals(Double.valueOf(-74.0060d), Double.valueOf(city.longitude));
        assertEquals(Boolean.TRUE, city.fields().get("locationEnabled"));
        assertEquals("US", city.fields().get("countryCode"));
        assertEquals("NY", city.fields().get("regionCode"));
        assertEquals("New York", city.fields().get("cityName"));
        assertEquals("CURATED_CITY", city.fields().get("locationResolution"));
        assertEquals("America/New_York", city.fields().get("timeZoneId"));
        assertEquals("en-US", city.fields().get("localeTag"));
        assertEquals("USD", city.fields().get("currencyCode"));
        assertEquals("US", city.fields().get("measurementSystem"));

        assertEquals("Opening the initial map point must not write any profile data",
                before, profiles.getAll());
    }
}
