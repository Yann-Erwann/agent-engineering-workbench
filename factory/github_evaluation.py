"""Compare complete and projected responses from GitHub on public fixtures."""

import json
import os
from math import isfinite
from pathlib import Path
from statistics import median
from time import perf_counter

from .github_source import fetch_pull_request
from .model_measurement import measure_model
from .workshop import read_skill_strategy

_FIELD_TYPES = {"number": int, "title": str, "state": str, "draft": bool}


def _load_cases(path: Path) -> list[dict]:
    cases = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        raise ValueError(f"{path}: fournir une liste non vide de cas GitHub")

    seen = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError(f"{path}: chaque cas doit être un objet JSON")
        repository = case.get("repository")
        number = case.get("number")
        expected = case.get("expected")
        if not isinstance(repository, str) or type(number) is not int or number < 1:
            raise ValueError(f"{path}: chaque cas doit indiquer un dépôt et un numéro positif")
        if not isinstance(expected, dict) or not expected or any(
            key not in _FIELD_TYPES or type(value) is not _FIELD_TYPES[key]
            for key, value in expected.items()
        ):
            raise ValueError(f"{path}: champs attendus invalides pour {repository}#{number}")
        identity = (repository.casefold(), number)
        if identity in seen:
            raise ValueError(f"{path}: cas en double pour {repository}#{number}")
        seen.add(identity)
    return cases


def _run(
    case: dict, projected: bool, model: str | None, prices: tuple | None
) -> tuple[dict, dict]:
    expected = case["expected"]
    fields = list(expected)
    started = perf_counter()
    payload, github_bytes = fetch_pull_request(
        case["repository"], case["number"], fields if projected else None
    )
    github_seconds = perf_counter() - started

    if model is None:
        result = {field: payload[field] for field in fields if field in payload}
        measurement = dict.fromkeys(
            ("input_tokens", "output_tokens", "cached_input_tokens", "model_seconds", "cost_usd")
        )
    else:
        measurement = measure_model(model, payload, fields, prices)
        result = measurement.pop("result")
    run = {
        "correct": json.dumps(result, sort_keys=True) == json.dumps(expected, sort_keys=True),
        "result": result,
        "github_calls": 1,
        "github_bytes": github_bytes,
        "github_seconds": github_seconds,
        **measurement,
    }
    return run, payload


def _summarize(runs: list[dict]) -> dict:
    summary = {
        key: sum(run[key] for run in runs)
        for key in ("correct", "github_calls", "github_bytes")
    }
    summary["median_github_seconds"] = median(run["github_seconds"] for run in runs)
    summary["median_model_seconds"] = (
        median(run["model_seconds"] for run in runs)
        if runs[0]["model_seconds"] is not None
        else None
    )
    for key in ("input_tokens", "output_tokens", "cached_input_tokens", "cost_usd"):
        summary[key] = sum(run[key] for run in runs) if runs[0][key] is not None else None
    return summary


def evaluate_github(
    cases_path: Path,
    skill_path: Path,
    repeats: int,
    model: str | None = None,
    prices: tuple | None = None,
    codex_inputs: Path | None = None,
) -> dict:
    if repeats < 1:
        raise ValueError("Le nombre de répétitions doit être positif")
    if prices is not None and (not model or any(not isfinite(price) or price < 0 for price in prices)):
        raise ValueError("Les tarifs doivent être positifs ou nuls et associés à un modèle")
    if model and not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("OPENAI_API_KEY est nécessaire pour mesurer la consommation du modèle")

    read_skill_strategy(skill_path)
    cases = _load_cases(cases_path)
    pairs = []
    captured = {"baseline": [], "skill": []}
    for repeat in range(1, repeats + 1):
        for case in cases:
            # Alternate the first mode to limit warm-up and order effects.
            modes = ("baseline", "skill") if len(pairs) % 2 == 0 else ("skill", "baseline")
            runs = {}
            for mode in modes:
                runs[mode], payload = _run(case, mode == "skill", model, prices)
                if codex_inputs is not None and repeat == 1:
                    captured[mode].append(payload)
            pairs.append({
                "repeat": repeat,
                "repository": case["repository"],
                "number": case["number"],
                "expected": case["expected"],
                **runs,
            })

    if codex_inputs is not None:
        codex_inputs.mkdir(parents=True, exist_ok=True)
        for index, batch in enumerate(captured.values(), start=1):
            (codex_inputs / f"input-{index}.json").write_text(
                json.dumps(batch, ensure_ascii=False), encoding="utf-8"
            )

    return {
        "model": model,
        "repeats": repeats,
        "prices_usd_per_million": prices,
        "pairs": pairs,
        "summary": {
            "pair_count": len(pairs),
            "both_correct": sum(pair["baseline"]["correct"] and pair["skill"]["correct"] for pair in pairs),
            "baseline": _summarize([pair["baseline"] for pair in pairs]),
            "skill": _summarize([pair["skill"] for pair in pairs]),
        },
    }
