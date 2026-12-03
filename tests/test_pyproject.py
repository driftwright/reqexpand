from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from reqexpand import PyprojectError, expand_pyproject, expand_requirements
from reqexpand.pyproject import (
    load_pyproject,
    merge_extras,
    optional_dependencies,
    project_dependencies,
    project_name,
)

SAMPLE = """
[project]
name = "my-app"
dependencies = [
    "click>=8",
    "my-app[win]; sys_platform == 'win32'",
]

[project.optional-dependencies]
win = ["pywin32>=306"]
cli = ["rich>=13"]
"""


def _write(tmp_path: Path, text: str, name: str = "pyproject.toml") -> Path:
    path = tmp_path / name
    path.write_text(text)
    return path


def test_expand_pyproject_reads_optional_dependencies(tmp_path):
    path = _write(tmp_path, SAMPLE)
    result = expand_pyproject(path, ["my-app[win]; sys_platform == 'win32'"])
    req = Requirement(result[0])
    assert canonicalize_name(req.name) == "pywin32"
    assert str(req.specifier) == ">=306"
    assert str(req.marker) == 'sys_platform == "win32"'


def test_expand_pyproject_defaults_to_project_dependencies(tmp_path):
    path = _write(tmp_path, SAMPLE)
    result = expand_pyproject(path)
    names = [canonicalize_name(Requirement(item).name) for item in result]
    assert names == ["click", "pywin32"]
    assert str(Requirement(result[1]).marker) == 'sys_platform == "win32"'


def test_explicit_requirements_replace_file_dependencies(tmp_path):
    path = _write(tmp_path, SAMPLE)
    result = expand_pyproject(path, ["my-app[cli]"])
    assert [canonicalize_name(Requirement(item).name) for item in result] == ["rich"]


def test_explicit_extras_are_appended_to_the_file(tmp_path):
    path = _write(tmp_path, SAMPLE)
    result = expand_pyproject(
        path,
        ["my-app[win]"],
        extras={"win": ["colorama"]},
    )
    assert [canonicalize_name(Requirement(item).name) for item in result] == [
        "pywin32",
        "colorama",
    ]


def test_name_override(tmp_path):
    path = _write(tmp_path, SAMPLE)
    # A different project name means my-app[win] is left alone.
    result = expand_pyproject(path, ["my-app[win]"], name="other")
    assert result == ["my-app[win]"]


def test_directory_path_finds_pyproject(tmp_path):
    _write(tmp_path, SAMPLE)
    result = expand_pyproject(tmp_path, ["my-app[cli]"])
    assert canonicalize_name(Requirement(result[0]).name) == "rich"


def test_missing_file_raises(tmp_path):
    with pytest.raises(PyprojectError, match="no pyproject.toml"):
        expand_pyproject(tmp_path / "missing.toml")


def test_invalid_toml_raises(tmp_path):
    path = _write(tmp_path, "this is not [toml")
    with pytest.raises(PyprojectError, match="invalid TOML"):
        load_pyproject(path)


def test_missing_project_name_raises(tmp_path):
    path = _write(tmp_path, "[project]\ndependencies = []\n")
    with pytest.raises(PyprojectError, match="no \\[project\\].name"):
        expand_pyproject(path)


def test_invalid_optional_dependencies_raises(tmp_path):
    path = _write(
        tmp_path,
        '[project]\nname = "my-app"\n[project.optional-dependencies]\nwin = "pywin32"\n',
    )
    data = load_pyproject(path)
    with pytest.raises(PyprojectError, match="optional-dependencies.win"):
        optional_dependencies(data)


def test_readers_and_merge_helpers(tmp_path):
    data = load_pyproject(_write(tmp_path, SAMPLE))
    assert project_name(data) == "my-app"
    assert project_dependencies(data)[0] == "click>=8"
    assert optional_dependencies(data)["win"] == ["pywin32>=306"]
    merged = merge_extras(optional_dependencies(data), {"win": ["colorama"], "docs": ["sphinx"]})
    assert merged["win"] == ["pywin32>=306", "colorama"]
    assert merged["docs"] == ["sphinx"]


