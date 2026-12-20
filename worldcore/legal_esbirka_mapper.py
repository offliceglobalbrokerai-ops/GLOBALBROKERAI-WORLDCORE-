"""Field-preserving mapper for documented e-Sbírka OpenData JSON-LD records.

Field names and record families below follow the official OpenData manual examples.
Every source object is retained verbatim in source_payload. Unrecognised fields and
record types are reported instead of being silently discarded.
"""
from __future__ import annotations

from typing import Any


def _refs(value: Any) -> list[dict[str, Any]]:
    """Collect linked IRIs, including references nested in relationship records."""
    if isinstance(value, dict):
        iri = value.get("iri") or value.get("@id")
        if isinstance(iri, str):
            return [{"iri": iri, "source_reference": value}]
        result: list[dict[str, Any]] = []
        for nested in value.values():
            result.extend(_refs(nested))
        return result
    if isinstance(value, list):
        result: list[dict[str, Any]] = []
        for item in value:
            result.extend(_refs(item))
        return result
    return []


def map_esbirka_record(record: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise ValueError("e-Sbírka record must be an object")

    source_iri = record.get("iri") or record.get("@id")
    source_type = record.get("typ") or record.get("@type")
    if not isinstance(source_iri, str) or not source_iri.strip():
        raise ValueError("e-Sbírka record is missing iri/@id")
    if not isinstance(source_type, str) or not source_type.strip():
        raise ValueError("e-Sbírka record is missing typ/@type")

    mapped: dict[str, Any] = {
        "source_iri": source_iri,
        "source_type": source_type,
        "source_payload": record,
        "record_family": "unmapped",
        "references": {},
        "unmapped_fields": sorted(record.keys()),
    }

    if source_type == "právní-akt":
        mapped.update({
            "record_family": "legal_act",
            "act_iri": record.get("akt-iri") or source_iri,
            "official_citation": record.get("akt-citace"),
            "title": record.get("akt-název-vyhlášený"),
            "act_number": record.get("akt-číslo-předpisu"),
            "act_year": record.get("akt-rok-předpisu"),
            "collection_code": record.get("akt-sbírka-kód"),
            "act_code": record.get("akt-kód"),
            "first_version": _refs(record.get("právní-akt-znění-první")),
            "last_version": _refs(record.get("právní-akt-znění-poslední")),
            "versions": _refs(record.get("právní-akt-znění")),
        })
        mapped["unmapped_fields"] = sorted(
            set(record) - {
                "typ", "iri", "akt-číslo-předpisu", "akt-rok-předpisu",
                "akt-sbírka-kód", "akt-citace", "akt-název-vyhlášený", "akt-iri",
                "akt-kód", "znění-base-id", "právní-akt-znění-první",
                "právní-akt-znění-poslední", "právní-akt-znění",
            }
        )

    elif source_type == "právní-akt-znění":
        mapped.update({
            "record_family": "act_version",
            "act_iri": record.get("akt-iri"),
            "official_citation": record.get("akt-citace"),
            "title": record.get("akt-název-vyhlášený"),
            "version_id": record.get("znění-id"),
            "version_code": record.get("znění-kód"),
            "document_id": record.get("znění-dokument-id"),
            "effective_from": record.get("znění-datum-účinnosti-od"),
            "effective_to": record.get("znění-datum-účinnosti-do"),
            "version_year": record.get("znění-ročník"),
            "version_type_code": record.get("cis-esb-typ-znění-položka"),
            "publication_status_code": record.get("cis-esb-stav-vyhlášení-aktu-položka"),
            "references": {
                "version_fragments": _refs(record.get("právní-akt-znění-fragment")),
                "related_versions": _refs(record.get("znění-vazba-akt")),
                "metadata": _refs(record.get("právní-akt-metadata")),
            },
        })
        known = {
            "typ", "iri", "akt-citace", "akt-název-vyhlášený", "akt-iri",
            "znění-id", "znění-kód", "znění-dokument-id", "znění-balíček-publikace-id",
            "znění-datum-čas-poslední-změny", "znění-base-id",
            "znění-datum-účinnosti-od", "znění-datum-účinnosti-do", "znění-eli",
            "znění-ročník", "cis-esb-sbírka", "cis-esb-sbírka-položka",
            "znění-částka", "znění-digitální-replika", "právní-akt-metadata",
            "cis-esb-typ-znění", "cis-esb-typ-znění-položka",
            "cis-esb-stav-vyhlášení-aktu", "cis-esb-stav-vyhlášení-aktu-položka",
            "právní-akt-znění-fragment", "právní-akt-související-dokument",
            "znění-vazba-akt", "znění-účinnost-textem",
        }
        mapped["unmapped_fields"] = sorted(set(record) - known)

    elif source_type == "právní-akt-metadata":
        mapped.update({
            "record_family": "legal_act_metadata",
            "act_iri": record.get("akt-iri"),
            "metadata_id": record.get("metadata-id"),
            "official_citation": record.get("metadata-citace") or record.get("akt-citace"),
            "title": record.get("metadata-název"),
            "title_citation": record.get("metadata-název-citace"),
            "short_title": record.get("metadata-název-zkrácený"),
            "act_number": record.get("metadata-cislo-predpisu"),
            "act_year": record.get("metadata-rok-předpisu"),
            "approval_date": record.get("metadata-datum-schválení"),
            "effective_from": record.get("metadata-datum-účinnosti-od"),
            "effective_to": record.get("metadata-datum-účinnosti-do"),
            "valid_from": record.get("metadata-datum-platnosti-od"),
            "valid_to": record.get("metadata-datum-platnosti-do"),
            "repeal_date": record.get("metadata-datum-zrušení"),
            "eli": record.get("metadata-eli"),
            "metadata_code": record.get("metadata-kód"),
            "references": {
                "territorial_scope": _refs(record.get("cis-esb-územní-platnost")),
                "act_category": _refs(record.get("cis-esb-kategorie-právní-akt")),
                "act_subtype": _refs(record.get("cis-esb-podtyp-právní-akt")),
                "approvers": _refs(record.get("cis-esb-schvalovatel")),
            },
        })
        mapped["unmapped_fields"] = sorted(
            key for key in record if key not in {
                "typ", "iri", "akt-citace", "akt-název-vyhlášený", "akt-iri",
                "metadata-id", "metadata-cislo-predpisu", "metadata-rok-předpisu",
                "metadata-citace", "metadata-název", "metadata-název-citace",
                "metadata-název-zkrácený", "metadata-datum-schválení",
                "metadata-datum-účinnosti-od", "metadata-datum-účinnosti-do",
                "metadata-datum-platnosti-od", "metadata-datum-platnosti-do",
                "metadata-datum-zrušení", "metadata-eli", "metadata-kód",
                "metadata-pozastavení-provádění", "metadata-oblast-úpravy",
                "cis-esb-územní-platnost", "cis-esb-kategorie-právní-akt",
                "cis-esb-podtyp-právní-akt", "cis-esb-schvalovatel",
                "metadata-účinnost-textem", "metadata-zrušení-textem",
            }
        )

    elif source_type == "právní-akt-znění-fragment":
        mapped.update({
            "record_family": "version_fragment",
            "fragment_id": record.get("znění-fragment-id"),
            "citation": record.get("znění-fragment-citace"),
            "citation_text": record.get("znění-fragment-citace-text"),
            "node_label": record.get("znění-fragment-označení-uzlu"),
            "node_label_text": record.get("znění-fragment-označení-uzlu-text"),
            "eli": record.get("znění-fragment-eli"),
            "url": record.get("znění-fragment-url"),
            "hierarchy": record.get("znění-fragment-hierarchie"),
            "hierarchy_hex": record.get("znění-fragment-hierarchie-hex"),
            "different_effective_date": record.get("znění-fragment-odlišná-účinnost"),
            "document_id": record.get("znění-fragment-dokument-id"),
            "references": {
                "parent": _refs(record.get("znění-fragment-předek")),
                "text_fragment": _refs(record.get("právní-akt-fragment")),
                "links": _refs(record.get("právní-akt-odkaz")),
                "comments": _refs(record.get("právní-akt-komentář-fragmentu")),
            },
        })
        known = {
            "typ", "iri", "znění-fragment-id", "znění-fragment-předek",
            "znění-fragment-citace", "znění-fragment-citace-text",
            "znění-fragment-označení-uzlu", "znění-fragment-označení-uzlu-text",
            "znění-fragment-eli", "znění-fragment-url", "znění-fragment-hierarchie",
            "znění-fragment-hierarchie-hex", "znění-fragment-odlišná-účinnost",
            "znění-fragment-dokument-id", "právní-akt-fragment", "právní-akt-odkaz",
            "právní-akt-komentář-fragmentu",
        }
        mapped["unmapped_fields"] = sorted(set(record) - known)

    elif source_type == "právní-akt-fragment":
        mapped.update({
            "record_family": "text_fragment",
            "fragment_id": record.get("fragment-id"),
            "fragment_base_id": record.get("fragment-base-id"),
            "text": record.get("fragment-text"),
            "fragment_type_code": record.get("cis-esb-typ-fragmentu-položka"),
            "references": {
                "base_fragment": _refs(record.get("fragment-base")),
                "binary_files": _refs(record.get("právní-akt-binární-soubor")),
            },
        })
        known = {
            "typ", "iri", "fragment-id", "fragment-base-id", "fragment-base",
            "fragment-text", "cis-esb-typ-fragmentu", "cis-esb-typ-fragmentu-položka",
            "právní-akt-binární-soubor",
        }
        mapped["unmapped_fields"] = sorted(set(record) - known)

    elif source_type == "právní-akt-vazba-konsolidační":
        mapped.update({
            "record_family": "consolidation_relation",
            "relation_id": record.get("vazba-konsolidační-id"),
            "effective_from": record.get("vazba-konsolidační-účinnost-od"),
            "instruction_code": record.get("cis-esb-typ-novelizační-instrukce-položka"),
            "references": {
                "instruction_type": _refs(record.get("cis-esb-typ-novelizační-instrukce")),
                "amendment_fragment": _refs(record.get("znění-fragment-novela")),
                "source_fragment": _refs(record.get("znění-fragment-zdroj")),
                "target_fragment": _refs(record.get("znění-fragment-cíl")),
            },
        })
        known = {
            "typ", "iri", "vazba-konsolidační-id", "vazba-konsolidační-účinnost-od",
            "cis-esb-typ-novelizační-instrukce", "cis-esb-typ-novelizační-instrukce-položka",
            "znění-fragment-novela", "znění-fragment-zdroj", "znění-fragment-cíl",
            "vazba-konsolidační-konflikt", "vazba-konsolidační-účinnost-textem",
        }
        mapped["unmapped_fields"] = sorted(set(record) - known)

    elif source_type == "právní-akt-odkaz":
        mapped.update({
            "record_family": "act_link",
            "link_id": record.get("odkaz-id"),
            "link_base_id": record.get("odkaz-base-id"),
            "references": {
                "target": _refs(record.get("znění-fragment-cíl")),
                "source": _refs(record.get("znění-fragment-zdroj")),
            },
        })
        mapped["unmapped_fields"] = sorted(
            key for key in record if key not in {
                "typ", "iri", "odkaz-id", "odkaz-base-id", "znění-fragment-cíl",
                "znění-fragment-zdroj", "cis-esb-typ-vazba-odkazu",
                "cis-esb-typ-vazba-odkazu-položka",
            }
        )

    elif source_type == "právní-akt-související-dokument":
        mapped.update({
            "record_family": "related_document",
            "document_id": record.get("související-dokument-id"),
            "document_title": record.get("související-dokument-název"),
            "document_content_id": record.get("související-dokument-dokument-id"),
            "document_type_code": record.get("cis-esb-typ-související-dokument-položka"),
            "references": {
                "version_fragments": _refs(record.get("právní-akt-znění-fragment")),
                "binary_files": _refs(record.get("právní-akt-binární-soubor")),
            },
        })
        mapped["unmapped_fields"] = sorted(
            key for key in record if key not in {
                "typ", "iri", "související-dokument-id", "související-dokument-název",
                "související-dokument-dokument-id", "cis-esb-typ-související-dokument",
                "cis-esb-typ-související-dokument-položka", "právní-akt-znění-fragment",
                "právní-akt-binární-soubor",
            }
        )

    return mapped
