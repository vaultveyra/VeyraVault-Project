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
import android.widget.ScrollView;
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
        root.setBackgroundColor(UiPalette.page(this));

        String cloneDisplayName = cloneEntry.displayName == null
                || cloneEntry.displayName.trim().isEmpty()
                ? cloneEntry.packageName : cloneEntry.displayName.trim();
        String cloneHeaderContext = cloneDisplayName + "  •  " + cloneEntry.packageName + "  •  "
                + (fa ? "فضای " : "Space ") + cloneEntry.getSpaceNumber();
        View detailHeader = createVeyraDetailHeader(
                fa, getString(R.string.set_location), cloneHeaderContext);
        LinearLayout.LayoutParams headerParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        headerParams.setMargins(dp(12), dp(8), dp(12), dp(8));
        root.addView(detailHeader, headerParams);

        // Map and controls share a measured content region so neither can push
        // the other outside a short window or an enlarged-font layout.
        LinearLayout locationContent = new LinearLayout(this);
        locationContent.setOrientation(LinearLayout.VERTICAL);
        locationContent.setPadding(dp(8), 0, dp(8), dp(8));
        root.addView(locationContent, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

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
        mapFrame.setMinimumHeight(dp(150));
        LinearLayout.LayoutParams mapParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1.10f);
        mapParams.bottomMargin = dp(8);
        locationContent.addView(mapFrame, mapParams);

        LinearLayout bottomCard = new LinearLayout(this);
        bottomCard.setOrientation(LinearLayout.VERTICAL);
        bottomCard.setBackground(locationSurface());
        bottomCard.setElevation(dp(3));
        bottomCard.setPadding(dp(16), dp(12), dp(16), dp(16));

        TextView locTitle = new TextView(this);
        locTitle.setText(fa ? "موقعیت مکانی (Location)" : "Location");
        locTitle.setTextSize(16f);
        locTitle.setTypeface(Typeface.DEFAULT_BOLD);
        locTitle.setTextColor(UiPalette.textPrimary(getApplicationContext()));
        bottomCard.addView(locTitle);

        citiesButton = new TextView(this);
        citiesButton.setText(fa ? "انتخاب سریع شهر / مختصات" : "Quick Cities / Coordinates");
        citiesButton.setTextColor(UiPalette.accent(this));
        citiesButton.setTextSize(12f);
        citiesButton.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        citiesButton.setGravity(Gravity.CENTER);
        citiesButton.setPadding(dp(12), dp(10), dp(12), dp(10));
        citiesButton.setMinHeight(dp(48));
        citiesButton.setBackground(locationActionSurface());
        citiesButton.setEnabled(false);
        citiesButton.setContentDescription(fa ? "انتخاب شهر یا ورود مختصات" : "Choose city or enter coordinates");
        citiesButton.setOnClickListener(v -> showCitiesDialog());
        LinearLayout.LayoutParams cityParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cityParams.topMargin = dp(8);
        bottomCard.addView(citiesButton, cityParams);

        LinearLayout coordBox = new LinearLayout(this);
        coordBox.setOrientation(LinearLayout.VERTICAL);
        coordBox.setBackground(locationActionSurface());
        coordBox.setPadding(dp(14), dp(12), dp(14), dp(12));
        LinearLayout.LayoutParams cblp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cblp.setMargins(0, dp(10), 0, dp(12));

        coordsTv = new TextView(this);
        coordsTv.setTextSize(19f);
        coordsTv.setTypeface(Typeface.DEFAULT_BOLD);
        coordsTv.setTextColor(UiPalette.textPrimary(getApplicationContext()));
        coordsTv.setText(String.format("%.4f, %.4f", selectedLat, selectedLng));
        coordBox.addView(coordsTv);

        TextView targetTv = new TextView(this);
        targetTv.setTextSize(13f);
        targetTv.setTextColor(UiPalette.muted(getApplicationContext()));
        targetTv.setText(cloneDisplayName + " (Space " + cloneEntry.getSpaceNumber() + ")");
        coordBox.addView(targetTv);
        bottomCard.addView(coordBox, cblp);

        sourceTv = new TextView(this);
        sourceTv.setTextSize(12f);
        sourceTv.setTextColor(UiPalette.muted(getApplicationContext()));
        sourceTv.setPadding(0, dp(8), 0, 0);
        sourceTv.setText(fa ? "در حال خواندن تنظیمات مؤثر..." : "Loading effective profile...");
        coordBox.addView(sourceTv);

        saveButton = new Button(this);
        saveButton.setText(getString(R.string.set_mock_location));
        styleVeyraPrimaryAction(saveButton);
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
        resetButton.setTextColor(UiPalette.textPrimary(getApplicationContext()));
        resetButton.setGravity(Gravity.CENTER);
        resetButton.setMinHeight(dp(48));
        resetButton.setPadding(dp(12), dp(10), dp(12), dp(10));
        resetButton.setBackground(locationActionSurface());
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

        ScrollView controlsScroll = new ScrollView(this);
        controlsScroll.setFillViewport(false);
        controlsScroll.setClipToPadding(false);
        controlsScroll.setVerticalScrollBarEnabled(true);
        controlsScroll.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS);
        controlsScroll.addView(bottomCard, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        locationContent.addView(controlsScroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        locationContent.addOnLayoutChangeListener((view, left, top, right, bottom,
                                                   oldLeft, oldTop, oldRight, oldBottom) -> {
            int usableWidth = right - left
                    - locationContent.getPaddingLeft() - locationContent.getPaddingRight();
            int oldUsableWidth = oldRight - oldLeft
                    - locationContent.getPaddingLeft() - locationContent.getPaddingRight();
            if (usableWidth > 0 && usableWidth != oldUsableWidth) {
                applyResponsiveLocationContentLayout(
                        locationContent, mapFrame, controlsScroll, usableWidth);
            }
        });

        setContentView(root);
        loadLocationProfiles();
    }

    /**
     * Reflows the existing map and controls using the Activity's measured content width.
     * The same View instances are detached/re-attached so map state, listeners and form
     * state survive window resizing. The map is never placed inside a ScrollView.
     */
    private void applyResponsiveLocationContentLayout(LinearLayout content,
                                                       FrameLayout mapFrame,
                                                       ScrollView controlsScroll,
                                                       int usableWidth) {
        boolean largeFont = getResources().getConfiguration().fontScale >= 1.25f;
        int breakpoint = dp(largeFont ? 760 : 600);
        boolean sideBySide = usableWidth >= breakpoint;
        int targetOrientation = sideBySide
                ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL;
        if (content.getOrientation() == targetOrientation) return;

        content.removeView(mapFrame);
        content.removeView(controlsScroll);
        content.setOrientation(targetOrientation);

        if (sideBySide) {
            mapFrame.setMinimumHeight(0);
            LinearLayout.LayoutParams mapParams = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.MATCH_PARENT, 1.25f);
            mapParams.setMarginEnd(dp(8));
            content.addView(mapFrame, mapParams);
            content.addView(controlsScroll, new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
        } else {
            mapFrame.setMinimumHeight(dp(150));
            LinearLayout.LayoutParams mapParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, 0, 1.10f);
            mapParams.bottomMargin = dp(8);
            content.addView(mapFrame, mapParams);
            content.addView(controlsScroll, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        }
    }

    private android.graphics.drawable.GradientDrawable locationSurface() {
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(UiPalette.surfaceElevated(this));
        surface.setCornerRadius(dp(18));
        surface.setStroke(dp(1), UiPalette.border(this));
        return surface;
    }

    private android.graphics.drawable.GradientDrawable locationActionSurface() {
        android.graphics.drawable.GradientDrawable surface =
                new android.graphics.drawable.GradientDrawable();
        surface.setColor(UiPalette.accentSurface(this));
        surface.setCornerRadius(dp(14));
        surface.setStroke(dp(1), UiPalette.border(this));
        return surface;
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
        coordsTv.setText(String.format("%.4f, %.4f", selectedLat, selectedLng));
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

        android.widget.ArrayAdapter<String> adapter =
                new android.widget.ArrayAdapter<String>(this, android.R.layout.simple_list_item_1, names) {
            @Override public View getView(int position, View convertView, ViewGroup parent) {
                TextView row = (TextView) super.getView(position, convertView, parent);
                row.setTextSize(14f);
                row.setTextColor(UiPalette.textPrimary(SetLocationActivity.this));
                row.setPadding(dp(16), dp(12), dp(16), dp(12));
                row.setMinHeight(dp(48));
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setLayoutDirection(fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);
                row.setBackgroundColor(UiPalette.surfaceSecondary(SetLocationActivity.this));
                return row;
            }
        };
        AlertDialog cityDialog = new AlertDialog.Builder(this)
                .setTitle(fa ? "انتخاب شهر یا مختصات" : "Select City or Coordinates")
                .setAdapter(adapter, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int which) {
                        if (which == 0) {
                            LinearLayout inputSurface = new LinearLayout(SetLocationActivity.this);
                            inputSurface.setOrientation(LinearLayout.VERTICAL);
                            inputSurface.setPadding(dp(20), dp(12), dp(20), dp(8));
                            inputSurface.setBackgroundColor(UiPalette.surface(SetLocationActivity.this));
                            inputSurface.setLayoutDirection(fa ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);

                            TextView coordinateLabel = new TextView(SetLocationActivity.this);
                            coordinateLabel.setText(fa
                                    ? "ابتدا عرض جغرافیایی و سپس طول جغرافیایی را وارد کنید."
                                    : "Enter latitude first, followed by longitude.");
                            coordinateLabel.setTextSize(14f);
                            coordinateLabel.setTextColor(UiPalette.textPrimary(SetLocationActivity.this));
                            coordinateLabel.setGravity(fa ? Gravity.RIGHT : Gravity.LEFT);
                            coordinateLabel.setLineSpacing(dp(2), 1f);
                            inputSurface.addView(coordinateLabel, new LinearLayout.LayoutParams(
                                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

                            TextView coordinateExample = new TextView(SetLocationActivity.this);
                            coordinateExample.setText(fa
                                    ? "نمونه: 1.3588, 103.8742"
                                    : "Example: 1.3588, 103.8742");
                            coordinateExample.setTextSize(12f);
                            coordinateExample.setTextColor(UiPalette.muted(SetLocationActivity.this));
                            coordinateExample.setTextDirection(View.TEXT_DIRECTION_LTR);
                            coordinateExample.setGravity(Gravity.LEFT);
                            coordinateExample.setPadding(0, dp(6), 0, dp(8));
                            inputSurface.addView(coordinateExample, new LinearLayout.LayoutParams(
                                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

                            final EditText et = new EditText(SetLocationActivity.this);
                            et.setHint(fa ? "عرض، طول" : "Latitude, Longitude");
                            et.setSingleLine(true);
                            et.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                                    | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL
                                    | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED);
                            et.setTextDirection(View.TEXT_DIRECTION_LTR);
                            et.setGravity(Gravity.LEFT | Gravity.CENTER_VERTICAL);
                            et.setMinHeight(dp(52));
                            et.setPadding(dp(12), dp(10), dp(12), dp(10));
                            et.setTextColor(UiPalette.textPrimary(SetLocationActivity.this));
                            et.setHintTextColor(UiPalette.muted(SetLocationActivity.this));
                            et.setBackgroundTintList(android.content.res.ColorStateList.valueOf(
                                    UiPalette.accent(SetLocationActivity.this)));
                            inputSurface.addView(et, new LinearLayout.LayoutParams(
                                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

                            ScrollView coordinateScroll = new ScrollView(SetLocationActivity.this);
                            coordinateScroll.setFillViewport(false);
                            coordinateScroll.setClipToPadding(false);
                            coordinateScroll.setVerticalScrollBarEnabled(false);
                            coordinateScroll.addView(inputSurface, new ScrollView.LayoutParams(
                                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
                            AlertDialog coordinateDialog = new AlertDialog.Builder(SetLocationActivity.this)
                                    .setTitle(fa ? "عرض جغرافیایی، طول جغرافیایی" : "Latitude, Longitude")
                                    .setView(coordinateScroll)
                                    .setPositiveButton(fa ? "تأیید" : "OK", new DialogInterface.OnClickListener() {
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
                                    })
                                    .setNegativeButton(fa ? "انصراف" : "Cancel", null)
                                    .create();
                            coordinateDialog.show();
                            if (coordinateDialog.getWindow() != null) {
                                coordinateDialog.getWindow().setBackgroundDrawable(
                                        new android.graphics.drawable.ColorDrawable(UiPalette.surface(SetLocationActivity.this)));
                            }
                            coordinateDialog.getButton(AlertDialog.BUTTON_POSITIVE)
                                    .setTextColor(UiPalette.accent(SetLocationActivity.this));
                            coordinateDialog.getButton(AlertDialog.BUTTON_NEGATIVE)
                                    .setTextColor(UiPalette.textSecondary(SetLocationActivity.this));
                            coordinateDialog.getButton(AlertDialog.BUTTON_POSITIVE).setMinHeight(dp(48));
                            coordinateDialog.getButton(AlertDialog.BUTTON_NEGATIVE).setMinHeight(dp(48));
                            et.requestFocus();
                        } else if (which > 0 && which <= cities.size()) {
                            selectCity(cities.get(which - 1));
                        }
                    }
                }).create();
        cityDialog.show();
        if (cityDialog.getWindow() != null) {
            cityDialog.getWindow().setBackgroundDrawable(
                    new android.graphics.drawable.ColorDrawable(UiPalette.surface(this)));
        }
        android.widget.ListView cityList = cityDialog.getListView();
        cityList.setDivider(new android.graphics.drawable.ColorDrawable(UiPalette.border(this)));
        cityList.setDividerHeight(dp(1));
        cityList.setPadding(dp(6), dp(4), dp(6), dp(4));
        cityList.setBackgroundColor(UiPalette.surface(this));
        cityList.setContentDescription(fa ? "فهرست شهرها و ورود مختصات" : "City and coordinate choices");
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
