# Spec 003 · Terrain, airspace and landable fields

- **Backlog item**: B-004
- **Status**: Draft (2026-11-29) → Confirmed by PO (2026-11-29) → Built (2026-11-29) → AC9-AC11 (streckenflug.at ratings) confirmed by PO (2026-11-30) → Shipped
- **Size**: M

## Summary (plain language)
One command, `comp-prep geo`, loads the three things every safety number will stand on:
the **terrain** height (Copernicus satellite elevation model, 30 m grid), the **airspace** from the
organisers' file, and the **turnpoints and landable fields** from the organisers' waypoint file. It
puts them into a local database, prints a short summary, and writes a list of **suspicious fields**
(impossible position, duplicate, stated height that does not match the terrain, warning words such
as "VERY SHORT"). Every landable field starts as **not checked**. The PO marks fields as checked in
a list file kept in the repository; the tool never uses a field that is not checked for a safety
height. There is no map yet (that comes with B-015); this is the foundation for the safety-height
cards (B-006) and the cockpit files (B-007).

## What the organisers' files contain (checked 2026-11-29)
- Waypoint file `Rieti26_TP.cup` (identical to `Rieti_25_TP_landables.cup`): 335 points —
  267 turnpoints, 35 grass airfields, 3 paved airfields, 27 outlanding fields, 2 gliding sites.
  Spread from 39.9° to 44.3° N and 10.6° to 16.1° E (Tuscany to Puglia), plus one point at 1.35° E.
- Known problems the checks must catch: "P AliTuscia" at 1.35° E (should be ~12.1° E, next to the
  airfield "ALITUSCIA"); "LAVELLO" and "173Lavello" at the same position; descriptions with
  "VERY SHORT", "LAST RESORT", "generic area", "OBSTACLES", "NARROW".
- Airspace file `Rieti26-AS_v3.txt` (OpenAir format, 14 zones: Perugia CTR, race-area sectors
  Bravo–Lima, prohibited zones, Terni, Foligno TSA). It differs from the 2025 file.

## User stories
- As the pilot, I want terrain, airspace and landable fields in one local database, so that later
  safety heights and cockpit files are computed from one consistent source.
- As the pilot, I want a list of suspicious fields, so that I know which organiser entries to
  check by hand before I rely on them.
- As the pilot, I want to mark which fields I have checked myself, so that only those fields are
  ever used for safety heights.

## Acceptance criteria
1. **AC1 – Terrain**
   Given the competition area (see open question 1)
   When I run `comp-prep geo`
   Then the Copernicus DEM GLO-30 tiles for that area are downloaded once into `data/terrain/`
   (only from the official Copernicus download location, over HTTPS) and later runs reuse them
   without network access. A tile that fails to download or cannot be read is reported by name;
   that area is marked "no terrain" and no height is guessed there. Sea tiles that do not exist are
   noted, not errors. The tool can then answer "terrain height at this position" (metres above
   sea level), or "unknown" outside the loaded area.
2. **AC2 – Airspace**
   Given the organisers' airspace file
   When it is loaded
   Then each zone is stored with its name, class/type, floor and ceiling (value, unit and
   reference: SFC, m/ft AMSL, AGL or FL, exactly as written) and its outline, with arcs and circles
   turned into points. A zone that cannot be read is listed with the reason and line number, never
   silently dropped. The file name and its checksum are stored, so it is always clear which version
   the numbers came from.
3. **AC3 – Turnpoints and landable fields**
   Given the organisers' waypoint file (.cup)
   When it is loaded
   Then every point is stored with name, code, position, stated elevation, type (turnpoint,
   airfield (grass or paved), outlanding field, gliding site), runway direction and length where given, and
   the description. Landable fields are the types airfield (grass), airfield (paved), outlanding
   field and gliding site. A line that cannot be read is listed with its line number and reason.
4. **AC4 – Plausibility checks**
   Each point is checked and every finding gets a reason in plain words:
   - **impossible position**: more than 500 km from Rieti airfield (PO, 2026-11-30; first agreed
     250 km, see "Changes after the real data"), or a landable field where the terrain model says
     sea;
   - **duplicate**: two points of the same kind within 200 m of each other or with the same name
     (both are listed; a turnpoint on top of an airfield is normal and not a finding);
   - **elevation mismatch**: stated elevation differs from the terrain height by more than 50 m
     (the terrain model includes trees and buildings, so small differences are expected);
   - **warning words** in the description: "VERY SHORT", "SHORT", "LAST RESORT", "generic",
     "OBSTACLES", "NARROW" (case-insensitive);
   - **missing data** for a landable field: no runway length or no runway direction.
   The checks never change the organisers' data; they only add findings.
