import tarfile
import textwrap
import zipfile

import pytest

pytest.importorskip("hatchling")

from hatchling.build import build_sdist, build_wheel

PROJECT = """\
[build-system]
requires = ["hatchling", "reqexpand"]
build-backend = "hatchling.build"

[project]
name = "demo-app"
version = "1.0"
dynamic = ["dependencies", "optional-dependencies"]

[tool.hatch.build.targets.wheel]
packages = ["demo_app"]

[dependency-groups]
runtime = ["attrs>=23", "colorama; sys_platform == 'win32'"]
{extra}
"""


def write_project(root, hook, extra=""):
    (root / "pyproject.toml").write_text(PROJECT.format(extra=extra) + textwrap.dedent(hook))
    (root / "demo_app").mkdir()
    (root / "demo_app" / "__init__.py").write_text("")


def wheel_metadata(root, monkeypatch):
    out = root / "dist"
    out.mkdir()
    monkeypatch.chdir(root)
    wheel = build_wheel(str(out))
    with zipfile.ZipFile(out / wheel) as zf:
        name = next(n for n in zf.namelist() if n.endswith("METADATA"))
        return zf.read(name).decode().splitlines()


def build(tmp_path, monkeypatch, hook, extra=""):
    write_project(tmp_path, hook, extra)
    return wheel_metadata(tmp_path, monkeypatch)


def requires(lines):
    # Hatchling writes markers with single quotes; compare with double quotes.
    return [
        line.split(": ", 1)[1].replace("'", '"')
        for line in lines
        if line.startswith("Requires-Dist: ")
    ]


def test_wheel_metadata_keeps_markers_from_self_extras(tmp_path, monkeypatch):
    lines = build(
        tmp_path,
        monkeypatch,
        """
        [tool.hatch.metadata.hooks.reqexpand]
        dependencies = ["demo-app[win]; python_version >= '3.10'"]

        [tool.hatch.metadata.hooks.reqexpand.optional-dependencies]
        win = ["pywin32>=306; sys_platform == 'win32'"]
        all = ["demo-app[win]"]
        """,
    )
    deps = requires(lines)
    assert not any("demo-app" in dep for dep in deps)
    assert 'pywin32>=306; python_version >= "3.10" and sys_platform == "win32"' in deps
    assert 'pywin32>=306; (sys_platform == "win32") and extra == "all"' in deps


def test_include_group_feeds_dependencies_and_extras(tmp_path, monkeypatch):
    lines = build(
        tmp_path,
        monkeypatch,
        """
        [tool.hatch.metadata.hooks.reqexpand]
        dependencies = [{include-group = "runtime"}]

        [tool.hatch.metadata.hooks.reqexpand.optional-dependencies]
        cli = [{include-group = "runtime"}, "rich"]
        """,
    )
    deps = requires(lines)
    assert "attrs>=23" in deps
    assert 'colorama; sys_platform == "win32"' in deps
    assert 'attrs>=23; extra == "cli"' in deps
    assert 'rich; extra == "cli"' in deps


def test_unknown_group_is_reported(tmp_path, monkeypatch):
    with pytest.raises(Exception, match="unknown dependency group 'nope'"):
        build(
            tmp_path,
            monkeypatch,
            """
            [tool.hatch.metadata.hooks.reqexpand]
            dependencies = [{include-group = "nope"}]
            """,
        )


def test_cycle_between_extras_is_reported(tmp_path, monkeypatch):
    with pytest.raises(Exception, match="cycle in extras"):
        build(
            tmp_path,
            monkeypatch,
            """
            [tool.hatch.metadata.hooks.reqexpand.optional-dependencies]
            a = ["demo-app[b]"]
            b = ["demo-app[a]"]
            """,
        )


def test_hook_without_dependencies_leaves_them_alone(tmp_path, monkeypatch):
    lines = build(
        tmp_path,
        monkeypatch,
        """
        [tool.hatch.metadata.hooks.reqexpand.optional-dependencies]
        docs = ["sphinx"]
        """,
    )
    assert requires(lines) == ['sphinx; extra == "docs"']


def test_own_extra_clause_is_not_repeated_in_metadata(tmp_path, monkeypatch):
    lines = build(
        tmp_path,
        monkeypatch,
        """
        [tool.hatch.metadata.hooks.reqexpand.optional-dependencies]
        docs = ["sphinx; extra == 'docs'", "furo; extra == 'docs' and os_name == 'posix'"]
        all = ["demo-app[docs]"]
        """,
    )
    deps = requires(lines)
    assert 'sphinx; extra == "docs"' in deps
    assert 'furo; (os_name == "posix") and extra == "docs"' in deps
    assert 'sphinx; extra == "all"' in deps
    assert 'furo; (os_name == "posix") and extra == "all"' in deps
    assert all(dep.count("extra ==") == 1 for dep in deps)


def test_dependency_for_another_extra_is_left_out_of_this_one(tmp_path, monkeypatch):
    lines = build(
        tmp_path,
        monkeypatch,
        """
        [tool.hatch.metadata.hooks.reqexpand.optional-dependencies]
        docs = ["sphinx", "pytest; extra == 'test'"]
        """,
    )
    assert requires(lines) == ['sphinx; extra == "docs"']


def test_wheel_built_from_the_sdist_has_the_same_requirements(tmp_path, monkeypatch):
    hook = """
        [tool.hatch.metadata.hooks.reqexpand]
        dependencies = ["demo-app[win]; python_version >= '3.10'", {include-group = "runtime"}]

        [tool.hatch.metadata.hooks.reqexpand.optional-dependencies]
        win = ["pywin32>=306; sys_platform == 'win32'"]
        all = ["demo-app[win]"]
        """
    source = tmp_path / "source"
    source.mkdir()
    write_project(source, hook)
    expected = requires(wheel_metadata(source, monkeypatch))

    sdist_dir = tmp_path / "sdist"
    sdist_dir.mkdir()
    monkeypatch.chdir(source)
    archive = sdist_dir / build_sdist(str(sdist_dir))
    unpacked = tmp_path / "unpacked"
    with tarfile.open(archive) as tar:
        tar.extractall(unpacked, filter="data")
    (project,) = unpacked.iterdir()

    from_sdist = requires(wheel_metadata(project, monkeypatch))
    assert from_sdist == expected
    assert not any("demo-app" in dep for dep in from_sdist)
