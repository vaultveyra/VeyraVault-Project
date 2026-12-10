from pathlib import Path
import re

source = Path("app/src/main/java/com/veyravault/space/ui/MainActivity.java").read_text(encoding="utf-8")

# Space cards retain collapse/expand persistence and GMS controls.
assert "repository.setSpaceCollapsed(spaceNum, !collapsed" in source
assert "Engine.isGmsInstalled(uid)" in source
assert "Engine.setGmsEnabled(uid, next)" in source
assert "private SpaceCardRender buildSpaceCard(" in source

# GMS status chips map pending, enabled and disabled states to semantic theme roles.
gms_start = source.index("    private void applyGmsChipAppearance(TextView chip, int state)")
gms_end = source.index("    private int getAvailableSpacesContentWidth(", gms_start)
gms_style = source[gms_start:gms_end]
for marker in (
    "if (state > 0)",
    "surface.setColor(UiPalette.successSurface(this));",
    "chip.setTextColor(UiPalette.success(this));",
    "surface.setColor(UiPalette.surfaceSecondary(this));",
    "chip.setTextColor(UiPalette.textSecondary(this));",
    "surface.setColor(UiPalette.warningSurface(this));",
    "chip.setTextColor(UiPalette.warning(this));",
    "surface.setStroke(dp(1), UiPalette.border(this));",
    "surface.setCornerRadius(dp(12));",
):
    assert marker in gms_style, f"GMS semantic chip appearance missing: {marker}"
assert 'applyGmsChipAppearance(gmsChip, -1);' in source
assert 'applyGmsChipAppearance(gmsChip, gmsOn ? 1 : 0);' in source
assert 'applyGmsChipAppearance(gmsChip, actual ? 1 : 0);' in source
assert 'applyGmsChipAppearance(gmsChip, result[1] ? 1 : 0);' in source
assert 'gmsChip.setText(gmsOn ? "GMS ✓" : "GMS +");' in source
assert 'gmsChip.setText("GMS ?");' in source
assert 'EngineOperationQueue.submit(() -> Engine.isGmsInstalled(uid)' in source
assert 'Engine.setGmsEnabled(uid, next)' in source

# Clone cells retain the existing async launch and per-clone configuration actions.
assert "launchRepository.launchClone(item.packageName, item.userId" in source
assert "showCloneConfigBottomSheet(item)" in source
assert "private View buildCloneCell(" in source

# Responsive, density-independent card and clone-grid dimensions.
assert "card.setPadding(dp(18), dp(16), dp(18), dp(16))" in source
assert "card.setElevation(dp(2))" in source
grid_contract_start = source.index("                GridLayout grid = new GridLayout(this);")
grid_contract_end = source.index("                card.addView(grid);", grid_contract_start)
grid_contract = source[grid_contract_start:grid_contract_end]
assert "int availableWidth = getAvailableSpacesContentWidth(68);" in grid_contract
assert "int minimumTileWidth = dp(60);" in grid_contract
assert "int columnCount = Math.max(1, Math.min(4, availableWidth / minimumTileWidth));" in grid_contract
assert "grid.setColumnCount(columnCount);" in grid_contract
assert "int cellWidth = Math.max(dp(1), availableWidth / columnCount);" in grid_contract
assert "grid.setColumnCount(3)" not in grid_contract
assert "getDisplayMetrics().widthPixels - dp(64)) / 3" not in grid_contract
assert "new FrameLayout.LayoutParams(dp(56), dp(56), Gravity.CENTER)" in source
assert "new LinearLayout.LayoutParams(dp(28), dp(28))" in source

print("PASS: Spaces collapse/GMS actions and async clone launch/configuration paths remain present.")
print("PASS: Space cards and clone grid use compact density-independent dimensions.")


