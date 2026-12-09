"""Merge a blind evidence replay and score paired review outputs."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from autocorrect import (
    _OUTCOMES, _SPLITS, _VERDICTS, _choice, _evidence, _index, _items, _load, _object,
    _revision, _summary, _text,
)


_RETRIEVAL = ("triggered_cases", "retrieved_cases", "reads", "bytes", "unresolved_cases")
_CONTROL = "reread_without_evidence"


def _results(value: object) -> dict:
    value = _object(value, "review")
    results = _index(value.get("results"), "results")
    for identifier, result in results.items():
        if "needs_evidence" in result and type(result["needs_evidence"]) is not bool:
            raise ValueError("needs_evidence doit être booléen.")
        results[identifier] = {
            **result,
            "verdict": _choice(result.get("verdict"), _VERDICTS, "verdict"),
            "detail": _text(result.get("detail"), "detail"),
        }
    return results


def _retrieval(value: object) -> dict:
    summary = _object(value, "retrieval")
    if any(type(summary.get(key)) is not int or summary[key] < 0 for key in _RETRIEVAL):
        raise ValueError("Les compteurs de récupération doivent être des entiers positifs ou nuls.")
    return {key: summary[key] for key in _RETRIEVAL}


def merge(first: object, resolved: object, second: object) -> dict:
    """Replace only cases replayed with evidence and retain the other verdicts."""
    initial = _results(first)
    replayed = _results(second)
    resolved = _object(resolved, "resolved")
    if type(resolved.get("schema_version")) is not int or resolved["schema_version"] != 1:
        raise ValueError("Format de résolution inconnu.")
    cases = _index(resolved.get("cases"), "cases")
    pending = _index(resolved.get("pending"), "pending")
    if replayed.keys() != cases.keys() or not (cases.keys() | pending.keys()) <= initial.keys():
        raise ValueError("Le rejeu doit couvrir exactement les cas ayant reçu des preuves.")
    results = []
    for identifier, original in initial.items():
        result = original.copy()
        if identifier in cases:
            proofs = _items(cases[identifier].get("evidence"), "evidence")
            if not proofs:
                raise ValueError(f"{identifier}: au moins une preuve attendue pour le rejeu.")
            result = replayed[identifier].copy()
            result["resources"] = [
                {key: value for key, value in _object(proof, "resource").items() if key != "text"}
                for proof in proofs
            ]
        if result.get("needs_evidence"):
            result["verdict"] = "unknown"
            reason = _text(pending.get(identifier, {}).get("reason", "preuve non disponible"), "reason")
            result["detail"] = f"{result['detail']} · Vérification ouverte ({reason})."
        results.append(result)
    return {
        "results": results,
        "retrieval": _retrieval(resolved.get("summary")),
        "pending": list(pending.values()),
    }


def _review_side(value: object, cases: list[dict], replay: int, reviewers: set[str]) -> dict:
    side = _object(value, "review side")
    reviewer = _text(side.get("reviewer"), "reviewer")
    if reviewer.casefold() in reviewers:
        raise ValueError(f"Le sous-agent {reviewer} doit être réservé à un seul passage.")
    reviewers.add(reviewer.casefold())
    results = _results(side)
    if results.keys() != {case["id"] for case in cases}:
        raise ValueError("Chaque passage doit couvrir les mêmes cas.")
    return {
        identifier: {**{key: value for key, value in result.items() if key != "id"}, "reviewer": reviewer, "replay": replay}
        for identifier, result in results.items()
    }


def compare(packet: object, reference: object, pairs: object, campaign: str) -> dict:
    packets = _index(packet, "packet")
    references = _index(reference, "reference")
    if not packets or packets.keys() != references.keys():
        raise ValueError("Le paquet et la référence doivent avoir les mêmes identifiants.")
    cases = []
    for identifier, item in packets.items():
        expected = references[identifier]
        cases.append({
            "id": identifier,
            **_revision(item),
            "criterion": _text(item.get("criterion"), "criterion"),
            "split": _choice(item.get("split", "holdout"), _SPLITS, "split"),
            "kind": _choice(item.get("kind", "github"), {"github", "fixture"}, "kind"),
            "expectation": _choice(expected.get("expectation"), _VERDICTS, "expectation"),
            "evidence": _evidence(expected.get("evidence")),
            "before": [],
            "after": [],
        })
    pairs = _items(pairs, "pairs")
    if not pairs:
        raise ValueError("Au moins une paire est requise.")
    control = [_CONTROL in _object(pair, "pair") for pair in pairs]
    if any(control) and not all(control):
        raise ValueError("Le contrôle sans preuves doit couvrir toutes les paires.")
    controls = [{**case, "after": []} for case in cases] if all(control) else []
    reviewers = {case["evidence"]["verifier"].casefold() for case in cases}
    retrieval = dict.fromkeys(_RETRIEVAL, 0)
    for replay, pair in enumerate(pairs, 1):
        for name in ("before", "after"):
            side = _review_side(pair.get(name), cases, replay, reviewers)
            for case in cases:
                case[name].append(side[case["id"]])
        for key, count in _retrieval(pair["after"].get("retrieval")).items():
            retrieval[key] += count
        if controls:
            side = _review_side(pair[_CONTROL], cases, replay, reviewers)
            for case in controls:
                case["after"].append(side[case["id"]])
    summary = _summary(cases)
    if controls:
        metrics = _summary(controls)["after"]
        summary[_CONTROL] = {key: metrics[key] for key in _OUTCOMES}
    time = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return {
        "schema_version": 1,
        "kind": "code_mode_evidence",
        "campaign_id": _text(campaign, "campaign"),
        "status": "measured",
        "repeats": len(pairs),
        "summary": summary,
        "retrieval": retrieval,
        "cases": cases,
        "rules": [],
        "events": [
            {"time": time, "type": "proof_retrieved", "detail": f"{retrieval['reads']} lectures, {retrieval['bytes']} octets de preuves."},
            {"time": time, "type": "compared", "detail": f"{len(pairs)} comparaisons par critère, sur les mêmes révisions."},
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Assembler et comparer les relectures de preuves")
    commands = parser.add_subparsers(dest="command", required=True)
    combine = commands.add_parser("merge")
    measure = commands.add_parser("compare")
    for command, paths in (
        (combine, ("first", "resolved", "second")),
        (measure, ("packet", "reference", "pairs")),
    ):
        for name in paths:
            command.add_argument(f"--{name}", type=Path, required=True)
    measure.add_argument("--campaign", required=True)
    args = parser.parse_args()
    try:
        if args.command == "merge":
            report = merge(_load(args.first), _load(args.resolved), _load(args.second))
        else:
            report = compare(_load(args.packet), _load(args.reference), _load(args.pairs), args.campaign)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
