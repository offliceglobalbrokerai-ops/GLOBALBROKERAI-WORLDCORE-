import json
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/justice/cz_district_court_catalogue_v1.json"
SCHEMA = ROOT / "schemas/cz_district_court_catalogue_v1.schema.json"


def load():
    return json.loads(SCHEMA.read_text(encoding="utf-8")), json.loads(DATA.read_text(encoding="utf-8"))


def test_catalogue_schema_validates():
    schema, data = load()
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(data))
    assert errors == []


def test_exactly_75_statutory_district_court_entries():
    _, data = load()
    assert data["district_courts_count"] == 75
    assert len(data["district_courts"]) == 75
    assert len({x["court_id"] for x in data["district_courts"]}) == 75


def test_regional_parent_counts_match_annex_2():
    _, data = load()
    counts = {}
    for court in data["district_courts"]:
        counts[court["parent_regional_court_id"]] = counts.get(court["parent_regional_court_id"], 0) + 1
    assert [counts[x[0]] for x in [
        ("CZ-COURT-KS-PRAHA",), ("CZ-COURT-KS-CESKE-BUDEJOVICE",),
        ("CZ-COURT-KS-PLZEN",), ("CZ-COURT-KS-USTI-NAD-LABEM",),
        ("CZ-COURT-KS-HRADEC-KRALOVE",), ("CZ-COURT-KS-BRNO",),
        ("CZ-COURT-KS-OSTRAVA",)
    ]] == [12, 8, 10, 10, 11, 13, 11]


def test_prague_and_brno_are_separate_entity_types():
    _, data = load()
    types = {x["entity_type"] for x in data["special_district_jurisdiction_units"]}
    assert "prague_district_court" in types
    assert "municipal_court_exercising_district_jurisdiction" in types
    assert len(data["special_district_jurisdiction_units"]) == 11


def test_three_statutory_district_court_branches():
    _, data = load()
    assert len(data["listed_district_court_branches"]) == 3


def test_karvina_statutory_scope_and_branch_allocation_are_separate():
    _, data = load()
    court = next(x for x in data["district_courts"] if x["court_id"] == "CZ-OS-KARVINA")
    scope = court["territorial_scope"]
    assert len(scope["legal_statutory_municipalities"]) == 16
    assert "Orlová" in scope["legal_statutory_municipalities"]
    assert "Orlová" not in scope["operational_allocation"]["main_court"]
    assert "Orlová" in scope["operational_allocation"]["branch_havirov"]
    branch = next(x for x in data["listed_district_court_branches"] if x["branch_id"] == "CZ-BRANCH-OS-KARVINA-HAVIROV")
    assert "Orlová" in branch["territorial_scope"]["municipalities"]


def test_frydek_mistek_statutory_scope_is_separate_from_unverified_branch_allocation():
    _, data = load()
    court = next(x for x in data["district_courts"] if x["court_id"] == "CZ-OS-FRYDEK-MISTEK")
    assert court["official_name"] == "Okresní soud ve Frýdku-Místku"
    scope = court["territorial_scope"]
    assert len(scope["legal_statutory_municipalities"]) == 75
    assert "Frýdek-Místek" in scope["legal_statutory_municipalities"]
    assert "Třinec" in scope["legal_statutory_municipalities"]
    assert scope["operational_allocation"]["main_court"] == []
    assert scope["operational_allocation"]["branch_havirov"] == []
    assert scope["operational_allocation"]["status"] == "not_published_in_reviewed_source"


def test_ostrava_statutory_scope_is_only_the_municipality_ostrava():
    _, data = load()
    court = next(x for x in data["district_courts"] if x["court_id"] == "CZ-OS-OSTRAVA")
    assert court["official_name"] == "Okresní soud v Ostravě"
    scope = court["territorial_scope"]
    assert scope["legal_statutory_municipalities"] == ["Ostrava"]
    assert scope["legal_source"]["locator"] == "Annex 3, item 42"
    assert scope["operational_allocation"]["main_court"] == []
    assert scope["operational_allocation"]["branch_havirov"] == []
    assert scope["operational_allocation"]["status"] == "not_published_in_reviewed_source"


def test_opava_statutory_scope_contains_80_unique_municipalities():
    _, data = load()
    court = next(x for x in data["district_courts"] if x["court_id"] == "CZ-OS-OPAVA")
    assert court["official_name"] == "Okresní soud v Opavě"
    scope = court["territorial_scope"]
    assert len(scope["legal_statutory_municipalities"]) == 80
    assert len(set(scope["legal_statutory_municipalities"])) == 80
    assert "Opava" in scope["legal_statutory_municipalities"]
    assert "Hlučín" in scope["legal_statutory_municipalities"]
    assert "Velká Polom" in scope["legal_statutory_municipalities"]
    assert scope["legal_source"]["locator"] == "Annex 3, item 41"
    assert scope["operational_allocation"]["status"] == "not_published_in_reviewed_source"


def test_novy_jicin_statutory_scope_contains_57_unique_municipalities():
    _, data = load()
    court = next(x for x in data["district_courts"] if x["court_id"] == "CZ-OS-NOVY-JICIN")
    assert court["official_name"] == "Okresní soud v Novém Jičíně"
    scope = court["territorial_scope"]
    assert len(scope["legal_statutory_municipalities"]) == 57
    assert len(set(scope["legal_statutory_municipalities"])) == 57
    assert "Nový Jičín" in scope["legal_statutory_municipalities"]
    assert "Kopřivnice" in scope["legal_statutory_municipalities"]
    assert "Odry" in scope["legal_statutory_municipalities"]
    assert scope["legal_source"]["locator"].startswith("Annex 3, item 38")
    assert scope["operational_allocation"]["status"] == "not_transcribed_pending_separate_review"


def test_bruntal_statutory_scope_and_krnov_operational_allocation():
    _, data = load()
    court = next(x for x in data["district_courts"] if x["court_id"] == "CZ-OS-BRUNTAL")
    assert court["official_name"] == "Okresní soud v Bruntále"
    scope = court["territorial_scope"]
    statutory = scope["legal_statutory_municipalities"]
    assert len(statutory) == 71
    assert len(set(statutory)) == 71
    assert "Bruntál" in statutory and "Krnov" in statutory and "Zátor" in statutory
    branch = next(x for x in data["listed_district_court_branches"] if x["branch_id"] == "CZ-BRANCH-OS-BRUNTAL-KRNOV")
    krnov = branch["territorial_scope"]["municipalities"]
    assert len(krnov) == 23
    assert set(krnov).issubset(set(statutory))
    assert "Čaková" not in krnov and "Sosnová" not in krnov and "Zátor" not in krnov
    assert len(set(statutory) - set(krnov)) == 48
    assert "criminal" in branch["territorial_scope"]["note"]


def test_jesenik_statutory_scope_contains_23_municipalities_and_flags_source_discrepancy():
    _, data = load()
    court = next(x for x in data["district_courts"] if x["court_id"] == "CZ-OS-JESENIK")
    assert court["official_name"] == "Okresní soud v Jeseníku"
    scope = court["territorial_scope"]
    municipalities = scope["legal_statutory_municipalities"]
    assert len(municipalities) == 23
    assert len(set(municipalities)) == 23
    assert "Žulová" in municipalities
    assert scope["legal_source"]["locator"].startswith("Annex 3, item 20")
    assert "omits Žulová" in scope["scope_model_note"]
    assert scope["operational_allocation"]["status"].startswith("no_separate_branch_allocation")
