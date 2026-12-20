# Historical Court Registry X

## Existing engine extended
This capability extends `worldcore/legal_court_structure.py`; it does not create
a second competing court registry.

The engine stores court identities, dated institutional versions, territorial
scope, subject-matter and functional competence metadata, and evidence-backed
relations. Each version and relation requires a source reference, SHA-256,
reviewer and timezone-aware review timestamp.

## Historical lineage relation types
The relation graph now accepts:
- `predecessor_of`
- `merged_into`
- `split_into`
- `renamed_as`
- `reorganized_as`

Existing relations remain available:
- `appeal_from`
- `administrative_supervision`
- `organizational_parent`

For lineage relations, the parent court is the source institution and the child
court is the target institution. This is a data convention, not a finding of
legal identity, universal succession or transfer of jurisdiction.

## Lineage query
`trace_historical_lineage(court_id)` returns the connected, recorded
succession/reorganization links reachable from the supplied court in either
direction. It does not infer missing links or merge institutions into one
identity. Every relation retains its own effective interval and source evidence.

## Historical data policy
Court names, institutional types, boundaries and competences must be entered
from documentary sources and reviewed. Do not seed an institution or a date
from an unsupported historical assumption. Where evidence is incomplete, record
the gap instead of inventing a predecessor or successor.

## Test status and limitations
New synthetic tests cover predecessor/successor chains, reverse traversal,
merge/split/rename relation types and unknown court rejection. Tests have been
written but must be run in the target environment. No real historical court
catalogue has been imported, and the engine does not certify legal competence
or complete historical coverage.
