# Spec 004 · Safety-height cards for key crossings

- **Backlog item**: B-006
- **Status**: Draft (2026-11-30) → Confirmed by PO (2026-11-30; terrain clearance 150 m and headwind default confirmed the same day) → Built and reviewed (2026-11-30)
- **Size**: L

## Summary (plain language)
A new command, `comp-prep cards`, makes one card for each key crossing around Rieti
(Terminillo, Gran Sasso, Sibillini / Norcia, Velino–Sirente, Val Roveto, the passes toward
Foligno). Each card answers three questions for the pilot:
- **Minimum safe height**: below this you cannot reach a usable field with margin: climb first.
  Computed from the terrain, a pessimistic LS3 polar, a headwind, a 300 m arrival height and a
  30 m GPS margin. Never taken from other pilots' flights.
- **Typical fast height**: how high the fast 15 m pilots actually crossed (from past
  competitions, with the number of flights behind it).
- **Top of the useful band**: above this, the fast pilots stopped climbing and went.
Each card lists its assumptions, the fields it relies on (with "checked by you" or "rated by
streckenflug.at, not checked by you"), and warnings (e.g. "15 m pilots crossed lower than the
safe height"). All heights are **GPS height above sea level, as on your LX9070** (ADR-0011).
The result is one printable page with all cards plus a CSV file.

## User stories
- As the pilot, I want a minimum safe height for each key crossing, so that I know when I must
  climb before I go.
- As the pilot, I want to see how high the fast pilots crossed and where they stopped climbing,
  so that I don't climb higher than needed.
- As the pilot, I want every number to say what it assumes and how many flights stand behind it,
  so that I can judge how much to trust it.

## Acceptance criteria
1. **AC1 – Crossings defined in one file**
   Given the file `sections/sections.csv` in the repository (name, start point, end point,
   corridor width, notes; editable in Numbers)
   When `comp-prep cards` runs
   Then one card is made per crossing. The first version holds the six crossings above, drawn by
   the agent from past tasks; the PO corrects them. A crossing with an unreadable or impossible
   point (> 500 km from Rieti) stops the run with the line number.
2. **AC2 – Minimum safe height (oracle-tested)**
   For points every 500 m along the crossing line, the height needed to glide to the best usable
   field is computed:
   - fields only from `landables_for_safety` (spec 003), field height = terrain at the field;
   - glide with the **standard LS3 polar, sink rate 20 % worse** than the book, flown at the
     speed for best glide in the headwind;
   - **headwind** = the 75th percentile over past days of each day's strongest reliable wind at
     any height (spec 002 day wind; each day counts once, so calm low-level winds cannot pull it
     down — review round 1), at least 15 km/h, always blowing against the glide. Without wind
     data the 15 km/h minimum is used and every card says so;
   - arrival **300 m above the field** + **30 m GPS margin**; the glide path must also stay at
     least **150 m above the terrain** all the way (Copernicus, checked every 25 m along the path,
     finer than the 30 m grid, taking the highest grid point around each check so no peak is missed);
   - no warm-air credit, no lift assumed.
   The card's minimum safe height is the highest of these values along the crossing (rounded up
   to the next 10 m), and the card names the point where it occurs and the field it relies on. A
   point from which no field can be reached even from 4000 m is reported as "no safe glide:
   do not cross here", never as a number. Hand-checked oracle tests cover a flat case, a ridge in
   the glide path and a headwind case.
3. **AC3 – Observed heights from past flights**
   From the 15 m flights (CIM/CCR 2025-2026, `comp-prep flights` data) the tool finds every flight
   that flew through the crossing's corridor in the crossing direction and records its GPS height
   (m MSL, ADR-0011) at entry and the top of its last climb started at or before entry (a pilot
   usually crosses the start line while still in the climb they then leave), and its crossing speed.
   - **Typical fast height** = median entry height of the fastest third (by crossing speed);
   - **Top of the useful band** = median top of the last climb before entry, fastest third;
   - each value states the number of flights and days; with fewer than 5 flights it says "weak"
     and is shown greyed; with none it says "no data".
   Flights marked "not reliable" or "altitude uncertain" (spec 002), and logs whose GPS datum is
   unknown, are left out and counted.
4. **AC4 – Warnings**
   A card warns when: 15 m pilots entered below the minimum safe height (how many, lowest height),
   the relied-on field is rated but not checked by you, rated Kat B (with its caution text), has
   an old rating, or is Kat C (emergency only: then the card also shows the minimum safe height
   without Kat C fields); the band comes within 300 m of an airspace limit given in pressure terms
   (ADR-0011, condition 3).
5. **AC5 – Output**
   `data/cards/cards.html` (printable, one card per half page, A4 and A5 kneeboard) and
   `data/cards/cards.csv`, listing per card: name, minimum safe height, typical fast, top of band,
   relied-on field(s), assumptions, sample sizes, warnings. Files stay under `data/` (not in git).
   Re-running with the same inputs gives the same result.
