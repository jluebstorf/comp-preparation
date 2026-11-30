# vibe-templater

**A starting point for building real applications with Claude Code — for product owners
without a technical background.**

You describe *what* you want. The agent works like a careful senior engineering team: it asks
precise questions, shows you options with benefits, risks, costs and a reasoned recommendation,
and builds behind guardrails that it cannot skip.

---

## Quick start

1. On GitHub, click **"Use this template" → "Create a new repository"**.
2. Open the new repository in Claude Code (terminal, desktop app, or claude.ai/code).
3. Type **`/kickoff`** and describe your idea.
4. Answer the agent's questions (it asks in small numbered rounds, with suggested answers).
5. Confirm the product brief and pick a stack from the options it presents.
6. Then build feature by feature with **`/feature`**, and manage your wishes with **`/backlog`**.

**Requirements**: `git` and `python3` on the machine where Claude Code runs (the guardrails are
small Python scripts). Cloud sessions on claude.ai/code already have both.

## Your commands

| Type this | What happens |
|---|---|
| `/kickoff` | Interview about your idea → product brief → stack & hosting options → project setup |
| `/feature` | Ask for a feature: questions → written spec for your OK → build → test → review → report |
| `/backlog` | Add wishes, see what's next, change priorities ("move B-007 to the top") |
| `/status` | Plain-language report: shipped, in progress, next, risks, costs |
| `/audit` | Full health check: security, dependencies, tests, performance, accessibility, privacy |
| `/release` | Pre-flight checks → your approval → deploy → verify (rollback if needed) |
| `/explain` | Explains anything in plain language |
| `/challenge` | Pokes holes in an idea before anything is built: fit, risks, alternatives, recommendation |

You can also just talk normally ("I want users to be able to invite colleagues"); the agent picks
the right workflow.

## How the agent works for you

```
You ask → it clarifies → you confirm the written spec → it presents decisions with options
→ you choose → it builds → automated checks + independent reviewers → plain-language report
```

- **It asks before significant decisions**: anything touching security, privacy, cost,
  reliability, performance, legal/compliance, user-visible behaviour, or hard-to-undo choices.
  Everything else it decides itself and writes down.
- **Every decision comes with options**: benefits, risks, monthly cost, effort, reversibility
  and a recommendation with reasoning. Decisions are recorded in `docs/decisions/`.
- **It scales to your project**: from a personal library (Tier 0) to a business app with
  thousands of users (Tier 2–3). Rigor and costs match the tier.
- **It knows what must never happen**: during `/kickoff` you name the worst outcome (e.g. "charge
  a customer twice"). The most important rules become automated tests, so the agent can't put code
  in the wrong place or ship a page without access control.
- **Large features get a team**: a lead agent splits the work into cards, runs up to four coder
  agents in parallel, and has every card checked by an independent code reviewer before the whole
  feature is reviewed again.
- **Reviews always end**: how many reviewers check a change depends on its risk (more for anything
  touching the worst outcome, logins, personal data or payments). Only serious findings hold the
  work; small ones go to your backlog. Each reviewer gets at most two rounds; after that the agent
  decides what's left and tells you why, except a critical finding, which always comes to you.

## Where things live

| What | Where |
|---|---|
| Your product brief (goals, users, scale, budget, compliance) | `docs/product/brief.md` |
| Your backlog (you own the order) | `backlog/BACKLOG.md` |
| Feature specs you confirmed | `docs/specs/` |
| Decisions and why they were made | `docs/decisions/` |
| What shipped | `CHANGELOG.md` |
| Agent rules | `CLAUDE.md` |
| Agent know-how (skills) | `.claude/skills/` |
| Independent reviewers and coder agents | `.claude/agents/` |
| Folder-specific rules (loaded only where they apply) | `.claude/rules/` |
| Automatic guardrails | `.claude/hooks/`, `.claude/settings.json` |
| The quality gate | `scripts/verify` |
| Automated checks on GitHub | `.github/workflows/ci.yml` |

## The guardrails: what is enforced, and what isn't

**Enforced automatically** (the agent cannot skip these; each is covered by tests in `tests/hooks/`):
- Secret files (`.env`, keys, credentials) cannot be read, written, printed or committed.
- Code containing API keys, private keys or database passwords cannot be written or committed.
- Destructive commands are blocked: wiping folders, force-pushing, bypassing checks, pushing
  directly to `main`.
- Risky actions need **your confirmation**: deployments, publishing, infrastructure changes,
  destructive database commands, changes to the guardrails themselves.
- The agent cannot finish a task while the quality gate (`scripts/verify`) fails without
  telling you.
- Weakening tests (skipping them, switching off checks) triggers a warning that the agent has to
  justify to you. This includes code written by the coder agents in team mode.
- **Review limit**: after 12 review runs in one session, every further review run asks you first,
  so a review loop can't run for hours unnoticed. Change the number in `.claude/settings.json`
  (`"env": {"VIBE_MAX_REVIEWS_PER_SESSION": "12"}`). See [ADR-0004](docs/decisions/0004-review-by-risk-in-two-rounds.md).
- Starting, approving or re-running deployments on GitHub, and changing its environments, secrets
  or variables, are your buttons: the agent has to ask.
- On GitHub, CI runs the quality gate and a secret scan of the full history. A dependency review
  (new vulnerable or AGPL-licensed packages in a pull request) is available but **turned off by
  default**, because GitHub offers it for private repositories only with paid Advanced Security;
  see "Optional: dependency review" below.
  Third-party GitHub Actions are pinned to exact versions.
- After `/kickoff`, the app's own guardrail tests (architecture boundaries, an access-control matrix
  covering every page, security rules, database query limits) run in the quality gate.

