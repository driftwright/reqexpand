# reqexpand

Expand a local project's extras into concrete requirements without dropping
PEP 508 environment markers.

A requirement such as `my-app[win]; sys_platform == "win32"` often loses that
marker when a tool substitutes the `win` extra's dependencies. reqexpand
replaces extras of the named project with those dependencies and combines
the parent marker with each dependency's own marker using `and`. Third-party
extras such as `coverage[toml]` are left alone.

## Install

```bash
pip install reqexpand
```

The package is not on PyPI yet; install from a clone:

```bash
pip install -e ".[dev]"
```

## Library

```python
from reqexpand import expand_requirements

expand_requirements(
    ["my-app[win]; sys_platform == 'win32'"],
    extras={"win": ["pywin32>=306"]},
    name="my-app",
)
# ['pywin32>=306; sys_platform == "win32"']

expand_requirements(
    ["my-app[win]; sys_platform == 'win32'"],
    extras={"win": ['pywin32>=306; python_version >= "3.10"']},
    name="my-app",
)
# ['pywin32>=306; sys_platform == "win32" and python_version >= "3.10"']
```

`name` is the local project. Only extras on requirements of that project
(after PEP 503 name normalization) are expanded. Nested extras are expanded
too; a cycle raises `CycleError`, and an unknown extra raises `ValueError`.

To take extras from the project's `pyproject.toml` instead of passing the
mapping by hand:

```python
from reqexpand import expand_pyproject

# uses [project].name, [project].dependencies, and
# [project.optional-dependencies]
expand_pyproject("pyproject.toml")

# explicit requirements, extras from the file
expand_pyproject("pyproject.toml", ["my-app[win]; sys_platform == 'win32'"])
```

`expand_pyproject` also accepts a directory that contains `pyproject.toml`.
Pass `extras=` to append more dependencies to the extras declared in the
file, and `name=` to override `[project].name`. The original
`expand_requirements` API is unchanged.

## Command line

```bash
reqexpand --name my-app --extra 'win=pywin32>=306' \
    'my-app[win]; sys_platform == "win32"'
# pywin32>=306; sys_platform == "win32"
```

Pass `--extra NAME=REQUIREMENT` once per dependency. Repeating the extra
name appends another dependency.

Read extras and, unless you pass requirements yourself, `[project].dependencies`
from a `pyproject.toml`:

```bash
reqexpand --pyproject pyproject.toml
reqexpand --pyproject . 'my-app[win]; sys_platform == "win32"'
```

`--name` defaults to `[project].name` when `--pyproject` is used. `--extra`
still works and is appended to the extras from the file.

PEP 735 dependency groups in the same file can be expanded instead of
`[project].dependencies`. Local extras inside a group are still expanded,
and `{include-group = "..."}` entries are followed. A cycle raises
`CycleError`.

```python
expand_pyproject("pyproject.toml", group="dev")
```

```bash
reqexpand --pyproject pyproject.toml --group dev
```

`--group` cannot be combined with requirement arguments.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

## License

MIT
