from worldcore.historical_archive_location import (
    AccessStatus,
    ArchivalImageAsset,
    DigitalArchiveReference,
    EvidenceStatus,
    HistoricalArchiveLocationRecord,
    PhysicalArchiveLocation,
)


def test_location_record_accepts_physical_and_digital_evidence():
    record = HistoricalArchiveLocationRecord(
        record_id="LOC-0001",
        archival_item_id="ITEM-0001",
        physical_locations=(
            PhysicalArchiveLocation(
                institution="Národní archiv",
                city="Praha",
                fond_or_collection="Desky zemské",
                evidence_status=EvidenceStatus.REPORTED,
            ),
        ),
        digital_references=(
            DigitalArchiveReference(
                portal_name="Digitální badatelna",
                record_url="https://example.invalid/item/1",
                access_status=AccessStatus.ONLINE_LOGIN,
            ),
        ),
    )
    assert record.validate() == []


def test_image_asset_checks_sha256_and_dimensions():
    record = HistoricalArchiveLocationRecord(
        record_id="LOC-0002",
        archival_item_id="ITEM-0002",
        image_assets=(
            ArchivalImageAsset(
                asset_id="IMG-0001",
                archival_item_id="ITEM-0002",
                pixel_width=1200,
                pixel_height=1800,
                sha256="a" * 64,
            ),
        ),
    )
    assert record.validate() == []


def test_invalid_image_metadata_is_reported():
    record = HistoricalArchiveLocationRecord(
        record_id="LOC-0003",
        archival_item_id="ITEM-0003",
        image_assets=(
            ArchivalImageAsset(
                asset_id="IMG-0002",
                archival_item_id="ITEM-0003",
                pixel_width=0,
                sha256="not-a-hash",
            ),
        ),
    )
    errors = record.validate()
    assert "pixel_width must be positive" in errors
    assert "sha256 must be a 64-character hexadecimal digest" in errors