**Guided by instructions** (followed very reliably, but not mechanically enforced): asking
questions, presenting options, writing specs, running reviewers, documentation. The independent
reviewer agents and CI exist to catch what slips through.

**Honest limits**: no setup makes software 100% bug-free or an agent 100% reliable. The goal is
defence in depth, so that a mistake has to get past several independent layers before it reaches
your users. The agent is not a lawyer: for privacy policies, terms, or regulated industries it
tells you when to get professional advice.

## One-time GitHub setup (recommended, 5 minutes)

The agent will walk you through these after `/kickoff`:
1. **Settings → Rules → Rulesets** (or *Branches*): protect `main`. Require a pull request and
   require the CI checks to pass. Block force pushes.
2. **Settings → Code security**: enable Dependabot alerts, Dependabot security updates, and
   secret scanning with push protection.
3. For personal Tier 0 projects where pull requests feel like overhead, you can allow direct
   pushes to `main` by adding `"env": {"VIBE_ALLOW_PUSH_TO_MAIN": "1"}` to `.claude/settings.json`.

## Optional: dependency review (off by default)

The CI job `Dependency review` checks every pull request for newly added packages with known
high-severity vulnerabilities or AGPL licences. It is **switched off** in this template
([ADR-0003](docs/decisions/0003-dependency-review-off-by-default.md)): on private repositories
GitHub supports it only with paid GitHub Advanced Security, and without it the job fails.

**Without it you are still covered for vulnerabilities**: the dependency audit in
`scripts/verify` (added during `/kickoff`, e.g. `npm audit` or `pip-audit`) runs on every push and
pull request, and Dependabot alerts (free) warn about vulnerable packages already in use.
Licences are checked during `/audit`.

**To turn it on** (public repository, or Advanced Security enabled for this repository):
1. Settings → Code security → enable **Dependency graph** (and Advanced Security if private).
2. Settings → Secrets and variables → Actions → **Variables** → *New repository variable*:
   name `DEPENDENCY_REVIEW`, value `true`.
3. The job runs on the next pull request. To turn it off again, delete the variable.

## Maintaining the template itself

- `scripts/verify` runs the guardrail tests and the template validator; CI runs it on every push.
- Changing a guardrail requires an ADR (see `docs/decisions/0001-…`).

---

## Your application

**comp-prep** is a personal analysis tool (private repository) that learns from past gliding
competitions in Rieti to prepare one club-class pilot for WGC Rieti 2027, safety first. It
produces preparation material and files for the LX9070. See `docs/product/brief.md` and
`docs/product/plan.md`.

### Run (Mac)
1. Install uv once: `curl -LsSf https://astral.sh/uv/install.sh | sh` (or `brew install uv`).
2. In the repository folder: `uv sync`, then `uv run comp-prep --version`.

