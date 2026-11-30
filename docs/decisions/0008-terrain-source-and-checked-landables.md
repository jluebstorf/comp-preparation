# 0008 · Terrain source and "only checked landable fields" for safety

- **Status**: Accepted
- **Date**: 2026-11-29
- **Decided by**: Product Owner (data sources, checked list, terrain area: spec 003) and agent
  (reader library, enforcement as a guardrail test)

## Context
Every later safety number (B-006 safety heights, B-007 cockpit files) stands on three inputs: the
terrain height, the airspace, and the list of landable fields. The brief's worst outcome includes
"listing a field that is not landable". So the tool needs one trusted terrain source, and a hard
rule that a field is used for safety only after the PO has checked it.

## Options considered
### Terrain: Copernicus DEM GLO-30 (chosen) vs. SRTM vs. national models
- GLO-30: free, worldwide, 30 m grid, newest (2011-2015 radar), official public download; licence
  allows use with attribution. It is a surface model (includes trees and buildings).
- SRTM: older (2000), more voids in mountains. National Italian models: patchy access per region.

### Reading the tiles: `tifffile` + `imagecodecs` (chosen) vs. `rasterio`
- `tifffile`/`imagecodecs`: small, BSD licence, widely used; enough for 1-degree tiles whose
  position is read from the GeoTIFF tags and checked against the tile name.
- `rasterio` (GDAL): standard for GIS work, but a large native library we do not need yet. Can be
  added later (e.g. for the map viewer, B-015) without changing the stored data.

### Enforcing "checked only": convention vs. one function + guardrail test (chosen)
- One function, `comp_prep.geo.safety.landables_for_safety`, returns only fields with
  `checked = yes`, no blocking finding (impossible position, duplicate, unknown terrain height)
  and a known terrain height; it refuses to answer when the checked list changed after the last
  `comp-prep geo` run.
- A guardrail test proves no other code reads the landable fields another way: not the waypoint
  table (any SQL spelling), not the organisers' .cup reader or the `landable` flag outside the
  `geo` package, and not the checked list. (Widened in review round 1, before this ADR shipped.)

## Decision
- Terrain: Copernicus GLO-30 for a box around all landable fields plus 20 km (PO, option A),
  downloaded once into `data/terrain/` (git-ignored, ~1.3 GB), only from the official HTTPS bucket.
- Airspace: the newest organisers' file is the reference (PO); a public database is a later
  cross-check.
- Landable fields: from the organisers' .cup; the PO's checked list `landables/checked.csv` is
  tracked in git; organiser moves > 100 m or elevation changes > 20 m reset a field to `re-check`
  (PO).
- Enforcement: `tests/guardrails/test_landables_only_via_safety_function.py`. Changing it needs a
  new ADR. Later features that need turnpoints from the .cup get a turnpoint-only function in the
  `geo` package; they never filter landable fields themselves.

## Consequences
- Later features get landable fields only through `landables_for_safety` and must show its
  `warnings` (e.g. "VERY SHORT") next to any number they produce.
- Terrain heights include trees and buildings; terrain clearance in B-006 must state that.
- Every map or export showing terrain carries the Copernicus attribution (README, page footers).
- Duplicates block both entries, unless the PO checked exactly one entry of a pair that describes
  the same place (≤ 200 m, ≤ 20 m elevation): then that entry is used and its twin is not (PO,
  2026-11-30; finding "duplicate (resolved)").
