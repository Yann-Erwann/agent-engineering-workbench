"""Gate a proposed review-skill correction using independent, paired Codex replays."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from difflib import unified_diff
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys


_MODES = ("before", "after")
_VERDICTS = {"bug", "clear", "unknown"}
_SPLITS = {"incident", "control", "holdout"}
_OUTCOMES = ("false_alerts", "detected", "missed", "indeterminate")


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _digest(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def _load(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _items(value: object, label: str) -> list:
    if not isinstance(value, list):
        raise ValueError(f"{label}: tableau JSON attendu")
    return value


def _object(value: object, label: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{label}: objet JSON attendu")
    return value


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError(f"{label}: texte non vide attendu")
    return value.strip()


def _fields(value: dict, keys: tuple[str, ...]) -> dict:
    return {key: _text(value.get(key), key) for key in keys}


def _choice(value: object, options: set[str], label: str) -> str:
    text = _text(value, label)
    if text not in options:
        raise ValueError(f"{label}: valeur inconnue ({text})")
    return text


def _evidence(value: object) -> dict:
    return _fields(_object(value, "evidence"), ("source", "detail", "verifier"))


def _revision(value: dict) -> dict:
    result = _fields(value, ("repository", "sha"))
    number = value.get("pull_request")
    if (
        not re.fullmatch(r"[\w.-]+/[\w.-]+", result["repository"], flags=re.ASCII)
        or not re.fullmatch(r"[0-9a-f]{40}", result["sha"])
        or type(number) is not int
        or number < 1
    ):
        raise ValueError("Révision invalide. Attendu dépôt owner/name, numéro de PR et SHA Git complet.")
    return {**result, "pull_request": number}


def _index(values: object, label: str) -> dict:
    items = {}
    for value in _items(values, label):
        item = _object(value, label)
        identifier = _text(item.get("id"), "id")
        if identifier in items:
            raise ValueError(f"{label}: cas en double ({identifier})")
        items[identifier] = item
    return items


def _cases(packet: object, reference: object) -> list[dict]:
    packets = _index(packet, "packet")
    labels = _index(reference, "reference")
    if not packets or packets.keys() != labels.keys():
        raise ValueError("Le paquet et la référence doivent avoir les mêmes identifiants de cas.")
    scopes = {}
    cases = []
    for identifier, item in packets.items():
        revision = _revision(item)
        split = _choice(item.get("split"), _SPLITS, "split")
        kind = _choice(item.get("kind", "github"), {"github", "fixture"}, "kind")
        pr = (revision["repository"].casefold(), revision["pull_request"])
        if scopes.setdefault(pr, (split, revision["sha"], kind)) != (split, revision["sha"], kind):
            raise ValueError(f"{identifier}: une PR doit garder un seul SHA, type et groupe.")
        expected = labels[identifier]
        _text(item.get("context"), "context")
        cases.append({
            "id": identifier,
            **revision,
            "criterion": _text(item.get("criterion"), "criterion"),
            "context": item["context"],
            "split": split,
            "kind": kind,
            "expectation": _choice(expected.get("expectation"), _VERDICTS, "expectation"),
            "evidence": _evidence(expected.get("evidence")),
        })
    return cases


def _review_packet(cases: list[dict]) -> list[dict]:
    hidden = {"split", "kind", "expectation", "evidence"}
    return [{key: value for key, value in case.items() if key not in hidden} for case in cases]


@contextmanager
def _workspace(directory: Path, *, write: bool = False):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "autocorrect.sqlite3"
    if path.is_symlink():
        raise ValueError("La base d’autocorrection doit appartenir à l’espace de travail.")
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS versions (id TEXT PRIMARY KEY, guidance TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS active (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    version TEXT NOT NULL, campaign TEXT
                );
                CREATE TABLE IF NOT EXISTS campaigns (
                    id TEXT PRIMARY KEY, stable TEXT NOT NULL, stable_campaign TEXT,
                    candidate TEXT NOT NULL, cases TEXT NOT NULL, repeats INTEGER NOT NULL,
                    report TEXT NOT NULL, runs_digest TEXT
                );
            """)
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
    finally:
        db.close()


def _active(db: sqlite3.Connection) -> sqlite3.Row:
    row = db.execute("SELECT version, campaign FROM active WHERE singleton = 1").fetchone()
    if row is None:
        raise ValueError("Aucune version active. Initialiser avec prepare --stable.")
    return row


