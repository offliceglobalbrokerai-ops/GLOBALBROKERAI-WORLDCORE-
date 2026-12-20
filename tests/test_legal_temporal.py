import pytest

from worldcore.legal_temporal import (
    add_provision, add_relation, connect, provision_as_of, register_act, relations_from
)


def setup_act(db):
    register_act(
        db, act_id="cz:1/2020", jurisdiction="CZ", official_identifier="1/2020 Sb.",
        title="Testovací zákon", act_type="law", source_uri="https://example.test/act",
        record_status="enacted", publication_date="2020-01-01", source_payload={"id": "x"},
    )


def test_temporal_provision_returns_correct_version_on_date():
    db = connect()
    setup_act(db)
    add_provision(
        db, provision_id="cz:1/2020#1", act_id="cz:1/2020", provision_type="paragraph",
        official_label="§ 1", text="Původní znění", valid_from="2020-01-01",
        valid_to="2023-07-01", source_uri="https://example.test/act#p1",
    )
    add_provision(
        db, provision_id="cz:1/2020#1", act_id="cz:1/2020", provision_type="paragraph",
        official_label="§ 1", text="Nové znění", valid_from="2023-07-01",
        source_uri="https://example.test/act#p1",
    )
    assert provision_as_of(db, "cz:1/2020#1", "2023-06-30")["text"] == "Původní znění"
    assert provision_as_of(db, "cz:1/2020#1", "2023-07-01")["text"] == "Nové znění"
    assert provision_as_of(db, "cz:1/2020#1", "2019-12-31") is None


def test_rejects_overlapping_versions_and_invalid_dates():
    db = connect()
    setup_act(db)
    args = dict(
        provision_id="cz:1/2020#2", act_id="cz:1/2020", provision_type="paragraph",
        official_label="§ 2", text="Text", valid_from="2020-01-01",
        source_uri="https://example.test/act#p2",
    )
    add_provision(db, **args, valid_to="2024-01-01")
    with pytest.raises(ValueError, match="overlaps"):
        add_provision(db, **args, valid_from="2023-01-01")
    with pytest.raises(ValueError, match="real calendar date"):
        provision_as_of(db, "cz:1/2020#2", "2023-02-30")


def test_stores_source_backed_amendment_relation():
    db = connect()
    add_relation(
        db, relation_id="amend-1", from_id="cz:2/2024", relation_type="amends",
        to_id="cz:1/2020", effective_from="2024-01-01",
        source_uri="https://example.test/amendment", evidence_text="Čl. II",
    )
    assert relations_from(db, "cz:2/2024", "amends")[0]["to_id"] == "cz:1/2020"


def test_failed_version_insert_rolls_back_new_provision_row():
    db = connect()
    setup_act(db)
    db.execute("""
        CREATE TRIGGER reject_test_version BEFORE INSERT ON provision_version
        BEGIN SELECT RAISE(ABORT, 'simulated version write failure'); END
    """)
    with pytest.raises(Exception, match="simulated version write failure"):
        add_provision(
            db, provision_id="cz:1/2020#rollback", act_id="cz:1/2020",
            provision_type="paragraph", official_label="§ 9", text="Text",
            valid_from="2020-01-01", source_uri="https://example.test/act#p9",
        )
    assert db.execute(
        "SELECT 1 FROM provision WHERE provision_id=?",
        ("cz:1/2020#rollback",),
    ).fetchone() is None


def test_temporal_write_does_not_commit_callers_outer_transaction():
    db = connect()
    setup_act(db)
    db.execute("INSERT INTO legal_act VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               ("pending", "CZ", "pending/1", "Pending", "law", "https://example.test/pending",
                None, None, "draft", "{}", "hash"))
    assert db.in_transaction
    add_relation(
        db, relation_id="pending-relation", from_id="pending",
        relation_type="related-to", to_id="cz:1/2020",
        source_uri="https://example.test/relation",
    )
    assert db.in_transaction
    db.rollback()
    assert db.execute(
        "SELECT 1 FROM legal_act WHERE act_id='pending'"
    ).fetchone() is None
    assert db.execute(
        "SELECT 1 FROM legal_relation WHERE relation_id='pending-relation'"
    ).fetchone() is None
