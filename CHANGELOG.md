# Changelog

## 0.1.0

First release.

- `expand_requirements` replaces extras of a named project with their
  dependencies and combines the parent marker with each dependency's own
  marker using `and`. Nested extras are followed, cycles raise `CycleError`,
  unknown extras raise `ValueError`, and third-party extras are left alone.
  `extra == "..."` clauses on an extra's own dependencies are settled
  for the extra being expanded. Requirements that need no change keep the
  text they were written with. Duplicate results are listed once, and
  invalid requirement strings are reported with the string and the extra
  they came from.
- `expand_pyproject` reads `[project]`, `[project.optional-dependencies]` and
  PEP 735 `[dependency-groups]` (including `include-group`) from a
  `pyproject.toml`. A file with no `[project]` table works for groups.
- `reqexpand` command line (also `python -m reqexpand`) with `--pyproject`,
  `--group`, `--name`, `--extra` and `--version`.
- Hatch metadata hook (`[tool.hatch.metadata.hooks.reqexpand]`) that writes
  flattened `dependencies` and `optional-dependencies` into built metadata,
  without repeating the `extra == "..."` clause Hatch adds itself.
