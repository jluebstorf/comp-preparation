# 0006 · SoaringSpot data is saved manually by the PO, not downloaded by a script

- **Status**: Accepted
- **Date**: 2026-11-29
- **Decided by**: Product Owner (on agent recommendation)

## Context
The plan assumed a slow download script for SoaringSpot pages and flight logs (IGC files).
On testing, every automated request to soaringspot.com (even `robots.txt`) gets a Cloudflare
"prove you're human" challenge, and the terms of use sit behind the same challenge. WeGlide also
refuses all requests from the cloud workspace, even with the PO's API key.

## Options considered
### Option A: Ask Naviter (SoaringSpot owner) for API access or permission
- Benefits: clean; one command for all years.
- Risks: may be refused or slow.
- Cost: €0. Effort: one email.
- Reversibility: high.

### Option B: The PO saves pages and downloads IGC files in their own browser; the tool reads the local files
- Benefits: works now; normal visitor use of the site; €0.
- Risks: manual clicking (hundreds of pages, thousands of flight logs for many years).
- Effort: low for the code, medium-high for the PO.
- Reversibility: high (the tool's input does not depend on how files were obtained).

### Option C: Other sources (WeGlide, organisers' sites)
- Benefits: possibly open.
- Risks: WeGlide blocked from the workspace; coverage unknown.

### Rejected: getting around the Cloudflare challenge
Would very likely breach SoaringSpot's terms and is fragile. Not considered further.

## Decision
Option B (PO, 2026-11-29). The PO starts with CIM and CCR 2025–2026, focusing on 15 m gliders,
and downloads the IGC files manually. The PO decided not to contact Naviter for now.

## Consequences
- The catalogue (B-002, spec 001) and flight-log import (B-003) read local files only and never
  access the network.
- The tool produces checklists of missing pages and flight logs so manual saving stays manageable.
- All saved pages and IGC files live under `data/` (git-ignored) and are for private use only.
- If more years are wanted later without the clicking, Option A can be revisited.