5. **AC5 – Checked list in the repository**
   Given the list file `landables/checked.csv` in the repository (opens in Numbers or Excel)
   When `comp-prep geo` runs
   Then every landable field from the organisers' file appears in it with the columns
   name, code, type, latitude, longitude, stated elevation, runway direction and length, `phone`
   (taken from the organisers' description), `checked` (yes / no / re-check), `checked_on`,
   `notes` and `status` (written by the tool). New fields are added as `checked = no`; the PO's existing entries (`checked`,
   `notes`, `checked_on`) are never overwritten. A field that the organisers have moved by more than
   100 m or whose stated elevation changed by more than 20 m since the PO checked it becomes
   **"re-check"** and counts as not checked. A field in the list that is no longer in the organisers'
   file is kept and marked "not in organisers' file". A malformed list (e.g. `checked = maybe`)
   stops the run with the line number; it is never guessed.
6. **AC6 – Only checked fields for safety**
   Given the database
   When any later feature asks for landable fields for a safety height
   Then it gets only fields marked `checked = yes` that have no impossible-position or duplicate
   finding and a known terrain height. Exception for duplicates (PO, 2026-11-30): if the PO checked
   exactly one entry of a duplicate pair and both entries describe the same place (within 200 m
   and 20 m of elevation, both elevations stated), that entry is used and its twin is not; if both
   are checked, they disagree, or name and code are identical (ignoring upper/lower case), neither
   is used. The used entry shows the finding "duplicate (resolved)" ([ADR-0009](../decisions/0009-checked-entry-of-a-duplicate-pair.md)). There is one function for this, and a guardrail test proves
   that no other code reads landable fields for safety purposes directly.
7. **AC7 – Summary and suspicious-field list**
   When the command finishes
   Then it prints a short summary (terrain tiles loaded / missing, airspace zones loaded / failed
   with the file version, points per type, landable fields checked / not checked / re-check, number
   of findings per kind) and writes `data/geo/suspicious-fields.html` and `.csv`, listing each
   field with a finding, its findings and the terrain height next to the stated elevation, worst
   first (impossible position, duplicate, no terrain height, elevation mismatch, warning words,
   duplicate (resolved), missing data); landable fields before turnpoints.
8. **AC8 – Safe re-runs, private**
   Re-running replaces the previous database contents (no duplicates) and gives the same result for
   the same inputs. The database and terrain tiles are written only under `data/` (never into git);
   the only file written into the repository is `landables/checked.csv`. The only network access is
   the terrain download, and only when a tile is missing; `--offline` forbids it.

### Added 2026-11-30: streckenflug.at ratings (PO, ADR-0010)
9. **AC9 – Read the catalogue**
   Given a streckenflug.at catalogue (`.cupx` or `.cup`) in `data/inbox/streckenflug-*/`
   (the newest folder; or chosen with `--ratings`)
   When `comp-prep geo` runs
   Then every field is read with its category (Kat A / B / C from the name), the year of the
   rating, position, stated elevation, runway and description. A field whose name has no
   category is listed as a problem with its line number, never guessed. Without a catalogue the
   run works as before and says so. The file stays under `data/` (its terms: private use only).
10. **AC10 – Match with the organisers' fields**
    An organisers' landable field takes the rating of the nearest catalogue field within 300 m,
    one to one (closest pairs first): a catalogue rating goes to one organisers' field only, and
    another organisers' field within 300 m of it gets "possible match" and no rating (review
    round 1, 2026-11-30). A catalogue entry within 300 m of an organisers' field that it did not
    get is not added as a field of its own (it is the same field); the organisers' field notes it.
    Catalogue-only fields cannot be vetoed with `unusable` yet (B-034).
    A catalogue field no organisers' field takes is added as a landable field of its own (source
    "streckenflug.at"); if an organisers' landable field is 300 m to 1 km away, it gets the
    finding **"possible match"**. Ratings older than 2015 get the finding **"old rating"**. A
    rating whose stated elevation differs from the terrain at the field's position by more than
    50 m (or has none) gets **"rating not confirmed"**. Catalogue fields go through the same
    plausibility checks (AC4) and appear in the suspicious-field list and summary with their
    source.
