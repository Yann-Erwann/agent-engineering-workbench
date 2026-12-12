import json
import subprocess
import unittest
from base64 import b64decode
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
from factory.dashboard_bundle import export_dashboard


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

    def make_repository(self, ignore=".workbench/\n"):
        repository = Path(self.directory.name) / "repository"
        repository.mkdir()
        subprocess.run(["git", "init", "-q", str(repository)], check=True)
        (repository / ".gitignore").write_text(ignore, encoding="utf-8")
        # A contributor's global ignore rules must not affect these fixtures.
        ignore_file = repository / ".git" / "test-excludes"
        ignore_file.touch()
        subprocess.run(["git", "-C", str(repository), "config", "core.excludesFile", str(ignore_file)], check=True)
        return repository

    def call_http(self, path, body=None):
        server = SimpleNamespace(workspace=self.workspace, local_only=True)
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
            return response.status, response.headers, response.read()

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
        def call(path, body=None):
            status, headers, payload = self.call_http(path, body)
            return status, headers, json.loads(payload)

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

    def assert_inline_app_assets(self, html):
        self.assertIn("<style>", html)
        self.assertIn(".app-shell", html)
        self.assertIn("function renderCampaign(", html)
        for attribute, mime, filename in (
            ("src", "image/webp", "aew.webp"),
            ("href", "image/png", "favicon.png"),
        ):
            prefix = f'{attribute}="data:{mime};base64,'
            self.assertIn(prefix, html)
            encoded = html.split(prefix, 1)[1].split('"', 1)[0]
            asset = Path(__file__).resolve().parents[1] / "factory" / "dashboard_ui" / filename
            self.assertEqual(b64decode(encoded, validate=True), asset.read_bytes())
        self.assertNotIn('rel="stylesheet" href=', html)
        self.assertNotIn('src="/app.js"', html)
        self.assertNotIn('src="./app.js"', html)

    def test_http_preview_paths_inline_the_app_without_embedding_the_workspace(self):
        report = _report()
        import_report(self.workspace, report)

        status, headers, root_page = self.call_http("/")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "text/html")
        status, headers, index_page = self.call_http("/index.html")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "text/html")
        self.assertEqual(index_page, root_page)

        html = root_page.decode("utf-8")
        self.assert_inline_app_assets(html)
        self.assertNotIn('id="workbench-snapshot"', html)
        self.assertNotIn(report["campaign_id"], html)

        for path, media_type in (("/styles.css", "text/css"), ("/app.js", "text/javascript")):
            status, headers, asset = self.call_http(path)
            self.assertEqual(status, 200)
            self.assertEqual(headers.get_content_type(), media_type)
            self.assertTrue(asset)
        status, _, overview = self.call_http("/api/workspace")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(overview)["campaigns"]), 1)

    def test_exported_preview_contains_a_workspace_snapshot_and_inline_assets(self):
        report = _report()
        import_report(self.workspace, report)
        output = Path(self.directory.name) / "preview" / "index.html"

        html = export_dashboard(self.workspace, output).read_text(encoding="utf-8")
        self.assert_inline_app_assets(html)
        source = html.split('<script id="workbench-snapshot" type="application/json">', 1)
        self.assertEqual(len(source), 2)
        snapshot = json.loads(source[1].split("</script>", 1)[0])
        self.assertIn("id", snapshot)
        self.assertEqual(len(snapshot["campaigns"]), 1)
        self.assertEqual(snapshot["campaigns"][0]["report"], report)

    def test_dashboard_refuses_writes_to_unignored_git_paths(self):
        repository = self.make_repository()
        visible_workspace = repository / "dashboard"
        with self.assertRaises(ValueError):
            create_campaign(visible_workspace, _request())
        self.assertFalse((visible_workspace / "campaigns.sqlite3").exists())

        import_report(self.workspace, _report())
        visible_output = repository / "preview" / "index.html"
        with self.assertRaises(ValueError):
            export_dashboard(self.workspace, visible_output)
        self.assertFalse(visible_output.exists())

    def test_dashboard_can_write_to_ignored_git_paths(self):
        private = self.make_repository() / ".workbench"
        workspace = private / "dashboard"
        report = _report()
        campaign = import_report(workspace, report)
        self.assertEqual(get_campaign(workspace, campaign["id"])["report"], report)
        output = private / "preview" / "index.html"
        self.assertEqual(export_dashboard(workspace, output), output)
        self.assertTrue(output.is_file())

    def test_dashboard_refuses_tracked_files_even_under_an_ignored_directory(self):
        repository = self.make_repository()
        workspace = repository / ".workbench" / "dashboard"
        create_campaign(workspace, _request())
        database = workspace / "campaigns.sqlite3"
        output = export_dashboard(workspace, repository / ".workbench" / "index.html")
        subprocess.run(
            ["git", "-C", str(repository), "add", "-f", "--", str(database), str(output)],
            check=True,
        )
        original_database = database.read_bytes()
        original_export = output.read_bytes()

        with self.assertRaises(ValueError):
            create_campaign(workspace, _request())
        with self.assertRaises(ValueError):
            export_dashboard(self.workspace, output)

        self.assertEqual(database.read_bytes(), original_database)
        self.assertEqual(output.read_bytes(), original_export)

    def test_dashboard_requires_git_ignore_rule_to_cover_sqlite_sidecars(self):
        repository = self.make_repository("campaigns.sqlite3\n")
        workspace = repository / "dashboard"
        with self.assertRaises(ValueError):
            import_report(workspace, _report())
        self.assertFalse((workspace / "campaigns.sqlite3").exists())

    def test_dashboard_requires_git_ignore_rule_to_cover_export_staging(self):
        repository = self.make_repository("index.html\n")
        import_report(self.workspace, _report())
        children = set(repository.iterdir())
        with self.assertRaises(ValueError):
            export_dashboard(self.workspace, repository / "index.html")
        self.assertEqual(set(repository.iterdir()), children)


if __name__ == "__main__":
    unittest.main()
