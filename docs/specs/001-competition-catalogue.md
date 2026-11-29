# Spec 001 · Competition catalogue from saved SoaringSpot pages

- **Backlog item**: B-002
- **Status**: Confirmed by PO (2026-11-29) → Built and reviewed (2026-11-29)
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
  DuckDB). Libraries added: `duckdb` (MIT) and `beautifulsoup4` (MIT) for reading saved pages.
- One flight scored in several classes is stored once in `flights` (key: competition, day, CN);
  every row in `results` carries its `flight_id`. Count flights, not result rows.
- Wingspan of a flight (PO, 2026-11-29): a flight scored in a 15 m or Standard class counts as
  15 m first, whatever the name says (pilots enter e.g. "LS 8-18" or "LS 3-17" but fly 15 m tips).
  Otherwise a span written in the name wins ("DG 600 17m"), then a well-known single-span type,
  then a Club class as fallback (Club classes also admit e.g. 17 m gliders). In mixed classes
  (Corsa, Open) unclear names stay "please classify". Stored as `flights.wingspan_m` with
  `wingspan_source` (class / name / type).
- HPH 304MS (Corsa, CCR 2025) stays "span unknown" and is left out of 15 m data (PO, 2026-11-29).
  Checked against all saved 2025-2026 pages: Corsa is fully mixed (15 to 20 m, span usually written
  in the name); Club classes contain a Janus C (20 m) and a DG 600 17m, so Club stays a fallback.
- Practice days (SoaringSpot "practice-N") are read and stored with negative task numbers
  (practice 1 = -1); they are kept out of result statistics but their flights stay available.
- Flight logs are matched by SoaringSpot's file name and date. A different CN or glider name typed
  into the logger is stored as a note (`igc_files.notes`), not a rejection: real data showed
  loggers often carry another glider's CN or free-text glider names (PO data, 2026-11-29).
- Handicaps are stored with their scale (`factor` or `index`); index values from different classes
  may come from different lists, so compare handicaps only within one class.

## Open questions
- Exact page layout: screenshots received (overview, daily results, downloads); the parser is
  built against the first real saved pages from the PO.
- Which glider types count as 15 m: a starting list is drafted from the pilots pages and shown to
  the PO.

## Test mapping (filled in after build)
| AC | Test(s) | Status |
|---|---|---|
| AC1 | `test_overview_lists_every_class_and_day_including_no_task_and_cancelled` | ✅ |
| AC2 | `test_pilots_page_gives_class_cn_glider_and_handicap`, `test_handicaps_of_different_scales_are_stored_with_their_scale` | ✅ |
| AC3 | `test_daily_page_gives_task_and_every_flight_row`, `test_aat_distance_gives_nominal_min_and_max_and_penalty_note`, `test_cancelled_task_is_recorded_and_left_out_of_flight_counts`, `test_task_page_gives_coordinates_in_degrees_and_notes` | ✅ |
| AC4 | `test_missing_page_lists_unsaved_daily_pages_as_links`, `test_one_task_page_covers_classes_that_flew_the_same_task` | ✅ |
| AC5 | `test_summary_prints_counts_and_no_names` | ✅ |
| AC6 | `test_rerun_with_more_pages_adds_without_duplicates` | ✅ |
| AC7 | `test_cloudflare_page_and_foreign_files_are_listed_and_fail_the_run`, `test_results_table_with_missing_columns_is_rejected`, `test_unused_soaringspot_page_is_a_notice_not_a_failure` | ✅ |
| AC8 | `test_output_outside_data_folder_is_refused`, `test_all_outputs_are_written_under_data`, `test_summary_prints_counts_and_no_names` | ✅ |
| AC9 | `test_catalogue_makes_no_network_requests` | ✅ |
| AC10 | `test_igc_file_is_matched_by_soaringspot_name_and_header`, `test_igc_with_empty_competition_id_is_matched_from_the_file_name`, `test_igc_files_that_cannot_be_matched_are_listed_not_guessed`, `test_igc_with_a_different_glider_is_matched_with_a_warning`, `test_soaringspot_igc_names_decode_month_and_day` | ✅ |
| AC11 | `test_wingspan_is_read_from_the_name_or_left_unknown`, `test_wingspan_filter_limits_counts_and_lists_unknown_gliders` | ✅ |

Also checked by hand against the PO's real saved pages (CIM 2025/2026, CCR 2026) and two real
IGC files: all pages read, both flight logs matched (one has an empty competition number in its
header and was matched from the file name).