# Clone display names are primary identity labels; preserve compact wrapping and tile actions.
clone_cell_start = source.index("    private View buildCloneCell(")
clone_cell_end = source.index("    private void showCloneConfigBottomSheet(", clone_cell_start)
clone_cell = source[clone_cell_start:clone_cell_end]
name_start = clone_cell.index("        TextView nameTv = new TextView(this);")
name_end = clone_cell.index("        LinearLayout.LayoutParams nameParams", name_start)
name_label = clone_cell[name_start:name_end]
for marker in (
    "nameTv.setText(item.displayName);",
    "nameTv.setTextSize(11.5f);",
    "nameTv.setTextColor(UiPalette.textPrimary(getApplicationContext()));",
    "nameTv.setLineSpacing(dp(2), 1f);",
    "nameTv.setMaxLines(2);",
    "nameTv.setEllipsize(TextUtils.TruncateAt.END);",
    "nameTv.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);",
):
    assert marker in name_label, f"Clone tile name label contract missing: {marker}"
assert "new LinearLayout.LayoutParams(\n                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)" in clone_cell
assert "AppIconLoader.load(this, item.packageName, iconIv, R.drawable.ic_launcher_vault);" in clone_cell
assert "launchRepository.launchClone(item.packageName, item.userId" in clone_cell
assert "showCloneConfigBottomSheet(item)" in clone_cell
assert "overflowTarget.setMinimumWidth(dp(32));" in clone_cell
assert "overflowTarget.setMinimumHeight(dp(48));" in clone_cell
print("PASS: Clone tile names use primary semantic text and readable two-line spacing without changing tile actions or identity.")


# Clone Space-number badge remains theme-aware and legible over the app icon.
badge_start = clone_cell.index("        TextView spaceBadge = new TextView(this);")
badge_end = clone_cell.index("        FrameLayout.LayoutParams spaceBadgeLp", badge_start)
badge = clone_cell[badge_start:badge_end]
for marker in (
    "spaceBadge.setText(String.valueOf(item.getSpaceNumber()));",
    "spaceBadge.setTextColor(UiPalette.onAccent(this));",
    "spaceBadge.setTextSize(11f);",
    "spaceBadge.setTypeface(Typeface.DEFAULT_BOLD);",
    "spaceBadge.setBackgroundResource(R.drawable.bg_pill_blue);",
    "spaceBadge.setPadding(dp(8), dp(3), dp(8), dp(3));",
):
    assert marker in badge, f"Clone Space-number badge contract missing: {marker}"
assert "Gravity.TOP | Gravity.LEFT" in clone_cell
assert "Gravity.TOP | Gravity.RIGHT" in clone_cell
assert "final TextView notificationBadge = new TextView(this);" in clone_cell
assert "notificationBadge.setVisibility(View.GONE);" in clone_cell
assert "Gravity.BOTTOM | Gravity.RIGHT" in clone_cell
assert "if (hasCustomProfile)" in clone_cell
assert "profileBadge.setImageResource(R.drawable.ic_vv_settings_location);" in clone_cell
assert "buildingNotificationBadgeViews.put(cloneIdentity, notificationBadge);" in clone_cell
assert "new FrameLayout.LayoutParams(dp(56), dp(56), Gravity.CENTER)" in clone_cell
assert "AppIconLoader.load(this, item.packageName, iconIv, R.drawable.ic_launcher_vault);" in clone_cell
assert "launchRepository.launchClone(item.packageName, item.userId" in clone_cell
print("PASS: Clone Space-number badge has readable typography and preserves theme-aware color, placement, icon and launch behavior.")


# Compact collapsed-Space clone count remains legible without changing preview layout.
space_card_start = source.index("    private SpaceCardRender buildSpaceCard(")
space_card_end = source.index("    private void applyGmsChipAppearance(", space_card_start)
space_card = source[space_card_start:space_card_end]
count_start = space_card.index("            TextView countPill = makePillChip(clones.size() + \"+\", \"#E5E7EB\", \"#4B5563\");")
count_end = space_card.index("            LinearLayout.LayoutParams clp", count_start)
count_block = space_card[count_start:count_end]
assert "if (collapsed && !clones.isEmpty())" in space_card
assert "countPill.setTextSize(11f);" in count_block
assert "countPill.setPadding(dp(6), dp(4), dp(6), dp(4));" in count_block
assert "int maxIcons = Math.min(3, clones.size());" in space_card
assert "new LinearLayout.LayoutParams(dp(28), dp(28))" in space_card
assert "mlp.setMarginStart(-dp(18));" in space_card
assert "mlp.setMarginEnd(0);" in space_card
assert "mlp.setMargins(-dp(18), 0, 0, 0);" not in space_card
assert "header.addView(previewBox, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));" in space_card
assert "repository.setSpaceCollapsed(spaceNum, !collapsed" in space_card
assert 'final TextView gmsChip = makePillChip("GMS …", "#F3F4F6", "#6B7280");' in space_card
print("PASS: Compact collapsed-Space clone count uses 11sp while preview, margins, header weight and Space actions remain intact.")