6. **AC6 – Assumptions are visible and in one place**
   The assumptions (polar and degradation, headwind, arrival height, GPS margin, terrain
   clearance) live in one settings file in the repository and are printed on every card. A
   changed setting changes every card.

## Out of scope
- The map (B-015); the cockpit export (B-007); forecast-based "today" cards (B-030).
- Ridge lift or "follow the ridge" final glides (B-027).
- The PO's own flights (B-014).

## Open questions (for the PO)
1. ~~LS3 polar source~~ — PO, 2026-11-30: use a public polar database. Taken from the XCSoar
   polar list ("LS-3": reference mass 383 kg; 93 km/h −0.64 m/s, 127 km/h −0.93 m/s,
   148.2 km/h −1.28 m/s; best glide ≈ 41 at ≈ 104 km/h; with sink 20 % worse ≈ 34.5; source
   recorded in the settings file). The PO can compare it with the LS3 polar in the LX9070.
2. ~~Terrain clearance en route~~ — PO, 2026-11-30: 150 m (the agent advised against 50 m:
   the 30 m grid smooths peaks, trees and cables are partly missing, GPS error, lee sink).
3. ~~Fastest third~~ — PO, 2026-11-30: yes.
4. ~~Headwind for a general card~~ — accepted with the spec (PO "yes", 2026-11-30): default below. You agreed "the day's headwind, at least 15 km/h", but these
   cards are not for one day (day cards come with B-030). Default: a wind that past days
   reached or exceeded one day in four (75th percentile), at least 15 km/h, always as a
   headwind. Alternative: a fixed 15 km/h, or 25 km/h.

## Guardrail impact
| Concern | Impact | How it's handled |
|---|---|---|
| Reliability | **yes – worst outcome** | Minimum safe heights only from computation with pessimistic assumptions and `landables_for_safety`; oracle tests; "no safe glide" instead of a number; observed heights never lower a safety height |
| Privacy & data | low | Uses flight logs locally; cards show no pilot names; output under `data/` |
| UX & scope | yes | New command and printable page; layout confirmed with the PO after a first version |
| Cost, security, compliance | none | Local, €0 |

## Data note
The flight logs are only on the PO's Mac (not in git). The agent can build and test with synthetic
data and compute the minimum safe heights here (terrain and fields are available); the observed
heights (AC3) are first computed when the PO runs the command on the Mac.

## Decisions
- PO, 2026-11-30: GPS height with three conditions (ADR-0011); defaults for crossings, arrival
  300 m, polar −20 %, headwind ≥ 15 km/h, GPS margin 30 m, no warm-air credit, 15 m data for the
  observed heights, one printable page + CSV.

## Decisions made during the build (2026-11-30)
- Terrain is checked every 25 m (finer than the 30 m grid) with the highest grid point around each
  check, so no peak is missed between checks (agent, safe side).
- The GPS margin (30 m) and the airspace warning distance (300 m) cannot be set lower in the
  assumptions file (ADR-0011); the sink factor cannot be better than the book.
- A4 "one card per half page": not built yet. The page prints one card after another (A5 page
  size when printed); the layout is confirmed with the PO after the first version (UX row of the
  guardrail table), backlog B-036.

## Changes after the PO's first look (2026-11-30)
- The real run on the Mac found no 15 m flight on any of the six draft lines. PO: correct the
  lines in Google Earth (option A): every run writes `data/cards/crossings.kml`;
  `comp-prep cards --lines-from FILE.kml` moves the crossings to the saved lines (matched by name;
  new names are added with a 3 km corridor; missing ones are kept and reported). The file is read
  with `defusedxml`.
- Diagnosis per crossing (PO: yes): 15 m logs read, flights that came into the corridor, flights
  that crossed it the other way; on the card and in the summary.
- "duplicate (resolved)" is no longer shown on the cards (PO: yes).
- PO: heights can change with direction (lee / wind) → B-037; the PO does not want cards on the
  kneeboard but a map with the numbers in it → B-038. Both need clarifying first.

## Test mapping (filled in after build)
Synthetic data only; oracle tests with hand-checked numbers for every safety calculation.

