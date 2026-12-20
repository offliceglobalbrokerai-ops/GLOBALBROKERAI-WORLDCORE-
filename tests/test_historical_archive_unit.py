from worldcore.historical_archive_unit import (
    ArchiveUnit,
    ArchiveUnitImageLink,
    UnitLevel,
)


def test_folio_requires_volume_and_records_recto_verso():
    unit = ArchiveUnit(
        unit_id="UNIT-FOL-1",
        parent_unit_id="UNIT-VOL-1",
        level=UnitLevel.FOLIO,
        title="Folio 12 verso",
        institution_id="ARCHIVE-NA",
        volume_number="12",
        folio_number="12",
        folio_side="verso",
    )
    assert unit.validate() == []


def test_folio_without_volume_is_invalid():
    unit = ArchiveUnit(
        unit_id="UNIT-FOL-2",
        parent_unit_id=None,
        level=UnitLevel.FOLIO,
        title="Folio without known volume",
        institution_id="ARCHIVE-NA",
    )
    assert "folio unit requires volume_number" in unit.validate()


def test_image_link_validates_viewer_index_and_confidence():
    link = ArchiveUnitImageLink(
        link_id="LINK-1",
        unit_id="UNIT-FOL-1",
        image_asset_id="IMG-1",
        viewer_page_index=3,
        source_page_label="12v",
        confidence=0.98,
    )
    assert link.validate() == []
    invalid = ArchiveUnitImageLink(
        link_id="LINK-2",
        unit_id="UNIT-FOL-1",
        image_asset_id="IMG-1",
        viewer_page_index=-1,
        confidence=1.5,
    )
    assert len(invalid.validate()) == 2
