"""Evidence catalogue for historical courts and archival fonds in Czech lands.

This is a source-backed finding aid, not a complete list of courts or surviving
case files. Entries describe institutions and archival fonds separately.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable


class HistoricalCourtCatalogError(ValueError):
    """Invalid historical court or archival source metadata."""


@dataclass(frozen=True)
class HistoricalCourtEntry:
    court_id: str
    name_cs: str
    name_variants: tuple[str, ...]
    territory: str
    court_type: str
    period_from: str
    period_to: str | None
    competence_summary: str
    source_refs: tuple[str, ...]
    evidence_status: str = "secondary_source_documented"
    notes: str = ""


@dataclass(frozen=True)
class HistoricalArchiveFond:
    fond_id: str
    repository: str
    title: str
    date_from: str | None
    date_to: str | None
    court_id: str | None
    record_kinds: tuple[str, ...]
    survival_status: str
    access_url: str
    source_refs: tuple[str, ...]
    rights_status: str = "unknown"
    notes: str = ""


class HistoricalCourtSourceCatalog:
    """Append-only in-memory source catalogue; no archival content is copied."""

    COURT_TYPES = {
        "provincial", "minor_provincial", "chamber", "appellate", "royal_court",
        "town", "manorial", "ecclesiastical", "mining", "boundary", "regional",
        "district", "unknown",
    }
    EVIDENCE = {
        "primary_source_seen", "archival_finding_aid", "secondary_source_documented",
        "research_lead_unverified",
    }
    SURVIVAL = {
        "extant", "partly_extant", "destroyed_known", "fragmentary",
        "not_assessed", "unknown",
    }

    def __init__(
        self,
        courts: Iterable[HistoricalCourtEntry] = (),
        fonds: Iterable[HistoricalArchiveFond] = (),
    ):
        self._courts: dict[str, HistoricalCourtEntry] = {}
        self._fonds: dict[str, HistoricalArchiveFond] = {}
        for court in courts:
            self.add_court(court)
        for fond in fonds:
            self.add_fond(fond)

    @staticmethod
    def _required(*values: str) -> None:
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise HistoricalCourtCatalogError("required metadata is missing")

    def add_court(self, court: HistoricalCourtEntry) -> HistoricalCourtEntry:
        self._required(court.court_id, court.name_cs, court.territory, court.court_type,
                       court.period_from, court.competence_summary)
        if court.court_type not in self.COURT_TYPES:
            raise HistoricalCourtCatalogError("unsupported court_type")
        if court.evidence_status not in self.EVIDENCE:
            raise HistoricalCourtCatalogError("unsupported evidence_status")
        if not court.source_refs:
            raise HistoricalCourtCatalogError("at least one source reference is required")
        if court.period_to and court.period_to < court.period_from:
            raise HistoricalCourtCatalogError("period_to precedes period_from")
        previous = self._courts.get(court.court_id)
        if previous is not None and previous != court:
            raise HistoricalCourtCatalogError("conflicting duplicate court_id")
        self._courts[court.court_id] = court
        return court

    def add_fond(self, fond: HistoricalArchiveFond) -> HistoricalArchiveFond:
        self._required(fond.fond_id, fond.repository, fond.title, fond.survival_status,
                       fond.access_url)
        if fond.survival_status not in self.SURVIVAL:
            raise HistoricalCourtCatalogError("unsupported survival_status")
        if not fond.source_refs:
            raise HistoricalCourtCatalogError("at least one source reference is required")
        if fond.date_from and fond.date_to and fond.date_to < fond.date_from:
            raise HistoricalCourtCatalogError("date_to precedes date_from")
        if fond.court_id and fond.court_id not in self._courts:
            raise HistoricalCourtCatalogError("fond references an unknown court_id")
        previous = self._fonds.get(fond.fond_id)
        if previous is not None and previous != fond:
            raise HistoricalCourtCatalogError("conflicting duplicate fond_id")
        self._fonds[fond.fond_id] = fond
        return fond

    def get_court(self, court_id: str) -> HistoricalCourtEntry | None:
        return self._courts.get(court_id)

    def get_fond(self, fond_id: str) -> HistoricalArchiveFond | None:
        return self._fonds.get(fond_id)

    def list_courts(self, territory: str | None = None) -> list[dict[str, object]]:
        values = self._courts.values()
        if territory:
            values = (item for item in values if item.territory == territory)
        return [asdict(item) for item in sorted(values, key=lambda x: (x.period_from, x.court_id))]

    def list_fonds(self, repository: str | None = None) -> list[dict[str, object]]:
        values = self._fonds.values()
        if repository:
            values = (item for item in values if item.repository == repository)
        return [asdict(item) for item in sorted(values, key=lambda x: x.fond_id)]

    def coverage_summary(self) -> dict[str, int]:
        return {
            "court_entries": len(self._courts),
            "archival_fonds": len(self._fonds),
            "primary_sources_seen": sum(
                item.evidence_status == "primary_source_seen" for item in self._courts.values()
            ),
            "fonds_with_unknown_rights": sum(
                item.rights_status == "unknown" for item in self._fonds.values()
            ),
        }


def documented_czech_historical_catalog() -> HistoricalCourtSourceCatalog:
    """Initial finding-aid seed; years are source-described, not universal start dates."""
    courts = (
        HistoricalCourtEntry(
            "CZ-HIST-BOHEMIAN-LAND-COURT", "Zemský soud Království českého",
            ("soud zemský", "judicium terrae"),
            "Čechy", "provincial", "1260", None,
            "Zemské soudnictví; agenda doložená zejména v zemských deskách.",
            ("NA-BOHEMIAN-LAND-TABLES", "NA-LABYRINT-LAND-TABLES"),
            notes="Počátek instituce a počátek dochovaných knih nejsou totožné.",
        ),
        HistoricalCourtEntry(
            "CZ-HIST-MORAVIAN-LAND-COURT", "Zemský soud Markrabství moravského",
            ("soud zemský moravský", "judicium terrae Moraviae"),
            "Morava", "provincial", "1348", None,
            "Zemské soudnictví; jednání v Brně a Olomouci, oddělené řady zemských desek.",
            ("NA-MORAVIAN-LAND-TABLES", "NA-MINOR-PROVINCIAL-COURT"),
            notes="Moravské zemské soudnictví nebylo totožné s českým.",
        ),
        HistoricalCourtEntry(
            "CZ-HIST-COURT-OF-COURT-OF-BOHEMIA", "Dvorský soud Království českého",
            ("soud dvorský", "curia regis"),
            "Čechy", "royal_court", "1341", None,
            "Královská soudní instituce; trestní a politické záležitosti a lenní agenda.",
            ("NA-COURT-BOOKS", "NA-COURT-FONDS"),
            notes="Desky dvorské se zachovaly; rozsah pravomoci se v čase měnil.",
        ),
        HistoricalCourtEntry(
            "CZ-HIST-APPEAL-COURT-PRAGUE", "Apelační soud v Praze",
            ("Rada nad apelacemi", "Všeobecný apelační soud"),
            "České země / později Čechy", "appellate", "1548", "1850",
            "Odvolací instance původně pro rozhodnutí městských soudů; kompetence se měnila.",
            ("NA-APPEAL-COURT-FOND", "CU-APPEAL-COURT-THESIS"),
            notes="Roku 1783 se název změnil na Všeobecný apelační soud; roku 1850 transformace.",
        ),
        HistoricalCourtEntry(
            "CZ-HIST-MORAVIAN-MINOR-PROVINCIAL", "Menší zemský soud Markrabství moravského",
            ("menší soud zemský", "czuda minor"),
            "Morava", "minor_provincial", "1576", "1618",
            "Agenda sporů o menší peněžní částky; instituce stavovské monarchie.",
            ("TA-RESEARCH-MINOR-PROVINCIAL-COURT",),
            evidence_status="secondary_source_documented",
            notes="Studie analyzuje dvě dochované rukopisné knihy; datace zde vymezuje doložený výzkumný soubor.",
        ),
        HistoricalCourtEntry(
            "CZ-HIST-BOHEMIAN-CHAMBER-COURT", "Komorní soud Království českého",
            ("soud komorní", "Kammergericht"),
            "Čechy", "chamber", "late-14th-century", "1547",
            "Královská soudní instituce; přesná agenda a institucionální proměny vyžadují další pramenné ověření.",
            ("OXFORD-MEDIEVAL-COURTS", "FONTES-LEGAL-SOURCES"),
            evidence_status="secondary_source_documented",
        ),
        HistoricalCourtEntry(
            "CZ-HIST-BOHEMIAN-BOUNDARY-COURT", "Mezní soud / soud mezní",
            ("soud mezní", "mezní právo"),
            "Čechy", "boundary", "medieval", None,
            "Spory o hranice panství a pozemků.",
            ("OXFORD-MEDIEVAL-COURTS", "FONTES-LEGAL-SOURCES"),
            evidence_status="secondary_source_documented",
        ),
        HistoricalCourtEntry(
            "CZ-HIST-BOHEMIAN-HIGH-BURGRAVE-COURT", "Soud nejvyššího purkrabího pražského",
            ("soud purkrabský",),
            "Čechy", "royal_court", "medieval", None,
            "Spory o rukojemství a dluhy zajištěné dlužními úpisy.",
            ("OXFORD-MEDIEVAL-COURTS",),
            evidence_status="secondary_source_documented",
        ),
        HistoricalCourtEntry(
            "CZ-HIST-TOWN-COURTS", "Městské soudy českých zemí",
            ("městské právo", "městský soud"),
            "Čechy, Morava a Slezsko", "town", "medieval", None,
            "Soudnictví podle městského práva; místní pravomoc a odvolací vazby se lišily.",
            ("OXFORD-MEDIEVAL-COURTS", "NA-APPEAL-COURT-FOND"),
            evidence_status="secondary_source_documented",
        ),
        HistoricalCourtEntry(
            "CZ-HIST-MANORIAL-COURTS", "Vrchnostenské a poddanské soudy",
            ("soudy vrchnostenské", "soudy poddanské"),
            "Čechy, Morava a Slezsko", "manorial", "medieval", "1848",
            "Soudnictví nad poddanými a v rámci vrchnostenských panství; rozsah se měnil.",
            ("OXFORD-MEDIEVAL-COURTS", "CZECH-LEGAL-HISTORY-STUDY"),
            evidence_status="secondary_source_documented",
        ),
        HistoricalCourtEntry(
            "CZ-HIST-ECCLESIASTICAL-COURTS", "Církevní soudy v českých zemích",
            ("duchovní soudy", "officiality"),
            "Čechy, Morava a Slezsko", "ecclesiastical", "medieval", None,
            "Církevní jurisdikce; konkrétní soudy a kompetence nutno rozepisovat podle diecéze a období.",
            ("CZECH-LEGAL-HISTORY-STUDY", "MORAVIAN-COURT-HISTORY"),
            evidence_status="secondary_source_documented",
        ),
        HistoricalCourtEntry(
            "CZ-HIST-MINING-COURTS", "Horní soudy v českých zemích",
            ("horní soud", "bergericht"),
            "Čechy, Morava a Slezsko", "mining", "medieval", None,
            "Soudnictví ve věcech horního práva; lokální organizace podle horních revírů.",
            ("MORAVIAN-COURT-HISTORY", "JUS-REGALE-MONTANORUM"),
            evidence_status="secondary_source_documented",
        ),
    )
    fonds = (
        HistoricalArchiveFond(
            "NA-BOHEMIAN-LAND-TABLES", "Národní archiv", "Desky zemské Království českého",
            "1351", "1883", "CZ-HIST-BOHEMIAN-LAND-COURT",
            ("kvaterny", "půhonné zápisy", "trhové zápisy", "zápisné a památné knihy"),
            "partly_extant", "https://www.nacr.cz/",
            ("NA-COURT-FONDS", "NA-LABYRINT-LAND-TABLES"),
            notes="Původní řada byla založena ve 13. století; většina knih shořela 2. 6. 1541; půhonné desky 1316–1325 se zachovaly.",
        ),
        HistoricalArchiveFond(
            "NA-COURT-BOOKS", "Národní archiv", "Desky dvorské",
            "1341", "1876", "CZ-HIST-COURT-OF-COURT-OF-BOHEMIA",
            ("dvorské knihy", "soudní zápisy", "lenní a trestní agenda"),
            "partly_extant", "https://www.nacr.cz/",
            ("NA-COURT-FONDS", "NA-COURT-BOOKS-HISTORY"),
            notes="Desky dvorské se zachovaly při požáru roku 1541; fondové časové údaje vyjadřují rozsah archivního souboru.",
        ),
        HistoricalArchiveFond(
            "NA-APPEAL-COURT-FOND", "Národní archiv", "Apelační soud",
            "1548", "1789", "CZ-HIST-APPEAL-COURT-PRAGUE",
            ("spisy odvolacích řízení", "soudní registratury"),
            "extant", "https://www.nacr.cz/",
            ("NA-COURT-FONDS", "PORTAFONTIUM-NA-COURT-FONDS"),
            notes="Fondový popis uvádí 1548–1789 (1827); závorkové datum je třeba zachovat jako katalogizační údaj.",
        ),
    )
    return HistoricalCourtSourceCatalog(courts, fonds)
