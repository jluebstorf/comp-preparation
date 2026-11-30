# Changelog

All notable changes are recorded here, in user-facing language.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions: [SemVer](https://semver.org/).

## [Unreleased]

### Added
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
