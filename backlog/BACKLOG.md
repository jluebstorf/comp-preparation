# Backlog

You (the Product Owner) own the order. Tell the agent things like "add …", "move B-007 to the
top", or "what's next?", or edit this file directly on GitHub.

**Format**: `- [ ] B-NNN · Title · Size (S/M/L/XL) · value: high/medium/low · risk: concerns`

## Now
<!-- Being built right now (max 1–2). -->

## Next
<!-- Ranked: the top item is built next. -->
<!-- Proposed MVP (plan Phases 0–3 + 5); waiting for the PO to confirm the cut. -->
- [ ] B-003 · Import IGC files downloaded manually by the PO (match to catalogue, list missing ones) · M · value: high · risk: privacy · ADR-0006 · note: also request flight logs of DNS rows that flew (e.g. start voided by an airspace violation, then outlanded) for the safety/outlanding analysis, kept out of result statistics
- [ ] B-004 · Load terrain, airfields, airspace and landables (with "verified by PO" flag) · M · value: high · risk: reliability (safety)
- [ ] B-006 · Safety-height section cards for 5–10 key crossings (min safe / fast / top of band) · L · value: high · risk: reliability (safety) · first: ADR on altitude reference (GPS height vs terrain for observed clearance; instrument/QNH terms for heights shown to the pilot; no warm-air credit; uncertainty budget) — see spec 002 findings
- [ ] B-007 · Export cockpit files for the flight computer (landables, decision points, danger zones) · M · value: high · risk: reliability (safety)

## Later
<!-- Wanted, but not soon. -->
- [ ] B-008 · Hotspot map by time of day and wind direction · M · value: high
- [ ] B-009 · Danger layer: outlanding/low-save clusters, lee areas, firefighting zones, airspace · M · value: high · risk: reliability (safety)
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
- [ ] B-018 · Nightly update workflow during the WGC (forecast → analog days → refreshed files) · M · value: medium
- [ ] B-024 · Wind/ridge layer: which slopes work in which wind direction and strength · M · value: medium
- [ ] B-025 · Forecast check: past forecasts vs what actually happened in Rieti · M · value: medium
- [ ] B-026 · MacCready / speed-to-fly calibration per day type for the LS3 · S · value: medium

## Done
<!-- Most recent first: - [x] B-NNN · Title · shipped YYYY-MM-DD · spec: docs/specs/NNN-... -->
- [x] B-005 · Flight processing: climbs, glides, day wind and climb tops · shipped 2026-11-29 · spec: docs/specs/002-flight-processing.md
- [x] B-002 · Catalogue Rieti comps/days/flights from saved SoaringSpot pages · shipped 2026-11-29 · spec: docs/specs/001-competition-catalogue.md
- [x] B-001 · Project skeleton + quality gate · shipped 2026-11-29
