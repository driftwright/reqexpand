"""Expand a local project's extras, combining PEP 508 markers with ``and``."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from packaging.markers import Marker
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

_EXTRA_SEP = re.compile(r"[-_.]+")


class CycleError(ValueError):
    """Raised when an extra of the local project refers back to itself."""


def normalize_extra(name: str) -> str:
    """Normalize an extra name (PEP 685: lowercase, ``[-_.]`` become ``-``)."""
    return _EXTRA_SEP.sub("-", name.strip().lower())


def combine_markers(*markers: Marker | str | None) -> Marker | None:
    """Return the conjunction of any non-empty markers, or ``None``.

    Parts that already contain ``and`` or ``or`` are wrapped in parentheses
    so a parent marker is not broken by a child, or the other way around.
    """
    parts: list[str] = []
    for marker in markers:
        if marker is None:
            continue
        text = str(marker).strip()
        if not text:
            continue
        parts.append(_group(text))
    if not parts:
        return None
    if len(parts) == 1:
        return Marker(parts[0])
    return Marker(" and ".join(parts))


def _group(text: str) -> str:
    if _is_wrapped(text):
        return text
    padded = f" {text} "
    if " and " in padded or " or " in padded:
        return f"({text})"
    return text


def _is_wrapped(text: str) -> bool:
    if not (text.startswith("(") and text.endswith(")")):
        return False
    depth = 0
    for index, char in enumerate(text):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index == len(text) - 1
            if depth < 0:
                return False
    return False


def expand_requirements(
    requirements: Sequence[str],
    extras: Mapping[str, Sequence[str]],
    *,
    name: str,
) -> list[str]:
    """Replace extras of *name* with their dependencies, keeping markers.

    Only extras on requirements whose distribution name matches *name*
    (PEP 503 normalization) are expanded. Other requirements are returned
    unchanged, including third-party extras such as ``coverage[toml]``.

    The marker on a parent requirement is combined with each expanded
    dependency's own marker using ``and``. Nested extras of *name* are
    expanded too. A cycle raises :class:`CycleError`. An unknown extra
    of *name* raises ``ValueError``.
    """
    project = canonicalize_name(name)
    extra_map = {normalize_extra(key): list(value) for key, value in extras.items()}
    expanded: list[str] = []
    for raw in requirements:
        for item in _expand_one(Requirement(raw), raw, extra_map, project, ()):
            expanded.append(_format(item))
    return expanded


_EXTRAS_CLAUSE = re.compile(r"\[([^\]]+)\]")


def _extras_in_declaration_order(req: Requirement, raw: str) -> list[str]:
    """Prefer the order written in *raw*; packaging stores extras as a set."""
    match = _EXTRAS_CLAUSE.search(raw)
    if not match:
        return list(req.extras)
    declared = [part.strip() for part in match.group(1).split(",") if part.strip()]
    wanted = {normalize_extra(extra) for extra in req.extras}
    ordered = [extra for extra in declared if normalize_extra(extra) in wanted]
    seen = {normalize_extra(extra) for extra in ordered}
    ordered.extend(extra for extra in req.extras if normalize_extra(extra) not in seen)
    return ordered


def _expand_one(
    req: Requirement,
    raw: str,
    extra_map: Mapping[str, Sequence[str]],
    project: str,
    stack: tuple[str, ...],
) -> list[Requirement]:
    if canonicalize_name(req.name) != project or not req.extras:
        return [req]
    out: list[Requirement] = []
    for extra in _extras_in_declaration_order(req, raw):
        key = normalize_extra(extra)
        if key not in extra_map:
            raise ValueError(f"unknown extra {extra!r} for project {project}")
        if key in stack:
            raise CycleError(f"cycle in extras: {' -> '.join((*stack, key))}")
        for dep_str in extra_map[key]:
            dep = Requirement(dep_str)
            dep.marker = combine_markers(req.marker, dep.marker)
            out.extend(_expand_one(dep, dep_str, extra_map, project, (*stack, key)))
    return out


def _format(req: Requirement) -> str:
    return str(req)
