"""Catalogue of individually identifiable historical legal and judicial sources.

Seed entries are research leads, not imported archival originals or case files.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable


class HistoricalSourceError(ValueError):
    pass


@dataclass(frozen=True)
class HistoricalSourceItem:
    source_id: str
    title: str
    source_kind: str
    territory: str
    date_from: str | None
    date_to: str | None
    repository_or_publisher: str
    locator: str
    source_url: str
    evidence_level: str
    content_status: str
    rights_status: str
    related_court_id: str | None = None
    notes: str = ""


class HistoricalSourceItemCatalog:
    KINDS = {
        "charter", "mandate", "court_register", "land_table", "court_book",
        "ecclesiastical_register", "legal_code", "published_edition",
        "regest", "archival_finding_aid", "research_article",
    }
    EVIDENCE = {
        "original_inspected", "digital_image_available", "catalogue_description",
        "published_edition", "secondary_research", "research_lead",
    }
    CONTENT = {
        "original_available", "partial_original", "edition_available",
        "regest_only", "catalogue_only", "fragment", "lost", "not_checked",
    }
    RIGHTS = {"permitted", "restricted", "prohibited", "unknown"}

    def __init__(self, items: Iterable[HistoricalSourceItem] = ()):
        self._items: dict[str, HistoricalSourceItem] = {}
        for item in items:
            self.add(item)

    def add(self, item: HistoricalSourceItem) -> HistoricalSourceItem:
        required = (item.source_id, item.title, item.source_kind, item.territory,
                    item.repository_or_publisher, item.locator, item.source_url)
        if any(not isinstance(value, str) or not value.strip() for value in required):
            raise HistoricalSourceError("required source metadata is missing")
        if item.source_kind not in self.KINDS:
            raise HistoricalSourceError("unsupported source_kind")
        if item.evidence_level not in self.EVIDENCE:
            raise HistoricalSourceError("unsupported evidence_level")
        if item.content_status not in self.CONTENT or item.rights_status not in self.RIGHTS:
            raise HistoricalSourceError("unsupported content or rights status")
        if item.date_from and item.date_to and item.date_to < item.date_from:
            raise HistoricalSourceError("date_to precedes date_from")
        previous = self._items.get(item.source_id)
        if previous is not None and previous != item:
            raise HistoricalSourceError("conflicting duplicate source_id")
        self._items[item.source_id] = item
        return item

    def get(self, source_id: str) -> HistoricalSourceItem | None:
        return self._items.get(source_id)

    def list(self, territory: str | None = None) -> list[dict[str, object]]:
        values = self._items.values()
        if territory:
            values = (item for item in values if item.territory == territory)
        return [asdict(item) for item in sorted(values, key=lambda x: (x.date_from or "", x.source_id))]

    def summary(self) -> dict[str, int]:
        return {
            "source_items": len(self._items),
            "originals_inspected": sum(x.evidence_level == "original_inspected" for x in self._items.values()),
            "research_leads": sum(x.evidence_level == "research_lead" for x in self._items.values()),
            "rights_unknown": sum(x.rights_status == "unknown" for x in self._items.values()),
        }


def initial_medieval_czech_source_catalog() -> HistoricalSourceItemCatalog:
    return HistoricalSourceItemCatalog((
        HistoricalSourceItem(
            "CZ-HIST-SOURCE-1284-MANDATE",
            "Mandát zemského soudu z roku 1284 (identifikace podle odborné literatury)",
            "mandate", "Čechy", "1284", "1284", "Odborná literatura",
            "Konkrétní signatura a edice musí být doplněna po ověření",
            "https://dokumen.pub/oxford-handbook-of-medieval-central-europe-9780190920715-9780190920739-0190920718.html",
            "secondary_research", "not_checked", "unknown",
            "CZ-HIST-BOHEMIAN-LAND-COURT",
            "Literatura jej popisuje jako jediný dochovaný dokument zemského soudu z pozdně přemyslovského období; nejde o úplný soudní spis.",
        ),
        HistoricalSourceItem(
            "CZ-HIST-SOURCE-BOHEMIAN-LAND-TABLES",
            "Zemské desky Království českého",
            "land_table", "Čechy", "1260", "1883", "Národní archiv",
            "Fond a jednotlivé kvaterny; přesné signatury doplnit z inventáře",
            "https://www.nacr.cz/wp-content/uploads/2021/05/labyrint-Kvaterny-desek-zemskych-2.pdf",
            "catalogue_description", "partial_original", "unknown",
            "CZ-HIST-BOHEMIAN-LAND-COURT",
            "Požár roku 1541 zničil většinu starších knih; zachované řady a pozdější opisy musí být rozlišeny.",
        ),
        HistoricalSourceItem(
            "CZ-HIST-SOURCE-DVORSKE-DESKY",
            "Desky dvorské",
            "court_book", "Čechy", "1341", "1876", "Národní archiv",
            "Archivní fond Desky dvorské; přesné signatury podle inventáře",
            "https://old.nacr.cz/C-fondy/pruv.aspx",
            "catalogue_description", "partial_original", "unknown",
            "CZ-HIST-COURT-OF-COURT-OF-BOHEMIA",
            "Soudní knihy se zachovaly přes požár roku 1541; rozsah konkrétních řad je nutno ověřit.",
        ),
        HistoricalSourceItem(
            "CZ-HIST-SOURCE-MORAVIAN-LAND-TABLES",
            "Moravské zemské desky",
            "land_table", "Morava", "1348", None, "Moravský zemský archiv",
            "Zemské desky v brněnské a olomoucké řadě; doplnit inventární jednotku",
            "https://www.mza.cz/",
            "catalogue_description", "not_checked", "unknown",
            "CZ-HIST-MORAVIAN-LAND-COURT",
            "Nezaměňovat institucionální počátek s datací dochované konkrétní knihy.",
        ),
        HistoricalSourceItem(
            "CZ-HIST-SOURCE-PRAGUE-ECCLESIASTICAL-BOOKS",
            "Knihy pražských církevních soudů a generálních vikářů",
            "ecclesiastical_register", "Čechy", "1373", "1424", "Odborné edice a archivní literatura",
            "Jednotlivé knihy a folia musí být rozlišeny podle edice a signatury",
            "https://nlp.fi.muni.cz/projekty/ahisto/portal/",
            "secondary_research", "edition_available", "unknown",
            "CZ-HIST-ECCLESIASTICAL-COURTS",
            "Výzkum uvádí dochované časové řady 1373–1408 a 1420–1424; jednotlivé knihy mají mezery.",
        ),
        HistoricalSourceItem(
            "CZ-HIST-SOURCE-MORAVIAN-HONOUR-LAWSUITS",
            "Zápisy sporů o čest v knize moravského zemského hejtmana Václava z Ludanic",
            "court_register", "Morava", "1541", "1556", "Odborná edice / archivní výzkum",
            "Kniha hejtmana Václava z Ludanic; přesná signatura a edice k ověření",
            "https://starfos.tacr.cz/en/vysledky-vyzkumu/RIV%2F61989592%3A15220%2F23%3A73622589",
            "secondary_research", "edition_available", "unknown",
            "CZ-HIST-MORAVIAN-LAND-COURT",
            "Záznamy sporů o čest v olomouckém kraji; nejde o všechny soudní spory daného období.",
        ),
        HistoricalSourceItem(
            "CZ-HIST-SOURCE-AHISTO-EDITION-PORTAL",
            "AHISTO – digitální portál historických pramenů",
            "published_edition", "Čechy a Morava", None, None, "Masarykova univerzita",
            "Portál edic, regest a transkripcí",
            "https://nlp.fi.muni.cz/projekty/ahisto/portal/",
            "digital_image_available", "edition_available", "unknown",
            notes="Portál je rozcestník k edicím; jednotlivé záznamy vyžadují vlastní bibliografická metadata.",
        ),
    ))
