"""Run the Agent Engineering Workbench."""

import argparse
from pathlib import Path

from .workshop import build_skill


def _build(args: argparse.Namespace) -> int:
    print(build_skill(args.spec, args.output))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Atelier d’évaluation de skills")
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build-skill", help="Générer le SKILL.md depuis une spec")
    build.add_argument("--spec", type=Path, default=Path("spec.md"))
    build.add_argument("--output", type=Path, default=Path(".workbench/SKILL.md"))
    build.set_defaults(run=_build)

    args = parser.parse_args()
    try:
        return args.run(args)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
