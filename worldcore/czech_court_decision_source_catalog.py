"""Evidence catalogue for Czech court-decision datasets.

Counts and licence statements are snapshots of cited dataset documentation, not
an authorization to redistribute every underlying court document or train every
model. Dataset configurations are kept separate because their licences differ.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable


class CourtDecisionCatalogError(ValueError):
    """Invalid court decision source metadata."""


@dataclass(frozen=True)
class CourtDecisionSource:
    source_id: str
    title: str
    source_url: str
    dataset_config: str
    record_count: int
    court_levels: tuple[str, ...]
    period_from: str
    period_to: str
    license_id: str
    commercial_use: str
    redistribution: str
    ai_training: str
    source_status: str
    notes: str = ""


@dataclass(frozen=True)
class CourtType:
    court_type_id: str
    label_cs: str
    level: str
    current_or_historical: str
    source_status: str


class CzechCourtDecisionSourceCatalog:
    """Small, explicit catalogue; no download or rights inference is performed."""

    COURT_TYPES = (
        CourtType("CZ-DISTRICT", "Okresní soud", "lower", "current", "category_only"),
        CourtType("CZ-REGIONAL", "Krajský soud", "lower", "current", "category_only"),
        CourtType("CZ-HIGH", "Vrchní soud", "lower", "current", "category_only"),
        CourtType("CZ-SUPREME", "Nejvyšší soud", "apex", "current", "category_only"),
        CourtType("CZ-SAC", "Nejvyšší správní soud", "apex", "current", "category_only"),
        CourtType("CZ-CONSTITUTIONAL", "Ústavní soud", "constitutional", "current", "category_only"),
    )

    def __init__(self, sources: Iterable[CourtDecisionSource] = ()):
        self._sources: dict[str, CourtDecisionSource] = {}
        for source in sources:
            self.add(source)

    def add(self, source: CourtDecisionSource) -> CourtDecisionSource:
        required = (source.source_id, source.title, source.source_url,
                    source.dataset_config, source.license_id, source.period_from,
                    source.period_to, source.source_status)
        if any(not isinstance(value, str) or not value.strip() for value in required):
            raise CourtDecisionCatalogError("source identity, URL, config, licence and period are required")
        if type(source.record_count) is not int or source.record_count < 0:
            raise CourtDecisionCatalogError("record_count must be a non-negative integer")
        if not source.court_levels:
            raise CourtDecisionCatalogError("at least one court level is required")
        if source.commercial_use not in {"permitted", "prohibited", "conditional", "unknown"}:
            raise CourtDecisionCatalogError("invalid commercial_use")
        if source.redistribution not in {"permitted", "prohibited", "conditional", "unknown"}:
            raise CourtDecisionCatalogError("invalid redistribution")
        if source.ai_training not in {"permitted", "prohibited", "conditional", "unknown"}:
            raise CourtDecisionCatalogError("invalid ai_training")
        previous = self._sources.get(source.source_id)
        if previous is not None and previous != source:
            raise CourtDecisionCatalogError("conflicting duplicate source_id")
        self._sources[source.source_id] = source
        return source

    def get(self, source_id: str) -> CourtDecisionSource | None:
        return self._sources.get(source_id)

    def list_sources(self) -> list[dict[str, object]]:
        return [asdict(item) for item in sorted(self._sources.values(), key=lambda x: x.source_id)]

    def total_records(self) -> int:
        """Sum only distinct source configurations registered in this catalogue."""
        return sum(item.record_count for item in self._sources.values())

    def license_matrix(self) -> list[dict[str, str]]:
        return [
            {
                "source_id": item.source_id,
                "config": item.dataset_config,
                "license_id": item.license_id,
                "commercial_use": item.commercial_use,
                "redistribution": item.redistribution,
                "ai_training": item.ai_training,
            }
            for item in sorted(self._sources.values(), key=lambda x: x.source_id)
        ]


def documented_huggingface_snapshot() -> CzechCourtDecisionSourceCatalog:
    """Dataset-card snapshot checked 20 Dec 2026; no records are downloaded."""
    url = "https://huggingface.co/datasets/overthelex/cz-court-decisions"
    return CzechCourtDecisionSourceCatalog((
        CourtDecisionSource(
            source_id="HF-CZ-COURT-DECISIONS-JUSTICE",
            title="Czech Court Decisions – lower courts",
            source_url=url,
            dataset_config="justice",
            record_count=539_622,
            court_levels=("district", "regional", "high"),
            period_from="2020",
            period_to="2026",
            license_id="CC-BY-4.0",
            commercial_use="permitted",
            redistribution="conditional",
            ai_training="unknown",
            source_status="dataset_card_documented_not_independently_audited",
            notes="Dataset card attributes this configuration to rozhodnuti.justice.cz.",
        ),
        CourtDecisionSource(
            source_id="HF-CZ-COURT-DECISIONS-CZCDC",
            title="Czech Court Decisions – apex courts",
            source_url=url,
            dataset_config="czcdc",
            record_count=331_549,
            court_levels=("supreme", "supreme_administrative", "constitutional"),
            period_from="1993",
            period_to="2023",
            license_id="CC-BY-NC-SA-4.0",
            commercial_use="prohibited",
            redistribution="conditional",
            ai_training="prohibited",
            source_status="dataset_card_documented_not_independently_audited",
            notes="Combined CzCDC and Paulik/Zenodo subset; non-commercial share-alike terms.",
        ),
    ))


# The handwritten note contains a separate figure. Its source and definition are
# not identifiable from the photograph, so it must not be added to dataset totals.
UNVERIFIED_HANDWRITTEN_COUNT = {
    "value": 327_591,
    "status": "unverified_photo_note",
    "meaning": "unknown; possibly a separate API/source count",
}
