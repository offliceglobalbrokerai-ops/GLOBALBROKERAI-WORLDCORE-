from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum


class PublicationStatus(StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    PUBLISHED = "published"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


@dataclass(frozen=True, slots=True)
class CreatorAsset:
    asset_id: str
    owner_id: str
    tenant_id: str
    title: str
    status: PublicationStatus = PublicationStatus.DRAFT
    review_id: str | None = None


class PublishingService:
    """In-memory workflow prototype; reviewer identity must be authorized upstream."""
    def __init__(self) -> None:
        self._assets: dict[str, CreatorAsset] = {}

    def create(self, asset: CreatorAsset) -> CreatorAsset:
        if not all((asset.asset_id, asset.owner_id, asset.tenant_id, asset.title)):
            raise ValueError("Asset identity and title are required")
        if asset.asset_id in self._assets:
            raise ValueError("Asset already exists")
        if asset.status != PublicationStatus.DRAFT:
            raise ValueError("New assets must start as drafts")
        self._assets[asset.asset_id] = asset
        return asset

    def submit_for_review(self, asset_id: str, tenant_id: str, review_id: str) -> CreatorAsset:
        asset = self._get(asset_id, tenant_id)
        if asset.status != PublicationStatus.DRAFT or not review_id:
            raise ValueError("Asset cannot be submitted")
        updated = replace(asset, status=PublicationStatus.IN_REVIEW, review_id=review_id)
        self._assets[asset_id] = updated
        return updated

    def decide_review(self, asset_id: str, tenant_id: str, *,
                      approved: bool, reviewer_id: str) -> CreatorAsset:
        asset = self._get(asset_id, tenant_id)
        if asset.status != PublicationStatus.IN_REVIEW or not reviewer_id:
            raise ValueError("Asset is not awaiting review")
        updated = replace(asset, status=(PublicationStatus.APPROVED if approved
                                        else PublicationStatus.REJECTED))
        self._assets[asset_id] = updated
        return updated

    def publish(self, asset_id: str, tenant_id: str) -> CreatorAsset:
        asset = self._get(asset_id, tenant_id)
        if asset.status != PublicationStatus.APPROVED:
            raise ValueError("Only approved assets may be published")
        updated = replace(asset, status=PublicationStatus.PUBLISHED)
        self._assets[asset_id] = updated
        return updated

    def _get(self, asset_id: str, tenant_id: str) -> CreatorAsset:
        asset = self._assets.get(asset_id)
        if asset is None or asset.tenant_id != tenant_id:
            raise LookupError("Asset not found")
        return asset
