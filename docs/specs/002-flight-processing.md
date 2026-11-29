# Spec 002 · Flight processing: climbs, glides, wind and cloudbase

- **Backlog item**: B-005
- **Status**: Confirmed by PO (2026-11-29) → Built and reviewed (2026-11-29) → checked against SeeYou by PO (2026-11-29)
- **Size**: L

## Summary (plain language)
One command reads every matched flight log and splits each flight into **climbs** (circling in a
thermal) and **glides** (straight flight between them). For each climb it stores where, when, how
high and how strong; for each glide how far, how much height was lost and the glide ratio. From
all flights of a day it estimates the **wind** (from how circles drift) and the **highest climb
tops** (a lower bound for cloudbase) by time of day. A comparison page lets the PO check a few
flights against SeeYou. This is the base for the hotspot map (B-008), the safety heights (B-006)
and the comparison with top pilots (B-013/B-014).

## User stories
- As the pilot, I want each flight broken into climbs and glides, so that later analyses can ask
  "where and when did the lift work, and how high did people cross each section".
- As the pilot, I want the day's wind and climb tops estimated from the flights themselves, so
  that I know the real conditions in the mountains, not only a coarse forecast grid.
- As the pilot, I want to check the tool's numbers against SeeYou for flights I know, so that I
  can trust them before anything is built on top.

## Acceptance criteria
1. **AC1 – Read flight logs**
   Given the flight logs matched in the catalogue (spec 001)
   When I run `comp-prep flights`
   Then each log's fixes (time, position, pressure altitude, GPS altitude, engine noise / engine
   sensor where recorded) are read; a log that cannot be read is listed by name with a reason and
   the rest is still processed.
2. **AC2 – Altitude in metres above sea level**
   Given the day's QNH from the saved Task page
   When altitudes are computed
   Then pressure altitude corrected with that QNH is used (m MSL), and GPS altitude (corrected for
   the ellipsoid where the logger says so) is used as a cross-check. A flight whose two altitudes
   disagree by more than 100 m for most of the flight, or that has no QNH for its day, is flagged
   with the reason and its altitudes are marked "uncertain". No altitude is silently guessed.
3. **AC3 – Engine runs excluded**
   Given a motor glider whose log records engine noise (ENL) or an engine sensor (MOP)
   When the engine was running
   Then that part of the flight is excluded from climbs and glides and the flight is flagged
   "engine used" with the time and height of each engine run.
4. **AC4 – Climbs and glides**
   When a flight is processed
   Then the time between release and landing is split into climbs (sustained circling) and glides
   (straight flight); each climb stores start/end time, centre position, base and top height
   (m MSL), height gained, average climb rate (m/s) and duration; each glide stores start/end
   position and time, distance (km), height lost, glide ratio and average ground speed (km/h).
5. **AC5 – Flight summary**
   For each flight: time circling (%), average climb rate, average glide ratio, average cruise
   speed, highest and lowest height after release, number of climbs, and the flags from AC2/AC3.
6. **AC6 – Wind per day**
   Given several climbs on one day
   When the wind is estimated from the drift of the circles
   Then the day gets wind direction and speed per 500 m height band and per 2-hour window, each
   with the number of climbs behind it; a value from fewer than 3 climbs is marked as weak.
7. **AC7 – Climb tops per day**
   Then the day gets the highest climb tops per 2-hour window (median and top 10 % of climb tops,
   with the number of climbs), labelled "climb tops (lower bound for cloudbase)", never as
   "cloudbase".
8. **AC8 – Check against SeeYou**
   When I run `comp-prep flights --compare <flight file>...`
   Then a local page shows for each chosen flight: number of climbs, average climb rate, time
   circling, average glide ratio and average cruise speed, side by side with empty columns for the
   SeeYou values, so I can type them in or compare by eye. The PO checks 2–3 known flights;
   expected agreement: average climb within 0.3 m/s, time circling within 5 percentage points.
9. **AC9 – Safe re-runs, private, offline**
   Re-running replaces the previous results (no duplicates); everything is written only under
   `data/` (never into git); no pilot names in console output; no network access.

## Out of scope
- Height above ground, terrain and landables (B-004); lowest point above ground comes later.
- Hotspot map (B-008), safety heights (B-006), comparisons between pilots (B-013/B-014).
- Downloading more flights; other classes' flights (PO adds them later if needed; climbs and
  wind are glider-independent, performance numbers carry the flight's wingspan).

## Guardrail impact
| Concern | Impact | How it's handled |
|---|---|---|
| Security | low | Local files only; hostile files reported, size limits as in spec 001 |
| Privacy & data | low | Results keyed by flight id (competition, day, CN); stored only under `data/` |
| Cost | none | €0 |
| Reliability | yes | Second-worst outcome (bad data → wrong conclusions): altitude cross-check, engine runs excluded, sample sizes on every day value, uncertain values flagged, SeeYou check before use |
| Performance & scale | low | ~700 flights × ~15 000 fixes; seconds to a few minutes on the Mac |
| Legal & compliance | none | |
| UX & scope | low | Command line + one comparison page |
| Irreversibility | low | Results are rebuilt from the logs on every run |

## Decisions
- PO, 2026-11-29: all classes would be fine for climbs/wind, but start with the flights already
  downloaded; the agent says when more classes are needed. Pressure altitude + QNH as primary,
  GPS as cross-check. Engine runs excluded. SeeYou comparison on 2–3 known flights.
