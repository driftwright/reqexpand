"""Read extras and dependencies from a local pyproject.toml."""

from __future__ import annotations

import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

from reqexpand.expand import CycleError, expand_requirements, normalize_extra


class PyprojectError(ValueError):
    """Raised when a pyproject.toml is missing or not usable."""


def _open_pyproject(path: str | Path) -> Path:
    location = Path(path)
    if location.is_dir():
        location = location / "pyproject.toml"
    if not location.is_file():
        raise PyprojectError(f"no pyproject.toml at {path}")
    return location


def load_pyproject(path: str | Path) -> dict:
    """Parse *path* (a file, or a directory containing pyproject.toml)."""
    location = _open_pyproject(path)
    try:
        with location.open("rb") as handle:
            return tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise PyprojectError(f"invalid TOML in {location}: {exc}") from exc


def project_name(data: Mapping) -> str:
    name = data.get("project", {}).get("name") if isinstance(data.get("project"), Mapping) else None
    if not name or not isinstance(name, str):
        raise PyprojectError("pyproject.toml has no [project].name")
    return name


def project_dependencies(data: Mapping) -> list[str]:
    project = data.get("project")
    if not isinstance(project, Mapping):
        return []
    deps = project.get("dependencies") or []
    if not isinstance(deps, list) or not all(isinstance(item, str) for item in deps):
        raise PyprojectError("[project.dependencies] must be a list of strings")
    return list(deps)


def optional_dependencies(data: Mapping) -> dict[str, list[str]]:
    project = data.get("project")
    if not isinstance(project, Mapping):
        return {}
    extras = project.get("optional-dependencies") or {}
    if not isinstance(extras, Mapping):
        raise PyprojectError("[project.optional-dependencies] must be a table")
    out: dict[str, list[str]] = {}
    for key, value in extras.items():
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise PyprojectError(f"[project.optional-dependencies.{key}] must be a list of strings")
        out[str(key)] = list(value)
    return out


def merge_extras(
    file_extras: Mapping[str, Sequence[str]],
    explicit: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, list[str]]:
    """Use extras from the file, then append any explicit extras of the same name."""
    merged: dict[str, list[str]] = {
        normalize_extra(key): list(value) for key, value in file_extras.items()
    }
    if not explicit:
        return merged
    for key, value in explicit.items():
        merged.setdefault(normalize_extra(key), []).extend(value)
    return merged


def dependency_groups(data: Mapping) -> dict[str, list]:
    """Return the raw ``[dependency-groups]`` table, keyed by normalized name."""
    raw = data.get("dependency-groups") or {}
    if not isinstance(raw, Mapping):
        raise PyprojectError("[dependency-groups] must be a table")
    out: dict[str, list] = {}
    for key, value in raw.items():
        if not isinstance(value, list):
            raise PyprojectError(f"[dependency-groups.{key}] must be a list")
        out[normalize_extra(str(key))] = list(value)
    return out


def resolve_dependency_group(
    data: Mapping,
    name: str,
    _stack: tuple[str, ...] = (),
) -> list[str]:
    """Flatten a PEP 735 dependency group, following ``include-group`` entries.

    A cycle raises :class:`CycleError`. Unknown groups and malformed
    entries raise :class:`PyprojectError`.
    """
    groups = dependency_groups(data)
    key = normalize_extra(name)
    if key not in groups:
        known = ", ".join(sorted(groups)) or "none"
        raise PyprojectError(f"unknown dependency group {name!r} (known groups: {known})")
    if key in _stack:
        raise CycleError(f"cycle in dependency groups: {' -> '.join((*_stack, key))}")
    return resolve_entries(data, groups[key], f"[dependency-groups.{name}]", (*_stack, key))


def resolve_entries(
    data: Mapping,
    entries: Sequence,
    label: str,
    stack: tuple[str, ...] = (),
) -> list[str]:
    """Flatten requirement strings and ``{include-group = ...}`` tables.

    *label* names the list in error messages. *stack* holds the groups
    being resolved, so that a cycle can be reported.
    """
    resolved: list[str] = []
    for index, item in enumerate(entries):
        if isinstance(item, str):
            resolved.append(item)
            continue
        if isinstance(item, Mapping) and set(item.keys()) == {"include-group"}:
            included = item["include-group"]
            if not isinstance(included, str) or not included.strip():
                raise PyprojectError(f"{label}[{index}].include-group must be a group name")
            resolved.extend(resolve_dependency_group(data, included, stack))
            continue
        raise PyprojectError(
            f'{label}[{index}] must be a requirement string or a table {{include-group = "..."}}'
        )
    return resolved


def expand_pyproject(
    path: str | Path,
    requirements: Sequence[str] | None = None,
    *,
    extras: Mapping[str, Sequence[str]] | None = None,
    name: str | None = None,
    group: str | None = None,
) -> list[str]:
    """Expand requirements using extras declared in *path*.

    *name* defaults to ``[project].name``; a file with no ``[project]``
    table has no local extras, so *name* is not needed there. *requirements* defaults to
    ``[project].dependencies``, or to the named PEP 735 dependency
    group when *group* is set. *requirements* and *group* cannot both
    be passed. Explicit *extras* are appended to
    ``[project.optional-dependencies]`` of the same name; the existing
    ``expand_requirements`` mapping is otherwise unchanged.
    """
    data = load_pyproject(path)
    if name is not None:
        project = name
    elif "project" in data:
        project = project_name(data)
    else:
        # A file with only [dependency-groups] has no local project, so
        # there are no extras to expand and any name will do.
        project = ""
    if group is not None and requirements is not None:
        raise PyprojectError("pass requirements or group, not both")
    if group is not None:
        reqs = resolve_dependency_group(data, group)
    elif requirements is not None:
        reqs = list(requirements)
    else:
        reqs = project_dependencies(data)
    mapping = merge_extras(optional_dependencies(data), extras)
    return expand_requirements(reqs, mapping, name=project)
