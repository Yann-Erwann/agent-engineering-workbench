"""Score saved review findings against a labeled corpus."""

import argparse
import json
from pathlib import Path, PurePosixPath, PureWindowsPath

_FindingKey = tuple[str, int, str]


def _read_finding(value: object, source: str) -> tuple[_FindingKey, dict]:
    if not isinstance(value, dict):
        raise ValueError(f"{source}: attendu un constat au format objet JSON")

    raw_path = value.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip() or "\x00" in raw_path:
        raise ValueError(f"{source}: path doit être un chemin relatif au dépôt")
    path = PurePosixPath(raw_path.strip().replace("\\", "/"))
    if not path.parts or path.anchor or ".." in path.parts or PureWindowsPath(str(path)).drive:
        raise ValueError(f"{source}: path doit être un chemin relatif au dépôt")

    line = value.get("line")
    if type(line) is not int or line < 1:
        raise ValueError(f"{source}: line doit être un entier positif")

    category = value.get("category")
    if not isinstance(category, str) or not category.strip():
        raise ValueError(f"{source}: category doit être une chaîne non vide")
    category = category.strip().casefold()

    finding = {"path": path.as_posix(), "line": line, "category": category}
    if "summary" in value:
        if not isinstance(value["summary"], str):
            raise ValueError(f"{source}: summary doit être une chaîne")
        finding["summary"] = value["summary"]
    return (finding["path"], line, category), finding


def _load_cases(path: Path) -> dict[str, dict[_FindingKey, dict]]:
    try:
        raw_cases = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: JSON invalide à la ligne {error.lineno}") from error
    if not isinstance(raw_cases, list):
        raise ValueError(f"{path}: attendu un tableau de cas")

    cases = {}
    for index, value in enumerate(raw_cases):
        source = f"{path}[{index}]"
        if not isinstance(value, dict):
            raise ValueError(f"{source}: attendu un cas au format objet JSON")
        case_id = value.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(f"{source}: case_id doit être une chaîne non vide")
        case_id = case_id.strip()
        if case_id in cases:
            raise ValueError(f"{source}: case_id en double ({case_id})")

        raw_findings = value.get("findings")
        if not isinstance(raw_findings, list):
            raise ValueError(f"{source}: findings doit être un tableau")
        findings = {}
        for finding_index, raw_finding in enumerate(raw_findings):
            finding_source = f"{source}.findings[{finding_index}]"
            key, finding = _read_finding(raw_finding, finding_source)
            if key in findings:
                raise ValueError(f"{finding_source}: constat en double ({key!r})")
            findings[key] = finding
        cases[case_id] = findings
    return cases


def evaluate_shadow_review(reference_path: Path, findings_path: Path) -> dict:
    """Compare exact matching keys within each labeled case."""
    reference = _load_cases(reference_path)
    findings = _load_cases(findings_path)
    missing = sorted(reference.keys() - findings.keys())
    unknown = sorted(findings.keys() - reference.keys())
    if missing or unknown:
        raise ValueError(f"{findings_path}: cas manquants {missing!r}, cas inconnus {unknown!r}")

    cases = []
    for case_id, expected in reference.items():
        predictions = findings[case_id]
        cases.append({
            "case_id": case_id,
            "matched": [finding for key, finding in predictions.items() if key in expected],
            "unmatched": [finding for key, finding in predictions.items() if key not in expected],
            "missed": [finding for key, finding in expected.items() if key not in predictions],
        })

    counts = {
        outcome: sum(len(case[outcome]) for case in cases)
        for outcome in ("matched", "unmatched", "missed")
    }
    matched = counts["matched"]
    predicted_count = matched + counts["unmatched"]
    reference_count = matched + counts["missed"]
    return {
        "cases": cases,
        "summary": {
            "case_count": len(cases),
            **counts,
            "precision": matched / predicted_count if predicted_count else None,
            "recall": matched / reference_count if reference_count else None,
        },
    }


def main() -> int:
    """Run the same scorer from an installed Codex skill."""
    parser = argparse.ArgumentParser(description="Comparer des constats à une revue de référence")
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--findings", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = evaluate_shadow_review(args.reference, args.findings)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
