from pathlib import Path

import pytest

from omega_world_test_x.profiles import PROFILES, describe_profiles, suite_paths


def test_all_implemented_profiles_resolve_only_existing_allowlisted_suites():
    tests_dir = Path(__file__).parent
    descriptions = describe_profiles(tests_dir)

    assert {item["profile_id"] for item in descriptions} == set(PROFILES)
    for profile_id, profile in PROFILES.items():
        if profile["suites"]:
            paths = suite_paths(profile_id, tests_dir)
            assert paths
            assert all(path.parent == tests_dir and path.is_file() for path in paths)


def test_stress_profile_is_ready_and_uses_only_the_bounded_harness():
    tests_dir = Path(__file__).parent
    stress = next(item for item in describe_profiles(tests_dir) if item["profile_id"] == "stress")

    assert stress["implemented"] is True
    assert stress["ready"] is True
    assert suite_paths("stress", tests_dir) == [tests_dir / "test_omega_world_stress.py"]


def test_unknown_profile_is_rejected_without_path_resolution():
    with pytest.raises(ValueError, match="Unknown"):
        suite_paths("../../", Path(__file__).parent)