### Build the competition catalogue (spec 001)
1. Save SoaringSpot pages in your browser into `data/inbox/<competition>/pages/` (one folder per
   competition, e.g. `data/inbox/cim-2026/`): the Tasks & results overview, the Pilots page, each
   Daily results page and, once per distinct task, the Task page. File names don't matter.
2. Download flight logs into `data/inbox/<competition>/igc/` and **keep SoaringSpot's file names**
   (e.g. `68F_LEO.igc`); the tool matches them by that name.
3. Run `uv run comp-prep catalogue` (add `--wingspan 15` to count and list only 15 m gliders).
4. Read the summary. Open `data/catalogue/missing.html` for clickable links to what is still
   missing. Fix any file listed under "SKIPPED"; the command fails while any file is skipped.

The catalogue is `data/catalogue/catalogue.duckdb`. It is rebuilt from the inbox on every run, so
adding pages never creates duplicates. The tool never connects to the internet.

### Process the flights (spec 002)
Run `uv run comp-prep flights` after the catalogue. It splits every matched flight log into
climbs and glides and estimates the day's wind and climb tops; results go to
`data/flights/flights.duckdb`. To check the numbers against SeeYou for flights you know:
`uv run comp-prep flights --compare 68F_TM.igc 68F_MS.igc`, then open `data/flights/compare.html`.

### Terrain, airspace and landable fields (spec 003)
Run `uv run comp-prep geo`. It reads the newest organisers' waypoint file (.cup) and airspace file
from `data/inbox/*/downloads/`, downloads the Copernicus terrain tiles once (about 1.3 GB into
`data/terrain/`; later runs work offline, or force that with `--offline`), checks every point and
writes `data/geo/geo.duckdb` plus a list of suspicious fields in `data/geo/suspicious-fields.html`
(and `.csv`).

