"""Replay local fixtures against a baseline and a projection skill."""

import json
from pathlib import Path
from typing import Any

from .workshop import read_skill_strategy


def validate_case(case: object, source: str = "case") -> dict[str, Any]:
    if not isinstance(case, dict):
        raise ValueError(f"{source}: attendu un objet JSON")

    case_id = case.get("id")
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError(f"{source}: id doit être une chaîne non vide")

    for key in ("rows", "expected"):
        records = case.get(key)
        if not isinstance(records, list) or not all(isinstance(row, dict) for row in records):
            raise ValueError(f"{source}: {key} doit être une liste d’objets")

    if not isinstance(case.get("where"), dict):
        raise ValueError(f"{source}: where doit être un objet")

    fields = case.get("fields")
    if not isinstance(fields, list) or not fields or not all(
        isinstance(field, str) and field.strip() for field in fields
    ):
        raise ValueError(f"{source}: fields doit contenir au moins un nom de champ")
    if len(set(fields)) != len(fields):
        raise ValueError(f"{source}: fields ne doit pas contenir de doublon")

    return case


def load_case(path: Path) -> dict[str, Any]:
    try:
        case = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: JSON invalide à la ligne {error.lineno}") from error
    return validate_case(case, str(path))


def _query(case: dict[str, Any]) -> list[dict[str, Any]]:
    filters = {field: _encoded(value) for field, value in case["where"].items()}
    return [
        {field: row[field] for field in case["fields"] if field in row}
        for row in case["rows"]
        if all(field in row and _encoded(row[field]) == value for field, value in filters.items())
    ]


def _encoded(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _record(
    result: list[dict[str, Any]], payload: list[dict[str, Any]], expected: bytes
) -> dict[str, Any]:
    return {
        "result": result,
        "correct": _encoded(result) == expected,
        "tool_calls": 1,
        "rows_returned": len(payload),
        "bytes_returned": len(_encoded(payload)),
    }


def _summarize(runs: list[dict[str, Any]]) -> dict[str, int]:
    return {
        metric: sum(run[metric] for run in runs)
        for metric in ("correct", "tool_calls", "rows_returned", "bytes_returned")
    }


def evaluate(cases_dir: Path, skill_path: Path | None = None) -> dict[str, Any]:
    """Measure compact UTF-8 JSON bytes returned by each simulated call."""
    if skill_path is not None:
        read_skill_strategy(skill_path)

    paths = sorted(cases_dir.glob("*.json"))
    if not paths:
        raise ValueError(f"{cases_dir}: aucun cas JSON")

    cases = []
    baseline_runs = []
    skill_runs = []
    case_ids = set()
    for path in paths:
        case = load_case(path)
        case_id = case["id"]
        if case_id in case_ids:
            raise ValueError(f"{path}: id déjà utilisé dans le corpus ({case_id})")
        case_ids.add(case_id)
        expected = _encoded(case["expected"])

        # Baseline: all rows cross the tool boundary before the runner queries them.
        baseline = _record(_query(case), case["rows"], expected)
        baseline_runs.append(baseline)
        skill = None
        if skill_path is not None:
            # Skill: the tool applies the query and returns only the projected rows.
            projected = _query(case)
            skill = _record(projected, projected, expected)
            skill_runs.append(skill)
        cases.append({"id": case_id, "baseline": baseline, "skill": skill})

    return {
        "cases": cases,
        "summary": {
            "case_count": len(cases),
            "baseline": _summarize(baseline_runs),
            "skill": _summarize(skill_runs) if skill_path is not None else None,
            "both_correct": sum(
                baseline["correct"] and skill["correct"]
                for baseline, skill in zip(baseline_runs, skill_runs)
            ) if skill_path is not None else None,
        },
    }
