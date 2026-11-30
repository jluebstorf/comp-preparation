# 0011 · GPS height (m above sea level) is the altitude reference for safety heights

- **Status**: Accepted
- **Date**: 2026-11-30
- **Decided by**: Product Owner (on agent recommendation, with three conditions)

## Context
Safety heights (B-006) compare a glider's height with the terrain and with landable fields, and
the pilot reads them in the cockpit. Two heights exist in every flight log and on the LX9070:
- **pressure (barometric) height** with the day's QNH: what a classic altimeter shows; in warm air
  it reads too low (spec 002 found GPS ≈ 150 m above pressure height at climb tops in Rieti);
- **GPS height**: geometric, independent of temperature; vertical error typically ±10-20 m.
The terrain model (Copernicus GLO-30) and the field elevations are geometric heights above sea
level (EGM2008 geoid). The PO flies with the LX9070 showing GPS (IGC) altitude.

## Options considered
### Option A — pressure height with QNH
- Benefits: what airspace limits and classic altimeters use.
- Risks: compared with terrain it is off by the temperature error (~150 m in summer, safe side
  when it under-reads, unsafe in cold air); the PO does not read it in flight.

### Option B — GPS height above sea level (chosen)
- Benefits: same reference as the terrain and the fields; the number the PO reads on the LX9070;
  no temperature error.
- Risks: GPS vertical error; some loggers record height above the WGS84 ellipsoid instead of sea
  level (≈ 45-50 m higher around Rieti); airspace is defined in pressure terms.
- Cost €0; reversible (heights are stored with their reference).

## Decision
Option B (PO, 2026-11-30: "GPS height makes sense, I always fly with GPS"; "I use GPS IGC
altitude with my LX9070"), under three conditions (PO, 2026-11-30):
1. **One zero level.** Every height is converted to metres above sea level (geoid). A log that
   records ellipsoid heights (IGC header `HFALG:ELL` or the datum found by the ground check of
   spec 002) is corrected by the geoid height at that position; a log whose datum cannot be
   determined is not used for observed heights.
2. **GPS margin.** A fixed margin of **30 m** is added to every minimum safe height.
3. **Airspace in pressure terms.** Where a card's band reaches within 300 m of an airspace floor
   or ceiling given in pressure terms (FL, or QNH), the card shows that limit as written, warns
   that GPS and pressure height differ (≈ 150 m in summer), and never gives a GPS height as
   "below the airspace".

No warm-air credit: the temperature difference is never used to lower a safety height.

## Consequences
- B-006 computes all heights in GPS m MSL; observed crossing heights are read from the GPS column
  of the logs (not the pressure-based climb and glide tables of spec 002).
- Cards state "GPS height above sea level (as on your LX9070)".
- B-007 exports use the same reference.
