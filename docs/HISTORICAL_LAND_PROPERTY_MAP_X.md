# Historical Land & Property Map X

## Purpose
A temporal, source-grounded map index for historical settlements, estates,
monasteries, church lands, municipal property and jurisdictional boundaries.

## Capabilities
- Preserve historical place names and link them to modern place identifiers.
- Store multiple boundary snapshots with independent validity periods.
- Reference vector geometry, scanned maps and external map resources.
- Record coordinate reference systems, map scales and uncertainty.
- Track ownership transfers, confiscations, restitutions, divisions, mergers,
  renamings and jurisdiction changes as sourced timeline events.
- Link map events to property assets, historical cases and archive evidence
  through stable identifiers in the wider system.

## Evidence rules
- Never copy a modern boundary into a historical period without a cited basis.
- Distinguish original surveyed boundaries from approximate reconstructions.
- Keep the original map image and derived geometry as separate artifacts.
- Record source repository, fonds, inventory number, sheet/page, scale,
  coordinate reference system, digitization operator and rights status in
  the connected evidence register.
- Unknown geometry is a valid state; do not draw invented polygons.
- A map event requires at least one source identifier.
- Conflicting maps remain separate source-backed snapshots until reconciled.

## Implementation status
The Python model and five validation tests are authored. No historical
geometries, map images, cadastral layers or archive records have been imported
by this module. Tests have not yet been executed.
