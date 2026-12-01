# Spec 006 · Task kneeboard: good routes and critical heights for the day's task

- **Backlog items**: B-038 (reshaped by the PO, 2026-12-01: "a daily task, the application
  calculates at least one good route, maybe 2 or more and then shows the critical parts of the
  task, like which heights where"); takes over B-019 (task briefing sheet) and the route part of
  B-030 (pre-flight planner)
- **Status**: Confirmed by the PO (2026-12-01); step 1 built 2026-12-01; step 2a (AC10-AC13) confirmed by the PO 2026-12-01, built 2026-12-01
- **Size**: XL, built in steps, each one useful on its own:
  - **Step 1 – racing tasks**: task file in, route options, critical points, safety labels,
    printable and phone-readable PDF.
  - **Step 2 – assigned area tasks (AAT)**: where to turn in each area, then as step 1
    (PO: "AAT will be very important"). **2a**: turn choices at climb areas, the fast pilots'
    past turn spots and depth points; **2b** (B-047, own spec): ridge stretches.
  - Later (not in this spec): weather (wind and lee B-037, cloudbase B-030).

## Summary (plain language)
On a competition morning the PO saves the day's task file into a folder and runs one command.
The tool joins the routes it already knows from past flights (spec 005: the glides between
climb areas, with their commit heights) into **one to three good ways around the task**. For
each way it picks out the **critical parts**: where you must be how high before leaving a climb
area, the points of no return, trap areas, and stretches with few usable fields. The result is
one PDF: a map sheet per route option plus a table of the critical points in large print. It
can be printed at A5 for the kneeboard and read on the phone.

The safety rules do not change. Every height is calculated by the spec 004 safety engine from
fields the PO has checked. A fast route that is unsafe is still shown, because the PO wants to
see it, but it is **clearly marked UNSAFE with the reason** (PO, 2026-12-01).

## User stories
- As the pilot, I want to give the tool the day's task file and get the good ways around it, so
  that I don't have to work out the route myself the night before or in the morning.
- As the pilot, I want to see for each way where I must be how high, so that I know the critical
  decisions before take-off.
- As the pilot, I want a fast but unsafe route to be shown and labelled unsafe with the reason,
  so that I know why the fast pilots took it and what the risk is.
- As the pilot, I want the same sheet on paper (A5 kneeboard) and on my phone.
- (Step 2) As the pilot, I want the tool to suggest where to turn in each AAT area, so that the
  route uses known climb areas and fits the task time.

## Acceptance criteria – step 1 (racing tasks)
1. **AC1 – Read the task file**
   Given a SeeYou `.cup` file with a task section, or a `.tsk` file, in the task folder
   (`data/tasks/`),
   when the PO runs `comp-prep task <file>`,
   then the tool reads the start, the turnpoints in order and the finish with their positions and
   observation zones (start line, cylinders, finish ring or line), and prints the task (type,
   legs, distance) for the PO to check against the briefing.
   Unhappy paths: a file without a task, an unknown turnpoint, a zone type it cannot read, or
   two tasks in one file → a plain error that names the problem; nothing is drawn. A turnpoint
   name that is in the task but not in the organisers' turnpoint file → a warning, its position
   from the task file is used.
2. **AC2 – Route options**
   Given the task and the spec 005 routes,
   when the tool searches for ways around the task,
   then it builds each option as a chain: start → climb areas joined by known routes → each
   turnpoint zone (in order, entered) → … → finish. It ranks the options by (a) how much of the
   task runs on known routes, (b) how many pilots, and how many fast pilots, used them, and (c)
   safety. It shows **at least one and at most three** options. Two options that share more than
   80 % of their path count as one.
3. **AC3 – Fastest option always shown**
   Given that the option the fast pilots used most is unsafe (AC5),
   then it is still one of the shown options, marked **UNSAFE** with every reason, and the
   safest option is shown next to it (PO, 2026-12-01).
4. **AC4 – Gaps without data**
   Given a part of the task where no known route runs (for example a turnpoint nobody turned in
   past competitions),
   then that part is drawn differently (dashed line) and labelled **"no route data"**. Its
   heights follow the rule the PO chooses in decision D1 (see "Decisions"). It never gets a
   number that looks the same as a number from observed routes.
5. **AC5 – Safety label per option** (rule B, PO 2026-12-01)
   Each option gets one label, worst part wins:
   - **UNSAFE** – any part has no usable field reachable (spec 005 "no field at the end"),
     a trap warning, or a commit height above the **90th percentile** of the climb tops in that
     climb area (only 1 climb in 10 gets that high; needs at least 10 known tops);
   - **CAUTION** – any part with a commit height above the **median** climb top (you need a
     better than average climb), "no route data" (not for the straight leg from the start line
     or the straight final glide: no route can end there; PO 2026-12-01), a field rated by streckenflug.at but not
     checked by the PO, fewer than 5 flights behind a height, climb tops unknown or too few to
     judge, terrain unknown;
   - **OK** – none of the above.
   The sheet lists every reason with the part of the task it applies to.
6. **AC6 – Critical points**
   For each option the sheet lists, in flying order, every point where a decision matters:
   - each climb area where a route starts: **commit height** (m MSL, GPS) in large print, the
     field it is based on, and the fast pilots' typical departure height in small print with
     the number of flights;
   - each point of no return;
   - each trap area and each stretch where the nearest usable field is more than a set distance
     away (default 20 km, in the settings file);
   - the **final glide**: the height needed at the last climb area to reach the finish with the
     spec 004 assumptions and the finish rules in the task file (finish height or ring).
   The same assumptions as spec 004 apply (LS3 polar 20 % worse, headwind, 300 m arrival, 150 m
   above terrain, 30 m GPS margin, no lift) and are printed in one line on every sheet.
7. **AC7 – The sheet**
   One PDF in `data/tasks/out/<date>-<task>.pdf`:
   - per option, an **A5 portrait map sheet**: terrain shading, the task (zones, legs), the
     route option, usable fields with names (checked by the PO; rated-only fields shown as such),
     airfields, danger clusters, and the commit heights written at their climb areas;
   - per option, an **A5 table sheet** with the critical points of AC6: each point's main line
     (place, what, height) in large print (at least 12 pt when printed at A5), the details
     below it (field, fast pilots' height) smaller; more pages if needed; readable on a phone;
   - a header with task name, date, option number, safety label, and the line "Planning aid
     only – never replaces the flight computer's live reach calculation or your judgement".
   It prints readably in black and white (safety labels are words, not only colours).
8. **AC8 – Runs on the PO's Mac, quickly**
   `comp-prep task <file>` reads the spec 005 routes and the geo database and writes the PDF in
   under one minute. If the routes or the geo database are missing or older than the flight
   database, it says which command to run first. Everything stays under `data/` (ADR-0007), no
   pilot names.
9. **AC9 – Checked against the past**
   For a set of past racing tasks from the catalogue (turnpoints rebuilt from the organisers'
   file, default: 5 tasks chosen by the agent and listed in this spec), the tool's top option is
   compared with what the fast pilots actually flew that day. The comparison is written to this
   spec before step 1 is called done. It is a plausibility check, not a pass/fail target.

## Acceptance criteria – step 2a (AAT) (confirmed by the PO 2026-12-01)
Words used: an **area** is an AAT turn area (a cylinder, or a sector with two sides, as the task
file says); a **turn choice** is a place in an area where the plan turns; the **planned
distance** is the task distance through the chosen turns (start, each turn, finish, centre to
turn to centre, as the organisers measure it); the **planned time** is planned distance ÷ speed.
The speed is used only for distance and time, **never for any height**: every height still
comes from the spec 004 engine exactly as in step 1.

10. **AC10 – Read AAT tasks and the day's speed**
    Given an AAT task file (`.cup` with areas and a task time, or `.tsk` of type AAT),
    when the PO runs `comp-prep task <file> [--speed <km/h>]`,
    then the tool reads every area with its full shape (cylinder radius; for a sector both
    sides and the radius) and the minimum time, and prints them with the speed it uses.
    Without `--speed` it uses the **typical AAT speed of the fast 15 m pilots** from past
    results (median of each past AAT day's top-5 speeds, now 121 km/h from 24 past AAT days) and says so.
    Unhappy paths: an AAT without a minimum time, a speed outside 50-200 km/h, or an area shape
    it cannot read → a plain error naming the problem; nothing is drawn.
11. **AC11 – Where to turn (turn suggestions)**
    Given the areas, the speed and the routes,
    then the turn choices in each area are (PO 2026-12-01: "we shouldn't only turn on climbs"):
    - the **known climb areas** inside it;
    - **where the fast pilots turned** on past AAT days, inside today's area (spots used by at
      least 2 fast flights, within 3 km of each other; often the end of a ridge or a valley),
      with how many flights turned there;
    - **depth points**: the area's nearest point to the route and the points at ¼, ½, ¾ and
      full depth along the line away from the previous and next turnpoints (inside the sector
      for a sector area), marked "computed" (heights as in D1).
    A turn choice that is not a climb area is reached and left by known routes where they pass
    within 3 km, otherwise by computed legs (dashed, "no route data"). The plan aims at a planned time of **minimum
    time + 5 minutes** (target): of all combinations of turn choices, an option uses one whose
    planned time is at or above the target and as close to it as possible (up to 15 minutes
    above counts as on target). Options are built as in AC2/AC3 (most flown by fast pilots,
    safest, alternative; at most three; 80 % overlap = one); everything in AC4-AC8 applies.
    If even the farthest turn choices are too short, the sheet says "**task ends early at this
    speed**: X min short - turn deeper than the known climb areas"; if even the nearest are too
    long, it says "**you finish late at this speed** even with the nearest turns".
12. **AC12 – Shorten and extend in the air**
    For each option the sheet has, per area, a small table with three rows - **nearer,
    planned, farther** (only those that exist): the climb area's name, how many km and minutes
    it adds or saves against the plan, its commit height and its safety label (an UNSAFE deep
    turn is shown, labelled, with its reasons). Below the plan's row: "**be here by h:mm after
    start** to finish on time" (planned distance to this turn ÷ speed). The numbers stay
    readable at A5 (main lines 12 pt) and in black and white.
13. **AC13 – Checked against the past**
    For 5 past AAT tasks of the 15 m class (chosen by the agent, listed in this spec), with
    each day's actual top-5 speed, the tool's suggested turns are compared with where the fast
    pilots actually turned (distance in km per area) and its planned distance with what they
    flew. Written to this spec before step 2 is called done; a plausibility check, not a
    pass/fail target.

## Out of scope (for now)
- Weather: wind and lee (B-037), cloudbase and forecast (B-030), day type (B-010).
- Live use in the air; loading the route into the LX9070 (B-007 cockpit files).
- Speed or time predictions beyond what AAT turn suggestions need.
- Classes other than 15 m (routes come from the 15 m flights, spec 005).
- A phone app: the phone shows the same PDF.

## Guardrail impact
| Concern | Impact | How it's handled |
|---|---|---|
| Reliability | **yes – worst outcome** | Heights only from the spec 004 engine and the PO's checked fields; unsafe options labelled UNSAFE with reasons; gaps labelled "no route data" (decision D1); assumptions printed on every sheet; disclaimer line |
| Privacy & data | low | Uses only spec 005 outputs (no pilot names); the PDF stays under `data/` |
| Cost | none | Local, €0; one PDF/map library (open-source licence checked when chosen) |
| Performance | low | One task against 104 routes: seconds |
| UX & scope | yes | One sheet design for paper and phone; B-019 and B-030 parts folded in |
| Security, compliance, irreversibility | none | Local tool, no new data sources |

## Decisions
- PO, 2026-12-01: input = task file (SeeYou `.cup` task or `.tsk`); racing tasks first, AAT
  second and very important; fast-but-unsafe routes shown and labelled unsafe; output for phone
  and paper; weather later.
- PO, 2026-12-01: spec confirmed; the UNSAFE / CAUTION / OK rule as in AC5; "few fields" = more
  than 20 km to the nearest usable field; 5 past racing tasks chosen by the agent for AC9.
- PO, 2026-12-01 (after the first run on 11 past tasks: with the median rule nearly every option
  was UNSAFE, because the conservative commit heights are often a few hundred metres above the
  median climb top): **rule B** - above the median climb top = CAUTION, above the 90th
  percentile = UNSAFE. Heights themselves unchanged.
- Agent, 2026-12-01: on the table page only each point's main line is 12 pt; details are
  smaller, so a 400 km task fits on 2-3 pages.
- Agent, 2026-12-01 (review round 1): a "safest" option nearly the same as option 1 but with a
  better label is shown as its own option; it is merged ("also the safest way found") only if
  it is not safer. AC2's ranking is read as a fixed order (most flown by fast pilots, safest,
  alternative), since AC3 needs the fast option and the safest side by side.
- PO, 2026-12-01 (QA review found that no option could ever be OK): the straight leg from the
  start line and the straight final glide are CAUTION only for their own reasons, not for "no
  route data" (no route can end at the start line or the finish). Their heights still come from
  the safety engine and are still marked "computed". A leg through a turnpoint stays CAUTION.
- **D1 – Gaps without route data**: PO, 2026-12-01: computed (option B): the spec 004 engine
  along the straight line of the gap, labelled "computed, no flights" (ADR-0013).

- PO, 2026-12-01 (step 2 rules, took the agent's suggestions): speed from `--speed`, default
  the fast pilots' typical past AAT speed; aim at minimum time + 5 min; turns only at known
  climb areas inside an area, else at its nearest point (no area centre); per area nearer /
  planned / farther with "be here by" times; check against 5 past AAT tasks.
- PO, 2026-12-01 (after "we shouldn't only turn on climbs; ridges can extend the route for
  free"): ridge lift is not calculated so far (only circling counts as a climb; heights assume
  no lift). Split: **step 2a** = AAT with wider turn choices (climb areas, the fast pilots' past
  turn spots, depth points), no ridges; **step 2b** = ridge stretches from the flights (B-047)
  as faster legs and turn choices, own small spec; never as height credit.

- PO, 2026-12-01 (map too crowded on long tasks, option B of three): heights stay on the
  map; each label takes the nearest free spot around its point (inside the map, covering no
  other label or labelled point), most important first (heights, then warnings, turnpoint
  names, AAT turn tags, PNR / few fields, field names); a label moved off its point gets a
  thin line to it; a height is never dropped, a field name is left out when there is no room.
  A climb area the way leaves twice gets one box with both heights in flying order.
  Review 2026-12-01: the line is dotted black with a white edge (unlike area outlines) and ends
  on a ring at a height's or warning's point; no line crosses a label or another line while a
  free spot exists; spots farther than about 12 mm are used only when nothing nearer is free;
  the two heights of one box read "1st ... / 2nd ..."; points of no return at one spot share
  one label ("PNR x2"); the header says "AAT planned ..." and "route ... km". No label sits
  nearer another height's point than its own (at least 9 pt from it), so a height cannot be
  read as another climb area's.

## Open questions (for the PO)
- None for step 1.
- None for step 2a.

## How step 1 reads the rules (built 2026-12-01)
- **Data**: `comp-prep routes` now also writes `data/routes/network.json` (climb areas with
  median and 90th percentile climb tops, routes with their typical paths, flights and fast
  pilots' heights, danger clusters; no names). `comp-prep task` recalculates every commit height
  from the fields usable *now*, so a field un-checked after `comp-prep routes` is never used.
- **Search**: nodes are the start, the climb areas and the finish; legs are known routes, gaps
  between areas up to 50 km apart (straight, "computed, no flights"), and turns through a
  turnpoint. A known route counts as reaching a cylinder turnpoint when its typical path enters
  the cylinder; other zone shapes are always flown through the turnpoint itself (longer, so
  conservative). After the last turnpoint, routes and gaps lead home; the leg into the finish is
  the final glide.
- **Options**: (1) most flown by fast pilots: shortest way, known routes up to 30 % cheaper by
  their share of fast flights, gaps 50 % dearer, safety ignored; (2) safest: UNSAFE legs 5x,
  CAUTION legs 1.3x dearer, every leg looked at is labelled from its commit height; (3)
  alternative: as (1) with (1)'s legs 50 % dearer. Options overlapping by more than 80 % (within
  3 km) count as one; when the safest equals option 1, option 1 says "also the safest way found"
  (no safer way exists with the known routes and checked fields).
- **Sheet**: per option an A5 map page (shaded terrain, task, route coloured by label, dashed
  where computed, commit heights in boxes, points of no return, fields within 15 km - checked
  ones filled, rated-only ones open - names within 5 km, outlanding clusters, 20 km scale bar)
  and table pages (UNSAFE reasons in full, CAUTION parts counted; one 12 pt line per decision
  point with its details and point of no return underneath; an entry never splits over pages).
- **Final glide and finish height** (review round 1): the final glide is at least the minimum
  finish height + the glide from the last climb area to the finish centre (no lift) + the GPS
  margin, rounded up. Read from an XCSoar `.tsk` (`finish_min_height`, MSL or above ground);
  SeeYou `.cup` files carry none, so the PO gives it with `--finish-min <m MSL>` when the
  briefing sets one. The sheet says on the final glide line which applies, or "no minimum
  finish height in the task file".
- **Way back** (review round 1): the commit line says "way back to X open the whole way", or a
  point of no return follows it, or a "NO way back" line (no usable field near the climb area in
  reach, or out of reach already at the commit height) - never nothing.
- **Sheet words** (review round 1): every line that is not OK carries the word CAUTION or
  UNSAFE and its reasons; computed heights say "computed" on the line and "*" in a dashed box on
  the map (C / U for the label); the file name and header carry the date the sheet was made.
- **Speed**: 13-23 s per past racing task on the PO's Mac (11 tasks).

## How step 2a reads the rules (built 2026-12-01)
- **Data**: `comp-prep routes` now writes `network.json` format 3 with the fast pilots' **turn
  spots** (each past AAT turn = the fix inside the area, after the start and the turn before,
  that makes the longest way from the previous turn to the next area's centre, as the scorer
  picks it; turns of 2+ fast flights within 3 km of the busiest one form a spot, its position
  their mean; 74 spots from 482 turns) and the **typical AAT speed** (median over past AAT days
  of each day's top-5 15 m speeds: 121 km/h from 24 days). No flight ids or names.
- **Areas**: cylinders, sectors with both sides (SeeYou Style 0, XCSoar Sector /
  AnnularSector with an inner radius) and SeeYou symmetric sectors (opened away from both
  legs). Other shapes (lines, keyholes, sectors turned "to next / previous / start") are refused
  with a plain message. The command prints each sector's sides to check against the briefing.
- **Sector direction** (review 2026-12-01): SeeYou's A12 points from the sector back to the
  point, so a fixed sector opens towards A12 + 180; the catalogue's "Radial1=120, Radial2=300"
  is the arc clockwise from Radial2 to Radial1. Both were checked on the one real Rieti sector
  (2025-08-07, 070Petogna, A12=210): all 19 pilots' logs turn in the half around 30 deg.
  "R2=0m" (always written by SeeYou) means no second zone.
- **Turn choices**: climb areas inside, turn spots inside, depth points at 0, 1/4, 1/2, 3/4 and
  full depth along the line away from both legs (a sector: along its middle). A known route
  "turns" at a choice when it passes within its distance to the area's edge, at most 3 km (so
  it really is inside the area; at the edge only flying through the choice counts); otherwise
  the plan flies through the choice (computed, dashed). Planned distance and times assume the
  turn at the choice itself.
- **Fitting the time**: every combination of choices (thinned to 400,000 if needed, busiest
  places and depth points kept) gets its planned distance (start, turns, finish centre to
  centre). On target = planned time from minimum time + 5 min to 15 min above that. The six on
  target built most on flown places (turn spots, then climb areas with routes, other climb
  areas, depth points) are planned with the step 1 planner, each turn a small cylinder; options
  are picked over all six (most flown by fast pilots, safest, alternative) and merged as in step
  1. If none of the six can be reached, the next best (nearest to the time window, up to 30) are
  tried six at a time, and the sheet says so ("the turns that fit the time best cannot be
  reached ..."). The heights are exactly the step 1 engine's: a test checks the AAT legs
  against a racing task with the same turns.
- **Shorten / extend**: per area the nearer and farther choice that changes the planned time by
  at least 5 min (the smallest such change), planned again with the other turns kept and with
  the same search as the option itself (fast, safest or alternative); the row
  shows km and minutes, the highest commit height of the legs into and out of the turn, and the
  worst label of those legs with its reasons. "Be here by" = planned distance from the start to
  the turn / speed.
- **Sheet**: header line with the planned distance and time; the map draws the areas (sectors as
  wedges), a star at each planned turn and open diamonds at the nearer / farther choices; the
  table pages start with the AAT plan and one block per area (main lines 12 pt).
- **Speed**: 24-48 s per past AAT task on the PO's Mac (5 tasks with 4-6 areas).

## Check against the past (AC13, 2026-12-01)
Five past AAT tasks of the corsa class, rebuilt from the catalogue, each planned with that day's
real top-5 speed. "Turn distance" = how far option 1's turn is from the fast pilots' turns in
each area (median, in task order).

| Task | Speed (top 5) | Fast pilots | Planned km (option 1) | Fast pilots flew km (median) | Turn distance per area, km | Option 1 label |
|---|---|---|---|---|---|---|
| 2025-08-07 T4 | 134 km/h | 4 | 392 | 404 | 6, 1, 6, 10 | UNSAFE |
| 2025-08-09 T6 | 123 km/h | 4 | 381 | 394 | 2, 9, 15, 1, 4, 1 | UNSAFE |
| 2026-08-06 T2 | 141 km/h | 7 | 393 | 394 | 10, 10, 7, 2 | UNSAFE |
| 2026-08-11 T7 | 154 km/h | 7 | 438 | 452 | 16, 0, 3, 7, 7, 2 | UNSAFE |
| 2026-08-18 T1 | 124 km/h | 5 | 342 | 367 | 19, 8, 6, 5, 12 | CAUTION |

(Run again after review round 1: sector direction corrected, edge turns flown through.)

Reading: at the day's real speed the plan's distance is 0-7 % shorter than what the fast pilots
flew (they finish a little after the minimum time, the plan aims at +5 min), and most planned
turns lie within about 10 km of where the fast pilots turned; a few areas differ by 12-19 km
(the plan prefers a turn spot or climb area with known routes; the fast pilots went elsewhere
that day). Most options are UNSAFE for the same reasons as in step 1 (few checked fields, high
commit heights on a few routes); B-034 helps here too.

## Check against the past (AC9, 2026-12-01)
Five past racing tasks of the corsa class (the 15 m pilots), turnpoints and zones from the
catalogue. "Near" = within 5 km.

| Task | Fast pilots | Option 1 (label, km, on known routes) | Option 1 near a fast pilot | Fast pilots' tracks near option 1 (median) |
|---|---|---|---|---|
| 2025-08-11 T7 | 2 | UNSAFE, 502 km, 65 % | 91 % | 84 % |
| 2026-08-09 T5 | 8 | UNSAFE, 449 km, 41 % | 98 % | 74 % |
| 2026-08-13 T8 | 7 | CAUTION, 451 km, 63 % | 98 % | 76 % |
| 2026-08-19 T2 | 5 | UNSAFE, 354 km, 43 % | 77 % | 57 % |
| 2026-08-22 T4 | 4 | UNSAFE, 390 km, 65 % | 92 % | 70 % |

Reading: option 1 runs where the fast pilots actually flew (77-98 % of it), and covers most of
their tracks (57-84 %). Most options are UNSAFE because of one or two legs: a turnpoint far
from any field checked by the PO (no usable field reachable from below 4,000 m), or a high
commit height on routes like R104 (L'Aquila) and R75 that only 1 climb in 10 reaches. On
2026-08-19 a CAUTION "safest" option exists (392 km instead of 354 km). More checked fields
(B-034) turn many of these UNSAFE legs into CAUTION or OK directly.

## Test mapping (filled in after build)
| AC | Test(s) | Status |
|---|---|---|
| AC1 | `test_task_file.py` (cup and tsk tasks, zones, units, Point lines, AAT, 19 refusals), `test_task_run.py::test_turnpoint_missing_from_the_organisers_file_is_warned`, `test_bad_task_file_writes_nothing` | ✅ |
| AC2 | `test_task_planner.py::test_option_follows_known_routes_and_reaches_the_turnpoint_on_a_route`, `test_turnpoint_off_every_route_is_flown_through_its_centre_with_no_route_data`, `test_alternative_differs_from_the_first_option_or_is_dropped`, `test_no_option_when_a_turnpoint_is_beyond_every_gap` | ✅ |
| AC3 | `test_fast_unsafe_option_is_shown_with_the_safest_beside_it`, `test_safest_equal_to_fast_is_said_on_the_one_option`, `test_options_keep_a_safer_twin`, `test_nearly_the_same_but_safer_way_is_kept_as_its_own_option` | ✅ |
| AC4 | `test_turnpoint_off_every_route_...`, `test_gap_without_route_data_is_at_least_caution`, `test_critical_points_in_flying_order_with_final_glide` ("computed, no flights") | ✅ |
| AC5 | `test_option_on_known_routes_with_checked_fields_is_ok`, `test_final_glide_through_a_turnpoint_without_route_data_stays_caution`, `test_known_route_with_checked_field_below_the_median_top_is_ok`, `test_commit_above_the_median_climb_top_is_caution`, `test_commit_above_the_90th_percentile_climb_top_is_unsafe`, `test_too_few_tops_for_a_90th_percentile_is_said`, `test_unknown_climb_tops_are_caution`, `test_trap_is_unsafe`, `test_no_reachable_field_is_unsafe`, `test_field_not_checked_by_the_po_is_caution`, `test_route_with_few_flights_is_caution`, `test_unknown_terrain_is_caution`, `test_option_label_is_the_worst_leg`, `test_quick_label_matches_the_full_label_and_is_cached` | ✅ |
| AC6 | `test_commit_height_on_a_known_route_is_the_safety_engine_number` (oracle 1800 m), `test_final_glide_height_without_a_finish_minimum_is_the_engine_number` (oracle 900 m), `test_minimum_finish_height_raises_the_final_glide` (oracle 1700 m), `test_minimum_finish_height_above_*`, `test_way_back_*`, `test_no_field_near_the_start_*`, `test_start_field_out_of_reach_*`, `test_point_of_no_return_appears_when_the_start_field_goes_out_of_reach` (oracle 30 km), `test_critical_points_*`, `test_few_fields_*`, `test_routes_step2.py::test_commit_height_without_the_return_part_is_the_same_number` | ✅ |
| AC7 | `test_task_run.py::test_command_prints_the_task_and_options_and_writes_one_pdf` (dated name), `test_task_sheet.py` (label words, reasons, computed marks, date, disclaimer, assumptions); layout checked by eye on real tasks (map and table pages) | ✅ |
| AC8 | `test_task_run.py` (missing / older network, changed checked list, unreadable database, missing terrain and wind, output folder guard); 13-23 s on real tasks | ✅ |
| AC9 | table above (script run on the PO's Mac, not a unit test: needs the real flights) | ✅ |
| AC10 | `test_task_run.py::test_aat_prints_areas_speed_turns_and_writes_a_pdf`, `test_aat_without_a_speed_uses_the_typical_past_speed`, `test_aat_refusals_write_nothing` (no minimum time, speed outside 50-200, unreadable area), `test_aat_without_any_speed_asks_for_one`; `test_task_file.py` (fixed / symmetric sectors, keyhole, XCSoar Sector / AnnularSector / MatCylinder, refusals); `test_task_aat.py` (areas: depth line, sector sides, symmetric sector, refusals, room to the edge); `test_routes_turns.py::test_typical_aat_speed_*`, `test_network_file_keeps_turn_spots_and_speed_without_flight_ids` | ✅ |
| AC11 | `test_task_aat.py::test_turn_choices_are_climb_areas_turn_spots_and_depth_points`, `test_fit_prefers_flown_places_among_the_turns_on_target`, `test_fit_says_when_the_task_ends_early_or_late`, `test_planned_distance_is_centre_to_turn_to_centre`, `test_aat_turns_at_a_climb_area_and_its_heights_are_the_racing_planner_heights` (oracle 1400 m), `test_a_faster_speed_plans_deeper_turns_never_other_heights`; `test_routes_turns.py` (turn = deepest fix, order, start, sector sides, spots, only fast flights); `test_task_run.py::test_aat_too_short_for_the_speed_says_so` | ✅ |
| AC12 | `test_task_aat.py::test_planned_row_says_when_to_be_at_the_turn` (oracle 0:23), `test_nearer_and_farther_change_the_time_by_at_least_five_minutes`, `test_small_area_has_no_nearer_or_farther_turn`; `test_task_sheet.py::test_aat_table_shows_plan_time_and_per_area_nearer_planned_farther` (12 pt), `test_aat_note_is_in_capitals_and_marked`, `test_aat_header_says_the_planned_distance_and_time`, `test_aat_sheet_with_a_sector_area_is_written`; map marks checked by eye on a real task | ✅ |
| AC13 | table "Check against the past (AC13)" (script run on the PO's Mac) | ✅ |