Your list of checked landable fields is `landables/checked.csv` (committed; open it in Numbers or
Excel). Every field starts as `checked = no`. After you have checked a field yourself, set
`checked` to `yes`, add the date in `checked_on` and anything you found in `notes`, save, and run
`comp-prep geo` again. A field is used for safety heights only without a blocking finding
(impossible position, duplicate, unknown terrain height) and if you marked it `yes`, or, for now,
if streckenflug.at rates it and its position is confirmed by the terrain (see below). Set
`checked` to `unusable` to keep a field out whatever its rating (`no` just means "not checked
yet"). If the organisers later move
a field by more than 100 m or change its elevation by more than 20 m, it goes back to `re-check`.
A field listed twice (e.g. RIETI and 000RietiFin): mark only the one entry you checked as `yes`;
the other stays out. If you mark both, neither is used.
After each run, check the line "Checked list read and written: <full path>": it must be the file
you edited.
Write corrections (e.g. "real elevation 120 m") in `notes`; do not change the position or
elevation columns, or the field goes back to `re-check` on the next run.

**streckenflug.at ratings (ADR-0010).** Put the catalogue you downloaded from streckenflug.at
(`.cupx`) into a folder `data/inbox/streckenflug-YYYYMMDD/` (git-ignored: its terms allow private
use only, no copying or passing on). The newest such folder is used, or choose a file with
`--ratings`. Kat A = green, Kat B = yellow (caution), Kat C = red (emergency only). An organisers'
field takes the rating of a catalogue field within 300 m; other catalogue fields are added as
fields of their own. A rating stands in for your check only if the catalogue's elevation agrees
with the terrain within 50 m. Ratings before 2015 are used with a warning. The summary line
"Usable for safety heights" says how many fields are usable and on which basis.

Terrain: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH
2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

### Safety-height cards (spec 004)
Run `uv run comp-prep geo` first (terrain and usable fields), and `uv run comp-prep flights` for
the observed heights; then `uv run comp-prep cards`. It writes `data/cards/cards.html` (print it
for the kneeboard, A5) and `data/cards/cards.csv`. All heights are **GPS height above sea level,
as on your LX9070** (ADR-0011).

- The crossings are in `sections/sections.csv`: name, start and end point, corridor width. The
  first six were drawn by the agent; correct them in Google Earth: open
  `data/cards/crossings.kml` (written by every run), drag the ends of each line (or add a new
  line; it is flown from its first to its last point; drag a new line into the "Key
  crossings" folder, or it is not saved with the file), save it as KML (not KMZ) (File → Save → Save Place
  As…, type KML), then run `uv run comp-prep cards --lines-from <saved file>.kml`. Lines are
  matched by name; a crossing missing from the file is kept (delete it in the CSV).
- The summary line of each crossing says how many 15 m logs were read, how many came into the
  corridor and how many crossed it the other way: if "used" is 0, this shows why.
- The assumptions are in `sections/assumptions.toml`: LS3 polar (XCSoar polar list) with sink
  20 % worse, headwind (75th percentile of past days, at least 15 km/h), 300 m above the field,
  150 m above the terrain all the way, 30 m GPS margin. Change a value and run again.
- **Minimum safe** is calculated (terrain + polar + wind + margins + usable fields), never taken
  from other pilots' flights. "NO SAFE GLIDE" means no usable field is reachable from part of the
  crossing. **Typical fast** and **top of band** come from the fastest third of the 15 m flights,
  with the number of flights behind them.

### Maps and routes from the 15 m flights (spec 005)
Run `uv run comp-prep catalogue`, `uv run comp-prep flights` and `uv run comp-prep geo` first;
then `uv run comp-prep routes`. Open `data/routes/routes.kml` in Google Earth; the layers can be
switched on and off:

- **Traffic**: 1 km squares the 15 m pilots glided through after their start (how many flights,
  how many of them fast: fastest third of the day). The map shows squares with 30 or more flights
  (yellow -> red); squares with 10-29 flights are a faint layer (off by default);
  `traffic.csv` lists all from 3.
- **Thermals** (off by default, switch them on): dots where climbs of 200 m or more started,
  light blue (weak) -> purple (strong climb), with median top (GPS) and usual time; dots from
  5 flights, fewer in their own layer. Climbs before the start are a separate layer.
- **Danger**: outlandings (field landings and engine saves), landings at another airfield, and
  low saves (below 300 m above the valley floor, away from airfields). Big markers are clusters
  within 3 km.

What was analysed and what was left out is in `data/routes/summary.txt` and in the KML
description. **An empty area means no recorded event, not a safe area.** Heights are GPS heights
above sea level and only come from logs with a checked altitude (ADR-0011). The thresholds are in
`routes/settings.toml`. The files contain other pilots' flights: they stay in `data/` and are not
for sharing.

**Routes** (layer "Routes", cyan; orange = trap warning): glides between two climb areas (8 km)
that at least 5 pilots flew on at least 3 different days. Routes flown by 10 or more pilots are
shown at first; the others are in the layer "more routes" (off). The label (a quarter of the way
along the route) gives the route number, start and end area (e.g. "R17 T1→T5") and the commit
height **at its start**; an arrow at the end shows the way it is flown. Points of no
return are a layer of their own (off). Click a route or its label for:
- **commit height** at its start (GPS): calculated like the cards (LS3 polar 20 % worse,
  headwind, 300 m above the field, 150 m above the terrain, 30 m GPS margin, no lift) along the
  typical path and on to the best usable field (checked by you), at any distance; the field and
  its distance from the route's end are named. Never taken from other pilots;
- **point of no return**: where, from the commit height and without lift, the start area's best
  field goes out of reach (layer "points of no return");
- **trap warning**: no usable field can be reached from the end, or 20 % or more of the route's
  pilots (at least 3) landed out within 20 km after it;
- what the pilots did (fast pilots' start and arrival heights, how many reached the end), with
  the number of flights; and the usable fields along the route (layer "Usable fields").
The same numbers are in `data/routes/routes.csv`.

### Test
`scripts/verify` runs everything: format, lint, type check, tests (coverage ≥ 85%) and the
dependency audit.

### Data
Saved SoaringSpot pages (`data/inbox/*/pages/`) and Downloads files (`data/inbox/*/downloads/`) are
committed to this private repository (ADR-0007), so the agent can check rules against real data.
Flight logs (`.igc`), the catalogue database and everything else in `data/` stay on your Mac only;
a guardrail test fails if they are committed. Keep this repository private.

### Deploy
Nothing to deploy: the tool runs locally. Cockpit files are exported to `exports/` (git-ignored) and copied to
the LX9070.

### Guardrails
- `tests/guardrails/test_no_flight_data_in_git.py`: no flight logs or pilot data in git.
- `tests/guardrails/test_landables_only_via_safety_function.py`: landable fields reach safety
  calculations only through the one function that keeps unchecked and unrated fields out
  (ADR-0008, ADR-0010).
