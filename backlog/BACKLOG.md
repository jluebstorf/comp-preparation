# Backlog

You (the Product Owner) own the order. Tell the agent things like "add …", "move B-007 to the
top", or "what's next?", or edit this file directly on GitHub.

**Format**: `- [ ] B-NNN · Title · Size (S/M/L/XL) · value: high/medium/low · risk: concerns`

## Now
<!-- Being built right now (max 1–2). -->

## Next
<!-- Ranked: the top item is built next. -->
<!-- Proposed MVP (plan Phases 0–3 + 5); waiting for the PO to confirm the cut. -->
- [ ] B-001 · Project skeleton + quality gate (after stack decision) · S · value: high · risk: irreversibility
- [ ] B-002 · Catalogue all Rieti comps/days/flights from SoaringSpot (CIM, CCR, EGC 2015) · M · value: high · risk: privacy, compliance
- [ ] B-003 · Download tasks + IGC files locally (throttled, git-ignored) · M · value: high · risk: privacy, compliance
- [ ] B-004 · Load terrain, airfields, airspace and landables (with "verified by PO" flag) · M · value: high · risk: reliability (safety)
- [ ] B-005 · Parse IGC + split flights into climbs/glides, wind and cloudbase per day · L · value: high · risk: reliability
- [ ] B-006 · Safety-height section cards for 5–10 key crossings (min safe / fast / top of band) · L · value: high · risk: reliability (safety)
- [ ] B-007 · Export cockpit files for the flight computer (landables, decision points, danger zones) · M · value: high · risk: reliability (safety)

## Later
<!-- Wanted, but not soon. -->
- [ ] B-008 · Hotspot map by time of day and wind direction · M · value: high
- [ ] B-009 · Danger layer: outlanding/low-save clusters, lee areas, firefighting zones, airspace · M · value: high · risk: reliability (safety)
- [ ] B-010 · Day-type classification + historical weather (ERA5, soundings, METARs, from flights) · L · value: high
- [ ] B-011 · "Days like tomorrow" analog search from a forecast · M · value: high
- [ ] B-012 · Task-setting patterns (turnpoints, areas, lengths, AAT vs racing, by weather) · M · value: medium
- [ ] B-013 · Fast vs slow pilots in Club class (circling %, climb, cruise speed, start time, route) · L · value: high
- [ ] B-014 · Compare own flights with top pilots on the same sections · M · value: high
- [ ] B-015 · Local map viewer with 3D terrain and layers · L · value: medium

## Ideas
<!-- Not yet clarified. The agent will ask questions before these move up. -->
- [ ] B-016 · Start strategy analysis (start time/height, gaggles) · M · value: medium
- [ ] B-017 · Final glide analysis (where pilots started final glide, margins) · S · value: medium
- [ ] B-018 · Nightly update workflow during the WGC (forecast → analog days → refreshed files) · M · value: medium

## Done
<!-- Most recent first: - [x] B-NNN · Title · shipped YYYY-MM-DD · spec: docs/specs/NNN-... -->