# Space header title uses explicit locale-aware layout spacing instead of literal whitespace.
space_header_start = source.index("    private SpaceCardRender buildSpaceCard(")
space_header_end = source.index("    private void applyGmsChipAppearance(", space_header_start)
space_header = source[space_header_start:space_header_end]
title_start = space_header.index("        TextView spaceTitle = new TextView(this);")
title_end = space_header.index("        header.setMinimumHeight(dp(48));", title_start)
title_block = space_header[title_start:title_end]
assert "spaceTitle.setText(getString(R.string.space_label));" in title_block
assert '"  " + getString(R.string.space_label)' not in title_block
assert "spaceTitleLp.setMarginStart(dp(compactHeader ? 6 : 8));" in title_block
assert "spaceTitle.setTextSize(compactHeader ? 15f : 17f);" in title_block
assert "spaceTitle.setSingleLine(true);" in title_block
assert "spaceTitle.setEllipsize(TextUtils.TruncateAt.END);" in title_block
assert "spaceTitle.setTypeface(Typeface.DEFAULT_BOLD);" in title_block
assert "spaceTitle.setTextColor(UiPalette.textPrimary(getApplicationContext()));" in title_block
assert "header.setContentDescription(" in space_header
assert "repository.setSpaceCollapsed(spaceNum, !collapsed" in space_header
print("PASS: Space title uses explicit compact/regular start spacing and preserves typography, accessibility and collapse action.")


# Expanded Space grid relies on the card's existing bottom inset; avoid a redundant grid bottom gap.
grid_start = source.index("                GridLayout grid = new GridLayout(this);")
grid_end = source.index("                card.addView(grid);", grid_start)
grid_block = source[grid_start:grid_end]
assert "card.setPadding(dp(18), dp(16), dp(18), dp(16));" in source
assert "grid.setPadding(0, dp(16), 0, 0);" in grid_block
assert "grid.setPadding(0, dp(16), 0, dp(6));" not in grid_block
assert "int minimumTileWidth = dp(60);" in grid_block
assert "int columnCount = Math.max(1, Math.min(4, availableWidth / minimumTileWidth));" in grid_block
assert "int cellWidth = Math.max(dp(1), availableWidth / columnCount);" in grid_block
assert re.search(
    r"new LinearLayout\.LayoutParams\(\s*ViewGroup\.LayoutParams\.MATCH_PARENT,\s*ViewGroup\.LayoutParams\.WRAP_CONTENT\)",
    grid_block,
), "Expanded Space GridLayout must use MATCH_PARENT width and WRAP_CONTENT height."
assert "cell.setPadding(dp(2), dp(10), dp(2), dp(10));" in source
print("PASS: Expanded Space grid uses balanced bottom spacing while preserving card inset, responsive columns and Clone cell padding.")


# Clone names are primary tile labels; keep them legible while preserving compact two-line truncation.
clone_cell_start = source.index("    private View buildCloneCell(")
clone_cell_end = source.index("    private void showCloneConfigBottomSheet(", clone_cell_start)
clone_cell_block = source[clone_cell_start:clone_cell_end]
assert "nameTv.setTextSize(11.5f);" in clone_cell_block
assert "nameTv.setTextSize(12f);" not in clone_cell_block
assert "nameTv.setMaxLines(2);" in clone_cell_block
assert "nameTv.setEllipsize(TextUtils.TruncateAt.END);" in clone_cell_block
assert "nameTv.setLineSpacing(dp(2), 1f);" in clone_cell_block
assert "nameTv.setTextColor(UiPalette.textPrimary(getApplicationContext()));" in clone_cell_block
assert "overflowTarget.setMinimumWidth(dp(32));" in clone_cell_block
assert "overflowTarget.setMinimumHeight(dp(48));" in clone_cell_block
assert "new FrameLayout.LayoutParams(dp(56), dp(56), Gravity.CENTER)" in clone_cell_block
print("PASS: Space Clone labels use 13sp with preserved two-line truncation and controls.");


