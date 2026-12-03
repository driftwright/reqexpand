import pytest
from packaging.markers import Marker
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from reqexpand.expand import (
    CycleError,
    combine_markers,
    expand_requirements,
    normalize_extra,
)


def parsed(items: list[str]) -> list[Requirement]:
    return [Requirement(item) for item in items]


def test_normalize_extra_follows_pep_685():
    assert normalize_extra("Win_32") == "win-32"
    assert normalize_extra("toml") == "toml"


def test_combine_markers_and_groups_or():
    combined = combine_markers(
        'sys_platform == "win32"',
        'python_version >= "3.10" or python_version < "3.8"',
    )
    assert combined is not None
    assert (
        str(combined)
        == 'sys_platform == "win32" and (python_version >= "3.10" or python_version < "3.8")'
    )


def test_combine_markers_skips_empty():
    assert combine_markers(None, "", Marker('os_name == "nt"')) == Marker('os_name == "nt"')
    assert combine_markers(None, "") is None


def test_passthrough_without_local_extras():
    reqs = ["click>=8", 'pytest>=7; python_version >= "3.10"']
    assert expand_requirements(reqs, {}, name="my-app") == [
        "click>=8",
        'pytest>=7; python_version >= "3.10"',
    ]


def test_third_party_extras_are_left_alone():
    reqs = ["coverage[toml]>=7", "my-app[win]"]
    extras = {"win": ["pywin32>=306"]}
    result = expand_requirements(reqs, extras, name="my-app")
    assert result[0] == "coverage[toml]>=7"
    assert parsed(result)[1].name == "pywin32"


def test_preserves_parent_marker_on_hatch_style_extra():
    # The marker sits on my-app[win], not on the extra's own dependency.
    result = expand_requirements(
        ["my-app[win]; sys_platform == 'win32'"],
        {"win": ["pywin32>=306"]},
        name="my-app",
    )
    req = Requirement(result[0])
    assert canonicalize_name(req.name) == "pywin32"
    assert str(req.specifier) == ">=306"
    assert req.marker is not None
    assert str(req.marker) == 'sys_platform == "win32"'


def test_ands_parent_and_dependency_markers():
    result = expand_requirements(
        ["my-app[win]; sys_platform == 'win32'"],
        {"win": ['pywin32>=306; python_version >= "3.10"']},
        name="my-app",
    )
    req = Requirement(result[0])
    assert req.marker is not None
    assert str(req.marker) == 'sys_platform == "win32" and python_version >= "3.10"'


def test_multiple_extras_on_one_requirement():
    result = expand_requirements(
        ["my-app[win,cli]"],
        {"win": ["pywin32>=306"], "cli": ["click>=8"]},
        name="my-app",
    )
    names = [canonicalize_name(req.name) for req in parsed(result)]
    assert names == ["pywin32", "click"]


def test_nested_extras_are_expanded():
    result = expand_requirements(
        ["my-app[dev]"],
        {
            "dev": ["my-app[win]", "pytest>=7"],
            "win": ["pywin32>=306"],
        },
        name="my-app",
    )
    names = [canonicalize_name(req.name) for req in parsed(result)]
    assert names == ["pywin32", "pytest"]


def test_nested_extra_combines_markers_along_the_chain():
    result = expand_requirements(
        ["my-app[dev]; os_name == 'nt'"],
        {
            "dev": ["my-app[win]"],
            "win": ['pywin32>=306; python_version >= "3.10"'],
        },
        name="my-app",
    )
    assert str(Requirement(result[0]).marker) == ('os_name == "nt" and python_version >= "3.10"')


def test_project_and_extra_names_are_normalized():
    result = expand_requirements(
        ["My_App[Win]"],
        {"Win": ["pywin32>=306"]},
        name="my.app",
    )
    assert canonicalize_name(Requirement(result[0]).name) == "pywin32"


def test_empty_extra_contributes_nothing():
    assert expand_requirements(["my-app[win]", "click"], {"win": []}, name="my-app") == ["click"]


def test_unknown_extra_raises():
    with pytest.raises(ValueError, match="unknown extra 'win'"):
        expand_requirements(["my-app[win]"], {}, name="my-app")


def test_cycle_raises():
    with pytest.raises(CycleError, match="cycle in extras: win -> cli -> win"):
        expand_requirements(
            ["my-app[win]"],
            {"win": ["my-app[cli]"], "cli": ["my-app[win]"]},
            name="my-app",
        )


def test_duplicate_requirements_are_listed_once():
    result = expand_requirements(["my-app[a,b]"], {"a": ["x"], "b": ["x", "y"]}, name="my-app")
    assert result == ["x", "y"]


def test_same_requirement_with_different_markers_is_kept():
    result = expand_requirements(
        ["my-app[a]", "my-app[b]; os_name == 'nt'"],
        {"a": ["x"], "b": ["x"]},
        name="my-app",
    )
    assert result == ["x", 'x; os_name == "nt"']


def test_invalid_requirement_names_the_string():
    with pytest.raises(ValueError, match=r"invalid requirement: 'bad req!!' \(Expected"):
        expand_requirements(["bad req!!"], {}, name="my-app")


def test_invalid_extra_dependency_names_the_extra():
    with pytest.raises(ValueError, match="invalid requirement in extra 'win': 'not ok!'"):
        expand_requirements(["my-app[win]"], {"win": ["not ok!"]}, name="my-app")


def test_version_specifier_on_self_requirement_is_dropped():
    result = expand_requirements(["my-app[a]>=1"], {"a": ["x"]}, name="my-app")
    assert result == ["x"]


def test_unknown_extra_lists_the_known_ones():
    with pytest.raises(ValueError, match=r"\(known extras: docs, win\)"):
        expand_requirements(["my-app[wim]"], {"win": ["x"], "docs": ["y"]}, name="my-app")


def test_unknown_extra_with_no_extras_defined():
    with pytest.raises(ValueError, match=r"\(known extras: none\)"):
        expand_requirements(["my-app[win]"], {}, name="my-app")


@pytest.mark.parametrize(
    "text",
    [
        "h2>=3,<5",
        "pytest >= 7.0",
        "build (>=1.2.1,<2.0.0)",
        "PySocks>=1.5.6, !=1.5.7",
        "colorama; os_name=='nt'",
        "coverage[toml] >=7.13,<8.0",
        "my-app>=1",
    ],
)
def test_requirements_that_need_no_change_are_kept_as_written(text):
    assert expand_requirements([text], {"win": ["x"]}, name="my-app") == [text]


def test_expanded_dependency_is_kept_as_written_when_its_marker_stays():
    extras = {"a": ["h2>=3,<5", "tomli; python_version<'3.11'"]}
    assert expand_requirements(["my-app[a]"], extras, name="my-app") == [
        "h2>=3,<5",
        "tomli; python_version<'3.11'",
    ]


def test_expanded_dependency_is_rewritten_when_its_marker_changes():
    extras = {"a": ["h2>=3,<5", "tomli; python_version<'3.11'"]}
    result = expand_requirements(["my-app[a]; os_name=='nt'"], extras, name="my-app")
    assert result == [
        'h2>=3,<5; os_name == "nt"',
        'tomli; os_name == "nt" and python_version < "3.11"',
    ]


def test_url_requirement_gets_the_combined_marker():
    extras = {"a": ["tool @ https://example.com/tool.zip"]}
    result = expand_requirements(["my-app[a]; os_name=='nt'"], extras, name="my-app")
    assert result == ['tool @ https://example.com/tool.zip ; os_name == "nt"']
