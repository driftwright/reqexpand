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

## Command line

```bash
reqexpand --name my-app --extra 'win=pywin32>=306' \
    'my-app[win]; sys_platform == "win32"'
# pywin32>=306; sys_platform == "win32"
```

Pass `--extra NAME=REQUIREMENT` once per dependency. Repeating the extra
name appends another dependency.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

## License

MIT
