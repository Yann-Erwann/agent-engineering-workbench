"""Record a review incident and check a regression candidate."""

import argparse
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from score import _read_finding

_FindingKey = tuple[str, int, str]
_IndexedResult = tuple[set[_FindingKey], set[str] | None]


def _object(value: object, source: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{source}: attendu un objet JSON")
    return value


def _text(value: object, source: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{source}: attendu un texte non vide")
    return value


def _load(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: JSON invalide à la ligne {error.lineno}") from error


def _write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _singleton(path: Path) -> dict:
    value = _load(path)
    if not isinstance(value, list) or len(value) != 1:
        raise ValueError(f"{path}: attendu un tableau avec exactement un cas")
    return _object(value[0], str(path))


def _case_id(case: object) -> str:
    case = _object(case, "case")
    for field in ("requirement", "diff"):
        _text(case.get(field), f"case.{field}")
    return _text(case.get("case_id"), "case.case_id")


def _index_result(result: object, case_id: str, source: str) -> _IndexedResult:
    result = _object(result, source)
    if result.get("case_id") != case_id:
        raise ValueError(f"{source}: case_id doit être {case_id!r}")

    findings = result.get("findings")
    if not isinstance(findings, list):
        raise ValueError(f"{source}: findings doit être un tableau")
    finding_keys = set()
    for index, value in enumerate(findings):
        key, _ = _read_finding(value, f"{source}.findings[{index}]")
        if key in finding_keys:
            raise ValueError(f"{source}: constat en double ({key!r})")
        finding_keys.add(key)

    checks = result.get("checks", [])
    if not isinstance(checks, list):
        raise ValueError(f"{source}: checks doit être un tableau")
    check_paths = set()
    for index, value in enumerate(checks):
        label = f"{source}.checks[{index}]"
        item = _object(value, label)
        raw_path = _text(item.get("path"), f"{label}.path")
        _text(item.get("summary"), f"{label}.summary")
        path = PurePosixPath(raw_path.strip().replace("\\", "/"))
        if (
            not path.parts or path.anchor or ".." in path.parts
            or PureWindowsPath(str(path)).drive or "\x00" in raw_path
        ):
            raise ValueError(f"{label}.path: attendu un chemin relatif au dépôt")
        check_paths.add(path.as_posix())
    return finding_keys, check_paths if "checks" in result else None


def _finding_keys(keys: set[_FindingKey]) -> list[dict]:
    return [
        {"path": path, "line": line, "category": category}
        for path, line, category in sorted(keys)
    ]


def _delta(expected: _IndexedResult, actual: _IndexedResult) -> dict:
    expected_findings, expected_checks = expected
    findings, checks = actual
    checks = checks or set()
    return {
        "unmatched_findings": _finding_keys(findings - expected_findings),
        "missed_findings": _finding_keys(expected_findings - findings),
        "unexpected_checks": sorted(checks - expected_checks) if expected_checks is not None else [],
        "missing_checks": sorted(expected_checks - checks) if expected_checks is not None else [],
    }


def _incident_id(value: object) -> str:
    identifier = _text(value, "incident_id")
    try:
        parsed = UUID(identifier)
    except ValueError as error:
        raise ValueError("incident_id doit être un UUID v4 canonique") from error
    if parsed.version != 4 or str(parsed) != identifier:
        raise ValueError("incident_id doit être un UUID v4 canonique")
    return identifier


def _validate_submission(value: object) -> dict:
    submission = _object(value, "submission")
    for field in ("summary", "evidence", "suggestion"):
        _text(submission.get(field), field)
    case_id = _case_id(submission.get("case"))
    observed = _index_result(submission.get("observed"), case_id, "observed")
    expected = _index_result(submission.get("expected"), case_id, "expected")
    if not any(_delta(expected, observed).values()):
        raise ValueError("L’observation correspond déjà à la référence")
    return submission


def _workspace_directory(workspace: Path, name: str) -> Path:
    directory = workspace / name
    if directory.is_symlink():
        raise ValueError(f"{directory}: le dossier doit appartenir à l’espace de travail")
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def record(submission_path: Path, workspace: Path) -> Path:
    submission = _validate_submission(_load(submission_path))
    identifier = str(uuid4())
    incident = {**submission, "incident_id": identifier}
    incidents = _workspace_directory(workspace, "incidents")
    destination = incidents / f"{identifier}.json"
    with TemporaryDirectory(prefix=".record-", dir=incidents) as staging:
        staged_file = Path(staging) / "incident.json"
        _write(staged_file, incident)
        os.link(staged_file, destination)
    return destination


def _candidate_metadata(destination: Path, identifier: str) -> dict:
    if destination.is_symlink() or not destination.is_dir():
        raise ValueError(f"{destination}: attendu un dossier de candidat")
    metadata = _object(_load(destination / "metadata.json"), "metadata.json")
    if metadata.get("incident_id") != identifier or metadata.get("status") != "pending_review":
        raise ValueError(f"{destination}: candidat incompatible avec l’incident")
    return metadata


def propose(incident_path: Path, workspace: Path) -> Path:
    incident = _validate_submission(_load(incident_path))
    identifier = _incident_id(incident.get("incident_id"))
    candidates = _workspace_directory(workspace, "candidates")
    destination = candidates / identifier
    if destination.exists() or destination.is_symlink():
        _candidate_metadata(destination, identifier)
        return destination

    with TemporaryDirectory(prefix=".candidate-", dir=candidates) as staging:
        temporary = Path(staging) / "candidate"
        temporary.mkdir()
        _write(temporary / "packet.json", [incident["case"]])
        _write(temporary / "reference.json", [incident["expected"]])
        _write(temporary / "observed.json", [incident["observed"]])
        _write(temporary / "metadata.json", {
            "incident_id": identifier,
            "status": "pending_review",
            **{field: incident[field] for field in ("summary", "evidence", "suggestion")},
        })
        try:
            temporary.rename(destination)
        except OSError:
            if not destination.exists() and not destination.is_symlink():
                raise
            _candidate_metadata(destination, identifier)
    return destination


def check(candidate: Path, findings_path: Path) -> dict:
    metadata = _candidate_metadata(candidate, _incident_id(candidate.name))
    case_id = _case_id(_singleton(candidate / "packet.json"))
    expected = _index_result(_singleton(candidate / "reference.json"), case_id, "reference")
    observed = _index_result(_singleton(candidate / "observed.json"), case_id, "observed")
    replayed = _index_result(_singleton(findings_path), case_id, "findings")
    original = _delta(expected, observed)
    replay = _delta(expected, replayed)
    return {
        "incident_id": metadata["incident_id"],
        "candidate_status": metadata["status"],
        "status": "pass" if any(original.values()) and not any(replay.values()) else "fail",
        "original": original,
        "replay": replay,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Préparer et rejouer un cas de régression")
    commands = parser.add_subparsers(dest="command", required=True)

    record_parser = commands.add_parser("record")
    record_parser.add_argument("--submission", type=Path, required=True)
    record_parser.add_argument("--workspace", type=Path, required=True)

    propose_parser = commands.add_parser("propose")
    propose_parser.add_argument("--incident", type=Path, required=True)
    propose_parser.add_argument("--workspace", type=Path, required=True)

    check_parser = commands.add_parser("check")
    check_parser.add_argument("--candidate", type=Path, required=True)
    check_parser.add_argument("--findings", type=Path, required=True)

    args = parser.parse_args()
    try:
        if args.command == "record":
            print(record(args.submission, args.workspace))
        elif args.command == "propose":
            print(propose(args.incident, args.workspace))
        else:
            report = check(args.candidate, args.findings)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["status"] == "pass" else 1
    except (OSError, ValueError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