def _campaign(db: sqlite3.Connection, identifier: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM campaigns WHERE id = ?", (identifier,)).fetchone()
    if row is None:
        raise ValueError(f"Campagne inconnue ({identifier})")
    return row


def _event(report: dict, event_type: str, detail: str) -> None:
    report["events"].append({
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "type": event_type,
        "detail": detail,
    })


def _summary(cases: list[dict]) -> dict:
    real = [case for case in cases if case["kind"] == "github"]
    summary = {
        "pull_requests": len({(case["repository"].casefold(), case["pull_request"]) for case in real}),
        "repositories": len({case["repository"].casefold() for case in real}),
        "known_bugs": sum(case["expectation"] == "bug" for case in cases),
    }
    for mode in _MODES:
        scores = dict.fromkeys(_OUTCOMES, 0)
        for case in cases:
            for result in case[mode]:
                observed = result["verdict"]
                expected = case["expectation"]
                scores["false_alerts"] += expected == "clear" and observed == "bug"
                scores["detected"] += expected == "bug" and observed == "bug"
                scores["missed"] += expected == "bug" and observed != "bug"
                scores["indeterminate"] += expected == "unknown" or observed == "unknown"
        summary[mode] = scores
    return summary


def prepare(directory: Path, identifier: str, stable: Path | None, candidate: Path,
            packet: Path, reference: Path, repeats: int) -> dict:
    if repeats < 1:
        raise ValueError("Le nombre de replays doit être positif.")
    identifier = _text(identifier, "campaign")
    cases = _cases(_load(packet), _load(reference))
    guidance = candidate.read_text(encoding="utf-8")
    _text(guidance, "candidate")
    proposed = _digest(guidance)
    with _workspace(directory, write=True) as db:
        version = None
        if stable is not None:
            text = stable.read_text(encoding="utf-8")
            _text(text, "stable")
            version = _digest(text)
        existing = db.execute("SELECT * FROM campaigns WHERE id = ?", (identifier,)).fetchone()
        if existing is not None:
            if (
                (existing["candidate"], existing["cases"], existing["repeats"]) != (proposed, _json(cases), repeats)
                or (version is not None and version != existing["stable"])
            ):
                raise ValueError("Cette campagne existe avec des entrées différentes.")
            return _report(db, existing)
        if stable is not None:
            db.execute("INSERT OR IGNORE INTO versions VALUES (?, ?)", (version, text))
            db.execute("INSERT OR IGNORE INTO active VALUES (1, ?, NULL)", (version,))
        active = _active(db)
        if stable is not None and version != active["version"]:
            raise ValueError("La référence fournie diffère de la version déjà active.")
        if proposed == active["version"]:
            raise ValueError("Le candidat doit différer de la version active.")
        db.execute("INSERT OR IGNORE INTO versions VALUES (?, ?)", (proposed, guidance))
        public = [{key: value for key, value in case.items() if key != "context"} for case in cases]
        for case in public:
            case.update(before=[], after=[])
        report = {
            "schema_version": 1, "campaign_id": identifier, "status": "prepared",
            "candidate": proposed, "stable_version": active["version"], "active_version": active["version"],
            "repeats": repeats, "summary": _summary(public), "cases": public, "rules": [], "events": [],
        }
        _event(report, "prepared", "Correction proposée, cas et preuves figés pour les replays.")
        db.execute(
            "INSERT INTO campaigns VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
            (identifier, active["version"], active["campaign"], proposed, _json(cases), repeats, _json(report)),
        )
        return _report(db, _campaign(db, identifier))


def _guidance(db: sqlite3.Connection, identifier: str) -> str:
    return db.execute("SELECT guidance FROM versions WHERE id = ?", (identifier,)).fetchone()[0]


def review_input(directory: Path, identifier: str, mode: str) -> dict:
    with _workspace(directory) as db:
        campaign = _campaign(db, identifier)
        cases = _review_packet(json.loads(campaign["cases"]))
        version = campaign["stable"] if mode == "before" else campaign["candidate"]
        return {
            "packet_sha256": _digest(_json(cases)),
            "skill_sha256": version,
            "guidance": _guidance(db, version),
            "cases": cases,
        }


def _replays(campaign: sqlite3.Row, cases: list[dict], runs: object) -> dict:
    fingerprints = {"before": campaign["stable"], "after": campaign["candidate"]}
    packet_digest = _digest(_json(_review_packet(cases)))
    verifiers = {case["evidence"]["verifier"].casefold() for case in cases}
    checks = {case["id"] for case in cases}
    reviewers = set()
    slots = {}
    for value in _items(runs, "runs"):
        run = _object(value, "run")
        mode = _choice(run.get("mode"), set(_MODES), "mode")
        index = run.get("replay")
        if type(index) is not int or not 1 <= index <= campaign["repeats"] or (mode, index) in slots:
            raise ValueError("Chaque mode doit avoir un résultat par numéro de replay.")
        reviewer = _text(run.get("reviewer"), "reviewer")
        if reviewer.casefold() in reviewers | verifiers:
            raise ValueError("Chaque replay exige un sous-agent distinct des autres replays et des vérificateurs.")
        reviewers.add(reviewer.casefold())
        if run.get("packet_sha256") != packet_digest or run.get("skill_sha256") != fingerprints[mode]:
            raise ValueError("Les empreintes du paquet ou du skill ne correspondent pas à la campagne.")
        results = _index(run.get("results"), "results")
        if results.keys() != checks:
            raise ValueError("Chaque replay doit statuer sur tous les cas de la campagne.")
        slots[mode, index] = {
            identifier: {
                "replay": index, "reviewer": reviewer,
                "verdict": _choice(result.get("verdict"), _VERDICTS, "verdict"),
                "detail": _text(result.get("detail"), "detail"),
            }
            for identifier, result in results.items()
        }
    if len(slots) != len(_MODES) * campaign["repeats"]:
        raise ValueError("La campagne attend tous les replays avant et après correction.")
    return slots


def _decide(cases: list[dict], summary: dict) -> list[dict]:
    incidents = [case for case in cases if case["split"] == "incident" and case["expectation"] == "clear"]
    controls = [case for case in cases if case["split"] == "control" and case["expectation"] == "bug"]
    holdout = [case for case in cases if case["split"] == "holdout" and case["kind"] == "github"]
    holdout_repos = {case["repository"].casefold() for case in holdout}
    reproduced = bool(incidents) and all(any(run["verdict"] == "bug" for run in case["before"]) for case in incidents)
    checks = (
        ("incident_reproduced", reproduced, "Chaque fausse alerte ciblée réapparaît avant correction."),
        ("positive_control", bool(controls), "Au moins un témoin positif distinct est présent."),
        ("real_holdout", len(holdout_repos) >= 2 and {"clear", "bug"} <= {case["expectation"] for case in holdout},
         f"Validation distincte dans {len(holdout_repos)} dépôt(s) réel(s), avec cas positif et négatif."),
        ("no_false_alert", summary["after"]["false_alerts"] == 0,
         f"Fausses alertes confirmées après correction : {summary['after']['false_alerts']}."),
        ("no_known_miss", summary["after"]["missed"] == 0,
         f"Défauts connus manqués après correction : {summary['after']['missed']}."),
        ("conclusive", summary["after"]["indeterminate"] == 0,
         f"Verdicts indéterminés après correction : {summary['after']['indeterminate']}."),
    )
    return [{"id": name, "passed": passed, "detail": detail} for name, passed, detail in checks]


def _report(db: sqlite3.Connection, campaign: sqlite3.Row) -> dict:
    report = json.loads(campaign["report"])
    report["active_version"] = _active(db)["version"]
    if "correction_diff" not in report:
        report["correction_diff"] = "\n".join(unified_diff(
            _guidance(db, campaign["stable"]).splitlines(),
            _guidance(db, campaign["candidate"]).splitlines(),
            fromfile="stable", tofile="candidate", n=1, lineterm="",
        ))
    return report


def evaluate(directory: Path, identifier: str, runs_path: Path) -> dict:
    runs = _load(runs_path)
    digest = _digest(_json(runs))
    with _workspace(directory, write=True) as db:
        campaign = _campaign(db, identifier)
        report = _report(db, campaign)
        if campaign["runs_digest"] is not None:
            if campaign["runs_digest"] != digest:
                raise ValueError("Cette campagne a déjà statué sur d’autres replays.")
            return report
        slots = _replays(campaign, json.loads(campaign["cases"]), runs)
        for case in report["cases"]:
            for mode in _MODES:
                case[mode] = [slots[mode, replay][case["id"]] for replay in range(1, campaign["repeats"] + 1)]
        report["summary"] = _summary(report["cases"])
        report["rules"] = _decide(report["cases"], report["summary"])
        _event(report, "replayed", f"{len(slots)} replays appariés par cas, avec preuves de référence indépendantes.")
        failed = {rule["id"] for rule in report["rules"] if not rule["passed"]}
        active = _active(db)
        if active["version"] != campaign["stable"] or active["campaign"] != campaign["stable_campaign"]:
            failed.add("stable_unchanged")
            report["rules"].append({
                "id": "stable_unchanged", "passed": False,
                "detail": "La version active a évolué pendant la campagne.",
            })
        if failed & {"no_false_alert", "no_known_miss"}:
            report["status"] = "rejected"
        elif failed:
            report["status"] = "shadow"
        else:
            report["status"] = "promoted"
            db.execute("UPDATE active SET version = ?, campaign = ? WHERE singleton = 1", (campaign["candidate"], identifier))
            report["active_version"] = campaign["candidate"]
        _event(report, report["status"], ", ".join(sorted(failed)) if failed else "Tous les contrôles de promotion ont réussi.")
        db.execute("UPDATE campaigns SET report = ?, runs_digest = ? WHERE id = ?", (_json(report), digest, identifier))
        return report


def audit(directory: Path, identifier: str, finding_path: Path) -> dict:
    finding = _object(_load(finding_path), "audit")
    revision = _revision(finding)
    details = _fields(finding, ("criterion", "reviewer", "skill_sha256"))
    proof = _evidence(finding.get("evidence"))
    observed = _choice(finding.get("verdict"), _VERDICTS, "verdict")
    expected = _choice(finding.get("expectation"), _VERDICTS, "expectation")
    if details["reviewer"].casefold() == proof["verifier"].casefold():
        raise ValueError("Le résultat du replay et la preuve d’audit exigent deux agents distincts.")
    with _workspace(directory, write=True) as db:
        campaign = _campaign(db, identifier)
        report = _report(db, campaign)
        if details["skill_sha256"] != campaign["candidate"]:
            raise ValueError("L’audit doit viser la version candidate de cette campagne.")
        if report["status"] not in {"promoted", "rolled_back"}:
            raise ValueError("L’audit après promotion exige une campagne promue.")
        identifier_hash = _digest(_json(finding))
        if any(event.get("audit_id") == identifier_hash for event in report["events"]):
            return report
        issue = (expected, observed) in {("bug", "clear"), ("bug", "unknown"), ("clear", "bug")}
        active = _active(db)
        if issue and active["campaign"] == identifier and active["version"] == campaign["candidate"]:
            db.execute("UPDATE active SET version = ?, campaign = ? WHERE singleton = 1",
                       (campaign["stable"], campaign["stable_campaign"]))
            report["status"] = "rolled_back"
            report["active_version"] = campaign["stable"]
            status = "rolled_back"
        else:
            status = "audit"
        detail = f"{revision['repository']}#{revision['pull_request']} · {details['criterion']} · {expected} → {observed}"
        _event(report, status, detail)
        report["events"][-1].update(audit_id=identifier_hash, revision=revision, evidence=proof)
        db.execute("UPDATE campaigns SET report = ? WHERE id = ?", (_json(report), identifier))
        return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Autocorrection de la Shadow Review")
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("prepare")
    for name in ("stable", "candidate", "packet", "reference"):
        setup.add_argument(f"--{name}", type=Path, required=name != "stable")
    setup.add_argument("--repeats", type=int, default=2)
    commands.add_parser("input").add_argument("--mode", choices=_MODES, required=True)
    commands.add_parser("evaluate").add_argument("--runs", type=Path, required=True)
    commands.add_parser("audit").add_argument("--finding", type=Path, required=True)
    commands.add_parser("report")
    commands.add_parser("active")
    for name, command in commands.choices.items():
        command.add_argument("--workspace", type=Path, required=True)
        if name != "active":
            command.add_argument("--campaign", required=True)
    args = parser.parse_args()
    try:
        path = args.workspace
        if args.command == "active":
            with _workspace(path) as db:
                sys.stdout.write(_guidance(db, _active(db)["version"]))
            return 0
        identifier = args.campaign
        if args.command == "prepare":
            result = prepare(path, identifier, args.stable, args.candidate, args.packet, args.reference, args.repeats)
        elif args.command == "input":
            result = review_input(path, identifier, args.mode)
        elif args.command == "evaluate":
            result = evaluate(path, identifier, args.runs)
        elif args.command == "audit":
            result = audit(path, identifier, args.finding)
        else:
            with _workspace(path) as db:
                result = _report(db, _campaign(db, identifier))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return int(args.command == "evaluate" and result["status"] != "promoted")
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
