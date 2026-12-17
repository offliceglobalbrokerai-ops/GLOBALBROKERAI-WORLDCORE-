import pytest

from worldcore.plugins.errors import DependencyResolutionError
from worldcore.plugins.resolver import validate_dependencies
from worldcore.plugins.versions import parse_version, version_satisfies


def test_semantic_versions_and_exact_dependency_resolution():
    assert parse_version("1.2.3")[:3] == (1, 2, 3)
    assert version_satisfies("1.2.3", "1.2.3")
    assert version_satisfies("1.2.3", "*")
    assert not version_satisfies("1.2.4", "1.2.3")
    validate_dependencies({"core": "1.0.0"}, {"core": "1.0.0"})


def test_missing_or_incompatible_dependency_fails():
    with pytest.raises(DependencyResolutionError):
        validate_dependencies({"core": "2.0.0"}, {"core": "1.0.0"})
    with pytest.raises(DependencyResolutionError):
        validate_dependencies({"core": "*"}, {}, installing_id="plugin")