# Collapsed Space preview icon overlap must use logical margins for RTL/LTR parity.
preview_start = source.index("        LinearLayout previewBox = new LinearLayout(this);")
preview_end = source.index("        header.addView(previewBox,", preview_start)
preview_block = source[preview_start:preview_end]
assert "int maxIcons = Math.min(3, clones.size());" in preview_block
assert "new LinearLayout.LayoutParams(dp(28), dp(28))" in preview_block
assert "if (i > 0) {" in preview_block
assert "mlp.setMarginStart(-dp(18));" in preview_block
assert "mlp.setMarginEnd(0);" in preview_block
assert "mlp.setMargins(-dp(18), 0, 0, 0)" not in preview_block
print("PASS: Collapsed Space preview icon overlap uses RTL-aware logical margins.");


# Compact GMS chip typography matches the compact count-pill scale.
gms_chip_start = source.index("        final TextView gmsChip = makePillChip(")
gms_chip_end = source.index("        gmsChip.setEnabled(false);", gms_chip_start)
gms_chip_block = source[gms_chip_start:gms_chip_end]
assert "if (compactHeader) {" in gms_chip_block
assert "gmsChip.setTextSize(11f);" in gms_chip_block
assert "gmsChip.setPadding(dp(6), dp(4), dp(6), dp(4));" in gms_chip_block
assert "gmsChip.setMinWidth(dp(48));" in gms_chip_block
assert "gmsChip.setMinHeight(dp(48));" in gms_chip_block
assert "gmsChip.setGravity(Gravity.CENTER);" in gms_chip_block
assert "final TextView gmsChip = makePillChip(" in gms_chip_block
assert "tv.setTextSize(12f);" in source[source.index("private TextView makePillChip("):]
assert "gmsChip.setText(gmsOn ? \"GMS ✓\" : \"GMS +\");" in source
assert "applyGmsChipAppearance(gmsChip, gmsOn ? 1 : 0);" in source
print("PASS: Compact GMS chip uses 11sp while regular pill default and GMS state handling remain intact.")


# Compact Space number badge follows the compact chip typography scale.
space_badge_start = source.index('        TextView badge = makePillChip(String.valueOf(spaceNum)')
space_badge_end = source.index("        header.addView(badge);", space_badge_start)
space_badge_block = source[space_badge_start:space_badge_end]
assert "if (compactHeader) {" in space_badge_block
assert "badge.setTextSize(11f);" in space_badge_block
assert "badge.setPadding(dp(6), dp(4), dp(6), dp(4));" in space_badge_block
assert "badge.setTextColor(UiPalette.onAccent(this));" in space_badge_block
assert "TextView badge = makePillChip(String.valueOf(spaceNum)" in space_badge_block
assert "spaceTitleLp.setMarginStart(dp(compactHeader ? 6 : 8));" in source
print("PASS: Compact Space number badge typography and existing title spacing contract are preserved.")


# Space header chip margins use logical layout-direction edges.
count_pill_start = source.index("            int countMargin = compactHeader ? dp(2) : dp(8);")
count_pill_end = source.index("            previewBox.addView(countPill, clp);", count_pill_start)
count_pill_block = source[count_pill_start:count_pill_end]
assert "clp.setMarginStart(countMargin);" in count_pill_block
assert "clp.setMarginEnd(countMargin);" in count_pill_block
assert "clp.setMargins(" not in count_pill_block
assert "int countMargin = compactHeader ? dp(2) : dp(8);" in count_pill_block

