"""Resolve ``extra == "..."`` clauses once an extra has been selected.

A dependency listed under an extra often carries ``extra == "name"`` in its
marker, as in built wheel metadata. Once the extra is expanded into plain
requirements that clause would be evaluated without any extra and the
requirement would never install, so the clause is settled here: true for the
extra being expanded, false for any other.
"""

from __future__ import annotations

from typing import Literal

from packaging.markers import Marker

# Truth value of a settled clause, or the text of one that is still open.
_Result = bool | str


def resolve_extra(marker: Marker | None, extra: str) -> Marker | Literal[False] | None:
    """Settle ``extra`` clauses in *marker* for the selected *extra*.

    Returns ``None`` when no condition is left, ``False`` when the marker
    can never hold for this extra, and a ``Marker`` otherwise. Markers
    without an ``extra`` clause are returned unchanged.
    """
    if marker is None or "extra" not in str(marker):
        return marker
    from reqexpand.expand import normalize_extra

    result = _resolve(marker._markers, normalize_extra(extra))
    if result is True:
        return None
    if result is False:
        return False
    assert isinstance(result, str)
    return Marker(result)


def _resolve(items: list, extra: str) -> _Result:
    groups: list[list[_Result]] = [[]]
    for item in items:
        if item == "or":
            groups.append([])
        elif item == "and":
            continue
        elif isinstance(item, list):
            groups[-1].append(_resolve(item, extra))
        else:
            groups[-1].append(_atom(item, extra))
    return _join_or([_join_and(group) for group in groups])


def _atom(clause: tuple, extra: str) -> _Result:
    from reqexpand.expand import normalize_extra

    lhs, op, rhs = clause
    names = {type(lhs).__name__, type(rhs).__name__}
    is_extra = "Variable" in names and "extra" in (
        getattr(lhs, "value", None),
        getattr(rhs, "value", None),
    )
    if is_extra and op.value in ("==", "!="):
        value = rhs.value if type(lhs).__name__ == "Variable" else lhs.value
        same = normalize_extra(value) == extra
        return same if op.value == "==" else not same
    return f"{_side(lhs)} {op.value} {_side(rhs)}"


def _side(part: object) -> str:
    value = part.value  # type: ignore[attr-defined]
    if type(part).__name__ == "Variable":
        return str(value)
    return f"'{value}'" if '"' in value else f'"{value}"'


def _join_and(parts: list[_Result]) -> _Result:
    if any(part is False for part in parts):
        return False
    open_parts = [part for part in parts if isinstance(part, str)]
    if not open_parts:
        return True
    if len(open_parts) == 1:
        return open_parts[0]
    return " and ".join(f"({p})" if " or " in f" {p} " else p for p in open_parts)


def _join_or(parts: list[_Result]) -> _Result:
    if any(part is True for part in parts):
        return True
    open_parts = [part for part in parts if isinstance(part, str)]
    if not open_parts:
        return False
    return " or ".join(open_parts)


def settle_requirements(requirements: list[str], extra: str) -> list[str]:
    """Apply :func:`resolve_extra` to each requirement listed under *extra*.

    Requirements that can never hold for *extra* are dropped.
    """
    from packaging.requirements import Requirement

    settled: list[str] = []
    for text in requirements:
        req = Requirement(text)
        marker = resolve_extra(req.marker, extra)
        if marker is False:
            continue
        req.marker = marker
        settled.append(str(req))
    return settled
