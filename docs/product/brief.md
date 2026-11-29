<!-- vibe:brief-unfilled -->
<!-- Draft written from the kickoff conversation on 2026-11-29. Remove the marker line above once the PO confirms. -->

# Product Brief

> Status: **Draft, waiting for the Product Owner's confirmation** (open questions in §9)
> Confirmed by the Product Owner on: _date_

## 1. Summary
- **Product name**: comp-preparation (working name)
- **One-liner** (what, for whom): A personal analysis tool that learns from past gliding
  competitions in Rieti so that one club-class pilot (the PO, flying an LS3) can prepare for the
  2027 World Gliding Championships in Rieti, and take Rieti-specific safety and performance
  knowledge into the cockpit through the flight computer.
- **Problem it solves**: The PO does not know the Rieti competition landscape: where the lift is,
  which outlanding options exist, how high you must be to cross each mountain section safely, what
  the useful height band is, how tasks are usually set, and what made fast pilots fast and slow
  pilots slow, all depending on the weather. Today that knowledge exists only in the heads of
  experienced local pilots and scattered across hundreds of published flight logs.
- **Success in 3 months looks like**: For the key Rieti crossings the PO can see the minimum safe
  height, the height the fast pilots used and the top of the useful band. There is a hotspot map
  and a list of landable fields, and these are loaded into the flight computer and tested on the
  PO's own spring flights.
- **Deadline / key dates**: WGC Rieti 2027 (expected around August 2027; date to be confirmed from
  the official bulletin). No fixed internal timeline: build in the backlog order as fast as
  practical. Cockpit files must be tested on real flights well before the WGC.
- **Worst outcome** (what this app must never do): **Suggest that a height, glide or route is safe
  when it is not.** For example: overstating the margin to a landable field, listing a field that
  is not landable, or using a polar or assumptions that are too optimistic.
- **Second-worst outcome**: Draw confident performance conclusions from bad or
  unrepresentative data, which would train the PO into wrong habits. Examples: mixing gliders that
  cannot be compared, too few days behind a number, or altitude errors.

**Safety first**: wherever safety and performance conflict, the tool shows the safety answer, and
every safety number states its assumptions and how much data stands behind it. The tool helps
the PO decide. It is never a guarantee, and it never replaces the flight computer's live
reach calculation or the PO's own judgement.

## 2. Users
| Role | Who they are | What they need to do |
|---|---|---|
| Pilot (only user) | The PO: club-class competition pilot, LS3 with new winglets (standard LS3 polar) | Analyse past Rieti competitions on the ground; export cockpit files; review own flights against the top pilots |

## 3. Platforms
- Runs locally on the PO's **Mac** (analysis + local map viewer). No public website, no app store.
- Output for the cockpit: files that the PO's existing flight computer can load (waypoints and
  landables, custom airspace for danger zones, notes per decision point). No custom in-flight app.
  - **Primary target: LXNAV LX9070** (installed in the LS3), e.g. SeeYou .cup waypoints and
    airspace files.
  - Secondary: WeGlide Copilot (iPhone), if it can import the same files.
  - XCSoar only as a fallback (not the PO's preference).
- Offline needed: the cockpit files must work fully offline. The analysis needs internet only for
  downloading data.
- UI languages: English
- **Language for talking with the Product Owner**: English

## 4. Core features (MVP)
See `backlog/BACKLOG.md` for the prioritised list and `docs/product/plan.md` for the phased plan.
MVP cut agreed: _no, waiting for the PO_

## 5. Data & integrations
- **Data stored**: competition flight logs (IGC files), tasks and results from SoaringSpot,
  terrain elevation, airfields, landables and airspace, historical weather, and the PO's own flights.
  **IGC files and results contain other pilots' names**, which is personal data. They are kept
  locally for the PO's personal analysis only, are never committed to git and never published.
- Login method: none (single local user)
- Payments: none
- External systems (read-only):
  - SoaringSpot: tasks, results and IGC files for CIM and CCR (Rieti, ~2012–2026) and EGC 2015
  - Copernicus DEM (terrain), OpenAIP (airfields, airspace), organisers' outlanding/turnpoint files
  - Weather history: ERA5 via Copernicus or Open-Meteo, Pratica di Mare soundings (Univ. of
    Wyoming), METARs (Iowa Mesonet), comp daily briefings, and weather reconstructed from the
    flights themselves
- File uploads: none (local files only)

## 6. Guardrail profile
| Item | Value |
|---|---|
| **Scale tier** | **0 Personal** |
| Expected users year 1 / concurrent | 1 / 1 |
| **Monthly budget** | €0 target; up to €5/month acceptable if clearly worth it (PO, 2026-11-29) |
| Availability need (impact of 1h downtime) | None for the analysis. The cockpit files must be valid and loaded before flight |
| Data sensitivity | Personal (other pilots' names in flight logs and results), kept local only |
| Data residency | PO's own computer |
| **Compliance** | GDPR: third-party pilot data used privately and never redistributed. Respect SoaringSpot, OpenAIP and Copernicus terms (attribution, polite download rate). Open-source licences of dependencies. Competition rules: pre-loaded data only, no live outside help in flight (check WGC Local Procedures) |
| Recovery targets (max data loss / max downtime) | Raw data can be downloaded again. Code and derived results live in git |

## 7. Operations & ownership
- Accounts owned by the PO: GitHub (`jluebstorf/comp-preparation`)
- Long-term maintainers: the PO with Claude
- How the PO tests before use: run the analysis locally, check results on the map, then test the
  cockpit files on real flights at home before Rieti

## 8. Brand & tone
- Logo / colours / fonts: not needed (personal tool). Maps must be readable in a cockpit-like
  light setting.
- Tone of voice: plain, numbers with clear units (m MSL, m/s, km/h) and their assumptions
- Apps or sites the PO likes: SeeYou, WeGlide, XCSoar, kk7 thermal maps (as references)

## 9. Open questions
1. Is the GitHub repository private? (If it is public, extra care is needed so that no pilot
   names or flight data are ever committed.)
2. Which file formats the LX9070 and WeGlide Copilot import is checked during B-007 (cockpit export).

Answered on 2026-11-29: worst outcomes agreed; flight computer LX9070 (+ WeGlide Copilot);
Mac; budget €0 (≤ €5 OK); no fixed timeline; Python (ADR-0005).