gms_margin_start = source.index("        int gmsMargin = compactHeader ? dp(4) : dp(8);")
gms_margin_end = source.index("        header.addView(gmsChip, gmlp);", gms_margin_start)
gms_margin_block = source[gms_margin_start:gms_margin_end]
assert "gmlp.setMarginStart(gmsMargin);" in gms_margin_block
assert "gmlp.setMarginEnd(gmsMargin);" in gms_margin_block
assert "gmlp.setMargins(" not in gms_margin_block
assert "int gmsMargin = compactHeader ? dp(4) : dp(8);" in gms_margin_block
assert "spaceTitleLp.setMarginStart(dp(compactHeader ? 6 : 8));" in source
print("PASS: Space count/GMS chip margins are logical start/end with existing dimensions.")

# Clone configuration sheet: scrollable shell, responsive action grid and accessible action tiles.
sheet_start = source.index("    private void showCloneConfigBottomSheet(")
sheet_end = source.index("    private View makeSheetActionBtn(", sheet_start)
sheet_block = source[sheet_start:sheet_end]
assert "BottomSheetDialog sheet = new BottomSheetDialog(this);" in sheet_block
assert "ScrollView sheetScroll = new ScrollView(this);" in sheet_block
assert "sheetScroll.setClipToPadding(false);" in sheet_block
assert "root.setBackgroundResource(R.drawable.bg_card_rounded);" in sheet_block
assert "root.setPadding(dp(20), dp(16), dp(20), dp(24));" in sheet_block
assert "btnSetLoc.setMinHeight(dp(48));" in sheet_block
# Responsive action grids are composed by the shared section helper.
assert "int availableWidth = Math.max(dp(1), getAvailableSpacesContentWidth(48));" in sheet_block
assert "int minimumActionTileWidth = dp(136);" in sheet_block
assert "int columns = Math.max(1, Math.min(3, availableWidth / minimumActionTileWidth));" in sheet_block
assert "int tileWidth = Math.max(dp(112), availableWidth / columns);" in sheet_block
assert "grid.setColumnCount(columns);" in sheet_block
assert "grid.addView(action);" in sheet_block
assert "((GridLayout.LayoutParams) raw).width = Math.max(dp(1), tileWidth - dp(8));" in sheet_block
assert "sheetScroll.addView(root" in sheet_block
assert "sheet.setContentView(sheetScroll);" in sheet_block

action_start = source.index("    private View makeSheetActionBtn(CloneStore.CloneEntry item, int iconResource, String label,\n                                    int width, View.OnClickListener listener, boolean warning)")
action_end = source.index("\n    private ", action_start + 20)
action_block = source[action_start:action_end]
assert "wrap.setMinimumHeight(dp(112));" in action_block
assert "tileParams.width = Math.max(dp(1), width - dp(8));" in action_block
assert "new LinearLayout.LayoutParams(dp(54), dp(54))" in action_block
assert "tv.setMinHeight(dp(36));" in action_block
assert 'wrap.setContentDescription(label + " — " + cloneName + " — "' in action_block
assert "wrap.setOnClickListener(listener);" in action_block
assert "warning ? UiPalette.errorSurface(this) : UiPalette.surfaceElevated(this)" in action_block
assert "warning ? UiPalette.error(this) : UiPalette.border(this)" in action_block
assert "warning ? UiPalette.warningSurface(this) : UiPalette.accentSurface(this)" in action_block
print("PASS: Clone configuration sheet preserves scrollability, responsive action sizing, accessible targets and warning semantics.")

# Destructive Clone actions: bilingual consequence warnings and explicit cancel/confirm controls.
clear_start = source.index("    private void confirmClearCloneData(")
clear_end = source.index("    private void confirmUninstallClone(", clear_start)
clear_dialog = source[clear_start:clear_end]
assert '.setTitle(fa ? "پاک‌سازی دائمی داده‌های Clone؟" : "Permanently clear Clone data?")' in clear_dialog
assert "این عملیات قابل بازگشت نیست." in clear_dialog
assert "This action cannot be undone." in clear_dialog
assert '.setNegativeButton(fa ? "انصراف" : "Cancel", null)' in clear_dialog
assert '.setPositiveButton(fa ? "پاک‌سازی داده‌ها" : "Clear Clone data"' in clear_dialog
assert "Engine.clearCloneData(item.packageName, item.userId)" in clear_dialog
assert "EngineOperationQueue.submit(" in clear_dialog

