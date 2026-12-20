# Verified amendment instruction catalog

## Source

The catalog is based on dataset 24, "Číselník typ novelizační instrukce", in the
published e-Sbírka OpenData manual:
https://opendata.eselpoint.cz/dokumentace/Prirucka_OpenData_e-Sbirka.htm

The documented examples identify these entries:

| Code | Published Czech description | Normalized class |
|---|---|---|
| `VKLADA` | vkládá část (fragment nebo skupinu fragmentů) | insert |
| `ZAMENUJE` | zaměňuje část (střídá fragment nebo skupinu fragmentů novým zněním) | replace |

This is a verified subset of the published manual, not a claim that the source
vocabulary will never contain additional values. The application must import the
complete live dataset 24 and reconcile its identifiers and codes before declaring
the catalog complete.

## Safety boundary

The catalog classifies a documented instruction but does not execute it. No
automated text mutation is enabled. Unknown or blank codes remain unknown and are
reported by the consolidation audit; the software must not guess their meaning.

The source relation also carries amendment, source and target fragment IRIs and
an effective-from date. Those references are preserved and audited separately.
A future legal-text reconstruction engine must validate ordering, target scope,
date applicability, and all source fragments before producing a consolidated
version. It must compare the result against the official consolidated text where
available.

## Local check

```bash
python -m pytest tests/test_legal_instruction_catalog.py tests/test_legal_consolidation_audit.py
```

No network access or GitHub Actions are used by these tests.
