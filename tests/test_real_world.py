"""Trimmed excerpts of pyproject.toml files from published projects.

Each excerpt keeps the shape that matters (a dependency group that names the
project's own extras, mixed-case names, underscores in extra names) and drops
the rest. Sources: psf/requests, pytest-dev/pytest, sqlalchemy/sqlalchemy.
"""

from reqexpand import expand_pyproject

REQUESTS = """\
[project]
name = "requests"
dependencies = ["charset_normalizer>=2,<4", "idna>=2.5,<4"]

[project.optional-dependencies]
security = []
socks = ["PySocks>=1.5.6, !=1.5.7"]
use_chardet_on_py3 = ["chardet>=3.0.2,<8"]

[dependency-groups]
test = ["requests[socks]", "pytest-httpbin==2.1.0", "pytest>=3"]
"""

PYTEST = """\
[project]
name = "pytest"
dependencies = ["pluggy>=1.6,<2", "colorama>=0.4; sys_platform=='win32'"]

[project.optional-dependencies]
dev = ["argcomplete", "asynctest; python_version<'3.11'", "attrs>=23.1"]

[dependency-groups]
dev = ["pytest[dev]"]
"""

SQLALCHEMY = """\
[project]
name = "SQLAlchemy"

[project.optional-dependencies]
asyncio = ["greenlet>=1"]
aiosqlite = ["greenlet>=1", "aiosqlite"]

[dependency-groups]
tests-greenlet = ["sqlalchemy[asyncio]"]
tests-sqlite = []
tests-sqlite-asyncio = [
    {include-group = "tests-greenlet"},
    {include-group = "tests-sqlite"},
    "sqlalchemy[aiosqlite]",
]
"""


def _write(tmp_path, text):
    (tmp_path / "pyproject.toml").write_text(text)
    return tmp_path


def test_requests_group_expands_its_own_extra_and_keeps_the_rest_as_written(tmp_path):
    path = _write(tmp_path, REQUESTS)
    assert expand_pyproject(path, group="test") == [
        "PySocks>=1.5.6, !=1.5.7",
        "pytest-httpbin==2.1.0",
        "pytest>=3",
    ]


def test_requests_extra_name_with_underscores(tmp_path):
    path = _write(tmp_path, REQUESTS)
    assert expand_pyproject(path, ["requests[use-chardet-on-py3]"]) == ["chardet>=3.0.2,<8"]
    assert expand_pyproject(path, ["requests[security]"]) == []


def test_pytest_dev_group_points_at_the_dev_extra(tmp_path):
    path = _write(tmp_path, PYTEST)
    assert expand_pyproject(path, group="dev") == [
        "argcomplete",
        "asynctest; python_version<'3.11'",
        "attrs>=23.1",
    ]


def test_sqlalchemy_mixed_case_name_and_nested_groups(tmp_path):
    path = _write(tmp_path, SQLALCHEMY)
    assert expand_pyproject(path, group="tests-sqlite-asyncio") == ["greenlet>=1", "aiosqlite"]
