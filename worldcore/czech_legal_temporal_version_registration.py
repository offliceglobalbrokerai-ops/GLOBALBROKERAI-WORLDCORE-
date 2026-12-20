"""Fail-closed registration of Czech temporal versions from reviewed binding artifacts."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from .czech_legal_artifact_verification import CzechLegalArtifactVerifier
from .legal_raw_archive import LegalRawArchive
from .legal_temporal_version import LegalTemporalVersionEngine, LegalTextVersion


class CzechLegalTemporalRegistrationError(ValueError):
    """Raised when a temporal version lacks required source and rights evidence."""


@dataclass(frozen=True)
class CzechLegalTemporalRegistration:
    version: LegalTextVersion
    official_identifier: str


class CzechLegalTemporalVersionRegistrar:
    """Gate temporal registration on a human-reviewed promulgated artifact and rights."""

    def __init__(
        self,
        archive: LegalRawArchive,
        artifact_verifier: CzechLegalArtifactVerifier,
        temporal_engine: LegalTemporalVersionEngine,
    ) -> None:
        self.archive = archive
        self.artifact_verifier = artifact_verifier
        self.temporal_engine = temporal_engine

    def register(self, registration: CzechLegalTemporalRegistration) -> dict[str, Any]:
        version = registration.version
        if version.jurisdiction_id != "CZ":
            raise CzechLegalTemporalRegistrationError("only Czech jurisdiction versions are accepted")
        if not isinstance(registration.official_identifier, str) or not registration.official_identifier.strip():
            raise CzechLegalTemporalRegistrationError("official_identifier is required")

        archived = self.archive.get(version.archive_id)
        if archived is None:
            raise CzechLegalTemporalRegistrationError("source archive record does not exist")
        if archived["jurisdiction_id"] != "CZ":
            raise CzechLegalTemporalRegistrationError("archive jurisdiction does not match CZ")
        if archived["rights_status"] != "permitted":
            raise CzechLegalTemporalRegistrationError(
                "temporal registration requires rights_status=permitted"
            )

        review = self.artifact_verifier.get_review(version.archive_id)
        if review is None:
            raise CzechLegalTemporalRegistrationError(
                "source artifact has no human-reviewed classification"
            )
        if review["classification"] != "promulgated_binding_pdf":
            raise CzechLegalTemporalRegistrationError(
                "temporal registration requires promulgated_binding_pdf classification"
            )
        if review["official_identifier"] != registration.official_identifier.strip():
            raise CzechLegalTemporalRegistrationError(
                "official identifier does not match the reviewed artifact"
            )

        payload = self.archive.read_content(version.archive_id)
        digest = hashlib.sha256(payload).hexdigest()
        if (
            digest != archived["content_sha256"]
            or digest != review["content_sha256"]
            or len(payload) != archived["byte_length"]
        ):
            raise CzechLegalTemporalRegistrationError(
                "archived bytes do not match the reviewed artifact hash"
            )
        if review["legal_content_verified"] or review["legal_validity_verified"]:
            raise CzechLegalTemporalRegistrationError(
                "unexpected legal certification flag; manual governance review required"
            )

        result = self.temporal_engine.add_version(version)
        result["registration_gate"] = "passed_source_classification_and_rights_checks"
        result["artifact_review_id"] = review["review_id"]
        result["official_identifier"] = registration.official_identifier.strip()
        result["legal_content_verified"] = False
        result["legal_validity_verified"] = False
        return result