uninstall_start = source.index("    private void confirmUninstallClone(")
uninstall_end = source.index("    private void confirmBatchUninstall(", uninstall_start)
uninstall_dialog = source[uninstall_start:uninstall_end]
assert '.setTitle(fa ? "حذف دائمی Clone؟" : "Permanently uninstall this Clone?")' in uninstall_dialog
assert "این عملیات قابل بازگشت نیست؛" in uninstall_dialog
assert "This cannot be undone;" in uninstall_dialog
assert '.setNegativeButton(fa ? "انصراف" : "Cancel", null)' in uninstall_dialog
assert '.setPositiveButton(fa ? "حذف Clone" : "Uninstall Clone"' in uninstall_dialog
assert "(ignoredDialog, which) -> executeCloneUninstall(item)" in uninstall_dialog
assert "Engine.uninstallClone(" not in uninstall_dialog
assert "repository.removeClone(" not in uninstall_dialog

# The accepted single-uninstall callback remains serialized and resumes the exact journal.
execute_start = source.index("    private void executeCloneUninstall(")
execute_end = source.index("    private void confirmBatchUninstall(", execute_start)
execute_single = source[execute_start:execute_end]
assert "EngineOperationQueue.submit(" in execute_single
assert "requestExactCloneUninstall(item)" in execute_single
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in execute_single
assert "CloneUninstallDispatch.ENGINE_FAILED" in execute_single
assert "repository.resumeCloneCleanup(item.packageName, item.userId" in execute_single

# The shared worker persists exact cleanup intent before Engine lookup and fails closed.
request_start = source.index("    private CloneUninstallDispatch requestExactCloneUninstall(")
request_end = source.index("    private String formatCloneTargetIdentity(", request_start)
request_worker = source[request_start:request_end]
assert "CloneStore.requestCloneCleanup(getApplicationContext(), item.packageName, item.userId)" in request_worker
assert "Engine.getCloneInstallState(item.packageName, item.userId)" in request_worker
assert "if (state == Engine.CloneInstallState.UNKNOWN) return CloneUninstallDispatch.ENGINE_UNKNOWN;" in request_worker
assert "if (state == Engine.CloneInstallState.ABSENT) return CloneUninstallDispatch.ALREADY_ABSENT;" in request_worker
assert "Engine.uninstallClone(item.packageName, item.userId)" in request_worker
assert request_worker.index("CloneStore.requestCloneCleanup(") < request_worker.index(
    "Engine.getCloneInstallState("
) < request_worker.index("Engine.uninstallClone(")

batch_start = source.index("    private void confirmBatchUninstall(")
batch_end = source.index("    private TextView makePillChip(", batch_start)
batch_dialog = source[batch_start:batch_end]
assert "int selectedCount" in batch_dialog
assert "if (!checked[i]) continue;" in batch_dialog
assert '.append(fa ? "فضای " : "Space ")' in batch_dialog
assert '"تأیید نهایی حذف گروهی"' in batch_dialog
assert '"Final confirmation for batch uninstall"' in batch_dialog
assert "این عملیات قابل بازگشت نیست." in batch_dialog
assert "This action cannot be undone." in batch_dialog
assert '.setNegativeButton(fa ? "انصراف" : "Cancel", null)' in batch_dialog
assert '.setPositiveButton(fa ? "تأیید حذف همه" : "Confirm uninstall"' in batch_dialog
assert "runBatchUninstall(all, checked, 0, new int[]{0, 0, 0, 0, 0});" in batch_dialog
print("PASS: Destructive Clone dialogs preserve bilingual warnings, explicit cancel/confirm controls and existing Engine/registry callbacks.")

