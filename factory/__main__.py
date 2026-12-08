"""Run the Agent Engineering Workbench."""

import argparse
import json
from pathlib import Path

from .evaluation import evaluate
from .incidents import log_papercut, propose_regression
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


def _log_papercut(args: argparse.Namespace) -> int:
    print(log_papercut(args.case, args.workspace / "incidents", args.summary, args.suggestion))
    return 0


def _propose_regression(args: argparse.Namespace) -> int:
    print(propose_regression(args.incident, args.workspace / "candidates"))
    return 0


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

    papercut = commands.add_parser("log-papercut", help="Enregistrer un incident reproductible")
    papercut.add_argument("--case", type=Path, required=True)
    papercut.add_argument("--summary", required=True)
    papercut.add_argument("--suggestion", default="")
    papercut.add_argument("--workspace", type=Path, default=Path(".workbench"))
    papercut.set_defaults(run=_log_papercut)

    regression = commands.add_parser("propose-regression", help="Préparer un cas pour la revue")
    regression.add_argument("--incident", type=Path, required=True)
    regression.add_argument("--workspace", type=Path, default=Path(".workbench"))
    regression.set_defaults(run=_propose_regression)

    args = parser.parse_args()
    try:
        return args.run(args)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
