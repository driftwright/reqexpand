"""Hatch metadata hook that writes expanded requirements into project metadata.

Declare ``dependencies`` and ``optional-dependencies`` as dynamic and list
them under ``[tool.hatch.metadata.hooks.reqexpand]``. Requirements there may
name the project's own extras, and may pull in PEP 735 groups with
``{include-group = "name"}``. The built metadata holds the flattened list,
with each parent marker combined into the requirements it replaced.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from hatchling.metadata.plugin.interface import MetadataHookInterface
from hatchling.plugin import hookimpl

from reqexpand.expand import expand_requirements, normalize_extra
from reqexpand.extra_marker import settle_requirements
from reqexpand.pyproject import PyprojectError, load_pyproject, resolve_entries

_SECTION = "[tool.hatch.metadata.hooks.reqexpand]"


class ReqexpandMetadataHook(MetadataHookInterface):
    PLUGIN_NAME = "reqexpand"

    def update(self, metadata: dict) -> None:
        data = load_pyproject(Path(self.root))
        entries = self._entries("dependencies")
        raw_extras = self._extras()
        extras = {
            normalize_extra(key): resolve_entries(
                data, value, f"{_SECTION[:-1]}.optional-dependencies.{key}]"
            )
            for key, value in raw_extras.items()
        }
        name = metadata.get("name")
        if not isinstance(name, str) or not name:
            raise PyprojectError("pyproject.toml has no [project].name")
        if entries is not None:
            deps = resolve_entries(data, entries, f"{_SECTION[:-1]}.dependencies]")
            metadata["dependencies"] = expand_requirements(deps, extras, name=name)
        if raw_extras:
            metadata["optional-dependencies"] = {
                key: settle_requirements(
                    expand_requirements(extras[normalize_extra(key)], extras, name=name), key
                )
                for key in raw_extras
            }

    def _entries(self, key: str) -> list | None:
        value = self.config.get(key)
        if value is None:
            return None
        if not isinstance(value, list):
            raise PyprojectError(f"{_SECTION[:-1]}.{key}] must be a list")
        return value

    def _extras(self) -> Mapping[str, list]:
        value = self.config.get("optional-dependencies") or {}
        if not isinstance(value, Mapping):
            raise PyprojectError(f"{_SECTION[:-1]}.optional-dependencies] must be a table")
        for key, items in value.items():
            if not isinstance(items, list):
                raise PyprojectError(f"{_SECTION[:-1]}.optional-dependencies.{key}] must be a list")
        return value


@hookimpl
def hatch_register_metadata_hook() -> type[ReqexpandMetadataHook]:
    return ReqexpandMetadataHook
