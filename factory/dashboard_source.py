"""Read a pinned GitHub review packet and resolve requested Code Mode evidence."""

import base64
from hashlib import sha256
import re
from urllib.parse import quote

from .github_source import _gh_api


_REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")
_SHA = re.compile(r"[0-9a-f]{40}", re.IGNORECASE | re.ASCII)
_UNSUPPORTED_PATH_CHARACTERS = re.compile(r"[\x00-\x1f\x7f\\\ud800-\udfff]")
_MAX_FILES = 300
_MAX_DIFF_BYTES = 256 * 1024
_MAX_BODY_CHARS = 4_000
_MAX_EVIDENCE_FILES = 3
_MAX_EVIDENCE_BYTES = 16 * 1024


def _read(endpoint: str, *options: str) -> dict:
    payload, _ = _gh_api(["--method", "GET", *options, endpoint])
    return payload


def _git_sha(value: object) -> str:
    if not isinstance(value, str) or _SHA.fullmatch(value) is None:
        raise ValueError("La révision ou la preuve GitHub doit avoir un SHA complet.")
    return value.lower()


def _repository(value: object) -> str:
    if not isinstance(value, str) or not _REPOSITORY.fullmatch(value) or value.split("/")[1] in {".", ".."}:
        raise ValueError("Le dépôt doit suivre le format GitHub propriétaire/dépôt.")
    return value


def _relative_path(value: object) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= 1024
        and all(part not in {"", ".", ".."} for part in value.split("/"))
        and _UNSUPPORTED_PATH_CHARACTERS.search(value) is None
    )


def _changes(files: list, warnings: list[str]) -> list[dict]:
    changes = []
    size = 0
    for file in files:
        if not isinstance(file, dict) or not _relative_path(file.get("filename")):
            raise ValueError("Le diff GitHub contient un chemin de fichier invalide.")
        filename = file["filename"]
        status = file.get("status")
        patch = file.get("patch", "")
        if not isinstance(status, str) or not isinstance(patch, str):
            raise ValueError("GitHub a renvoyé un fichier modifié sans statut ou patch valide.")
        change = {"filename": filename, "status": status, "patch": patch}
        previous = file.get("previous_filename")
        if previous is not None:
            if not _relative_path(previous):
                raise ValueError("Le diff GitHub contient un ancien chemin de fichier invalide.")
            change["previous_filename"] = previous
        added = file.get("additions")
        removed = file.get("deletions")
        if not patch:
            warnings.append(f"Patch textuel indisponible pour {filename}.")
        elif type(added) is int and type(removed) is int and (
            sum(line.startswith("+") for line in patch.split("\n")) != added
            or sum(line.startswith("-") for line in patch.split("\n")) != removed
        ):
            warnings.append(f"Patch textuel incomplet pour {filename}.")
        size += len(patch.encode("utf-8")) + len(filename.encode("utf-8"))
        if size > _MAX_DIFF_BYTES:
            raise ValueError("Le diff GitHub dépasse le budget de 256 Kio d’une revue automatique.")
        changes.append(change)
    return changes


def fetch_review_case(pin: dict, case_id: str) -> dict:
    """Fetch GitHub metadata and compare immutable base and head commits."""
    repository = _repository(pin.get("repository"))
    number = pin.get("pull_request")
    head = _git_sha(pin.get("sha"))
    if type(number) is not int or not 1 <= number <= 2_147_483_647:
        raise ValueError("Le numéro de pull request est invalide.")
    prefix = f"repos/{repository}"
    pull = _read(f"{prefix}/pulls/{number}")
    try:
        base = _git_sha(pull["base"]["sha"])
        current = _git_sha(pull["head"]["sha"])
    except (KeyError, TypeError) as error:
        raise ValueError("GitHub n’a pas fourni les révisions de la pull request.") from error
    if current != head:
        raise ValueError("Le SHA demandé ne correspond plus à la tête de la pull request.")
    count = pull.get("changed_files")
    if type(count) is not int or count < 0:
        raise ValueError("GitHub n’a pas fourni le nombre de fichiers modifiés.")
    if count > _MAX_FILES:
        raise ValueError("La pull request dépasse la limite GitHub de 300 fichiers par comparaison.")

    comparison = _read(f"{prefix}/compare/{base}...{head}?per_page=1&page=1")
    files = comparison.get("files")
    if not isinstance(files, list) or len(files) != count:
        raise ValueError("Le diff GitHub épinglé est incomplet ou la base de la pull request a changé.")
    try:
        if _git_sha(comparison["base_commit"]["sha"]) != base:
            raise ValueError("La base du diff GitHub diffère de la base demandée.")
        merge_base = _git_sha(comparison["merge_base_commit"]["sha"])
    except (KeyError, TypeError) as error:
        raise ValueError("GitHub n’a pas identifié la base du diff épinglé.") from error

    title = pull.get("title")
    body = pull.get("body")
    if not isinstance(title, str) or (body is not None and not isinstance(body, str)):
        raise ValueError("GitHub n’a pas fourni un titre et une description de pull request valides.")
    body = body or ""
    warnings = []
    if len(body) > _MAX_BODY_CHARS:
        warnings.append("La description de la pull request a été limitée à 4 000 caractères.")
    changes = _changes(files, warnings)
    return {
        "id": case_id,
        "repository": repository,
        "pull_request": number,
        "sha": head,
        "base_sha": base,
        "merge_base_sha": merge_base,
        "title": title,
        "body": body[:_MAX_BODY_CHARS],
        "diff": changes,
        "warnings": warnings,
    }


def _text_content(file: dict) -> bytes | None:
    size = file.get("size")
    if file.get("type") != "file" or type(size) is not int or not 0 < size <= _MAX_EVIDENCE_BYTES:
        return None
    encoded = file.get("content")
    if file.get("encoding") != "base64" or not isinstance(encoded, str):
        return None
    try:
        content = base64.b64decode(encoded.replace("\n", ""), validate=True)
    except ValueError as error:
        raise ValueError("GitHub a renvoyé une preuve mal encodée.") from error
    if len(content) != size:
        raise ValueError("La taille de la preuve GitHub diffère de la taille annoncée.")
    return content


def fetch_review_evidence(case: dict, paths: list[str]) -> list[dict]:
    """Read at most three UTF-8 files from the exact head revision being reviewed."""
    repository = _repository(case.get("repository"))
    head = _git_sha(case.get("sha"))
    requested = list(dict.fromkeys(path for path in paths if _relative_path(path)))[:_MAX_EVIDENCE_FILES]
    evidence = []
    for path in requested:
        encoded_path = quote(path, safe="/")
        try:
            file = _read(
                f"repos/{repository}/contents/{encoded_path}?ref={head}",
                "--header", "Accept: application/vnd.github.object+json",
            )
        except ValueError as error:
            if str(error).endswith("(HTTP 404)"):
                continue
            raise
        if file.get("path") != path:
            continue
        content = _text_content(file)
        if content is None or b"\x00" in content:
            continue
        try:
            value = content.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if not value.strip():
            continue
        evidence.append({
            "path": path,
            "label": path,
            "source": f"https://github.com/{repository}/blob/{head}/{encoded_path}",
            "revision": head,
            "sha": _git_sha(file.get("sha")),
            "sha256": sha256(content).hexdigest(),
            "bytes": len(content),
            "text": value,
        })
    return evidence
