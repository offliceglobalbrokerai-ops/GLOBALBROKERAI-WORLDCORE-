from worldcore.language_ecosystem import get_language_catalogue, inspect_toolchains


def test_catalogue_contains_six_groups_and_expected_languages():
    catalogue = get_language_catalogue()
    assert len(catalogue) == 6
    assert [group["id"] for group in catalogue] == [
        "c-family", "web-development", "scripting", "jvm", "mobile", "modern"
    ]
    names = {
        language["name"]
        for group in catalogue
        for language in group["languages"]
    }
    assert {"C", "C++", "C#", "Objective-C", "Rust", "JavaScript",
            "TypeScript", "HTML", "CSS", "PHP", "Python", "Ruby",
            "Perl", "Lua", "Shell (Bash)", "Java", "Kotlin", "Scala",
            "Groovy", "Swift", "Kotlin (Android)", "Dart", "Go"} <= names


def test_catalogue_is_detached():
    first = get_language_catalogue()
    first[0]["languages"][0]["name"] = "changed"
    assert get_language_catalogue()[0]["languages"][0]["name"] == "C"


def test_toolchain_inspection_is_read_only_and_structured():
    results = inspect_toolchains()
    assert results
    assert all(item["status"] in {"available", "not_installed", "not_applicable"}
               for item in results)
    assert all("available" in item and "tools" in item for item in results)
