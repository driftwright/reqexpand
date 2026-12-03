import subprocess
import sys

import pytest

from reqexpand import __version__
from reqexpand.cli import main


def test_cli_prints_expanded_requirements(capsys):
    code = main(
        [
            "--name",
            "my-app",
            "--extra",
            "win=pywin32>=306",
            "my-app[win]; sys_platform == 'win32'",
        ]
    )
    assert code == 0
    assert capsys.readouterr().out.strip() == 'pywin32>=306; sys_platform == "win32"'


def test_cli_repeats_extra_to_add_dependencies(capsys):
    code = main(
        [
            "--name",
            "my-app",
            "--extra",
            "win=pywin32>=306",
            "--extra",
            "win=colorama",
            "my-app[win]",
        ]
    )
    assert code == 0
    assert capsys.readouterr().out.splitlines() == ["pywin32>=306", "colorama"]


def test_cli_reports_unknown_extra(capsys):
    code = main(["--name", "my-app", "my-app[win]"])
    assert code == 1
    assert "unknown extra 'win'" in capsys.readouterr().err


def test_cli_rejects_malformed_extra():
    try:
        main(["--name", "my-app", "--extra", "win", "my-app"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("expected argparse to exit")


SAMPLE_PYPROJECT = """
[project]
name = "my-app"
dependencies = [
    "click>=8",
    "my-app[win]; sys_platform == 'win32'",
]

[project.optional-dependencies]
win = ["pywin32>=306"]
"""


def test_cli_requires_name_without_pyproject():
    try:
        main(["my-app[win]"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("expected argparse to exit")


def test_cli_reads_extras_from_pyproject(tmp_path, capsys):
    path = tmp_path / "pyproject.toml"
    path.write_text(SAMPLE_PYPROJECT)
    code = main(["--pyproject", str(path)])
    assert code == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "click>=8"
    assert lines[1] == 'pywin32>=306; sys_platform == "win32"'


def test_cli_pyproject_directory_and_explicit_requirements(tmp_path, capsys):
    (tmp_path / "pyproject.toml").write_text(SAMPLE_PYPROJECT)
    code = main(["--pyproject", str(tmp_path), "my-app[win]"])
    assert code == 0
    assert capsys.readouterr().out.strip() == "pywin32>=306"


def test_cli_pyproject_merges_extra_flags(tmp_path, capsys):
    (tmp_path / "pyproject.toml").write_text(SAMPLE_PYPROJECT)
    code = main(
        ["--pyproject", str(tmp_path), "--extra", "win=colorama", "my-app[win]"]
    )
    assert code == 0
    assert capsys.readouterr().out.splitlines() == ["pywin32>=306", "colorama"]


def test_cli_pyproject_missing_file(tmp_path, capsys):
    code = main(["--pyproject", str(tmp_path / "nope.toml")])
    assert code == 1
    assert "no pyproject.toml" in capsys.readouterr().err


GROUPS_PYPROJECT = """
[project]
name = "my-app"

[project.optional-dependencies]
win = ["pywin32>=306"]

[dependency-groups]
dev = [
    "pytest>=7",
    "my-app[win]; sys_platform == 'win32'",
]
"""


def test_cli_expands_a_dependency_group(tmp_path, capsys):
    (tmp_path / "pyproject.toml").write_text(GROUPS_PYPROJECT)
    code = main(["--pyproject", str(tmp_path), "--group", "dev"])
    assert code == 0
    assert capsys.readouterr().out.splitlines() == [
        "pytest>=7",
        'pywin32>=306; sys_platform == "win32"',
    ]


def test_cli_group_requires_pyproject():
    try:
        main(["--group", "dev", "--name", "my-app", "pytest"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("expected argparse to exit")


def test_cli_rejects_group_and_requirements(tmp_path):
    (tmp_path / "pyproject.toml").write_text(GROUPS_PYPROJECT)
    try:
        main(["--pyproject", str(tmp_path), "--group", "dev", "pytest"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("expected argparse to exit")


def test_cli_expands_a_group_in_a_file_without_a_project(tmp_path, capsys):
    (tmp_path / "pyproject.toml").write_text('[dependency-groups]\ndev = ["pytest"]\n')
    assert main(["--pyproject", str(tmp_path), "--group", "dev"]) == 0
    assert capsys.readouterr().out == "pytest\n"


def test_cli_prints_the_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out == f"reqexpand {__version__}\n"


def test_module_entry_point_runs(tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "reqexpand", "--name", "my-app", "--extra", "a=x", "my-app[a]"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert result.stdout == "x\n"
