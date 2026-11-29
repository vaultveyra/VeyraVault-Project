package com.veyravault.space.ui;

import android.app.AlertDialog;
import android.content.DialogInterface;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.preference.PreferenceManager;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import com.veyravault.space.R;
import com.veyravault.space.core.CloneStore;
import com.veyravault.space.core.LocaleHelper;
import com.veyravault.space.core.LocationProfileCatalog;
import com.veyravault.space.core.ProfileSettings;
import com.veyravault.space.core.ProfileResolver;
import com.veyravault.space.core.ProfileRuntimeApplier;
import com.veyravault.space.core.VirtualHookManager;
import org.osmdroid.config.Configuration;
import org.osmdroid.events.MapEventsReceiver;
import org.osmdroid.tileprovider.tilesource.TileSourceFactory;
import org.osmdroid.util.GeoPoint;
import org.osmdroid.views.MapView;
import org.osmdroid.views.overlay.MapEventsOverlay;
import org.osmdroid.views.overlay.Marker;

import java.util.Map;

public class SetLocationActivity extends BaseActivity {

    private MapView mapView;
    private Marker pinMarker;
    private TextView coordsTv;
    private double selectedLat;
    private double selectedLng;
    private CloneStore.CloneEntry cloneEntry;
    private boolean fa;
    private com.veyravault.space.core.AsyncCloneRepository repository;
    private com.veyravault.space.core.AsyncLocationHookRepository hookRepository;
    private ProfileSettings cloneProfile;
    private ProfileSettings globalProfile;
    private boolean cloneProfileLoaded;
    private boolean globalProfileLoaded;
    private Button saveButton;
    private TextView resetButton;
    private TextView sourceTv;
    private TextView citiesButton;
    private boolean locationPointSelected;
    private Map<String, Object> selectedLocationFields;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        fa = LocaleHelper.isPersian(this);
        Configuration.getInstance().load(getApplicationContext(), PreferenceManager.getDefaultSharedPreferences(getApplicationContext()));
        Configuration.getInstance().setUserAgentValue(getPackageName());

