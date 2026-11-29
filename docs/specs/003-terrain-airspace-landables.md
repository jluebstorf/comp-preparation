# Spec 003 · Terrain, airspace and landable fields

- **Backlog item**: B-004
- **Status**: Draft (2026-11-29) → Confirmed by PO → Built → Shipped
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
  267 turnpoints, 35 airfields, 27 outlanding fields, 2 gliding sites, 3 airstrips.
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
   airfield, outlanding field, gliding site, airstrip), runway direction and length where given, and
   the description. Landable fields are the types airfield, outlanding field, gliding site and
   airstrip. A line that cannot be read is listed with its line number and reason.
4. **AC4 – Plausibility checks**
   Each point is checked and every finding gets a reason in plain words:
   - **impossible position**: more than 250 km from Rieti airfield, or where the terrain model says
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
   name, code, type, latitude, longitude, stated elevation, `checked` (yes/no), `notes`,
   `checked_on`. New fields are added as `checked = no`; the PO's existing entries (`checked`,
   `notes`, `checked_on`) are never overwritten. A field that the organisers have moved by more than
   100 m or whose stated elevation changed by more than 20 m since the PO checked it becomes
   **"re-check"** and counts as not checked. A field in the list that is no longer in the organisers'
   file is kept and marked "not in organisers' file". A malformed list (e.g. `checked = maybe`)
   stops the run with the line number; it is never guessed.
6. **AC6 – Only checked fields for safety**
   Given the database
   When any later feature asks for landable fields for a safety height
   Then it gets only fields marked `checked = yes` that have no impossible-position or duplicate
   finding and a known terrain height. There is one function for this, and a guardrail test proves
   that no other code reads landable fields for safety purposes directly.
7. **AC7 – Summary and suspicious-field list**
   When the command finishes
   Then it prints a short summary (terrain tiles loaded / missing, airspace zones loaded / failed
   with the file version, points per type, landable fields checked / not checked / re-check, number
   of findings per kind) and writes `data/geo/suspicious-fields.html` and `.csv`, listing each
   field with a finding, its findings and the terrain height next to the stated elevation, worst
   first (impossible position, duplicate, elevation mismatch, warning words, missing data).
8. **AC8 – Safe re-runs, private**
   Re-running replaces the previous database contents (no duplicates) and gives the same result for
   the same inputs. The database and terrain tiles are written only under `data/` (never into git);
   the only file written into the repository is `landables/checked.csv`. The only network access is
   the terrain download, and only when a tile is missing; `--offline` forbids it.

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
| Privacy & data | none | No personal data; the checked list holds only field data and the PO's notes (organiser phone numbers in descriptions are not copied into the list) |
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
- Agent (internal, pending build): read the terrain tiles with `rasterio` (widely used, open-source
  BSD licence, no cost); store everything in a DuckDB file `data/geo/geo.duckdb` like the earlier
  features.

## Open questions (for the PO)
1. **Terrain area** — A (recommended): a box around all landable fields plus 20 km
   (~25–30 tiles, ~1 GB, every field can be height-checked, including Lavello in Puglia);
   B: only the race area plus 50 km (~9 tiles, ~0.3 GB; far-away fields get "no terrain" and
   cannot be height-checked).
2. **Airspace version** — load only the newest file (`Rieti26-AS_v3.txt`) as the reference
   (recommended), and keep the 2025 file out?
3. **Checked list** — `landables/checked.csv` as described in AC5, including the automatic
   "re-check" when the organisers move a field (>100 m) or change its elevation (>20 m)? (recommended)
4. **Thresholds** — 250 km from Rieti for "impossible position", 200 m for duplicates, 50 m for
   elevation mismatch: OK as starting values?

## Test mapping (filled in after build)
| AC | Test(s) | Status |
|---|---|---|
