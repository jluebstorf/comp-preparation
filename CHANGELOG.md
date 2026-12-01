# Changelog

All notable changes are recorded here, in user-facing language.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions: [SemVer](https://semver.org/).

## [Unreleased]

### Added
- `comp-prep task <file>` (spec 006, step 1, racing tasks): from the day's task file (SeeYou
  `.cup` with a task, or XCSoar `.tsk`) the tool joins the known routes into up to three ways
  around the task - most flown by fast pilots, safest, alternative - and labels each OK,
  CAUTION or UNSAFE with the reasons (UNSAFE: no reachable checked field, a trap, or a commit
  height only 1 climb in 10 reaches). It writes one PDF for the A5 kneeboard and the phone: per
  option a map page with the commit heights written on it and pages with every critical point
  (commit heights, points of no return, traps, stretches with few fields, final glide). Parts
  with no route data get a computed height, marked as such (ADR-0013). AAT comes in step 2.
- `comp-prep routes` also writes `data/routes/network.json` for `comp-prep task`.
- `comp-prep task` plans assigned area tasks (spec 006, step 2a): it suggests where to turn in
  each area - at climb areas, at the places where the fast pilots turned in past AATs, or at
  depth points - so that the task takes the minimum time + 5 minutes at your speed
  (`--speed 120`, default the fast pilots' typical past AAT speed, now 121 km/h). Per area the
  sheet shows a nearer and a farther turn with the minutes they save or add, their commit height
  and safety label, and when to be at the planned turn. The speed never changes a height.
  Ridge stretches come later (B-047).
- Task sheet maps: labels no longer cover each other. Each height, warning and name takes the
  nearest free spot around its point, joined to it by a thin line when moved; a climb area the
  route leaves twice shows one box with both heights.

### Changed
- Routes map in Google Earth: one label per climb area lists every route from there with its
  own commit height (e.g. "T5 → T2 2720 m · T4 3010 m · T9 3000 m") instead of one label per
  line; thinner lines; smaller arrows that point the way each route is flown, one arrow where
  lines end together; labels moved off danger symbols. The shared L'Aquila-Fucino corridor is
  readable again. No height changed.

### Added
- `comp-prep routes` (spec 005, step 2): routes between climb areas that 5+ pilots flew on 3+
  days, each with a calculated commit height (spec 004 engine, fields checked by you only), the
  point of no return, a trap warning, the pilots' observed heights and the usable fields along
  it; in Google Earth and `data/routes/routes.csv`.
- `comp-prep routes` (spec 005, step 1): maps from the 15 m flights for Google Earth
  (`data/routes/routes.kml`, plus CSV tables): where pilots glide (traffic), where they climb
  (thermals, 200 m or more, before and after the start apart) and where it went wrong
  (outlandings including engine saves, landings at other airfields, low saves measured above the
  valley floor), with clusters. Heights only from logs with a checked altitude (ADR-0011); what
  was left out is written into the maps. Thresholds in `routes/settings.toml`. Unchecked
  airfield positions are used only to tell where a past flight ended (ADR-0012).
- `comp-prep cards`: safety-height cards for six key crossings (Terminillo, Gran Sasso,
  Sibillini / Norcia, Velino-Sirente, Val Roveto, passes toward Foligno): minimum safe height
  (calculated with a pessimistic LS3 polar, headwind, 300 m arrival, 150 m terrain clearance and
  30 m GPS margin), typical fast height and top of the useful band from the 15 m flights, and
  warnings. GPS height above sea level (spec 004, ADR-0011). The crossing lines go to Google
  Earth (`data/cards/crossings.kml`) and come back with `--lines-from`; each crossing reports how
  many 15 m flights came near it or crossed it the other way.
- `comp-prep geo` reads the streckenflug.at outlanding-field catalogue (Kat A green, B yellow,
  C red). For now a rated field whose position the terrain confirms can be used for safety
  heights without your own check; it always says "rated by streckenflug.at YEAR, not checked by
  you". Old ratings (before 2015) carry a warning; `checked = unusable` vetoes a field (spec 003
  AC9-AC11, ADR-0010).
- `comp-prep geo`: loads the Copernicus terrain, the organisers' airspace and the organisers'
  turnpoints and landable fields into a local database, lists suspicious fields (impossible
  position, duplicate, stated elevation off the terrain, warning words, missing runway data) and
  keeps your list of checked fields in `landables/checked.csv`. Only fields you have checked are
  ever used for safety heights (spec 003, ADR-0008). A field listed twice can be used through the
  one entry you checked (ADR-0009). Each run shows the full path of the checked list it read.
- `comp-prep flights`: splits every matched flight log into climbs and glides, estimates the
  day's wind and climb tops from the flights, flags uncertain altitudes and engine use, and
  writes a page to check the numbers against SeeYou (spec 002).
- `comp-prep catalogue`: builds a local catalogue of Rieti competitions, task days and
  flights from SoaringSpot pages and flight logs you saved, with a summary and a clickable
  checklist of what is still missing (spec 001). Optional `--wingspan 15` filter.
- Project initialised: product brief, phased plan and backlog for WGC Rieti 2027 preparation;
  Python skeleton (`comp-prep` command) with quality gate and a guardrail that keeps flight data
  out of git.