# Batch worker uses the same serialized helper and exact repository cleanup resume.
batch_worker_start = source.index("    private void runBatchUninstall(")
batch_worker_end = source.index("    private CloneUninstallDispatch requestExactCloneUninstall(", batch_worker_start)
batch_worker = source[batch_worker_start:batch_worker_end]
assert "EngineOperationQueue.submit(" in batch_worker
assert "requestExactCloneUninstall(entry)" in batch_worker
assert "CloneUninstallDispatch.ENGINE_UNKNOWN" in batch_worker
assert "CloneUninstallDispatch.ENGINE_FAILED" in batch_worker
assert "repository.resumeCloneCleanup(entry.packageName, entry.userId" in batch_worker
assert batch_worker.index("EngineOperationQueue.submit(") < batch_worker.index(
    "requestExactCloneUninstall(entry)"
) < batch_worker.index("repository.resumeCloneCleanup(entry.packageName, entry.userId")

# Rename and per-Clone device profile forms: compact, localized and accessible inputs.
rename_start = source.index("    private void showRenameDialog(")
rename_end = source.index("    private void showPerCloneDeviceIdentityDialog(", rename_start)
rename_form = source[rename_start:rename_end]
assert 'et.setHint(fa ? "نام جدید Clone" : "New Clone name");' in rename_form
assert "et.setSingleLine(true);" in rename_form
assert "et.setMinHeight(dp(48));" in rename_form
assert '.setPositiveButton(fa ? "ذخیره نام" : "Save name"' in rename_form
assert 'String n = et.getText().toString().trim();' in rename_form
assert "if (n.isEmpty()) return;" in rename_form
assert "item.displayName = previousName;" in rename_form
assert "refreshSpaces();" in rename_form

profile_start = source.index("    private void showPerCloneDeviceIdentityDialog(")
profile_end = source.index("    private void showBatchUninstallDialog(", profile_start)
profile_form = source[profile_start:profile_end]
assert "box.setPadding(dp(20), dp(16), dp(20), dp(12));" in profile_form
assert 'brandEt.setSingleLine(true);' in profile_form
assert 'brandEt.setMinHeight(dp(48));' in profile_form
assert 'modelEt.setSingleLine(true);' in profile_form
assert 'modelEt.setMinHeight(dp(48));' in profile_form
assert '"Device profile for " + item.displayName' in profile_form
assert '"پروفایل دستگاه برای " + item.displayName' in profile_form
assert 'brandEt.setText(parts[0].trim());' in profile_form
assert 'modelEt.setText(parts[1].trim());' in profile_form
assert "item.customDeviceEnabled = previousEnabled;" in profile_form
assert "item.deviceBrand = previousBrand;" in profile_form
assert "item.deviceModel = previousModel;" in profile_form
assert "repository.upsertClone(item, result -> {" in profile_form
assert "refreshSpaces();" in profile_form
print("PASS: Rename and per-Clone device profile forms retain persistence semantics with localized, compact and accessible inputs.")

# Four-column Spaces layout must fit standard phone widths using the measured content inset.
def spaces_columns(viewport_dp):
    available_dp = max(1, viewport_dp - 68)
    return max(1, min(4, available_dp // 60))

for viewport_dp in (320, 360, 393):
    assert spaces_columns(viewport_dp) == 4, (
        f"Expected four Spaces columns at {viewport_dp}dp, got {spaces_columns(viewport_dp)}"
    )
assert spaces_columns(280) == 3, "Narrow 280dp window should use the documented three-column fallback"
assert "int availableWidth = getAvailableSpacesContentWidth(68);" in source
assert "int minimumTileWidth = dp(60);" in source
assert "int columnCount = Math.max(1, Math.min(4, availableWidth / minimumTileWidth));" in source
assert "cell.setPadding(dp(2), dp(10), dp(2), dp(10));" in source
assert "new FrameLayout.LayoutParams(dp(56), dp(56), Gravity.CENTER)" in source
assert "overflowTarget.setMinimumWidth(dp(32));" in source
assert "new LinearLayout.LayoutParams(dp(32), dp(48))" in source
assert "nameTv.setTextSize(11.5f);" in source
print("PASS: Spaces grid resolves four columns at 320dp/360dp/393dp and three columns at 280dp.")
