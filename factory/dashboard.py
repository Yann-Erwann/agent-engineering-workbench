"""Serve the local campaign dashboard and retain its execution history."""

import hashlib
import json
import math
import os
import re
import socket
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import time
from urllib.parse import urlsplit
from uuid import uuid4

from .dashboard_bundle import render_dashboard
from .dashboard_privacy import require_private_paths


_ASSETS = Path(__file__).with_name("dashboard_ui")
_FILES = {
    "app.js": "text/javascript; charset=utf-8",
    "details.js": "text/javascript; charset=utf-8",
    "styles.css": "text/css; charset=utf-8",
}
_CAMPAIGN_ROUTE = re.compile(r"/api/campaigns/([0-9a-f]{32})(?:/(report|request))?")
_CAMPAIGN_ID = re.compile(r"[0-9a-f]{32}")
_REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")
_REVISION = re.compile(r"[0-9a-fA-F]{40}")
_MAX_JSON = 8 * 1024 * 1024
_MODES = {"code_mode_evidence", "autocorrect"}
_PHASES = {"prepare", "review", "evidence", "replay", "decision", "audit"}
_REPORT_PHASES = {
    "prepared": "prepare",
    "measured": "decision",
    "shadow": "decision",
    "promoted": "decision",
    "rejected": "decision",
    "rolled_back": "audit",
}
_EVENT_PHASES = {
    **_REPORT_PHASES,
    "proof_retrieved": "evidence",
    "compared": "replay",
    "replayed": "replay",
    "audit": "audit",
}


class _NotFound(ValueError):
    """The requested campaign or report is missing."""


class _InvalidRequest(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _json(value: object, *, sort_keys: bool = False) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=sort_keys,
                      separators=(",", ":")).encode("utf-8")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _text(value: object, label: str, limit: int, *, optional: bool = False) -> str:
    if not isinstance(value, str) or len(value) > limit or (not optional and not value.strip()):
        raise ValueError(f"{label} doit contenir au plus {limit} caractères.")
    return value.strip()


def _repeats(value: object) -> int:
    if type(value) is not int or not 1 <= value <= 100:
        raise ValueError("Le nombre de répétitions doit être compris entre 1 et 100.")
    return value


def _revision(value: object) -> dict:
    if not isinstance(value, dict):
        raise ValueError("Une révision GitHub doit être un objet.")
    repo = value.get("repository")
    number = value.get("pull_request")
    sha = value.get("sha")
    if not isinstance(repo, str) or _REPOSITORY.fullmatch(repo) is None:
        raise ValueError("Indiquez un dépôt GitHub au format propriétaire/dépôt.")
    if type(number) is not int or not 1 <= number <= 2_147_483_647:
        raise ValueError("Le numéro de pull request doit être un entier positif valide.")
    if not isinstance(sha, str) or _REVISION.fullmatch(sha) is None:
        raise ValueError("Indiquez le SHA Git complet à 40 caractères.")
    return {"repository": repo, "pull_request": number, "sha": sha.lower()}


def _revisions(items: list[dict]) -> list[dict]:
    pins = {}
    for item in items:
        pin = _revision(item)
        key = (pin["repository"].casefold(), pin["pull_request"], pin["sha"])
        pins.setdefault(key, pin)
    return list(pins.values())


def _pin_keys(pins: list[dict]) -> set[tuple]:
    return {(pin["repository"].casefold(), pin["pull_request"], pin["sha"]) for pin in pins}


def _repository_names(pins: list[dict]) -> list[str]:
    return sorted({pin["repository"].casefold(): pin["repository"] for pin in pins}.values(), key=str.casefold)


