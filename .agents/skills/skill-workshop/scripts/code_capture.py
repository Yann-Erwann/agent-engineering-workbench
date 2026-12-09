"""Capture named, read-only Git results for a Code Mode review."""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path, PurePosixPath, PureWindowsPath
from tempfile import TemporaryDirectory
from typing import BinaryIO

_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")
_SHA = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
_REVISIONS = {"show": ("revision",), "diff": ("base", "head")}


def _git(
    repo: Path, arguments: list[str], output: BinaryIO | int = subprocess.PIPE
) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            ["git", "--no-pager", "--literal-pathspecs", "-C", str(repo), *arguments],
            stdout=output,
            stderr=subprocess.PIPE,
            check=False,
            timeout=60,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"Git a dépassé 60 secondes pour {arguments[0]}") from error


def _require_success(result: subprocess.CompletedProcess[bytes], description: str) -> None:
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"{description}: {detail or 'Git a renvoyé une erreur'}")


def _validate_path(path: object, source: str) -> None:
    if not isinstance(path, str) or not path or "\x00" in path or "\\" in path:
        raise ValueError(f"{source}: attendu un chemin Git relatif")
    parsed = PurePosixPath(path)
    if (
        parsed.anchor or not parsed.parts or ".." in parsed.parts
        or parsed.as_posix() != path or PureWindowsPath(path).drive
    ):
        raise ValueError(f"{source}: attendu un chemin Git relatif normalisé")


def _load_requests(path: Path) -> list[dict]:
    try:
        requests = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: JSON invalide à la ligne {error.lineno}") from error
    if not isinstance(requests, list) or not requests:
        raise ValueError(f"{path}: attendu un tableau non vide de requêtes")

    identifiers = set()
    for position, request in enumerate(requests, start=1):
        source = f"{path}, requête {position}"
        if not isinstance(request, dict):
            raise ValueError(f"{source}: attendu un objet")
        identifier = request.get("id")
        if not isinstance(identifier, str) or not _ID.fullmatch(identifier):
            raise ValueError(f"{source}: id doit suivre la forme [a-z][a-z0-9_-]{{0,63}}")
        if identifier in identifiers:
            raise ValueError(f"{source}: id déjà utilisé ({identifier})")
        identifiers.add(identifier)

        label = request.get("label")
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"{source}: label doit être un texte non vide")
        operation = request.get("operation")
        if not isinstance(operation, str) or operation not in _REVISIONS:
            raise ValueError(f"{source}: operation doit valoir show ou diff")
        if request.keys() != {"id", "label", "operation", "path", *_REVISIONS[operation]}:
            raise ValueError(f"{source}: champs invalides pour {operation}")
        _validate_path(request.get("path"), source)
        for field in _REVISIONS[operation]:
            revision = request[field]
            if not isinstance(revision, str) or not _SHA.fullmatch(revision):
                raise ValueError(f"{source}: {field} doit être un SHA de commit complet")
    return requests


def _check_snapshots(repo: Path, requests: list[dict]) -> None:
    revisions = dict.fromkeys(
        request[field] for request in requests for field in _REVISIONS[request["operation"]]
    )
    for revision in revisions:
        result = _git(repo, ["cat-file", "-t", revision])
        _require_success(result, f"Commit introuvable {revision}")
        if result.stdout.strip() != b"commit":
            raise ValueError(f"{revision}: attendu un objet Git de type commit")

    for request in requests:
        path = request["path"]
        object_types = [
            _git(repo, ["cat-file", "-t", f"{request[field]}:{path}"]).stdout.strip()
            for field in _REVISIONS[request["operation"]]
        ]
        if b"blob" not in object_types or any(kind not in (b"", b"blob") for kind in object_types):
            raise ValueError(f"{request['id']}: {path} doit désigner un fichier Git")


def _capture_result(repo: Path, request: dict, destination: Path) -> tuple[int, int]:
    path = request["path"]
    if request["operation"] == "show":
        arguments = ["cat-file", "blob", f"{request['revision']}:{path}"]
    else:
        arguments = [
            "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames",
            request["base"], request["head"], "--", path,
        ]

    with destination.open("wb") as stream:
        result = _git(repo, arguments, stream)
    _require_success(result, f"Requête {request['id']} ({path})")

    try:
        with destination.open(encoding="utf-8", newline="") as stream:
            line_count = 0
            for line in stream:
                if "\x00" in line:
                    raise ValueError(f"{request['id']}: le résultat contient un octet nul")
                line_count += 1
    except UnicodeDecodeError as error:
        raise ValueError(f"{request['id']}: attendu un résultat texte UTF-8") from error
    return destination.stat().st_size, line_count


def _publish(staged: Path, output: Path) -> None:
    # Reserve the name without replacing an existing directory or symlink.
    output.mkdir()
    try:
        if os.name == "nt":
            # Windows cannot replace even an empty directory. Publish the index last.
            results = output / "results"
            (staged / "results").rename(results)
            try:
                (staged / "index.json").rename(output / "index.json")
            except BaseException:
                results.rename(staged / "results")
                raise
        else:
            staged.rename(output)
    except BaseException:
        output.rmdir()
        raise


def capture(repo: Path, requests_path: Path, output: Path) -> Path:
    """Write all Git responses and their index to a new directory."""
    repo = repo.resolve()
    parent = output.parent.resolve()
    output = parent / output.name
    if output.exists() or output.is_symlink():
        raise ValueError(f"{output}: le dossier de résultats existe déjà")
    requests = _load_requests(requests_path)
    _check_snapshots(repo, requests)

    parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".code-capture-", dir=parent) as temporary:
        staged = Path(temporary) / "store"
        (staged / "results").mkdir(parents=True)
        resources = []
        for request in requests:
            file = f"results/{request['id']}.txt"
            size, line_count = _capture_result(repo, request, staged / file)
            resources.append({**request, "file": file, "bytes": size, "lines": line_count})
        (staged / "index.json").write_text(
            json.dumps({"schema_version": 1, "resources": resources}, ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )
        _publish(staged, output)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Capturer des résultats Git dans des fichiers")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--requests", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(capture(args.repo, args.requests, args.output))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