- Agent (internal): own IGC reader (the format is simple and we need full control over bad
  records) plus `numpy` for the vector maths; circling detected from sustained turn rate.

## Changes to AC2/AC3 after the real data (confirmed by PO 2026-11-29)
- AC2: the pressure/GPS cross-check is done **on the ground before takeoff** (limit 50 m),
  because in flight a difference of ~150 m is normal in warm air. A logger's own datum
  statement is honoured; only loggers without one get the datum guessed (noted, not flagged).
  Short altitude dropouts (≤30 s) are interpolated; longer gaps, a log that starts at takeoff,
  a missing release from tow or several flights in one log make the flight "not reliable".
- Day values (AC6/AC7) use only reliable flights and state climbs **and flights** behind each
  value; a value from one flight is weak even with many climbs.
- AC3: reported as "engine sensor active" (MOP on some jets/turbos is not always the engine);
  airbrake/landing-roll noise (ends <3 min before landing, <150 m above it, no climb) is ignored.

## SeeYou check (PO, 2026-11-29)
| Flight | Avg climb tool / SeeYou | Circling % | Cruise km/h | Glide ratio | Climbs | Max alt |
|---|---|---|---|---|---|---|
| JD | 1.52 / 1.5 | 35.8 / 35.9 | 153.8 / 154.1 | 46.7 / 48 | 36 / 34 | 3429 / 3448 |
| MS | 1.88 / 1.9 | 29.8 / 28.4 | 146.6 / 146.1 | 46.4 / 48 | 33 / 26 | 3346 / 3352 |
| TM | 1.85 / 1.8 | 36.4 / 34.7 | 147.0 / 146.1 | 36.1 / 39 | 41 / 30 | 3375 / 3305 |

All within the agreed tolerances. The remaining differences come from scope: SeeYou's statistics
cover the task (start to finish), this tool the whole flight (release to landing), e.g. TM's
highest point was before the start; the glide ratio here includes pre-start and post-finish
glides (3-8 % lower, the cautious direction), and short circles (<60 s) count as climbs here.
Comparisons between pilots (B-013/B-014) must use the start-to-finish part.

## Findings from the PO's real flights (CIM 2026 task 10, 25 logs)
- **Warm air:** in flight, GPS height is about 150 m above the instrument (pressure + QNH) height
  at climb tops, while both agree on the ground. That is the known warm-air error of pressure
  altimeters (≈4 % per 10 °C above standard). So the cross-check in AC2 is done **on the ground**
  (wrong QNH / faulty sensor), and every climb stores both heights (`top_m` instrument,
  `top_gps_m` geometric). Safety heights against terrain (B-006) must decide which to use; the
  instrument height under-reads in warm air, which is conservative for terrain clearance, while
  heights given to the pilot must be in instrument terms.
- **Engine sensors:** ENL rises on tow (tow-plane noise) and on landing (airbrakes, roll); MOP on
  some turbo/jet gliders shows short "active" periods. Only signals between release and landing
  and more than 100 m above landing height count; they are reported as "engine sensor active"
  and excluded from climbs/glides.
- **GPS datum:** some loggers (Oudie) do not state ellipsoid or geoid; the datum is chosen from
  the ground comparison (affects only the GPS column).
- **Wind:** fitted from the ground-speed circle while circling (two full circles, plausible
  airspeed, low scatter); day values are vector means with a steadiness measure ("variable").
- Thresholds (turn rate 6 °/s, min. 20 s circling, release after ≥200 m tow gain and the first
  sink or turn) give release heights of 1150–1300 m against 1190 m in the task notes.

## Test mapping (filled in after build)
| AC | Test(s) | Status |
|---|---|---|
| AC1 | `test_fixes_are_read_with_altitudes_and_engine_sensors`, `test_unreadable_logs_raise_a_plain_reason`, `test_log_with_many_broken_fixes_is_rejected`, `test_unreadable_log_is_reported_and_others_processed` | ✅ |
| AC2 | `test_qnh_correction_matches_the_standard_atmosphere`, `test_altitude_uses_pressure_and_qnh`, `test_warm_air_difference_in_flight_is_not_a_problem`, `test_wrong_qnh_is_caught_on_the_ground`, `test_missing_qnh_is_flagged` | ✅ |
| AC3 | `test_engine_run_in_flight_is_excluded_and_reported`, `test_tow_and_landing_noise_are_not_engine_runs` | ✅ |
| AC4 | `test_thermals_are_found_with_their_climb_rate`, `test_glides_give_distance_and_glide_ratio`, `test_straight_flight_has_no_climbs` | ✅ |
| AC5 | `test_command_writes_flights_climbs_glides_and_day_values`, `test_flight_summary_values` | ✅ |
| AC6 | `test_wind_from_circling_matches_the_simulated_wind`, `test_day_wind_counts_climbs_and_marks_weak_values` | ✅ |
| AC7 | `test_day_climb_tops_are_median_and_top_ten_percent`, `test_command_writes_flights_climbs_glides_and_day_values` (label) | ✅ |
| AC8 | `test_compare_page_lists_chosen_flights_with_empty_seeyou_columns`, `test_compare_with_unknown_flight_fails`; PO's SeeYou check on JD, MS, TM (2026-11-29): average climb within 0.05 m/s, time circling within 1.7 points, cruise speed within 1 km/h | ✅ |
| AC9 | `test_rerun_replaces_results`, `test_output_outside_data_is_refused`, `test_flights_command_is_offline` | ✅ |
