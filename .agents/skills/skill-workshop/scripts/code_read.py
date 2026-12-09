"""Read captured tool results and measure the bytes returned to the caller."""

import argparse
import json
import os
import re
import sys
from pathlib import Path

_RESOURCE_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")


def _read_file(path: Path) -> bytes:
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"{path}: attendu un fichier ordinaire sans lien symbolique")
    return path.read_bytes()


def _load_index(store: Path) -> tuple[bytes, dict[str, dict]]:
    raw = _read_file(store / "index.json")
    index = json.loads(raw.decode("utf-8"))
    if (
        not isinstance(index, dict)
        or type(index.get("schema_version")) is not int
        or index["schema_version"] != 1
        or not isinstance(index.get("resources"), list)
    ):
        raise ValueError("Format d’index inconnu")

    resources = {}
    for entry in index["resources"]:
        if not isinstance(entry, dict):
            raise ValueError("Chaque ressource de l’index doit être un objet")
        identifier = entry.get("id")
        if not isinstance(identifier, str) or not _RESOURCE_ID.fullmatch(identifier):
            raise ValueError(f"Identifiant de ressource invalide : {identifier!r}")
        if identifier in resources or entry.get("file") != f"results/{identifier}.txt":
            raise ValueError(f"Chemin de ressource invalide ou identifiant en double : {identifier}")
        if any(type(entry.get(key)) is not int or entry[key] < 0 for key in ("bytes", "lines")):
            raise ValueError(f"Taille ou nombre de lignes invalide : {identifier}")
        resources[identifier] = entry
    return raw, resources


def _read_resource(store: Path, entry: dict) -> bytes:
    data = _read_file(store / entry["file"])
    data.decode("utf-8")
    if len(data) != entry["bytes"] or len(data.splitlines()) != entry["lines"]:
        raise ValueError(f"{entry['id']}: résultat différent des dimensions de l’index")
    return data


def _read_all(store: Path, resources: dict[str, dict]) -> bytes:
    output = bytearray()
    for identifier, entry in resources.items():
        output.extend(f"--- {identifier} ---\n".encode("ascii"))
        data = _read_resource(store, entry)
        output.extend(data)
        if data and not data.endswith(b"\n"):
            output.extend(b"\n")
    return bytes(output)


def _slice_lines(data: bytes, start: int | None, end: int | None) -> tuple[bytes, dict]:
    if start is None and end is None:
        return data, {}
    lines = data.splitlines(keepends=True)
    start = 1 if start is None else start
    end = len(lines) if end is None else end
    if not 1 <= start <= end <= len(lines):
        raise ValueError(f"Plage de lignes invalide : {start} à {end}, fichier de {len(lines)} lignes")
    return b"".join(lines[start - 1:end]), {"start": start, "end": end}


def _return_payload(store: Path, trace: Path, data: bytes, record: dict) -> None:
    destination = trace.resolve()
    if destination.is_relative_to(store) or trace.is_symlink():
        raise ValueError("La trace doit être un fichier ordinaire hors du dossier de capture")
    if destination.exists() and not destination.is_file():
        raise ValueError(f"{trace}: attendu un fichier ordinaire")
    destination.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps({**record, "bytes": len(data)}, separators=(",", ":")) + "\n"
    with destination.open("ab", buffering=0) as log:
        if os.fstat(log.fileno()).st_nlink != 1:
            raise ValueError(f"{trace}: la trace ne doit pas partager un lien physique")
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
        log.write(line.encode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Lire les résultats capturés et mesurer la sortie")
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--trace", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("index", help="Afficher l’index des résultats")
    commands.add_parser("all", help="Afficher tous les résultats dans l’ordre de l’index")
    read = commands.add_parser("read", help="Afficher une ressource ou une plage de lignes")
    read.add_argument("id")
    read.add_argument("--start", type=int)
    read.add_argument("--end", type=int)
    args = parser.parse_args()

    try:
        store = args.store.resolve(strict=True)
        if not store.is_dir():
            raise ValueError(f"{args.store}: attendu un dossier de capture")
        index, resources = _load_index(store)
        record = {"kind": args.command}
        if args.command == "index":
            payload = index
        elif args.command == "all":
            payload = _read_all(store, resources)
        else:
            if args.id not in resources:
                raise ValueError(f"Ressource inconnue : {args.id!r}")
            data = _read_resource(store, resources[args.id])
            payload, selected = _slice_lines(data, args.start, args.end)
            record.update(id=args.id, **selected)
        _return_payload(store, args.trace, payload, record)
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
