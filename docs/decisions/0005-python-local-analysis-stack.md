# 0005 · Python for the local analysis stack

- **Status**: Accepted
- **Date**: 2026-11-29
- **Decided by**: Product Owner (on agent recommendation)

## Context
The tool is personal (Tier 0) and runs on the PO's Mac. It parses a few thousand IGC flights,
works with terrain rasters, geometry, weather grids and statistics, and exports files for the
flight computer. We need one main language for this.

## Options considered
### Option A: Python
- Benefits: the most mature ecosystem for this exact work: IGC parsing (aerofiles), dataframes
  (pandas/polars), geometry (shapely/geopandas), rasters (rasterio), weather grids (xarray),
  local SQL (DuckDB), and notebooks for exploring. It is the fastest way to iterate.
- Risks: slower than compiled languages. Not a problem at this data volume (thousands of flights,
  not millions).
- Cost: €0 / €0.
- Effort: lowest.
- Reversibility: high. Heavy computations can later be moved into compiled modules if ever needed.

### Option B: Rust
- Benefits: very fast, memory-safe, a single binary.
- Risks: a much thinner ecosystem for geo, weather and data analysis, and slower to iterate and
  explore. Much more effort for the same results.
- Cost: €0 / €0.
- Effort: high.
- Reversibility: medium.

### Option C: Same stack as Contest Hub
- Benefits: possible code sharing (IGC parsing, task geometry).
- Risks: weaker tools for this kind of analysis. It also couples a private tool to another product.
- Effort: medium.

## Decision
Option A, Python. It is the best fit for data analysis on one laptop, at no cost. Rust's speed is not
needed at this data volume, and its weaker analysis tools would slow down the path to Rieti.

## Consequences
- Tooling: `uv` for Python and dependency management (lockfile), `ruff` (format and lint), `mypy`
  (strict type checks), `pytest`. `scripts/verify` will run these plus a dependency audit.
- Exact libraries are chosen when each feature is built, and notable ones are recorded here.
- A small Rust module stays possible later for any proven hot spot. No plan for one now.
