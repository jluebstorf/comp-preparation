# Spec 006 · Task kneeboard: good routes and critical heights for the day's task

- **Backlog items**: B-038 (reshaped by the PO, 2026-12-01: "a daily task, the application
  calculates at least one good route, maybe 2 or more and then shows the critical parts of the
  task, like which heights where"); takes over B-019 (task briefing sheet) and the route part of
  B-030 (pre-flight planner)
- **Status**: Confirmed by the PO (2026-12-01)
- **Size**: XL, built in steps, each one useful on its own:
  - **Step 1 – racing tasks**: task file in, route options, critical points, safety labels,
    printable and phone-readable PDF.
  - **Step 2 – assigned area tasks (AAT)**: where to turn in each area, then as step 1
    (PO: "AAT will be very important").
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
     better than average climb), "no route data", a field rated by streckenflug.at but not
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

## Acceptance criteria – step 2 (AAT), detailed before step 2 starts
10. **AC10 – Turn suggestions in AAT areas**
    Given an AAT task with its areas and minimum time,
    the tool suggests where to turn in each area: at known climb areas inside it, so that the
    whole task fits the minimum time at the fast pilots' typical speed on those routes (from
    spec 005), with at most three options as in AC2; everything in AC3-AC8 applies.
11. **AC11 – Shorten and extend**
    The sheet shows, per area, the nearer and farther turn choices, so that the PO can shorten
    or extend in the air, each with its commit height.
    (Exact rules agreed with the PO before building step 2.)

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
- **D1 – Gaps without route data**: PO, 2026-12-01: computed (option B): the spec 004 engine
  along the straight line of the gap, labelled "computed, no flights" (ADR-0013).

## Open questions (for the PO)
- None for step 1.

## Test mapping (filled in after build)
| AC | Test(s) | Status |
|---|---|---|
