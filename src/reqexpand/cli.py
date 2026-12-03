"""Command-line entry point for reqexpand."""

from __future__ import annotations

import argparse
import sys

from reqexpand import __version__
from reqexpand.expand import CycleError, expand_requirements
from reqexpand.pyproject import PyprojectError, expand_pyproject


def _parse_extras(parser: argparse.ArgumentParser, items: list[str]) -> dict[str, list[str]]:
    extras: dict[str, list[str]] = {}
    for item in items:
        if "=" not in item:
            parser.error(f"--extra must be NAME=REQUIREMENT, got {item!r}")
        extra_name, requirement = item.split("=", 1)
        extra_name = extra_name.strip()
        requirement = requirement.strip()
        if not extra_name or not requirement:
            parser.error(f"--extra must be NAME=REQUIREMENT, got {item!r}")
        extras.setdefault(extra_name, []).append(requirement)
    return extras


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="reqexpand",
        description=(
            "Expand extras of a local project into concrete requirements, "
            "keeping PEP 508 environment markers."
        ),
    )
    parser.add_argument("--version", action="version", version=f"reqexpand {__version__}")
    parser.add_argument(
        "--pyproject",
        metavar="PATH",
        help=(
            "pyproject.toml, or a directory containing one; extras come from "
            "[project.optional-dependencies] and --name defaults to [project].name"
        ),
    )
    parser.add_argument(
        "--name",
        help="name of the local project whose extras should be expanded "
        "(required unless --pyproject is given)",
    )
    parser.add_argument(
        "--group",
        metavar="NAME",
        help=(
            "expand a PEP 735 [dependency-groups] entry instead of "
            "[project].dependencies (requires --pyproject)"
        ),
    )
    parser.add_argument(
        "--extra",
        action="append",
        default=[],
        metavar="NAME=REQUIREMENT",
        dest="extras",
        help=(
            "dependency of a local extra; pass once per requirement, "
            "repeating the extra name to add more"
        ),
    )
    parser.add_argument(
        "requirements",
        nargs="*",
        help="requirement strings, for example 'my-app[win]; sys_platform == \"win32\"'",
    )
    args = parser.parse_args(argv)
    extras = _parse_extras(parser, args.extras)

    if args.group and args.pyproject is None:
        parser.error("--group requires --pyproject")
    if args.group and args.requirements:
        parser.error("pass --group or requirement arguments, not both")

    if args.pyproject is None:
        if not args.name:
            parser.error("--name is required unless --pyproject is given")
        if not args.requirements:
            parser.error("at least one requirement is required unless --pyproject is given")
        try:
            expanded = expand_requirements(args.requirements, extras, name=args.name)
        except (CycleError, ValueError) as exc:
            print(f"reqexpand: {exc}", file=sys.stderr)
            return 1
    else:
        try:
            expanded = expand_pyproject(
                args.pyproject,
                args.requirements or None,
                extras=extras or None,
                name=args.name,
                group=args.group,
            )
        except (CycleError, PyprojectError, ValueError) as exc:
            print(f"reqexpand: {exc}", file=sys.stderr)
            return 1

    for line in expanded:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
