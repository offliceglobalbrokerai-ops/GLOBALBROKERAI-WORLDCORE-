"""Field-preserving mapper for documented e-Sbírka OpenData record families.

The mapper intentionally emits canonical intermediate records instead of directly
writing legal conclusions. Unknown source fields remain in source_payload and unknown
relationships are retained as references for later reconciliation.
"""
from __future__ import annotations

from typing import Any


def _reference_iris(value: Any) -> list[str]:
    if isinstance(value, dict):
        iri = value.get("iri") or value.get("@id")
        return [iri] if isinstance(iri, str) and iri else []
    if isinstance(value, list):
        result: list[str] = []
        for item in value:
            result.extend(_reference_iris(item))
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
        "references": {},
        "unmapped_fields": [],
    }

    if source_type == "právní-akt":
        mapped["record_family"] = "legal_act"
        mapped["official_citation"] = record.get("akt-citace")
        mapped["title"] = record.get("akt-název") or record.get("akt-název-vyhlášený")
        mapped["act_number"] = record.get("akt-číslo-předpisu")
        mapped["act_year"] = record.get("akt-rok-předpisu")
        mapped["act_category"] = record.get("cis-esb-kategorie-právní-akt-položka")
        mapped["act_subtype"] = record.get("cis-esb-podtyp-právní-akt-položka")
        mapped["territorial_scope"] = record.get("cis-esb-územní-platnost-položka")

    elif source_type == "právní-akt-metadata":
        mapped["record_family"] = "legal_act_metadata"
        mapped["act_iri"] = record.get("akt-iri")
        mapped["official_citation"] = record.get("metadata-citace") or record.get("akt-citace")
        mapped["title"] = record.get("metadata-název") or record.get("akt-název-vyhlášený")
        mapped["short_title"] = record.get("metadata-název-zkrácený")
        mapped["approval_date"] = record.get("metadata-datum-schválení")
        mapped["effective_from"] = record.get("metadata-datum-účinnosti-od")
        mapped["effective_to"] = record.get("metadata-datum-účinnosti-do")
        mapped["valid_to"] = record.get("metadata-datum-platnosti-do")
        mapped["repeal_date"] = record.get("metadata-datum-zrušení")
        mapped["act_category"] = record.get("cis-esb-kategorie-právní-akt-položka")
        mapped["act_subtype"] = record.get("cis-esb-podtyp-právní-akt-položka")
        mapped["act_kind"] = record.get("cis-esb-druh-právní-akt-položka")

    elif source_type == "právní-akt-znění":
        mapped["record_family"] = "act_version"
        mapped["act_iri"] = record.get("akt-iri")
        mapped["official_citation"] = record.get("akt-citace")
        mapped["title"] = record.get("akt-název-vyhlášený") or record.get("metadata-název")
        mapped["version_id"] = record.get("znění-id")
        mapped["version_code"] = record.get("znění-kód")
        mapped["effective_from"] = record.get("znění-datum-účinnosti-od")
        mapped["effective_to"] = record.get("znění-datum-účinnosti-do")
        mapped["version_type"] = record.get("cis-esb-typ-znění-položka")
        mapped["publication_status"] = record.get("cis-esb-stav-vyhlášení-aktu-položka")
        mapped["references"]["version_fragments"] = _reference_iris(
            record.get("právní-akt-znění-fragment")
        )
        mapped["references"]["related_versions"] = _reference_iris(
            record.get("znění-vazba-akt")
        )

    elif source_type == "právní-akt-znění-fragment":
        mapped["record_family"] = "version_fragment"
        mapped["parent_iri"] = _reference_iris(
            record.get("znění-fragment-předek")
        )
        mapped["citation"] = record.get("znění-fragment-citace")
        mapped["citation_text"] = record.get("znění-fragment-citace-text")
        mapped["node_label"] = record.get("znění-fragment-označení-uzlu")
        mapped["node_label_text"] = record.get("znění-fragment-označení-uzlu-text")
        mapped["hierarchy"] = record.get("znění-fragment-hierarchie")
        mapped["different_effective_date"] = record.get("znění-fragment-odlišná-účinnost")
        mapped["document_id"] = record.get("znění-fragment-dokument-id")
        mapped["references"]["text_fragments"] = _reference_iris(
            record.get("právní-akt-fragment")
        )

    elif source_type == "právní-akt-fragment":
        mapped["record_family"] = "text_fragment"
        mapped["fragment_id"] = record.get("fragment-id")
        mapped["fragment_base_id"] = record.get("fragment-base-id")
        mapped["text"] = record.get("fragment-text")
        mapped["fragment_type"] = record.get("cis-esb-typ-fragmentu-položka")
        mapped["references"]["base_fragment"] = _reference_iris(
            record.get("fragment-base")
        )
        mapped["references"]["binary_files"] = _reference_iris(
            record.get("právní-akt-binární-soubor")
        )

    elif source_type == "právní-akt-vazba-konsolidační":
        mapped["record_family"] = "consolidation_relation"
        mapped["effective_from"] = record.get("vazba-konsolidační-účinnost-od")
        mapped["references"]["source"] = _reference_iris(
            record.get("znění-fragment-zdroj")
        )
        mapped["references"]["target"] = _reference_iris(
            record.get("znění-fragment-cíl")
        )
        mapped["references"]["amendment"] = _reference_iris(
            record.get("znění-fragment-novela")
        )

    else:
        mapped["record_family"] = "unmapped"
        mapped["unmapped_fields"] = sorted(record.keys())

    return mapped
