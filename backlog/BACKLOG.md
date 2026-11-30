# Backlog

You (the Product Owner) own the order. Tell the agent things like "add …", "move B-007 to the
top", or "what's next?", or edit this file directly on GitHub.

**Format**: `- [ ] B-NNN · Title · Size (S/M/L/XL) · value: high/medium/low · risk: concerns`

## Now
<!-- Being built right now (max 1–2). -->
- [ ] B-004 · Load terrain, airfields, airspace and landables (with "verified by PO" flag) · M · value: high · risk: reliability (safety) · PO answers 2026-11-29 (start with spec 003): (1) terrain = Copernicus DEM GLO-30 for the competition area, kept in data/ only, download host allowed in the cloud environment; (2) airspace = organisers' file (Rieti26-AS in data/inbox/*/downloads) as reference, public database later as cross-check; (3) landables from the organisers' .cup (airfields + outlanding fields), every field starts "not checked", PO marks checked in a list file in the repo (checked yes/no + notes), unchecked fields never used for safety heights; (4) automatic plausibility checks: impossible positions (e.g. "P AliTuscia" at 1 E), duplicates (LAVELLO twice), stated vs terrain elevation >50 m, warning words ("VERY SHORT", "LAST RESORT", "generic area"); (5) done = one command loads all into a local database, prints a summary and writes a list of suspicious fields; map comes with B-015 · spec: docs/specs/003-terrain-airspace-landables.md (confirmed 2026-11-29; built and reviewed 2026-11-30; duplicates and 500 km limit decided 2026-11-30; streckenflug.at ratings added 2026-11-30 (AC9-AC11, ADR-0010); the PO's manual check is postponed to B-034)

## Next
<!-- Ranked: the top item is built next. -->
<!-- Proposed MVP (plan Phases 0–3 + 5); waiting for the PO to confirm the cut. -->
- [ ] B-006 · Safety-height section cards for 5–10 key crossings (min safe / fast / top of band) · L · value: high · risk: reliability (safety) · spec: docs/specs/004-safety-height-cards.md (draft 2026-11-30, waiting for the PO) · ADR-0011 (GPS height, accepted 2026-11-30) · first: ADR on altitude reference (GPS height vs terrain for observed clearance; instrument/QNH terms for heights shown to the pilot; no warm-air credit; uncertainty budget) — see spec 002 findings · PO 2026-11-30: GPS height, provided (1) all heights are converted to metres above sea level (geoid, not the WGS84 ellipsoid; ~45-50 m around Rieti), (2) a fixed GPS uncertainty margin is added to every minimum height, (3) near airspace limits the cards show pressure (QNH/FL) terms with a margin · from spec 003 review: interpolate across tile edges (now the last row/column is copied, ≤1 grid step), field elevation = terrain at the confirmed position (PO 2026-11-30, ADR-0010; `SafeLandable.field_elevation_m`), return data sources with landables_for_safety, batch terrain lookups along glide lines
- [ ] B-007 · Export cockpit files for the flight computer (landables, decision points, danger zones) · M · value: high · risk: reliability (safety)

## Later
<!-- Wanted, but not soon. -->
- [ ] B-008 · Hotspot map by time of day and wind direction · M · value: high
- [ ] B-009 · Danger layer: outlanding/low-save clusters, lee areas, firefighting zones, airspace · M · value: high · risk: reliability (safety) · include flights of DNS rows that flew (e.g. start voided by an airspace violation, then outlanded)
- [ ] B-010 · Day-type classification + historical weather (ERA5, soundings, METARs, from flights) · L · value: high
- [ ] B-011 · "Days like tomorrow" analog search from a forecast · M · value: high
- [ ] B-012 · Task-setting patterns (turnpoints, areas, lengths, AAT vs racing, by weather) · M · value: medium
- [ ] B-013 · Fast vs slow pilots in Club class (circling %, climb, cruise speed, start time, route) · L · value: high · use the start-to-finish part of each flight (as SeeYou does; spec 002 SeeYou check)
- [ ] B-014 · Compare own flights with top pilots on the same sections · M · value: high
- [ ] B-015 · Local map viewer with 3D terrain and layers · L · value: medium
- [ ] B-019 · Task briefing sheet / kneeboard card from the day's task (crossings, landables, past top routes) · L · value: high · risk: reliability (safety)
- [ ] B-020 · Timing by area: when thermals start and when they shut down (sea breeze, overdevelopment, decay) · M · value: high
- [ ] B-021 · Time-loss breakdown of own flights vs a reference pilot (climbs, deviations, too high) · M · value: high · extends B-014
- [ ] B-022 · Landable-field workbook (satellite view, size, slope, approach, August crops, road access, "checked by me") · M · value: high · risk: reliability (safety)
- [ ] B-023 · AAT turn-area analysis: where it is historically best to turn in each area, and why · M · value: high

## Ideas
<!-- Not yet clarified. The agent will ask questions before these move up. -->
- [ ] B-016 · Start strategy analysis (start time/height, gaggles) · M · value: medium
- [ ] B-017 · Final glide analysis (where pilots started final glide, margins) · S · value: medium
- [ ] B-027 · Final glide along the ridges: when can you safely start a final glide that follows the ridge (ridge lift, landables along the way) even if the straight-line glide doesn't work yet · M · value: high · risk: reliability (safety) · related B-017, B-024 · PO idea 2026-11-29
- [ ] B-028 · Catalogue polish (review minors, spec 001): find `data/` from the repository root instead of the current folder; group the missing-pages checklist under headings per competition and class; tests for DNS/disqualified statuses and a table-by-table determinism check; mark "LS8 neo" and "LS 6c" as unknown span; leave `results.flight_id` empty for rows not in `flights`; make stray .html/.igc files outside pages/ and igc/ fail the run; print the summary even when writing fails; report (not crash on) absurdly large numbers in a Task page's embedded data · S · value: low
- [ ] B-029 · Geology layer: compare thermal hotspots with a geological map (rock type, e.g. limestone vs. clay, slope aspect) to see what makes lift good or bad · M · value: medium · needs B-008 · PO idea 2026-11-29
- [ ] B-030 · Interactive pre-flight planner on the Mac: enter or import the day's task; show key sections with altitude bands (min safe / fast / top of band, capped by forecast cloudbase, with an extra safety step when cloudbase is low), a recommended line ("follow this ridge", "don't go beyond here", "don't enter this valley if cloudbase is below X") · XL · value: high · risk: reliability (safety) · builds on B-006, B-008, B-015, B-019 · PO idea 2026-11-29
- [ ] B-031 · Phone companion: view (and later edit) the day's plan on the iPhone, offline; possibly an in-flight status view next to the LX9070 (which cannot run extensions). Options to compare: offline web app (PWA) vs. files for WeGlide Copilot / SeeYou Navigator. Check WGC 2027 Local Procedures on phones and electronic aids first · L · value: medium · risk: compliance, reliability (safety) · after B-030 · PO idea 2026-11-29
- [ ] B-032 · Flight processing polish (review minors, spec 002): run provenance table (time, git version, thresholds); local time via Europe/Rome instead of fixed UTC+2; flag logging gaps >30 s inside glides; store 'ambiguous' and 'has engine' per flight; PRIMARY KEY on flights; flag a day when classes give QNH values more than 1 hPa apart; write the error message of a log caught by the processing safety net to a debug log; keep a short failed engine start just before an outlanding; use only ground fixes with a settled GPS height for the altitude check · S · value: low
- [ ] B-034 · Final landable-field pass immediately before the competition: the PO checks the fields (`checked` yes / unusable), catalogue-only fields (streckenflug.at) join the checked list so the PO can veto them too, review old ratings (2000/2008) and "possible match" pairs; then decide whether ratings alone may still count (ADR-0010 is "for now") · M · value: high · risk: reliability (safety) · PO 2026-11-30
- [ ] B-035 · Ratings polish (review minors, spec 003 AC9-AC11): keep the catalogue's own position and the gap to the organisers' position (up to 300 m) and show it when > 100 m; decide which position B-007 exports; refuse an outdated database when the ratings file changed or was removed; key "checked by PO" on source + name + code in the report and duplicate resolution; `checked_by_po` flag on SafeLandable instead of comparing the basis text; move `apply_ratings` into ratings.py; `tuple[Any, ...]` instead of seven `type: ignore` in safety.py; a PO veto on an organisers' field should also cover its catalogue "possible match" twin (raise with B-034); German caution words ("Vorsicht", "kurz"); test that "unusable" survives an organisers' move; tell the PO a "re-check" field can be released by a rating; limit `--ratings` to data/; protect CSV cells from spreadsheet formulas; file name in .cup error messages; guardrail docstring + ADR-0008 status note "amended by ADR-0010"; ADR index lists 0009/0010; a test for the source check in resolve_duplicates (catalogue duplicate pair named like a checked organisers' field); B-006 cards show the worst signal, not the colour alone · S · value: medium · risk: reliability (safety)
- [ ] B-033 · Terrain/landables polish (review minors, spec 003): protect CSV cells starting with = + - @ against spreadsheet formulas; Italian warning words (CORTA, OSTACOLI, STRETTA, EMERGENZA — ask PO); read .cup as UTF-8 then cp1252 instead of replacing characters; report empty/unknown style codes; validate only tile tags on later runs and visit points grouped by tile (run now ~16 s); show the database's .cup version and refuse when a newer organisers' file exists; store the PO-checked position (not the organisers' current one) for "yes" fields; review round 2: guardrail is a text check (add `.style` outside geo/ when the turnpoint function comes; note the limit in its docstring), catch imagecodecs' own error classes instead of all RuntimeError, compare .cup column count with the header length (repeated header names) · S · value: low
- [ ] B-018 · Nightly update workflow during the WGC (forecast → analog days → refreshed files) · M · value: medium
- [ ] B-024 · Wind/ridge layer: which slopes work in which wind direction and strength · M · value: medium
- [ ] B-025 · Forecast check: past forecasts vs what actually happened in Rieti · M · value: medium
- [ ] B-026 · MacCready / speed-to-fly calibration per day type for the LS3 · S · value: medium

## Done
<!-- Most recent first: - [x] B-NNN · Title · shipped YYYY-MM-DD · spec: docs/specs/NNN-... -->
- [x] B-003 · Import flight logs · done 2026-11-29 as part of B-002/B-005 (matching + processing); DNS rows that flew go to the outlanding analysis (B-009)
- [x] B-005 · Flight processing: climbs, glides, day wind and climb tops · shipped 2026-11-29 · spec: docs/specs/002-flight-processing.md
- [x] B-002 · Catalogue Rieti comps/days/flights from saved SoaringSpot pages · shipped 2026-11-29 · spec: docs/specs/001-competition-catalogue.md
- [x] B-001 · Project skeleton + quality gate · shipped 2026-11-29
