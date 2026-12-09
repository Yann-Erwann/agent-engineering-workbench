import json
import unittest
from http.client import HTTPResponse
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from factory.dashboard import (
    _DashboardHandler,
    create_campaign,
    get_campaign,
    get_workspace,
    import_report,
    record_dashboard_event,
)


_PIN = {"repository": "example/service", "pull_request": 17, "sha": "a" * 40}
_TIME = "2026-01-03T10:00:00+00:00"


def _request(mode: str = "code_mode_evidence") -> dict:
    return {
        "title": "Revue pilote",
        "objective": "Vérifier la couverture des preuves.",
        "mode": mode,
        "repeats": 1,
        "repositories": [_PIN.copy()],
    }


def _report(mode: str = "code_mode_evidence", status: str = "measured") -> dict:
    return {
        "schema_version": 1,
        "campaign_id": "Revue exportée",
        "kind": mode,
        "status": status,
        "repeats": 1,
        "summary": {
            "before": {"false_alerts": 1, "detected": 0, "missed": 0, "indeterminate": 0},
            "after": {"false_alerts": 0, "detected": 0, "missed": 0, "indeterminate": 0},
        },
        "cases": [{
            **_PIN,
            "id": "test-evidence",
            "kind": "github",
            "criterion": "Vérifier l’assertion.",
            "split": "incident",
            "expectation": "clear",
            "evidence": {"source": "Test de référence", "detail": "L’assertion est correcte."},
            "before": [{"replay": 1, "verdict": "bug", "detail": "Échec annoncé."}],
            "after": [{"replay": 1, "verdict": "clear", "detail": "Réfuté avec la preuve."}],
        }],
        "rules": [],
        "events": [{"time": _TIME, "type": status, "detail": "Données mesurées."}],
    }


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.workspace = Path(self.directory.name) / "dashboard"

    def test_request_persists_and_waits_until_codex_records_progress(self):
        campaign = create_campaign(self.workspace, _request())
        campaign_id = campaign["id"]
        self.assertEqual(campaign["status"], "queued")
        self.assertEqual(campaign["phase"], "prepare")
        self.assertEqual([event["type"] for event in campaign["events"]], ["queued"])
        self.assertIsNone(campaign["report"])
        self.assertEqual(get_campaign(Path(str(self.workspace)), campaign_id), campaign)

        updated = record_dashboard_event(self.workspace, campaign_id, "review", "Rejeu démarré par Codex.")
        self.assertEqual(updated["status"], "running")
        self.assertEqual(updated["phase"], "review")
        self.assertEqual(updated["request"], campaign["request"])
        self.assertEqual(updated["events"][-1]["detail"], "Rejeu démarré par Codex.")
        self.assertEqual(get_workspace(self.workspace)["repositories"], [_PIN["repository"]])
        overview = get_workspace(self.workspace)["campaigns"][0]
        self.assertEqual(overview["id"], campaign_id)
        self.assertEqual(overview["phase"], "review")
        self.assertNotIn("report", overview)
        self.assertEqual(get_campaign(self.workspace, campaign_id), updated)

    def test_import_only_attaches_report_to_matching_request(self):
        campaign_id = create_campaign(self.workspace, _request())["id"]
        wrong_revision = _report()
        wrong_revision["cases"][0]["sha"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "SHA"):
            import_report(self.workspace, wrong_revision, campaign_id)
        with self.assertRaisesRegex(ValueError, "mode"):
            import_report(self.workspace, _report("autocorrect", "promoted"), campaign_id)

        before_import = get_campaign(self.workspace, campaign_id)
        self.assertEqual(before_import["status"], "queued")
        self.assertIsNone(before_import["report"])

        report = _report()
        imported = import_report(self.workspace, report, campaign_id)
        self.assertEqual(imported["status"], "measured")
        self.assertEqual(imported["phase"], "decision")
        self.assertEqual(imported["report"], report)
        self.assertEqual(imported["request"], before_import["request"])
        self.assertEqual(import_report(self.workspace, report, campaign_id), imported)
        self.assertEqual(import_report(self.workspace, report), imported)
        self.assertEqual(len(get_workspace(self.workspace)["campaigns"]), 1)

    def test_decision_status_is_derived_from_the_imported_report(self):
        campaign_id = create_campaign(self.workspace, _request("autocorrect"))["id"]
        progress = record_dashboard_event(self.workspace, campaign_id, "decision", "Critères en cours d’examen.")
        self.assertEqual(progress["status"], "running")
        promoted = import_report(self.workspace, _report("autocorrect", "promoted"), campaign_id)
        self.assertEqual(promoted["status"], "promoted")
        self.assertEqual(promoted["phase"], "decision")
        rolled_back = import_report(self.workspace, _report("autocorrect", "rolled_back"), campaign_id)
        self.assertEqual(rolled_back["status"], "rolled_back")
        self.assertEqual(rolled_back["phase"], "audit")
        self.assertIn("promoted", [event["type"] for event in rolled_back["events"]])
        self.assertIn("rolled_back", [event["type"] for event in rolled_back["events"]])

    def test_http_create_import_and_export(self):
        server = SimpleNamespace(workspace=self.workspace, local_only=True)

        def call(path, body=None):
            method = "POST" if body is not None else "GET"
            headers = [f"{method} {path} HTTP/1.1", "Host: localhost", "Connection: close"]
            payload = b""
            if body is not None:
                payload = json.dumps(body).encode("utf-8")
                headers.extend(["Content-Type: application/json", f"Content-Length: {len(payload)}"])
            request = "\r\n".join(headers).encode("ascii") + b"\r\n\r\n" + payload
            wire = BytesIO()
            client = SimpleNamespace(makefile=lambda *_: BytesIO(request), sendall=wire.write)
            with patch.object(_DashboardHandler, "log_message"):
                _DashboardHandler(client, ("127.0.0.1", 0), server)
            response_wire = SimpleNamespace(makefile=lambda *_: BytesIO(wire.getvalue()))
            with HTTPResponse(response_wire) as response:
                response.begin()
                return response.status, response.headers, json.load(response)

        status, _, created = call("/api/campaigns", _request())
        self.assertEqual(status, 201)
        base = "/api/campaigns/" + created["id"]
        _, headers, request = call(base + "/request")
        self.assertIn("attachment;", headers["Content-Disposition"])
        self.assertEqual(request["repositories"], [_PIN])
        self.assertEqual(call(base + "/report")[0], 404)

        report = _report()
        _, _, imported = call("/api/import", {"campaign_id": created["id"], "report": report})
        self.assertEqual(imported["status"], "measured")
        _, headers, exported = call(base + "/report")
        self.assertIn("attachment;", headers["Content-Disposition"])
        self.assertEqual(exported, report)


if __name__ == "__main__":
    unittest.main()
