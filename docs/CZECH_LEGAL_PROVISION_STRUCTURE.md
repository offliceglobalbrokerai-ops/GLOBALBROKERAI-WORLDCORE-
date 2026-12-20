# CZ Legal Provision Structure X

## Hierarchy model
Each structural node has a stable caller-supplied ID, parent ID, node type, sibling ordinal,
label, optional exact text, citation fragment, act/version identity and effective interval.
Supported node types include parts, chapters, divisions, sections, articles, paragraphs,
subparagraphs, letters, points, annexes, fragments, preambles, footnotes and closing provisions.

## Provenance
Every node requires an archived source with CZ jurisdiction and permitted rights, a source
excerpt, extraction method, reviewer and timezone-aware review timestamp. Source bytes are
re-hashed at registration; node text receives its own SHA-256 digest.

## Integrity rules
- parent must exist in the same act and version;
- parent interval must contain the child interval;
- sibling ordinals are unique;
- a batch is inserted atomically;
- records are append-only and keyed by jurisdiction, act, version and node ID.

## Limits
This component does not parse e-Sbírka documents, generate nodes automatically, decide legal
meaning, establish the official hierarchy for an act, or prove that any act/version is complete.
It stores only caller-supplied, human-reviewed structural records. No legal corpus is imported.
