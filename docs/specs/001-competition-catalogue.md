# Spec 001 · Competition catalogue from saved SoaringSpot pages

- **Backlog item**: B-002
- **Status**: Confirmed by PO (2026-11-29)
- **Size**: M

## Summary (plain language)
SoaringSpot blocks automated downloads (a "prove you're human" check in front of every page), so
the catalogue is built from pages the PO saves in their own browser. The PO puts the saved pages
in one folder; one command reads them and builds a local catalogue of every competition, class,
task day and flight, with glider, handicap, result and the link to each flight log. It also
produces a checklist of the daily pages that still need saving. Nothing is fetched from the
internet, and nothing with pilot names goes into git.

Start: CIM and CCR 2025 and 2026 (PO's choice, closest to how 2027 tasks will be set), 15 m
gliders first. More years can be added at any time by saving more pages and running the command
again.

## Where the PO puts the files
One folder per competition, under `data/inbox/` (git-ignored, so these folders exist only on the
computer, never on GitHub; the command creates them on first run):

```
data/inbox/
  cim-2026/
    pages/       saved SoaringSpot pages (results overview, pilots, daily results), any file names
    igc/         flight logs downloaded from the daily results pages, any file names
    downloads/   files from the Downloads tab (turnpoints .cup, airspace, bulletins, handicap lists)
  ccr-2026/ ...
```

The tool recognises each page's type by its content, so pages need no renaming or sorting.

## User stories
- As the pilot, I want one command that turns my folder of saved SoaringSpot pages into a
  catalogue, so that every later analysis starts from a complete, consistent list of flights.
- As the pilot, I want a checklist of the daily result pages I still have to save (as clickable
  links), so that I don't miss days or save pages twice.
- As the pilot, I want a short summary (competitions, classes, days, flights, by year and class),
  so that I can see at a glance how much data is behind later numbers.

## Acceptance criteria
1. **AC1 – Read competitions and classes**
   Given saved results-overview pages for one or more competitions in the input folder
   When I run `comp-prep catalogue <folder>`
   Then the catalogue holds each competition (name, year, SoaringSpot address) with its classes
   and every task day listed (class, task number, date).
2. **AC2 – Read pilots**
   Given a saved pilots page for a competition
   When I run the command
   Then each pilot entry holds class, competition number, name, glider type and handicap.
   Handicaps are stored exactly as shown together with their scale, because classes use
   different scales (e.g. Corsa "110.5" vs Club "1.062"); they are never mixed in one number.
3. **AC3 – Read daily results**
   Given a saved daily results page
   When I run the command
   Then each flight row holds: competition, class, task number, date, pilot, glider, handicap,
   rank, speed (km/h), distance (km), points, whether the result is a landout/no-finish where the
   page shows it, DNF/DNS status, penalty notes, and the address of the flight log (IGC) if
   present. Per day it stores: task type (Racing Task / Assigned Area Task), task distance (for
   AAT: minimum / maximum / nominal), task duration (AAT), the turnpoint names in order, and
   whether the task was cancelled ("No task" days and struck-through tasks are recorded as such,
   with no flights).
4. **AC4 – Checklist of missing daily pages**
   Given overview pages are saved but some daily pages are not
   When I run the command
   Then it writes a local page (`data/catalogue/missing.html`) with one clickable link per missing
   daily page, grouped by competition and class, and the summary prints how many are missing.
5. **AC5 – Summary**
   When the command finishes
   Then it prints counts of competitions, classes, task days and flights by year and class, plus
   how many days are cancelled/without results.
6. **AC6 – Re-running is safe**
   Given the catalogue already exists
   When I add more saved pages and run the command again
   Then the new pages are added and nothing is duplicated; the same input always gives the same
   catalogue.
7. **AC7 – Bad or unexpected pages are reported, not hidden**
   Given a file in the folder that is not a recognised SoaringSpot page, or a page whose layout
   the tool cannot read (e.g. a Cloudflare check page saved by mistake, an empty table)
   When I run the command
   Then that file is listed by name with the reason, the rest is still processed, and the command
   ends with a non-zero exit code if any file was skipped. It never invents or guesses values.
8. **AC8 – Data stays private**
   When the command runs
   Then the catalogue and all outputs are written only under `data/` (git-ignored), and pilot
   names are never written to logs or the console (the summary shows counts only).
9. **AC9 – Offline**
   When the command runs
   Then it makes no network requests at all.
10. **AC10 – Flight logs matched to the catalogue**
    Given IGC files in a competition's `igc/` folder, with any file names
    When I run the command
    Then each file is matched to its flight (pilot, class, day) using the date and the glider /
    competition number in the IGC file header, checked against the catalogue; files that match
    no flight or match more than one are listed by name with the reason and are never assigned by
    guesswork; and the checklist page also lists the flights whose flight log is still missing.
11. **AC11 – Filter by glider**
    Given the catalogue
    When I run `comp-prep catalogue <folder> --wingspan 15`
    Then the summary and the missing-files checklist are limited to 15 m gliders (recognised from
    the glider type, e.g. "JS3 15m", "Ventus-2ax", "LS 8 15m"); glider types the tool cannot
    place are listed so the PO can classify them, never silently in- or excluded.

## Out of scope
- Downloading anything from the internet (ADR-0006).
- Reading the flight path inside the IGC files (climbs, glides, heights): B-005. Here only the
  header is read, to match the file to its flight.
- Turnpoint coordinates and task geometry (only type and distance here; geometry comes with the
  flight logs / task files later).
- Files from the competitions' downloads pages (turnpoints, airspace, outlanding fields): the PO
  saves them now, they are used in B-004.
- Competitions outside Rieti; WeGlide or other sources.

## Guardrail impact
| Concern | Impact | How it's handled |
|---|---|---|
| Security | low | Reads local HTML only, no network; HTML parsed as data, never executed |
| Privacy & data | yes | Pilot names stored only under `data/` (git-ignored, guardrail test); not logged; data inventory updated |
| Cost | none | €0 |
| Reliability | low | Unreadable pages are reported and fail the run; no guessed values |
| Performance & scale | none | Hundreds of pages, seconds |
| Legal & compliance | yes | No automated access to SoaringSpot; pages saved by the PO as a normal visitor, for private use, never redistributed |
| UX & scope | low | Command-line output + one local checklist page |
| Irreversibility | low | Catalogue format is internal and can be rebuilt from the saved pages at any time |

## Decisions
- ADR-0006: pages and flight logs are saved manually by the PO, because SoaringSpot blocks
  automated access. No request to Naviter for now (PO, 2026-11-29).
- Catalogue stored as a local DuckDB file under `data/catalogue/` (internal choice, ADR-0005 lists
  DuckDB).

## Open questions
- Exact page layout: screenshots received (overview, daily results, downloads); the parser is
  built against the first real saved pages from the PO.
- Which glider types count as 15 m: a starting list is drafted from the pilots pages and shown to
  the PO.

## Test mapping (filled in after build)
| AC | Test(s) | Status |
|---|---|---|
