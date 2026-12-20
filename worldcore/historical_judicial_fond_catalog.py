"""Expanded catalogue of Czech historical judicial archival fonds.

Dates reproduce catalogue descriptions, including bracketed supplementary dates
in a separate field. They are not automatically court-institution lifespans.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable


class HistoricalFondCatalogError(ValueError):
    pass


@dataclass(frozen=True)
class HistoricalFond:
    fond_id: str
    repository: str
    official_title: str
    date_from: str | None
    date_to: str | None
    supplementary_date: str | None
    fonds_type: str
    creating_institution: str
    record_description: str
    digital_access_status: str
    digital_access_url: str | None
    source_url: str
    evidence_status: str = "catalogue_description"
    rights_status: str = "unknown"
    notes: str = ""


class HistoricalJudicialFondCatalog:
    TYPES = {"court", "court_register", "land_record", "fief_record", "property_record"}
    DIGITAL = {"digitized_partial", "digitized_complete", "online_finding_aid", "not_known"}
    EVIDENCE = {"catalogue_description", "digital_image_seen", "original_inspected"}
    RIGHTS = {"permitted", "restricted", "prohibited", "unknown"}

    def __init__(self, fonds: Iterable[HistoricalFond] = ()):
        self._fonds: dict[str, HistoricalFond] = {}
        for fond in fonds:
            self.add(fond)

    def add(self, fond: HistoricalFond) -> HistoricalFond:
        required = (fond.fond_id, fond.repository, fond.official_title,
                    fond.fonds_type, fond.creating_institution,
                    fond.record_description, fond.source_url)
        if any(not isinstance(x, str) or not x.strip() for x in required):
            raise HistoricalFondCatalogError("required metadata missing")
        if fond.fonds_type not in self.TYPES or fond.digital_access_status not in self.DIGITAL:
            raise HistoricalFondCatalogError("unsupported fonds type or digital status")
        if fond.evidence_status not in self.EVIDENCE or fond.rights_status not in self.RIGHTS:
            raise HistoricalFondCatalogError("unsupported evidence or rights status")
        if fond.date_from and fond.date_to and fond.date_to < fond.date_from:
            raise HistoricalFondCatalogError("date_to precedes date_from")
        previous = self._fonds.get(fond.fond_id)
        if previous is not None and previous != fond:
            raise HistoricalFondCatalogError("conflicting duplicate fond_id")
        self._fonds[fond.fond_id] = fond
        return fond

    def get(self, fond_id: str) -> HistoricalFond | None:
        return self._fonds.get(fond_id)

    def list(self) -> list[dict[str, object]]:
        return [asdict(x) for x in sorted(self._fonds.values(), key=lambda x: x.fond_id)]

    def summary(self) -> dict[str, int]:
        return {
            "fonds": len(self._fonds),
            "digitized_partial": sum(x.digital_access_status == "digitized_partial" for x in self._fonds.values()),
            "online_finding_aid": sum(x.digital_access_status == "online_finding_aid" for x in self._fonds.values()),
            "originals_inspected": sum(x.evidence_status == "original_inspected" for x in self._fonds.values()),
            "rights_unknown": sum(x.rights_status == "unknown" for x in self._fonds.values()),
        }


def initial_national_archives_judicial_fonds() -> HistoricalJudicialFondCatalog:
    na = "https://www.nacr.cz/wp-content/uploads/2025/05/NA-pruvodce.pdf"
    guide = "https://barn.portafontium.cz/cbguide/nacr?language=cs"
    return HistoricalJudicialFondCatalog((
        HistoricalFond(
            "CZ-NA-LAND-TABLES", "Národní archiv", "Desky zemské",
            "1351", "1883", "1964", "land_record", "Zemský soud a úřad desek zemských",
            "Více než sto druhů vkladů soukromého sporného i nesporného práva a práva veřejného.",
            "digitized_partial", "https://www.nacr.cz/verejnost/badatelna/digitalni-badatelna/desky-zemske",
            na, notes="Fondový popis: 1351–1883 [1964]. Starší knihy před rokem 1541 jsou z větší části ztraceny.",
        ),
        HistoricalFond(
            "CZ-NA-APPEAL-COURT", "Národní archiv", "Apelační soud",
            "1548", "1789", "1827", "court", "Apelační soud / Všeobecný apelační soud",
            "Písemná pozůstalost odvolací soudní instance pro města zemí České koruny.",
            "online_finding_aid", None, guide,
            notes="Fondový popis uvádí 1548–1789 (1827); závorkové datum se zachovává samostatně.",
        ),
        HistoricalFond(
            "CZ-NA-DVORSKE-DESKY", "Národní archiv", "Desky dvorské",
            "1341", "1876", "1899", "court_register", "Dvorský soud",
            "Písemnosti dvorského soudu; záležitosti manů a leníků českého krále, také trestní a politická agenda.",
            "online_finding_aid", None, guide,
            notes="Fondový popis uvádí 1341–1876 [1899].",
        ),
        HistoricalFond(
            "CZ-NA-CZECH-FIEFS", "Národní archiv", "Česká léna",
            "1414", "1910", None, "fief_record", "Lenní správa České koruny",
            "Písemnosti k lenním vztahům uvnitř České koruny.",
            "online_finding_aid", None, guide,
            notes="Fondový popis uvádí (1414) 1511–1910; počáteční údaj v závorce je třeba zachovat jako předběžnou dataci.",
        ),
        HistoricalFond(
            "CZ-NA-GERMAN-FIEFS-ADMIN", "Národní archiv", "Hejtmanství německých lén",
            "1501", "1867", "1906", "fief_record", "Hejtmanství německých lén",
            "Písemnosti správy zahraničních lén České koruny.",
            "online_finding_aid", None, guide,
            notes="Fondový popis uvádí (1251) 1501–1867 (1906).",
        ),
        HistoricalFond(
            "CZ-NA-GERMAN-FIEFS-TABLES", "Národní archiv", "Desky Hejtmanství německých lén",
            "1500", "1851", "1454", "land_record", "Hejtmanství německých lén",
            "Knihy a zápisy k zahraničním lénům České koruny.",
            "online_finding_aid", None, guide,
            notes="Fondový popis uvádí (1454) 1500–1851.",
        ),
        HistoricalFond(
            "CZ-NA-FREEMEN-BOOKS", "Národní archiv", "Knihy svobodnické",
            "1542", "1850", None, "property_record", "Knihy svobodnické",
            "Vklady nesporného majetkoprávního charakteru svobodníků, osobně svobodných vlastníků poddaných přímo králi.",
            "online_finding_aid", None, guide,
        ),
    ))
