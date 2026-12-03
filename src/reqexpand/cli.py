"""Command-line entry point for reqexpand."""

from __future__ import annotations

import argparse
import sys

from reqexpand.expand import CycleError, expand_requirements


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="reqexpand",
        description=(
            "Expand extras of a local project into concrete requirements, "
            "keeping PEP 508 environment markers."
        ),
    )
    parser.add_argument(
        "--name",
        required=True,
        help="name of the local project whose extras should be expanded",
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
        nargs="+",
        help="requirement strings, for example 'my-app[win]; sys_platform == \"win32\"'",
    )
    args = parser.parse_args(argv)

    extras: dict[str, list[str]] = {}
    for item in args.extras:
        if "=" not in item:
            parser.error(f"--extra must be NAME=REQUIREMENT, got {item!r}")
        extra_name, requirement = item.split("=", 1)
        extra_name = extra_name.strip()
        requirement = requirement.strip()
        if not extra_name or not requirement:
            parser.error(f"--extra must be NAME=REQUIREMENT, got {item!r}")
        extras.setdefault(extra_name, []).append(requirement)

    try:
        expanded = expand_requirements(args.requirements, extras, name=args.name)
    except (CycleError, ValueError) as exc:
        print(f"reqexpand: {exc}", file=sys.stderr)
        return 1

    for line in expanded:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