@contextmanager
def _store(workspace: Path, *, write: bool = False):
    path = workspace / "campaigns.sqlite3"
    if path.is_symlink():
        raise ValueError("Le fichier de campagnes doit appartenir à l’espace du dashboard.")
    require_private_paths(path, f"{path.name}-journal", f"{path.name}-wal", f"{path.name}-shm")
    workspace.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(descriptor)
    db = sqlite3.connect(path)
    try:
        with db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS campaigns (
                    id TEXT PRIMARY KEY,
                    updated_at TEXT NOT NULL,
                    report_digest TEXT,
                    overview TEXT NOT NULL,
                    document TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS campaign_reports ON campaigns(report_digest)")
            db.execute("""
                CREATE TABLE IF NOT EXISTS dashboard_runs (
                    campaign_id TEXT PRIMARY KEY,
                    token TEXT NOT NULL,
                    expires_at REAL NOT NULL
                )
            """)
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
    finally:
        db.close()


def _load(db: sqlite3.Connection, campaign_id: str) -> dict:
    if not isinstance(campaign_id, str) or _CAMPAIGN_ID.fullmatch(campaign_id) is None:
        raise _NotFound("Campagne introuvable.")
    result = db.execute("SELECT document FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if result is None:
        raise _NotFound("Campagne introuvable.")
    return json.loads(result[0])


def _save(db: sqlite3.Connection, campaign: dict, digest: str | None = None) -> None:
    overview = {k: v for k, v in campaign.items() if k not in {"request", "report", "events"}}
    overview["summary"] = campaign["report"]["summary"] if campaign["report"] else None
    db.execute(
        """INSERT INTO campaigns (id, updated_at, report_digest, overview, document) VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET updated_at = excluded.updated_at,
               report_digest = COALESCE(excluded.report_digest, campaigns.report_digest),
               overview = excluded.overview, document = excluded.document""",
        (campaign["id"], campaign["updated_at"], digest, _json(overview), _json(campaign)),
    )


def _event(time: str, phase: str, event_type: str, detail: str) -> dict:
    return {"time": time, "phase": phase, "type": event_type, "detail": detail}


def _make_campaign(title: str, objective: str, mode: str, repeats: int, pins: list[dict], now: str) -> dict:
    campaign_id = uuid4().hex
    return {
        "id": campaign_id,
        "title": title,
        "status": "queued",
        "kind": mode,
        "phase": "prepare",
        "repositories": _repository_names(pins),
        "created_at": now,
        "updated_at": now,
        "repeats": repeats,
        "request": {
            "campaign_id": campaign_id, "title": title, "objective": objective,
            "mode": mode, "repeats": repeats, "repositories": pins,
        },
        "report": None,
        "events": [],
    }


def create_campaign(workspace: Path, request: dict) -> dict:
    """Save a pinned work request without claiming an agent has started it."""
    if not isinstance(request, dict):
        raise ValueError("Demande de campagne invalide.")
    title = _text(request.get("title"), "Le titre", 200)
    objective = _text(request.get("objective", ""), "L’objectif", 4_000, optional=True)
    mode = request.get("mode")
    if not isinstance(mode, str) or mode not in _MODES:
        raise ValueError("Choisissez un mode de campagne valide.")
    repeats = _repeats(request.get("repeats"))
    rows = request.get("repositories")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 500:
        raise ValueError("Sélectionnez entre 1 et 500 révisions de pull requests.")
    pins = _revisions(rows)
    if len(pins) != len(rows):
        raise ValueError("Chaque révision ne peut figurer qu’une fois dans la campagne.")
    now = _now()
    campaign = _make_campaign(title, objective, mode, repeats, pins, now)
    campaign["events"] = [_event(now, "prepare", "queued", "Campagne préparée, en attente d’une session Codex.")]
    with _store(workspace, write=True) as db:
        _save(db, campaign)
    return campaign


def get_campaign(workspace: Path, campaign_id: str) -> dict:
    """Return the current persisted campaign and its report."""
    with _store(workspace) as db:
        return _load(db, campaign_id)


def _validate_lease(lease_seconds: float) -> None:
    if type(lease_seconds) not in (int, float) or not math.isfinite(lease_seconds) or lease_seconds <= 0:
        raise ValueError("La durée du bail d’exécution doit être positive.")


def _active_run_token(db: sqlite3.Connection, campaign_id: str, now: float) -> str | None:
    row = db.execute(
        "SELECT token FROM dashboard_runs WHERE campaign_id = ? AND expires_at > ?",
        (campaign_id, now),
    ).fetchone()
    return row[0] if row else None


def _remove_run(db: sqlite3.Connection, campaign_id: str) -> None:
    db.execute("DELETE FROM dashboard_runs WHERE campaign_id = ?", (campaign_id,))


def _fail_run(db: sqlite3.Connection, campaign: dict, detail: str) -> None:
    now = _now()
    campaign.update(status="failed", updated_at=now)
    campaign["events"].append(_event(now, campaign["phase"], "runner_failed", detail))
    _save(db, campaign)
    _remove_run(db, campaign["id"])


def claim_dashboard_run(workspace: Path, lease_seconds: float) -> tuple[dict, str] | None:
    """Reserve the oldest queued campaign and expire abandoned automatic runs."""
    _validate_lease(lease_seconds)
    with _store(workspace, write=True) as db:
        now = time()
        expired = db.execute(
            "SELECT campaign_id FROM dashboard_runs WHERE expires_at <= ?", (now,),
        ).fetchall()
        for (campaign_id,) in expired:
            campaign = _load(db, campaign_id)
            _fail_run(db, campaign, "Le processus Codex a cessé de signaler son activité.")

        pending = db.execute("SELECT id, overview FROM campaigns ORDER BY rowid")
        for campaign_id, overview in pending:
            if json.loads(overview)["status"] != "queued":
                continue
            campaign = _load(db, campaign_id)
            token = uuid4().hex
            db.execute("INSERT INTO dashboard_runs VALUES (?, ?, ?)", (campaign_id, token, now + lease_seconds))
            started_at = _now()
            campaign.update(status="running", phase="prepare", updated_at=started_at)
            campaign["events"].append(
                _event(started_at, "prepare", "runner_started", "Campagne prise en charge par le processus Codex.")
            )
            _save(db, campaign)
            return campaign, token
    return None


def update_dashboard_run(
    workspace: Path, campaign_id: str, token: str, lease_seconds: float,
    *, phase: str | None = None, event_type: str | None = None, detail: str | None = None,
) -> bool:
    """Renew the lease, optionally appending a progress event in the same transaction."""
    _validate_lease(lease_seconds)
    if phase is not None and phase not in _PHASES:
        raise ValueError("Étape inconnue.")
    if event_type is not None or detail is not None:
        event_type = _text(event_type, "Le type d’événement", 100)
        detail = _text(detail, "Le détail d’étape", 4_000)
    with _store(workspace, write=True) as db:
        now = time()
        active_token = _active_run_token(db, campaign_id, now)
        if active_token is None or token != active_token:
            return False
        db.execute("UPDATE dashboard_runs SET expires_at = ? WHERE campaign_id = ?",
                   (now + lease_seconds, campaign_id))
        if phase is not None or event_type is not None:
            campaign = _load(db, campaign_id)
            updated_at = _now()
            campaign.update(phase=phase or campaign["phase"], updated_at=updated_at)
            if event_type is not None:
                campaign["events"].append(_event(updated_at, campaign["phase"], event_type, detail))
            _save(db, campaign)
    return True


def fail_dashboard_run(workspace: Path, campaign_id: str, token: str, detail: str) -> bool:
    """Record a terminal error only while the caller owns the campaign."""
    detail = _text(detail, "Le détail de l’échec", 4_000)
    with _store(workspace, write=True) as db:
        active_token = _active_run_token(db, campaign_id, time())
        if active_token is None or token != active_token:
            return False
        _fail_run(db, _load(db, campaign_id), detail)
    return True


def _report_metadata(report: dict) -> tuple[str, str, str, int, list[dict]]:
    if not isinstance(report, dict) or type(report.get("schema_version")) is not int or report["schema_version"] != 1:
        raise ValueError("Importez un rapport Agent Workbench au format version 1.")
    title = _text(report.get("campaign_id"), "Le nom de la campagne", 200)
    kind = report.get("kind", "autocorrect")
    status = report.get("status")
    if not isinstance(kind, str) or kind not in _MODES or not isinstance(status, str) or status not in _REPORT_PHASES:
        raise ValueError("Le type ou le statut du rapport est inconnu.")
    if (kind == "code_mode_evidence") != (status == "measured"):
        raise ValueError("Le statut du rapport ne correspond pas à son mode.")
    repeats = _repeats(report.get("repeats"))
    cases = report.get("cases")
    if not isinstance(cases, list) or not cases or len(cases) > 5_000 or not isinstance(report.get("summary"), dict):
        raise ValueError("Le rapport doit contenir un résumé et entre 1 et 5 000 cas.")
    pins = []
    for case in cases:
        if not isinstance(case, dict) or case.get("kind", "github") not in ("github", "fixture"):
            raise ValueError("Les cas doivent être des révisions GitHub ou des cas locaux.")
        for field in ("before", "after"):
            if not isinstance(case.get(field), list) or any(not isinstance(run, dict) for run in case[field]):
                raise ValueError("Les résultats avant et après doivent être des listes de passages.")
        if case.get("kind", "github") == "github":
            pins.append(case)
    events = report.get("events", [])
    if not isinstance(events, list) or len(events) > 10_000 or any(not isinstance(event, dict) for event in events):
        raise ValueError("Le journal du rapport est invalide.")
    return title, kind, status, repeats, _revisions(pins)


def _report_events(report: dict, default_phase: str) -> list[dict]:
    events = []
    for item in report.get("events", []):
        event_type = _text(item.get("type"), "Le type d’événement", 100)
        detail = _text(item.get("detail"), "Le détail d’événement", 4_000, optional=True)
        received_time = _text(item.get("time"), "La date d’événement", 50)
        try:
            date = datetime.fromisoformat(received_time[:-1] + "+00:00" if received_time.endswith("Z") else received_time)
        except ValueError as error:
            raise ValueError("Une date du rapport ne respecte pas le format ISO.") from error
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        phase = item.get("phase")
        if not isinstance(phase, str) or phase not in _PHASES:
            phase = _EVENT_PHASES.get(event_type, default_phase)
        events.append(_event(date.astimezone(timezone.utc).isoformat(timespec="seconds"), phase, event_type, detail))
    return events


def import_report(
    workspace: Path, report: dict, campaign_id: str | None = None, *, run_token: str | None = None,
) -> dict:
    """Import an engine report, optionally attaching it to its original request."""
    if run_token is not None and campaign_id is None:
        raise ValueError("Le rapport d’une exécution automatique doit être rattaché à sa campagne.")
    try:
        report_bytes = _json(report, sort_keys=True)
    except (TypeError, ValueError, RecursionError) as error:
        raise ValueError("Le rapport ne peut pas être encodé en JSON.") from error
    if len(report_bytes) > _MAX_JSON:
        raise ValueError("Le rapport ne peut pas dépasser 8 Mio.")
    title, kind, status, repeats, pins = _report_metadata(report)
    phase = _REPORT_PHASES[status]
    events = _report_events(report, phase)
    if status == "promoted" and any(event["phase"] == "audit" for event in events):
        phase = "audit"
    digest = hashlib.sha256(report_bytes).hexdigest()
    now = _now()
    with _store(workspace, write=True) as db:
        if campaign_id is None:
            saved = db.execute("SELECT document FROM campaigns WHERE report_digest = ?", (digest,)).fetchone()
            if saved is not None:
                return json.loads(saved[0])
            campaign = _make_campaign(title, "", kind, repeats, pins, now)
            if events:
                campaign["created_at"] = min(event["time"] for event in events)
        else:
            campaign = _load(db, campaign_id)
            active_token = _active_run_token(db, campaign_id, time())
            if run_token is not None and run_token != active_token:
                raise _InvalidRequest(409, "Cette exécution Codex ne dispose plus du bail de la campagne.")
            if run_token is None and active_token is not None:
                raise _InvalidRequest(409, "Cette campagne est en cours d’exécution automatique.")
            if campaign["kind"] != kind or campaign["repeats"] != repeats:
                raise ValueError("Le mode ou le nombre de répétitions du rapport diffère de la campagne.")
            if _pin_keys(campaign["request"]["repositories"]) != _pin_keys(pins):
                raise ValueError("Les dépôts, les PR et les SHA du rapport doivent correspondre à la campagne.")
            if campaign["report"] == report:
                return campaign
            _remove_run(db, campaign_id)
        campaign.update(report=report, status=status, phase=phase, updated_at=now)
        timeline = campaign["events"]
        seen = {(event["time"], event["type"], event["detail"], event["phase"]) for event in timeline}
        for event in events:
            key = (event["time"], event["type"], event["detail"], event["phase"])
            if key not in seen:
                timeline.append(event)
                seen.add(key)
        timeline.append(_event(now, phase, "imported", "Rapport de campagne importé."))
        timeline.sort(key=lambda event: event["time"])
        _save(db, campaign, digest)
    return campaign


def record_dashboard_event(workspace: Path, campaign_id: str, phase: str, detail: str) -> dict:
    """Record an explicitly reported stage from a Codex session."""
    if not isinstance(phase, str) or phase not in _PHASES:
        raise ValueError("Étape inconnue.")
    detail = _text(detail, "Le détail d’étape", 4_000)
    now = _now()
    with _store(workspace, write=True) as db:
        campaign = _load(db, campaign_id)
        if _active_run_token(db, campaign_id, time()) is not None:
            raise _InvalidRequest(409, "Cette campagne est en cours d’exécution automatique.")
        _remove_run(db, campaign_id)
        campaign.update(phase=phase, updated_at=now)
        if campaign["status"] in {"queued", "prepared", "failed"}:
            campaign["status"] = "running"
        campaign["events"].append(_event(now, phase, "progress", detail))
        _save(db, campaign)
    return campaign


def get_workspace(workspace: Path) -> dict:
    """Return the lightweight campaign index and known repositories."""
    with _store(workspace) as db:
        rows = db.execute("SELECT overview FROM campaigns ORDER BY updated_at DESC, rowid DESC").fetchall()
    campaigns = [json.loads(overview) for (overview,) in rows]
    repos = {repo.casefold(): repo for campaign in campaigns for repo in campaign["repositories"]}
    return {"campaigns": campaigns, "repositories": sorted(repos.values(), key=str.casefold)}


class _DashboardHandler(BaseHTTPRequestHandler):
    server_version = "AgentWorkbench"
    sys_version = ""

    def _respond(self, status: int, payload: bytes, content_type: str, attachment: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if attachment is not None:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, status: int, payload: dict, attachment: str | None = None) -> None:
        self._respond(status, _json(payload), "application/json; charset=utf-8", attachment)

    def _body(self) -> dict:
        origin = self.headers.get("Origin")
        if self.headers.get("Sec-Fetch-Site") == "cross-site" or (
            origin and urlsplit(origin).netloc.casefold() != self.headers.get("Host", "").casefold()
        ):
            raise _InvalidRequest(403, "Cette demande ne provient pas du dashboard.")
        if self.headers.get_content_type() != "application/json":
            raise _InvalidRequest(415, "Envoyez un corps application/json.")
        if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
            raise ValueError("La taille du corps de requête est requise.")
        try:
            length = int(self.headers["Content-Length"])
        except (TypeError, ValueError) as error:
            raise ValueError("La taille du corps de requête est invalide.") from error
        if length > _MAX_JSON:
            raise _InvalidRequest(413, "Le fichier dépasse la limite de 8 Mio.")
        if length <= 0:
            raise ValueError("Le corps de requête est vide.")
        try:
            value = json.loads(self.rfile.read(length))
        except (ValueError, RecursionError) as error:
            raise ValueError("Le corps de requête n’est pas un JSON valide.") from error
        if not isinstance(value, dict):
            raise ValueError("Le corps de requête doit être un objet JSON.")
        return value

    def _get(self, path: str) -> None:
        if path in {"/", "/index.html"}:
            self._respond(200, render_dashboard().encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/workspace":
            self._send_json(200, get_workspace(self.server.workspace))
            return
        match = _CAMPAIGN_ROUTE.fullmatch(path)
        if match is not None:
            campaign_id, attachment = match.groups()
            campaign = get_campaign(self.server.workspace, campaign_id)
            if attachment is None:
                self._send_json(200, campaign)
            else:
                value = campaign[attachment]
                if value is None:
                    raise _NotFound("Aucun rapport n’a encore été importé pour cette campagne.")
                self._send_json(200, value, f"{attachment}-{campaign_id}.json")
            return
        name = path.removeprefix("/assets/").removeprefix("/")
        if name not in _FILES:
            raise _NotFound("Page ou ressource introuvable.")
        asset = _ASSETS / name
        if not asset.is_file() or asset.is_symlink():
            raise _NotFound("Page ou ressource introuvable.")
        self._respond(200, asset.read_bytes(), _FILES[name])

    def _post(self, path: str) -> None:
        if path == "/api/campaigns":
            self._send_json(201, create_campaign(self.server.workspace, self._body()))
        elif path == "/api/import":
            body = self._body()
            value = import_report(self.server.workspace, body.get("report"), body.get("campaign_id"))
            self._send_json(200, value)
        else:
            raise _NotFound("Page ou ressource introuvable.")

    def _dispatch(self, handle) -> None:
        try:
            host = urlsplit(f"//{self.headers.get('Host', '')}").hostname
            if self.server.local_only and host not in {"localhost", "127.0.0.1", "::1"}:
                raise _InvalidRequest(403, "Utilisez l’adresse locale du dashboard.")
            handle(urlsplit(self.path).path)
        except _NotFound as error:
            self._send_json(404, {"error": str(error)})
        except _InvalidRequest as error:
            self._send_json(error.status, {"error": str(error)})
        except ValueError as error:
            self._send_json(400, {"error": str(error)})
        except (BrokenPipeError, ConnectionResetError):
            return
        except (OSError, sqlite3.Error):
            self._send_json(500, {"error": "Le dashboard ne peut pas accéder à son espace local."})

    def do_GET(self) -> None:
        self._dispatch(self._get)

    def do_POST(self) -> None:
        self._dispatch(self._post)


class _DashboardServer(ThreadingHTTPServer):
    def __init__(self, workspace: Path, host: str, port: int):
        self.workspace = workspace
        self.local_only = host in {"localhost", "127.0.0.1", "::1"}
        if ":" in host:
            self.address_family = socket.AF_INET6
        super().__init__((host, port), _DashboardHandler)

    def get_request(self) -> tuple[socket.socket, tuple]:
        connection, address = super().get_request()
        connection.settimeout(20)
        return connection, address


def serve_dashboard(workspace: Path, host: str, port: int) -> None:
    """Start the local UI and campaign API."""
    with _store(workspace):
        pass
    with _DashboardServer(workspace, host, port) as server:
        display_host = f"[{host}]" if ":" in host else host
        print(f"Dashboard disponible sur http://{display_host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