| AC | Test(s) | Status |
|---|---|---|
| AC1 | `test_cards_run.py`: `test_crossings_go_to_google_earth_and_come_back_moved`, `test_crossing_missing_from_the_file_is_kept_and_reported`, `test_bad_kml_is_refused_and_the_crossings_stay`, `test_lines_from_google_earth_update_the_crossings_file_before_the_cards`, `test_cards_run_writes_the_google_earth_file_and_the_diagnosis`; `tests/unit/test_cards.py`: `test_the_six_crossings_file_in_the_repository_is_valid`, `test_bad_crossing_line_stops_with_its_line_number`, `test_same_crossing_name_twice_is_refused`, `test_crossings_saved_by_excel_with_semicolons_are_read`, `test_crossings_file_not_in_utf8_is_a_clear_error`; `test_cards_run.py`: `test_bad_crossings_file_stops_with_the_line` | ✅ |
| AC2 | `test_cards.py`: polar oracles (`test_polar_best_glide_without_wind_matches_the_hand_calculation`, `test_worse_sink_lowers_the_glide_ratio_by_the_same_factor`, `test_headwind_glide_matches_the_hand_calculation`, `test_xcsoar_ls3_polar_gives_about_41_and_34_5_when_degraded`), `test_flat_terrain_needs_field_height_arrival_glide_and_gps_margin`, `test_ridge_in_the_glide_path_raises_the_height_by_terrain_clearance`, `test_no_peak_is_missed_between_two_samples`, `test_headwind_ratio_is_used_for_the_glide`, `test_path_with_unknown_terrain_is_never_used`, `test_unknown_terrain_on_a_path_is_marked_on_the_result`, `test_the_field_needing_the_least_height_is_chosen`, `test_out_of_reach_from_the_highest_start_is_no_safe_glide`, `test_ridge_pushing_the_need_above_the_highest_start_is_no_safe_glide`, `test_card_minimum_is_the_highest_point_rounded_up_to_10_m`, `test_rounding_never_goes_down`, `test_point_without_any_reachable_field_makes_the_card_say_no_safe_glide`, `test_headwind_is_the_75th_percentile_of_reliable_day_winds`, `test_weak_low_band_winds_do_not_lower_the_headwind`, `test_headwind_is_never_below_the_minimum`, `test_minimum_headwind_without_data_is_flagged`; `test_cards_run.py`: `test_crossing_over_unknown_terrain_is_no_safe_glide_and_the_run_says_so`, `test_outdated_geo_database_stops_the_cards`, `test_unreadable_geo_database_is_a_clear_error` | ✅ |
| AC3 | `tests/unit/test_cards_observed.py` (`test_diagnosis_counts_logs_read_flights_near_and_reverse_crossings`, crossing detection, direction, corridor, fastest third oracle, weak, exclusions, geoid, no data, `test_a_bug_while_analysing_a_log_is_counted_with_its_error_type`); `test_cards_run.py`: `test_weak_observed_values_are_greyed_on_the_page` | ✅ |
| AC4 | `test_cards_run.py`: `test_pilots_entering_below_the_safe_height_are_a_warning`, `test_rated_field_not_checked_by_you_and_kat_b_caution_are_warnings`, `test_no_safe_glide_part_of_the_crossing_is_a_warning_and_no_number`, `test_crossing_without_15_m_flights_says_no_data_and_few_flights_say_weak`, `test_kat_c_lowest_height_is_shown_as_emergency_only`, `test_airspace_limit_near_the_band_is_a_pressure_warning`, `test_airspace_limit_near_the_top_of_the_band_but_far_from_the_minimum_warns`, `test_card_under_an_airspace_floor_warns`, `test_missing_terrain_is_a_warning_on_the_card`; `test_cards.py`: `test_emergency_only_field_is_not_planned_but_shown_separately`, `test_flight_level_and_feet_limits_are_converted_to_metres`, `test_airspace_limit_within_300_m_of_the_band_is_a_warning` | ✅ |
| AC5 | `test_cards_run.py`: `test_command_writes_printable_cards_and_csv` (incl. assumptions column), `test_rerun_gives_the_same_cards`, `test_spreadsheet_formulas_in_names_are_neutralised_in_the_csv`, `test_cards_command_refuses_to_write_outside_data`, `test_cards_command_refuses_to_write_into_the_committed_inbox` | ✅ (A4 half-page layout: B-036) |
| AC6 | `test_cards.py`: `test_assumptions_file_in_the_repository_holds_the_agreed_values`, `test_assumption_that_would_be_optimistic_is_refused`, `test_adr_0011_margins_cannot_be_lowered`, `test_missing_assumptions_file_is_a_clear_error`; assumptions line on every card in `test_command_writes_printable_cards_and_csv` | ✅ |

## Results of the first run (2026-11-30, real terrain and fields, no flight data here)
Glide ratio over the ground 29.6 (15 km/h minimum headwind, no day-wind data in this environment;
every card says so). Minimum safe: Terminillo 2090 m, Gran Sasso 2320 m, Sibillini / Norcia
2060 m, Velino-Sirente 2560 m, Val Roveto 2030 m, passes toward Foligno 1240 m; on all six the
terrain clearance decides, not the arrival height. The crossing lines are the agent's drafts and
need the PO's correction.