11. **AC11 – Rated fields for safety**
    `landables_for_safety` also returns fields that are not checked by the PO but have a rating
    without "rating not confirmed", provided they have no blocking finding and a known terrain
    height, and the PO has not set `checked = unusable` (a new value in the checked list; "no"
    keeps meaning "not checked yet"). Each returned field says its basis ("checked by you" or
    "rated by streckenflug.at YEAR, not checked by you"), its colour (Kat A green, Kat B yellow,
    Kat C red = emergency only), the catalogue's description for Kat B and C, and its field
    height = terrain at its position. The summary prints how many fields are usable and on
    which basis.

## Out of scope
- The map (B-015), the landable-field workbook with satellite view, slope, crops and access (B-022).
- Cross-check against a public airspace database (later, per the PO).
- Glide reach, safety heights and arrival heights (B-006); cockpit files (B-007).
- Using the terrain for flight logs (height above ground in flights) — later, with B-006/B-009.
- Correcting the organisers' data: the tool reports, the PO decides (via notes in the checked list).

## Guardrail impact
| Concern | Impact | How it's handled |
|---|---|---|
| Security | low | One fixed HTTPS download host; downloaded tiles checked to be valid elevation rasters with the expected bounds; organisers' files size-limited and parsed defensively |
| Privacy & data | low | No pilot data. The checked list holds field data, the PO's notes and the field operators' phone numbers from the organisers' published file (PO asked for them, 2026-11-29); private repository (ADR-0007) |
| Cost | none | €0. Terrain data is free; ~1 GB disk on the Mac for option A, ~0.3 GB for option B |
| Reliability | **yes – worst outcome** | Fields not checked by the PO are never used for safety (AC6, guardrail test); organisers' changes reset "checked" (AC5); no guessed heights (AC1); every finding listed (AC4) |
| Performance & scale | low | One-off download (minutes); later runs in seconds |
| Legal & compliance | low | Copernicus DEM licence allows free use with attribution; attribution added to the README and later to every map/export |
| UX & scope | low | Command line + one list page + one CSV the PO edits |
| Irreversibility | low | Everything except the checked list is rebuilt on each run; the checked list is in git, so every change is visible and reversible |

## Decisions
- PO, 2026-11-29 (backlog answers): Copernicus GLO-30 terrain kept only in `data/`; organisers'
  airspace as reference; landables from the organisers' .cup, all start "not checked", PO marks them
  in a list file in the repository; checks as in AC4; done = one command, summary, suspicious list.
- PO, 2026-11-29 (spec confirmation): 1 terrain area A (all landable fields + 20 km); 2 only the
  newest airspace file; 3 checked list with automatic "re-check"; 4 thresholds as proposed; add
  the phone number to the checked list.
- PO, 2026-11-30: duplicates may be used through the one checked entry (ADR-0009); distance
  limit 500 km.
- PO, 2026-11-30 (ADR-0010): the streckenflug.at catalogue rating stands in for the PO's check
  until the manual pass before the competition; Kat A/B/C = green/yellow/red; ratings before
  2015 used with a warning; 300 m automatic match, 300 m-1 km "possible match"; the field height
  of a usable field is the terrain model at its position.
- [ADR-0008](../decisions/0008-terrain-source-and-checked-landables.md): terrain source, reader
  library (`tifffile` + `imagecodecs`, not `rasterio`), and the guardrail test for AC6.

## Changes after the real data (confirmed by the PO 2026-11-30)
- **500 km instead of 250 km** for "impossible position": the organisers' area reaches 393 km from Rieti
  (turnpoints in Basilicata; airfields GRUMENA at 351 km and LAVELLO at 288 km). With 250 km those
  real points are "impossible" and so never used for safety, which is the safe side but wrong.
  "P AliTuscia" (945 km) is still caught. The limit mainly catches typos and keeps the terrain
  download to the competition region.
