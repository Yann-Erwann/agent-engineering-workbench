"""Retrieve approved Code Mode evidence for cases flagged by a first review."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from autocorrect import _VERDICTS, _choice, _index, _items, _object, _revision, _text
from code_read import _RESOURCE_ID, _load_index, _read_resource, _slice_lines

_DEFAULT_MAX_BYTES = 65536
_PROVENANCE = ("source", "label", "operation", "path", "revision", "base", "head")


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_cases(packet: object, first: object) -> tuple[dict, list[str]]:
    source_cases = _index(packet, "packet")
    if isinstance(first, dict):
        first = first.get("results")
    verdicts = _index(first, "results")
    if source_cases.keys() != verdicts.keys():
        raise ValueError("Le premier passage doit fournir un verdict pour chaque cas du paquet.")

    cases = {}
    triggered = []
    for identifier, source in source_cases.items():
        result = verdicts[identifier]
        verdict = _choice(result.get("verdict"), _VERDICTS, "verdict")
        _text(result.get("detail"), "detail")
        needs_evidence = result.get("needs_evidence", False)
        if type(needs_evidence) is not bool:
            raise ValueError(f"{identifier}: needs_evidence doit être booléen")
        _text(source.get("context"), "context")
        cases[identifier] = {
            "id": identifier,
            **_revision(source),
            "criterion": _text(source.get("criterion"), "criterion"),
            "context": source["context"],
        }
        if verdict in ("bug", "unknown") or needs_evidence:
            triggered.append(identifier)
    return cases, triggered


def _read_routes(value: object, cases: dict) -> dict:
    routes = {}
    seen = set()
    for position, raw in enumerate(_items(value, "routes"), start=1):
        label = f"route {position}"
        route = _object(raw, label)
        if not {"case_id", "id"} <= route.keys() <= {"case_id", "id", "start", "end"}:
            raise ValueError(f"{label}: champs invalides")
        case_id = _text(route["case_id"], "case_id")
        identifier = _text(route["id"], "id")
        if case_id not in cases or not _RESOURCE_ID.fullmatch(identifier):
            raise ValueError(f"{label}: cas ou identifiant de ressource invalide")
        for field in ("start", "end"):
            if field in route and (type(route[field]) is not int or route[field] < 1):
                raise ValueError(f"{label}: {field} doit être un numéro de ligne positif")
        start, end = route.get("start"), route.get("end")
        if start is not None and end is not None and start > end:
            raise ValueError(f"{label}: plage de lignes inversée")
        key = (case_id, identifier, start, end)
        if key in seen:
            raise ValueError(f"{label}: route en double")
        seen.add(key)
        routes.setdefault(case_id, []).append((identifier, start, end))
    return routes


def plan_evidence(packet: object, first: object, route_index: object) -> dict:
    """List the approved resource requests before any source is read."""
    cases, triggered = _read_cases(packet, first)
    routes = _read_routes(route_index, cases)
    requests = []
    pending = []
    for case_id in triggered:
        selected_routes = routes.get(case_id, [])
        if not selected_routes:
            pending.append({"id": case_id, "reason": "no_route"})
        for identifier, start, end in selected_routes:
            request = {"case_id": case_id, "id": identifier}
            if start is not None:
                request["start"] = start
            if end is not None:
                request["end"] = end
            requests.append(request)
    return {"schema_version": 1, "requests": requests, "pending": pending}


def _retrieve(
    store: Path, entry: dict, start: int | None, end: int | None, remaining: int,
) -> tuple[dict | None, str | None]:
    if remaining == 0 or (start is None and end is None and entry["bytes"] > remaining):
        return None, "budget_exceeded"
    try:
        data = _read_resource(store, entry)
        if "sha256" in entry and sha256(data).hexdigest() != entry["sha256"]:
            return None, "integrity_error"
        selected, bounds = _slice_lines(data, start, end)
    except (OSError, RuntimeError, ValueError):
        return None, "resource_unavailable"
    if len(selected) > remaining:
        return None, "budget_exceeded"
    if not selected.strip():
        return None, "empty_resource"

    metadata = {key: entry[key] for key in _PROVENANCE if isinstance(entry.get(key), str)}
    return {
        "id": entry["id"], **metadata, **bounds, "bytes": len(selected),
        "sha256": sha256(selected).hexdigest(), "text": selected.decode("utf-8"),
    }, None


def resolve_evidence(
    packet: object, first: object, route_index: object,
    store: Path, max_bytes: int = _DEFAULT_MAX_BYTES,
) -> tuple[dict, list[dict]]:
    """Produce a blinded second-review packet and successful-read events."""
    if type(max_bytes) is not int or max_bytes < 0:
        raise ValueError("Le budget max-bytes doit être un entier positif ou nul.")
    cases, triggered = _read_cases(packet, first)
    routes = _read_routes(route_index, cases)
    store = store.resolve()
    resources = {}
    if store.exists() and any(routes.get(case_id) for case_id in triggered):
        _, resources = _load_index(store)
    included = []
    pending = []
    trace = []
    total = 0

    for case_id in triggered:
        evidence = []
        reasons = []
        selected_routes = routes.get(case_id, [])
        if not selected_routes:
            reasons.append("no_route")
        for identifier, start, end in selected_routes:
            entry = resources.get(identifier)
            if entry is None:
                reasons.append("resource_unavailable")
                continue
            item, reason = _retrieve(store, entry, start, end, max_bytes - total)
            if reason is not None:
                reasons.append(reason)
                continue
            evidence.append(item)
            total += item["bytes"]
            trace.append({
                "kind": "evidence", "case_id": case_id,
                **{key: value for key, value in item.items() if key != "text"},
            })
        if evidence:
            included.append({**cases[case_id], "evidence": evidence})
        if reasons:
            pending.append({"id": case_id, "reason": ", ".join(dict.fromkeys(reasons))})

    report = {
        "schema_version": 1,
        "cases": included,
        "summary": {
            "triggered_cases": len(triggered), "retrieved_cases": len(included),
            "reads": len(trace), "bytes": total, "unresolved_cases": len(pending),
        },
        "pending": pending,
    }
    return report, trace


def _publish(report: dict, trace: list[dict], output: Path, log: Path) -> None:
    # Stage both files before publishing. The packet appears last as a completion marker.
    contents = {
        log: "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in trace),
        output: json.dumps(report, ensure_ascii=False, indent=2) + "\n",
    }
    staged = {}
    try:
        for path, body in contents.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", prefix=".code-evidence-",
                dir=path.parent, delete=False,
            ) as file:
                staged[path] = Path(file.name)
                file.write(body)
        os.link(staged[log], log)
        try:
            os.link(staged[output], output)
        except BaseException:
            if log.samefile(staged[log]):
                log.unlink()
            raise
    finally:
        for path in staged.values():
            path.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description="Compléter automatiquement les preuves d’une Shadow Review")
    for name in ("packet", "first", "routes"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    for name in ("store", "output", "trace"):
        parser.add_argument(f"--{name}", type=Path)
    parser.add_argument("--plan", action="store_true", help="Lister les ressources à capturer sans lire leur contenu")
    parser.add_argument("--max-bytes", type=int, default=_DEFAULT_MAX_BYTES)
    args = parser.parse_args()
    destinations = (args.store, args.output, args.trace)
    if args.plan and any(path is not None for path in destinations):
        parser.error("--plan est incompatible avec --store, --output et --trace.")
    if not args.plan and any(path is None for path in destinations):
        parser.error("--store, --output et --trace sont requis pour la récupération.")
    try:
        packet, first, routes = map(_read_json, (args.packet, args.first, args.routes))
        if args.plan:
            print(json.dumps(plan_evidence(packet, first, routes), ensure_ascii=False, indent=2))
            return 0
        output, trace = args.output.resolve(), args.trace.resolve()
        store = args.store.resolve()
        if output == trace or any(
            original.is_symlink() or destination.exists() or destination.is_relative_to(store)
            for original, destination in ((args.output, output), (args.trace, trace))
        ):
            raise ValueError("Choisir deux nouveaux fichiers distincts hors du dossier de capture.")
        report, log = resolve_evidence(packet, first, routes, store, args.max_bytes)
        _publish(report, log, output, trace)
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