def test_expand_requirements_still_works_without_a_file():
    result = expand_requirements(
        ["my-app[win]; sys_platform == 'win32'"],
        {"win": ["pywin32>=306"]},
        name="my-app",
    )
    assert str(Requirement(result[0]).marker) == 'sys_platform == "win32"'


GROUPS = """
[project]
name = "my-app"

[project.optional-dependencies]
win = ["pywin32>=306"]

[dependency-groups]
test = ["pytest>=7", "coverage[toml]"]
docs = ["sphinx"]
dev = [
    {include-group = "test"},
    {include-group = "docs"},
    "ruff",
    "my-app[win]; sys_platform == 'win32'",
]
cycle-a = [
    {include-group = "cycle-b"},
]
cycle-b = [
    {include-group = "cycle-a"},
]
"""


def test_resolve_dependency_group_includes_and_preserves_order(tmp_path):
    from reqexpand.pyproject import resolve_dependency_group

    data = load_pyproject(_write(tmp_path, GROUPS))
    assert resolve_dependency_group(data, "dev") == [
        "pytest>=7",
        "coverage[toml]",
        "sphinx",
        "ruff",
        "my-app[win]; sys_platform == 'win32'",
    ]


def test_expand_pyproject_group_expands_local_extras(tmp_path):
    path = _write(tmp_path, GROUPS)
    result = expand_pyproject(path, group="dev")
    names = [canonicalize_name(Requirement(item).name) for item in result]
    assert names == ["pytest", "coverage", "sphinx", "ruff", "pywin32"]
    assert result[1] == "coverage[toml]"
    assert str(Requirement(result[-1]).marker) == 'sys_platform == "win32"'


def test_expand_pyproject_rejects_requirements_and_group(tmp_path):
    path = _write(tmp_path, GROUPS)
    with pytest.raises(PyprojectError, match="requirements or group"):
        expand_pyproject(path, ["pytest"], group="test")


def test_unknown_dependency_group_raises(tmp_path):
    from reqexpand.pyproject import resolve_dependency_group

    data = load_pyproject(_write(tmp_path, GROUPS))
    with pytest.raises(PyprojectError, match="unknown dependency group 'lint'"):
        resolve_dependency_group(data, "lint")


def test_dependency_group_cycle_raises(tmp_path):
    from reqexpand.expand import CycleError
    from reqexpand.pyproject import resolve_dependency_group

    data = load_pyproject(_write(tmp_path, GROUPS))
    with pytest.raises(CycleError, match="cycle in dependency groups"):
        resolve_dependency_group(data, "cycle-a")


def test_invalid_dependency_group_entry_raises(tmp_path):
    from reqexpand.pyproject import resolve_dependency_group

    path = _write(
        tmp_path,
        '[project]\nname = "my-app"\n[dependency-groups]\ndev = [{path = "./vendor"}]\n',
    )
    with pytest.raises(PyprojectError, match="must be a requirement string"):
        resolve_dependency_group(load_pyproject(path), "dev")


def test_group_without_project_table_needs_no_name(tmp_path):
    _write(
        tmp_path,
        '[dependency-groups]\ndev = ["pytest", "colorama; sys_platform == \'win32\'"]\n',
    )
    assert expand_pyproject(tmp_path, group="dev") == [
        "pytest",
        'colorama; sys_platform == "win32"',
    ]


def test_project_table_without_name_still_raises_for_a_group(tmp_path):
    _write(tmp_path, '[project]\nversion = "1"\n[dependency-groups]\ndev = ["pytest"]\n')
    with pytest.raises(PyprojectError, match=r"no \[project\]\.name"):
        expand_pyproject(tmp_path, group="dev")


def test_unknown_group_lists_the_known_ones(tmp_path):
    _write(tmp_path, '[dependency-groups]\ntest = ["pytest"]\ndocs = ["sphinx"]\n')
    with pytest.raises(PyprojectError, match=r"\(known groups: docs, test\)"):
        expand_pyproject(tmp_path, group="tests")


def test_group_names_are_matched_normalized(tmp_path):
    _write(tmp_path, '[dependency-groups]\nDev_Tools = ["ruff"]\n')
    assert expand_pyproject(tmp_path, group="dev.tools") == ["ruff"]
