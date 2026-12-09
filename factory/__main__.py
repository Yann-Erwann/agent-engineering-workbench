"""Run the Agent Engineering Workbench."""

import argparse
import json
from pathlib import Path

from .evaluation import evaluate
from .github_evaluation import evaluate_github
from .incidents import log_papercut, propose_regression
from .kit import install_kit
from .shadow_review import evaluate_shadow_review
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


def _evaluate_github(args: argparse.Namespace) -> int:
    prices = tuple(args.prices) if args.prices is not None else None
    report = evaluate_github(
        args.cases, args.skill, args.repeats, args.model, prices, args.codex_inputs
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    summary = report["summary"]
    return int(summary["both_correct"] != summary["pair_count"])


def _shadow_review(args: argparse.Namespace) -> int:
    report = evaluate_shadow_review(args.reference, args.findings)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def _install_kit(args: argparse.Namespace) -> int:
    for path in install_kit(args.target):
        print(path)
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

    github = commands.add_parser("evaluate-github", help="Comparer deux lectures de PR publiques")
    github.add_argument("--cases", type=Path, required=True)
    github.add_argument("--skill", type=Path, required=True)
    github.add_argument("--repeats", type=int, default=3)
    github.add_argument("--model", help="Modèle OpenAI à mesurer dans les deux modes")
    github.add_argument("--codex-inputs", type=Path, help="Exporter les deux entrées pour Codex")
    github.add_argument(
        "--prices", nargs=3, type=float, metavar=("INPUT", "CACHED", "OUTPUT"),
        help="Tarifs en USD par million de tokens",
    )
    github.set_defaults(run=_evaluate_github)

    shadow = commands.add_parser("shadow-review", help="Comparer des constats à une revue de référence")
    shadow.add_argument("--findings", type=Path, required=True)
    shadow.add_argument(
        "--reference", type=Path, default=Path("examples/shadow-review/reference.json")
    )
    shadow.set_defaults(run=_shadow_review)

    install = commands.add_parser("install-kit", help="Installer les skills Codex dans un projet")
    install.add_argument("--target", type=Path, required=True, help="Dossier du projet")
    install.set_defaults(run=_install_kit)

    args = parser.parse_args()
    try:
        return args.run(args)
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
