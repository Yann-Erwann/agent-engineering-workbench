"""Record papercuts and stage regression candidates for review."""

import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from .evaluation import load_case, validate_case

_INCIDENT_ID = re.compile(r"[a-f0-9]{32}")


def _write_new_json(path: Path, data: dict) -> None:
    """Publish complete JSON atomically without overwriting an existing file."""
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(content)
        os.link(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def log_papercut(
    case_path: Path, incident_dir: Path, summary: str, suggestion: str = ""
) -> Path:
    """Capture the issue and the exact fixture observed during the incident."""
    if not summary.strip():
        raise ValueError("Provide a summary of the observed failure")

    case = load_case(case_path)
    incident_id = uuid4().hex
    incident_path = incident_dir / f"{incident_id}.json"
    _write_new_json(incident_path, {
        "incident_id": incident_id,
        "summary": summary.strip(),
        "suggestion": suggestion.strip(),
        "case_file": case_path.name,
        "case": case,
    })
    return incident_path


def propose_regression(incident_path: Path, candidate_dir: Path) -> Path:
    """Stage a fixture from the saved evidence for human review."""
    incident = json.loads(incident_path.read_text(encoding="utf-8"))
    if not isinstance(incident, dict):
        raise ValueError(f"{incident_path} must contain an incident object")
    incident_id = incident.get("incident_id")
    if not isinstance(incident_id, str) or not _INCIDENT_ID.fullmatch(incident_id):
        raise ValueError(f"{incident_path} must contain a valid incident ID")

    case = validate_case(incident.get("case"), str(incident_path))
    candidate_id = f"{case['id']}-regression-{incident_id}"
    candidate = {**case, "id": candidate_id}
    candidate_path = candidate_dir / f"regression-{incident_id}.json"
    try:
        _write_new_json(candidate_path, candidate)
    except FileExistsError:
        # A retry must preserve changes made during review.
        if not candidate_path.is_file():
            raise
    return candidate_path
