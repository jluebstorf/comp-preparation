# Personal Data Inventory

Keep this up to date whenever personal data is added, changed, or shared (see `data-privacy` skill).

| Data | Purpose | Legal basis | Stored where (region) | Shared with (sub-processor) | Retention | Deletion method |
|---|---|---|---|---|---|---|
| Other pilots' names, clubs, CNs, gliders and results (SoaringSpot pages saved by the PO; IGC flight logs, whose header also names the pilot) | Personal preparation analysis for WGC 2027 (spec 001) | Legitimate interest, private use of published competition results | PO's Mac under `data/`; saved pages also in the private GitHub repository (ADR-0007); IGC files and the catalogue database never in git; never in logs or console output | GitHub (private repository hosting, saved pages only) | Until the PO deletes it; can be re-saved from SoaringSpot | Delete `data/inbox/` and `data/catalogue/` |
| Derived flight data per pilot (climbs, glides, flight summaries keyed by competition number) | Flight analysis (spec 002) | as above | PO's Mac only, `data/flights/` (never in git) | Nobody | Rebuilt from the flight logs on each run | Delete `data/flights/` |
