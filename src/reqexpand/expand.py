"""Expand a local project's extras, combining PEP 508 markers with ``and``."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from packaging.markers import Marker
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from reqexpand.extra_marker import resolve_extra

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
    unchanged and as written, including third-party extras such as
    ``coverage[toml]``; so is an expanded dependency whose marker did not
    have to change.
    A version specifier or URL on an expanded requirement is dropped,
    since the project is being replaced by its own dependencies. Exact
    duplicates in the result are listed once.

    The marker on a parent requirement is combined with each expanded
    dependency's own marker using ``and``. Nested extras of *name* are
    expanded too. A cycle raises :class:`CycleError`. An unknown extra
    of *name* raises ``ValueError``.
    """
    project = canonicalize_name(name)
    extra_map = {normalize_extra(key): list(value) for key, value in extras.items()}
    expanded: list[str] = []
    for raw in requirements:
        for text in _expand_one(_parse(raw, "requirement"), raw, extra_map, project, ()):
            if text not in expanded:
                expanded.append(text)
    return expanded


def _parse(raw: str, where: str) -> Requirement:
    """Parse *raw*, naming the offending string and its place in errors."""
    try:
        return Requirement(raw)
    except InvalidRequirement as exc:
        reason = str(exc).splitlines()[0]
        raise InvalidRequirement(f"invalid {where}: {raw!r} ({reason})") from None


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
    changed: bool = False,
) -> list[str]:
    if canonicalize_name(req.name) != project or not req.extras:
        # Keep the text as written unless its marker had to change.
        return [_with_marker(req, raw) if changed else raw.strip()]
    out: list[str] = []
    for extra in _extras_in_declaration_order(req, raw):
        key = normalize_extra(extra)
        if key not in extra_map:
            known = ", ".join(sorted(extra_map)) or "none"
            raise ValueError(
                f"unknown extra {extra!r} for project {project} (known extras: {known})"
            )
        if key in stack:
            raise CycleError(f"cycle in extras: {' -> '.join((*stack, key))}")
        for dep_str in extra_map[key]:
            dep = _parse(dep_str, f"requirement in extra {key!r}")
            settled = resolve_extra(dep.marker, key)
            if settled is False:
                continue
            combined = combine_markers(req.marker, settled)
            altered = _marker_text(combined) != _marker_text(dep.marker)
            dep.marker = combined
            out.extend(_expand_one(dep, dep_str, extra_map, project, (*stack, key), altered))
    return out


def _with_marker(req: Requirement, raw: str) -> str:
    """Write *req* with its current marker, keeping the rest of *raw* as written."""
    if req.url is not None:
        return str(req)
    head = raw.split(";", 1)[0].strip()
    return head if req.marker is None else f"{head}; {req.marker}"


def _marker_text(marker: Marker | None) -> str:
    return "" if marker is None else str(marker)