        String pkg = getIntent().getStringExtra("pkg");
        int uid = getIntent().getIntExtra("uid", -1);
        if (pkg == null || pkg.trim().isEmpty() || uid < 0) {
            Toast.makeText(this, fa ? "کلون مقصد معتبر نیست." : "A valid target clone is required.",
                    Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        cloneEntry = CloneStore.getClone(this, pkg, uid);
        if (cloneEntry == null) {
            Toast.makeText(this, fa ? "کلون پیدا نشد یا اطلاعات ذخیره‌شده قابل خواندن نیست." :
                    "Clone not found or stored data is unreadable.", Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        LocationProfileCatalog.CityProfile initialMapCity = initialMapCity();
        selectedLat = initialMapCity.latitude;
        selectedLng = initialMapCity.longitude;

        repository = com.veyravault.space.core.AsyncCloneRepository.getInstance(getApplicationContext());
        hookRepository = com.veyravault.space.core.AsyncLocationHookRepository.getInstance(getApplicationContext());

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(UiPalette.page(getApplicationContext()));

        LinearLayout topBar = new LinearLayout(this);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        topBar.setPadding(36, 28, 36, 28);

        citiesButton = new TextView(this);
        citiesButton.setText(fa ? "🌍 انتخاب سریع شهر / مختصات" : "🌍 Quick Cities / Coords");
        citiesButton.setTextColor(UiPalette.accent(getApplicationContext()));
        citiesButton.setBackgroundResource(R.drawable.bg_pill_lightblue);
        citiesButton.setPadding(28, 14, 28, 14);
        citiesButton.setEnabled(false);
        citiesButton.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { showCitiesDialog(); }
        });
        topBar.addView(citiesButton);

        TextView title = new TextView(this);
        title.setText(getString(R.string.set_location));
        title.setTextSize(19f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setGravity(Gravity.CENTER);
        topBar.addView(title, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView back = new TextView(this);
        back.setText("›");
        back.setTextSize(28f);
        back.setPadding(20, 0, 20, 0);
        back.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { finish(); }
        });
        topBar.addView(back);
        root.addView(topBar);

        FrameLayout mapFrame = new FrameLayout(this);
        mapView = new MapView(this);
        mapView.setTileSource(TileSourceFactory.MAPNIK);
        mapView.setMultiTouchControls(true);
        mapView.getController().setZoom(13.5);
        GeoPoint startPoint = new GeoPoint(selectedLat, selectedLng);
        mapView.getController().setCenter(startPoint);

        pinMarker = new Marker(mapView);
        pinMarker.setPosition(startPoint);
        pinMarker.setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_BOTTOM);
        mapView.getOverlays().add(pinMarker);

        MapEventsOverlay eventsOverlay = new MapEventsOverlay(new MapEventsReceiver() {
            @Override
            public boolean singleTapConfirmedHelper(GeoPoint p) {
                if (!cloneProfileLoaded || !globalProfileLoaded) return false;
                updateSelectedPoint(p.getLatitude(), p.getLongitude());
                return true;
            }
            @Override
            public boolean longPressHelper(GeoPoint p) {
                if (!cloneProfileLoaded || !globalProfileLoaded) return false;
                updateSelectedPoint(p.getLatitude(), p.getLongitude());
                return true;
            }
        });
        mapView.getOverlays().add(eventsOverlay);
        mapFrame.addView(mapView);
        root.addView(mapFrame, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        LinearLayout bottomCard = new LinearLayout(this);
        bottomCard.setOrientation(LinearLayout.VERTICAL);
        bottomCard.setBackgroundResource(R.drawable.bg_card_rounded);
        bottomCard.setPadding(48, 36, 48, 48);

        TextView locTitle = new TextView(this);
        locTitle.setText(fa ? "موقعیت مکانی (Location)" : "Location");
        locTitle.setTextSize(17f);
        locTitle.setTypeface(Typeface.DEFAULT_BOLD);
        locTitle.setTextColor(UiPalette.textPrimary(getApplicationContext()));
        bottomCard.addView(locTitle);

        LinearLayout coordBox = new LinearLayout(this);
        coordBox.setOrientation(LinearLayout.VERTICAL);
        coordBox.setBackgroundResource(R.drawable.bg_pill_lightblue);
        coordBox.setPadding(36, 28, 36, 28);
        LinearLayout.LayoutParams cblp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cblp.setMargins(0, 20, 0, 28);

        coordsTv = new TextView(this);
        coordsTv.setTextSize(19f);
        coordsTv.setTypeface(Typeface.DEFAULT_BOLD);
        coordsTv.setTextColor(UiPalette.textPrimary(getApplicationContext()));
        coordsTv.setText(String.format("%.4f, %.4f  📍", selectedLat, selectedLng));
        coordBox.addView(coordsTv);

        TextView targetTv = new TextView(this);
        targetTv.setTextSize(13f);
        targetTv.setTextColor(UiPalette.muted(getApplicationContext()));
        targetTv.setText(cloneEntry.displayName + " (Space " + cloneEntry.getSpaceNumber() + ")");
        coordBox.addView(targetTv);
        bottomCard.addView(coordBox, cblp);

        sourceTv = new TextView(this);
        sourceTv.setTextSize(12f);
        sourceTv.setTextColor(UiPalette.muted(getApplicationContext()));
        sourceTv.setPadding(0, 10, 0, 0);
        sourceTv.setText(fa ? "در حال خواندن تنظیمات مؤثر..." : "Loading effective profile...");
        coordBox.addView(sourceTv);

        saveButton = new Button(this);
        saveButton.setBackgroundResource(R.drawable.bg_pill_blue);
        saveButton.setTextColor(Color.WHITE);
        saveButton.setTextSize(15f);
        saveButton.setAllCaps(false);
        saveButton.setText(getString(R.string.set_mock_location));
        saveButton.setEnabled(false);
        saveButton.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                if (cloneProfile == null || globalProfile == null) return;
                saveButton.setEnabled(false);
                resetButton.setEnabled(false);
                Map<String, Object> fields = selectedLocationFields != null
                        ? selectedLocationFields
                        : LocationProfileCatalog.resolveCoordinates(selectedLat, selectedLng);
                repository.saveCloneProfileFields(cloneEntry.packageName, cloneEntry.userId, fields, result -> {
                    if (isFinishing() || isDestroyed()) return;
                    if (!result.isSuccess() || !Boolean.TRUE.equals(result.getValue())) {
                        saveButton.setEnabled(true);
                        resetButton.setEnabled(true);
                        Toast.makeText(SetLocationActivity.this,
                                (fa ? "ذخیره پروفایل موقعیت کامل نشد: " : "Location profile update did not fully complete: ")
                                        + result.getMessage(), Toast.LENGTH_LONG).show();
                        return;
                    }
                    if (cloneProfile == null) cloneProfile = new ProfileSettings();
                    cloneProfile.locationEnabled = Boolean.TRUE;
                    cloneProfile.latitude = Double.valueOf(selectedLat);
                    cloneProfile.longitude = Double.valueOf(selectedLng);
                    syncSavedCloneLocation();
                });
            }
        });
        bottomCard.addView(saveButton);

        resetButton = new TextView(this);
        resetButton.setText(fa ? "بازگشت تنظیمات موقعیت این کلون به پروفایل سراسری" :
                "Reset this clone's location to Global profile");
        resetButton.setTextColor(UiPalette.accent(getApplicationContext()));
        resetButton.setGravity(Gravity.CENTER);
        resetButton.setPadding(0, 24, 0, 0);
        resetButton.setEnabled(false);
        resetButton.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                saveButton.setEnabled(false);
                resetButton.setEnabled(false);
                repository.clearCloneLocationOverrides(cloneEntry.packageName, cloneEntry.userId, result -> {
                    if (isFinishing() || isDestroyed()) return;
                    if (!result.isSuccess()) {
                        saveButton.setEnabled(true);
                        resetButton.setEnabled(true);
                        Toast.makeText(SetLocationActivity.this,
                                (fa ? "بازنشانی به پروفایل سراسری ناموفق بود: " :
                                        "Reset to Global profile failed: ") + result.getMessage(),
                                Toast.LENGTH_LONG).show();
                        return;
                    }
                    if (cloneProfile == null) cloneProfile = new ProfileSettings();
                    cloneProfile.locationEnabled = null;
                    cloneProfile.latitude = null;
                    cloneProfile.longitude = null;
                    locationPointSelected = false;
                    applyLoadedProfilesIfReady();
                    syncSavedCloneLocation();
                });
            }
        });
        bottomCard.addView(resetButton);

        root.addView(bottomCard);
        setContentView(root);
        loadLocationProfiles();
    }

    /**
     * Canonical visual starting point only. Effective Clone/Global profile values
     * replace it after both asynchronous reads complete; this method never persists.
     */
    static LocationProfileCatalog.CityProfile initialMapCity() {
        LocationProfileCatalog.CityProfile city = LocationProfileCatalog.findById("new-york");
        if (city == null) {
            throw new IllegalStateException("The reviewed New York safe-default city is unavailable");
        }
        return city;
    }

    private void loadLocationProfiles() {
        repository.loadCloneProfile(cloneEntry.packageName, cloneEntry.userId, result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess()) {
                showProfileLoadFailure((fa ? "خواندن تنظیمات کلون ناموفق بود: " :
                        "Could not read clone profile: ") + result.getMessage());
                return;
            }
            cloneProfile = result.getValue();
            cloneProfileLoaded = true;
            applyLoadedProfilesIfReady();
        });
        repository.loadGlobalProfile(result -> {
            if (isFinishing() || isDestroyed()) return;
            if (!result.isSuccess()) {
                showProfileLoadFailure((fa ? "خواندن پروفایل سراسری ناموفق بود: " :
                        "Could not read Global profile: ") + result.getMessage());
                return;
            }
            globalProfile = result.getValue();
            globalProfileLoaded = true;
            applyLoadedProfilesIfReady();
        });
    }

    private void applyLoadedProfilesIfReady() {
        if (!cloneProfileLoaded || !globalProfileLoaded) return;
        ProfileResolver.ResolvedProfile effective = ProfileResolver.resolve(
                cloneProfile, globalProfile, ProfileRuntimeApplier.systemFallback());
        if (effective.latitude != null && effective.longitude != null) {
            renderPoint(effective.latitude, effective.longitude);
            locationPointSelected = false;
            selectedLocationFields = null;
        } else if (!locationPointSelected) {
            saveButton.setEnabled(false);
        }
        String state = String.valueOf(effective.locationEnabled) + " (" + effective.locationEnabledSource + ")";
        String coordinates = effective.latitude == null || effective.longitude == null
                ? (fa ? "مختصات مؤثر تنظیم نشده" : "No effective coordinates configured")
                : effective.latitudeSource + " / " + effective.longitudeSource;
        sourceTv.setText(fa ? "وضعیت مؤثر: " + state + "؛ منبع مختصات: " + coordinates
                : "Effective enabled: " + state + "; coordinate source: " + coordinates);
        citiesButton.setEnabled(true);
        saveButton.setEnabled(locationPointSelected);
        resetButton.setEnabled(true);
    }

    private void showProfileLoadFailure(String message) {
        saveButton.setEnabled(false);
        resetButton.setEnabled(false);
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    private void syncSavedCloneLocation() {
        hookRepository.syncCloneLocationHook(cloneEntry.packageName, cloneEntry.userId, (hookResult, error) -> {
            if (isFinishing() || isDestroyed()) return;
            if (error != null || hookResult == null) {
                saveButton.setEnabled(locationPointSelected);
                resetButton.setEnabled(true);
                Toast.makeText(this, (fa ? "ذخیره انجام شد اما اجرای همگام‌سازی ناموفق بود: " :
                        "Profile saved, but hook synchronization could not run: ")
                        + (error == null ? "No hook result" : error), Toast.LENGTH_LONG).show();
                return;
            }
            showHookResult(hookResult);
        });
    }

    private void showHookResult(VirtualHookManager.LocationApplyResult result) {
        if (result.status == VirtualHookManager.LocationStatus.APPLIED
                || result.status == VirtualHookManager.LocationStatus.DISABLED) {
            Toast.makeText(this, fa
                    ? "نتیجه موتور تأیید شد: " + result.status + " (" + result.detail + ")"
                    : "Engine result verified: " + result.status + " (" + result.detail + ")",
                    Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        saveButton.setEnabled(locationPointSelected);
        resetButton.setEnabled(true);
        Toast.makeText(this, (fa ? "تنظیم ذخیره شد اما اعمال موقعیت تأیید نشد: " :
                "Profile saved, but engine application was not verified: ")
                + result.status + " (" + result.detail + ")", Toast.LENGTH_LONG).show();
    }

    private void renderPoint(double lat, double lng) {
        selectedLat = lat;
        selectedLng = lng;
        GeoPoint gp = new GeoPoint(lat, lng);
        pinMarker.setPosition(gp);
        mapView.getController().animateTo(gp);
        mapView.invalidate();
        coordsTv.setText(String.format("%.4f, %.4f  📍", selectedLat, selectedLng));
    }

    private void updateSelectedPoint(double lat, double lng) {
        if (Double.isNaN(lat) || Double.isInfinite(lat) || lat < -90.0d || lat > 90.0d
                || Double.isNaN(lng) || Double.isInfinite(lng) || lng < -180.0d || lng > 180.0d) {
            Toast.makeText(this, fa ? "مختصات واردشده معتبر نیست." : "Coordinates are invalid.",
                    Toast.LENGTH_SHORT).show();
            return;
        }
        renderPoint(lat, lng);
        selectedLocationFields = LocationProfileCatalog.resolveCoordinates(lat, lng);
        locationPointSelected = true;
        if (saveButton != null && cloneProfileLoaded && globalProfileLoaded) saveButton.setEnabled(true);
    }

    private void selectCity(LocationProfileCatalog.CityProfile city) {
        if (city == null) return;
        selectedLocationFields = city.fields();
        renderPoint(city.latitude, city.longitude);
        locationPointSelected = true;
        if (saveButton != null && cloneProfileLoaded && globalProfileLoaded) saveButton.setEnabled(true);
    }

    private void showCitiesDialog() {
        final java.util.List<LocationProfileCatalog.CityProfile> cities = LocationProfileCatalog.all();
        final String[] names = new String[cities.size() + 1];
        names[0] = fa ? "ورود دستی مختصات (Lat, Lng)" : "Manual Coordinates Input";
        for (int i = 0; i < cities.size(); i++) names[i + 1] = cities.get(i).displayName;
        new AlertDialog.Builder(this)
                .setTitle(fa ? "انتخاب شهر یا مختصات" : "Select City or Coordinates")
                .setItems(names, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int which) {
                        if (which == 0) {
                            final EditText et = new EditText(SetLocationActivity.this);
                            et.setHint("e.g. 1.3588, 103.8742");
                            new AlertDialog.Builder(SetLocationActivity.this)
                                    .setTitle("Latitude, Longitude")
                                    .setView(et)
                                    .setPositiveButton("OK", new DialogInterface.OnClickListener() {
                                        @Override
                                        public void onClick(DialogInterface d2, int w2) {
                                            try {
                                                String[] p = et.getText().toString().split(",");
                                                updateSelectedPoint(Double.parseDouble(p[0].trim()),
                                                        Double.parseDouble(p[1].trim()));
                                            } catch (Exception invalid) {
                                                Toast.makeText(SetLocationActivity.this,
                                                        fa ? "فرمت مختصات معتبر نیست." : "Invalid coordinate format.",
                                                        Toast.LENGTH_SHORT).show();
                                            }
                                        }
                                    }).show();
                        } else if (which > 0 && which <= cities.size()) {
                            selectCity(cities.get(which - 1));
                        }
                    }
                }).show();
    }
}
