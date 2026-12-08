"""Run the Agent Engineering Workbench."""

import argparse
import json
from pathlib import Path

from .evaluation import evaluate
from .workshop import build_skill


def _build(args: argparse.Namespace) -> int:
    print(build_skill(args.spec, args.output))
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    report = evaluate(args.cases, args.skill)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    summary = report["summary"]
    correct = summary["baseline"]["correct"] if args.skill is None else summary["both_correct"]
    return int(correct != summary["case_count"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Atelier d’évaluation de skills")
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build-skill", help="Générer le SKILL.md depuis une spec")
    build.add_argument("--spec", type=Path, default=Path("spec.md"))
    build.add_argument("--output", type=Path, default=Path(".workbench/SKILL.md"))
    build.set_defaults(run=_build)

    evaluation = commands.add_parser("evaluate", help="Comparer les résultats au corpus de référence")
    evaluation.add_argument("--cases", type=Path, default=Path("examples/cases"))
    evaluation.add_argument("--skill", type=Path)
    evaluation.set_defaults(run=_evaluate)

    args = parser.parse_args()
    try:
        return args.run(args)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
