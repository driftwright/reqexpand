"""Read extras and dependencies from a local pyproject.toml."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

from reqexpand.expand import expand_requirements, normalize_extra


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
            raise PyprojectError(
                f"[project.optional-dependencies.{key}] must be a list of strings"
            )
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


def expand_pyproject(
    path: str | Path,
    requirements: Sequence[str] | None = None,
    *,
    extras: Mapping[str, Sequence[str]] | None = None,
    name: str | None = None,
) -> list[str]:
    """Expand requirements using extras declared in *path*.

    *name* defaults to ``[project].name``. *requirements* defaults to
    ``[project].dependencies``. Explicit *extras* are appended to
    ``[project.optional-dependencies]`` of the same name; the existing
    ``expand_requirements`` mapping is otherwise unchanged.
    """
    data = load_pyproject(path)
    project = name if name is not None else project_name(data)
    reqs = list(requirements) if requirements is not None else project_dependencies(data)
    mapping = merge_extras(optional_dependencies(data), extras)
    return expand_requirements(reqs, mapping, name=project)