- **Results of the first run (Rieti26_TP.cup)**: 31 terrain tiles (~1.3 GB), 4 open-sea tiles;
  14 airspace zones, none rejected; 2 zones give a ceiling without AMSL/AGL (AREZZO AD 4000m,
  TSA113 Foligno 2700m), kept as written and noted. Landable fields: terrain and stated elevation
  agree to a median of 6 m; 6 fields are off by more than 50 m (PEALA stated 390 m, terrain 117 m;
  ACCUMULI +148 m; TURANO −142 m; SCHGIN +121 m; MASION +111 m; CITADU +70 m). Duplicates:
  RIETI / 000RietiFin, LAVELLO / 173Lavello, VALLESANTA / 155Vallesanta. 65 of 67 fields have no
  runway direction (the file has 0) and many no runway length.

## Open questions (for the PO)
1. ~~Distance limit~~ — decided by the PO on 2026-11-30: 500 km.
2. ~~Duplicates~~ — decided by the PO on 2026-11-30: yes, the one checked entry of a pair that
   agrees is used (built; see AC6).

## Test mapping (filled in after build)
All tests in `tests/unit/test_geo.py` unless named otherwise; synthetic data only.

| AC | Test(s) | Status |
|---|---|---|
| AC1 | `test_terrain_tiles_are_downloaded_once_and_reused_offline`, `test_terrain_height_is_interpolated_between_grid_points` (oracle), `test_tile_not_in_the_copernicus_list_is_open_sea`, `test_failed_download_gives_unknown_height_never_a_guess`, `test_height_outside_the_loaded_area_is_unknown`, `test_tile_for_the_wrong_square_is_rejected_and_not_kept`, `test_tile_with_impossible_heights_is_rejected`, `test_offline_run_without_tiles_reports_them_as_missing`, `test_downloads_only_from_the_copernicus_host`, `test_damaged_tile_is_reported_as_failed_and_not_kept`, `test_damaged_tile_list_makes_tiles_failed_never_sea`, `test_tile_list_that_cannot_be_downloaded_says_why`, `test_redirect_away_from_the_copernicus_host_is_refused`, `test_broken_off_download_is_a_failed_download_not_a_crash` | ✅ |
| AC2 | `test_airspace_zones_keep_class_name_heights_and_outline`, `test_airspace_heights_are_parsed_as_written`, `test_unreadable_zone_is_listed_with_its_line_and_others_kept`, `test_airspace_zone_without_ceiling_or_centre_is_reported`, `test_file_without_any_zone_is_an_error`, `test_arc_by_angles_runs_the_chosen_way_round`; file checksum: `test_command_loads_everything_and_prints_a_summary` | ✅ |
| AC3 | `test_waypoint_file_gives_positions_types_and_runways`, `test_feet_and_southern_western_coordinates`, `test_unreadable_waypoint_line_is_reported_with_line_number`, `test_unclosed_quote_is_reported_instead_of_swallowing_the_next_line`, `test_reported_line_numbers_are_file_lines`, `test_line_with_more_columns_than_the_header_is_refused`, `test_waypoint_file_without_required_columns_is_an_error`, `test_coordinate_with_wrong_degree_digits_is_refused`, `test_related_tasks_section_is_not_read_as_waypoints` | ✅ |
| AC4 | `test_position_far_from_rieti_is_impossible`, `test_position_beyond_500_km_is_impossible_but_300_km_is_not`, `test_landable_field_at_sea_is_impossible`, `test_points_close_together_or_with_the_same_name_are_duplicates`, `test_turnpoint_on_top_of_an_airfield_is_not_a_duplicate`, `test_stated_elevation_far_from_terrain_is_flagged`, `test_landable_field_without_terrain_height_is_flagged`, `test_warning_words_are_found_once_each`, `test_warning_words_and_missing_runway_data_are_findings` | ✅ |
| AC5 | `test_new_fields_start_not_checked_and_turnpoints_are_left_out`, `test_po_entries_are_never_overwritten`, `test_checked_field_moved_by_the_organisers_must_be_checked_again`, `test_checked_field_with_changed_elevation_must_be_checked_again`, `test_small_organiser_changes_keep_the_checked_position`, `test_field_removed_by_the_organisers_is_kept_and_marked`, `test_malformed_checked_list_stops_with_the_line_number`, `test_same_field_twice_in_the_checked_list_is_an_error`, `test_checked_list_without_required_columns_is_an_error`, `test_checked_list_saved_by_excel_with_semicolons_is_read`, `test_checked_list_is_written_only_when_it_changes`, `test_malformed_checked_list_stops_before_anything_is_written`, `test_checked_list_errors_name_the_file_line_after_a_multiline_note`, `test_empty_checked_list_file_stops_the_run`, `test_checked_list_with_old_mac_line_endings_is_read`, `test_run_says_which_checked_list_it_read_and_warns_about_lost_checks` | ✅ |
| AC6 | `test_only_checked_fields_without_blocking_findings_are_used_for_safety`, `test_the_one_checked_entry_of_a_duplicate_pair_is_used_and_its_twin_is_not`, `test_duplicate_pair_with_both_entries_checked_is_not_used`, `test_duplicate_pair_that_disagrees_on_elevation_is_not_used`, `test_same_name_far_apart_is_not_the_same_place`, `test_same_name_and_code_twice_is_never_used`, `test_checked_fields_at_sea_far_away_or_without_terrain_are_never_used`, `test_field_to_be_checked_again_is_never_used`, `test_blocking_findings_are_exactly_the_agreed_three`, `test_safety_function_refuses_an_outdated_database`; guardrail `tests/guardrails/test_landables_only_via_safety_function.py` | ✅ |
| AC7 | `test_command_loads_everything_and_prints_a_summary`, `test_suspicious_field_list_puts_landable_fields_and_worst_findings_first`, `test_failed_terrain_tile_makes_the_run_report_a_problem` | ✅ |
| AC8 | `test_rerun_gives_the_same_result_and_works_offline`, `test_geo_command_refuses_to_write_outside_data`, `test_newest_competition_files_are_chosen_and_ambiguity_is_refused`; guardrail `test_no_flight_data_in_git.py` (database and tiles stay out of git) | ✅ |
| AC9 | `tests/unit/test_geo_ratings.py`: `test_catalogue_name_gives_category_year_and_clean_name`, `test_catalogue_name_without_category_or_landable_type_is_reported_with_its_line`, `test_cupx_is_read_through_its_points_file`, `test_cupx_without_points_file_or_not_a_zip_is_an_error`, `test_run_without_a_catalogue_works_as_before_and_says_so`, `test_newest_catalogue_folder_is_used_and_two_catalogues_are_refused`, `test_catalogue_folder_without_a_catalogue_file_is_an_error`, `test_unreadable_catalogue_line_makes_the_run_report_a_problem`, `test_catalogue_fields_are_not_written_into_the_checked_list` | ✅ |
| AC10 | `test_organisers_field_takes_the_nearest_rating_within_300_m`, `test_one_rating_goes_to_one_organisers_field_only`, `test_unreadable_catalogue_line_is_reported_with_its_line_number`, `test_damaged_or_encrypted_cupx_gives_a_clear_error`, `test_failure_to_count_usable_fields_is_unknown_not_zero`, `test_second_catalogue_entry_near_a_rated_field_is_not_added_again`, `test_match_limit_is_300_m`, `test_possible_match_limit_is_1_km`, `test_rating_from_2014_is_old`, `test_catalogue_field_never_inherits_the_po_check_of_a_same_named_field`, `test_catalogue_field_beyond_300_m_is_added_and_within_1_km_flagged`, `test_same_name_in_both_sources_is_not_a_duplicate_but_twice_in_the_catalogue_is`, `test_rating_whose_height_disagrees_with_terrain_is_not_used`, `test_rating_within_50_m_of_terrain_is_confirmed`, `test_old_rating_is_used_with_a_warning_and_its_year`, `test_rating_from_2015_is_not_old`, `test_suspicious_list_shows_rating_and_source_and_the_terms` | ✅ |
| AC11 | `test_rated_field_confirmed_by_terrain_is_used_with_terrain_height_and_basis`, `test_kat_b_is_yellow_with_its_caution_and_kat_c_is_red_emergency_only`, `test_po_unusable_vetoes_a_rated_field`, `test_po_check_comes_first_even_when_the_rating_is_not_confirmed`, `test_rating_does_not_release_a_duplicate_pair`; guardrail `test_landables_only_via_safety_function.py` (unchanged) | ✅ |
