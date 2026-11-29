# Plan: preparing for WGC Rieti 2027

> Status: **Draft proposal** (2026-11-29). The PO confirms the MVP cut and the stack before any building starts.
> Related: `docs/product/brief.md`, `backlog/BACKLOG.md`

## Goal in one sentence
Turn a decade of published Rieti competition flights into (1) preparation knowledge and
(2) Rieti-specific files for the flight computer, so that in the cockpit the PO can see:
**"I am below the safe band: climb"**, **"I am in the band: continue"**, or **"I am above the
useful band: stop climbing and go"**. Safety comes first.

## Guiding principles
1. **Safety numbers are conservative and explained.** Every minimum height uses a degraded polar,
   a headwind assumption, a safety arrival height and **only landables the PO has checked**. It also
   shows the assumptions and the number of flights behind it.
2. **No custom cockpit app.** The flight computer (e.g. XCSoar) keeps doing the live reach
   calculation. We only feed it better Rieti data.
3. **Compare like with like.** Performance analysis focuses on Club class, and on gliders whose
   handicap is close to the LS3. Speeds are normalised by handicap.
4. **Data stays private.** Raw flights never go into git, and pilot names never go anywhere public
   (saved results pages may be kept in the private repository, ADR-0007).
5. **Small steps, each useful on its own.** Every phase ends with something the PO can look at.

## Data sources
| What | Source | Notes |
|---|---|---|
| Tasks, results, IGC flights | SoaringSpot: CIM and CCR in Rieti (~2012–2026), EGC 2015 Rieti (Club/Std/15m) | A few hundred task days. Collect a link list via browser, then a throttled download script runs locally |
| Terrain | Copernicus DEM GLO-30 | Free, 30 m |
| Airfields, airspace | OpenAIP + the organisers' airspace files | Attribution required |
| Landables | Organisers' TP/outlanding file + Italian landout guides + PO's own checks | **The most important safety dataset.** Each field gets a "verified by PO" flag |
| Glider polar | Standard LS3 polar (the new winglets don't change it) | Applied with a safety degradation factor |
| Weather history | ERA5 (Copernicus / Open-Meteo), Pratica di Mare soundings, METARs, comp daily briefings | Coarse in the mountains, so it is combined with the next row |
| Weather from flights | Derived: cloudbase from thermal tops, climb strength, wind from circling drift | The most accurate local "sensor" |

## Phases (in order; no fixed dates. We build as fast as practical)

### Phase 0: Foundations
- Confirm the brief, choose the stack (ADR), set up the project skeleton and the quality gate.
- **Outcome:** an empty but running project, with `scripts/verify` green.

### Phase 1: Data collection
- Catalogue every Rieti competition, class, task day and flight (with glider and handicap).
- Download tasks and IGC files into `data/raw/` (git-ignored).
- Load terrain, airfields, airspace and the landables list.
- **Outcome:** a local database of all flights and tasks, plus a summary ("N days, M flights, by class and year").

### Phase 2: Flight processing
- Parse IGC files and clean up altitude (pressure vs GPS, consistent reference).
- Split each flight into climbs and glides: climb rate, height gained, glide ratio achieved, speed.
- Estimate wind from circling drift, and cloudbase and climb strength for each day and area.
- Mark outlandings and low points.
- **Outcome:** per-flight and per-day statistics, checked against a few flights in SeeYou.

### Phase 3: Safety heights for key crossings (**MVP core**)
- Define the 5–10 key sections, e.g. Terminillo, Gran Sasso, Sibillini / Norcia, Velino–Sirente,
  Val Roveto, the passes toward Foligno.
- For each section, calculate the **minimum safe height** from terrain, the polar, wind, the safety
  arrival height and the reachable checked landables.
- Compare with the data: the arrival heights the field actually used, who arrived low, who landed
  out, and the heights the fast pilots used.
- **Outcome:** a section card for each crossing: min safe / typical fast / top of useful band, with
  assumptions and sample size.

### Phase 4: Maps and day types
- Hotspot map (thermals by time of day and wind direction), outlanding and low-save clusters, danger zones
  (lee areas, firefighting exclusion zones, airspace).
- Classify each past day (wind, cloudbase, climb strength, sea-breeze/convergence) and search for
  **"days like tomorrow"**.
- Task-setting patterns: which turnpoints and areas are used in which weather, task lengths, AAT vs racing.
- **Outcome:** a local map viewer with layers, plus an analog-day search.

### Phase 5: Cockpit export (**MVP cockpit**)
- Export for the **LX9070** (primary) and WeGlide Copilot (if supported): checked landables, decision points with min/fast/max
  heights in the notes, and danger zones as custom airspace.
- **Outcome:** files loaded in the flight computer and checked on the ground in simulator mode.

### Phase 6: Test and learn
- Fly the files on spring flights at home. Load the PO's own flights and compare them with the top pilots
  on similar sections ("where did I lose time?").
- Adjust the margins from experience. Train in Rieti if possible, and check key landables in person.
- **Outcome:** a tested, trusted setup before the WGC.

### Phase 7: During the WGC (summer 2027)
- Each evening: load the forecast, find analog days, review the next task area. Each night: update the files.

## Proposed MVP cut
**MVP = Phases 1–3 + Phase 5** for the key crossings: data → processing → safety heights →
cockpit files. Hotspot maps, day types, task patterns and the comparison with the PO's own flights follow right after.

## Main risks
| Risk | Mitigation |
|---|---|
| Landables data incomplete or outdated | "Verified by PO" flag. Unverified fields are never used for safety heights. Check fields in person in Rieti |
| False confidence from statistics | Show the sample size, keep conservative defaults, and give the theoretical (terrain + polar) number priority over the historical one |
| Too few comparable Club-class flights | Include other classes, normalised by handicap, and mark them as such |
| SoaringSpot access or terms | Download politely, keep files for private use only, collect the link list via the browser if needed |
| Coarse weather history in the mountains | Prefer weather reconstructed from the flights themselves |
| Time pressure before the WGC | The MVP focuses on safety for the key crossings. Everything else is optional |
