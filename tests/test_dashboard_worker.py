import json
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
from unittest.mock import patch

from factory.dashboard import (
    claim_dashboard_run,
    create_campaign,
    get_campaign,
    update_dashboard_run,
)
from factory.dashboard_worker import run_next_campaign


_PIN = {"repository": "example/service", "pull_request": 17, "sha": "a" * 40}
_NATIVE_PAYLOAD = "private native event payload"


def _review_case(pin, case_id):
    return {
        **pin,
        "id": case_id,
        "title": "Retirer une vérification redondante",
        "body": "Le comportement doit rester identique.",
        "diff": "diff --git a/src/module.py b/src/module.py\n@@ -1 +1 @@\n-guard()\n+verify()",
    }


def _review_evidence(case, paths):
    evidence = "def verify():\n    return guard()\n"
    return [
        {"path": path, "text": evidence, "bytes": len(evidence.encode()), "sha": case["sha"]}
        for path in paths
    ]


class DashboardWorkerTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.workspace = self.root / "dashboard"

    def _campaign(self, mode="code_mode_evidence", repeats=1):
        return create_campaign(self.workspace, {
            "title": "Revue locale",
            "objective": "Vérifier la préservation du comportement.",
            "mode": mode,
            "repeats": repeats,
            "repositories": [_PIN],
        })["id"]

    def _codex(self, *, spawn=True, exit_code=0):
        executable = self.root / "codex-test"
        script = dedent(f"""
            import json
            import sys
            from pathlib import Path
            from uuid import uuid4

            arguments = sys.argv[1:]
            assert "--json" in arguments
            assert arguments[arguments.index("--sandbox") + 1] == "read-only"
            assert arguments[-1] == "-" and sys.stdin.read().strip()
            if {exit_code!r}:
                print({_NATIVE_PAYLOAD!r}, file=sys.stderr)
                sys.exit({exit_code!r})

            directory = Path(arguments[arguments.index("-C") + 1])
            packet = json.loads((directory / "packet.json").read_text(encoding="utf-8"))
            assert packet["stage"] in {{"review", "replay"}}
            assert type(packet["replay"]) is int and packet["replay"] > 0
            initial = packet["stage"] == "review"
            for case in packet["cases"]:
                if initial:
                    assert "evidence" not in case
                else:
                    [proof] = case["evidence"]
                    assert proof["path"] == "src/module.py"
                    assert "text" not in proof
                    assert "return guard()" in (directory / proof["file"]).read_text(encoding="utf-8")
            results = [{{
                "id": case["id"],
                "verdict": "defect" if initial else "clear",
                "detail": "Vérifier la fonction appelée." if initial else "La vérification est conservée.",
                "paths": ["src/module.py"] if initial else [],
                "proposal": "Lire la fonction appelée avant le verdict." if not initial else "",
            }} for case in packet["cases"]]
            output = Path(arguments[arguments.index("-o") + 1])
            output.write_text(json.dumps({{"results": results}}), encoding="utf-8")
            if {spawn!r}:
                print(json.dumps({{
                    "type": "item.completed",
                    "item": {{
                        "type": "collab_tool_call",
                        "tool": "spawn_agent",
                        "status": "completed",
                        "receiver_thread_ids": [str(uuid4())],
                        "prompt": {_NATIVE_PAYLOAD!r},
                    }},
                }}))
            print(json.dumps({{"type": "turn.completed"}}))
        """)
        executable.write_text(f"#!{sys.executable}\n{script}", encoding="utf-8")
        executable.chmod(0o700)
        return str(executable)

    def _run(self, executable, fetch_evidence=_review_evidence):
        with (
            patch("factory.dashboard_worker.fetch_review_case", side_effect=_review_case),
            patch("factory.dashboard_worker.fetch_review_evidence", side_effect=fetch_evidence) as evidence,
        ):
            self.assertTrue(run_next_campaign(self.workspace, executable=executable, timeout=10))
        return evidence

    def test_runs_every_replay_and_imports_the_unscored_code_mode_report(self):
        campaign_id = self._campaign(repeats=2)
        executable = self._codex()
        evidence = self._run(executable)

        campaign = get_campaign(self.workspace, campaign_id)
        report = campaign["report"]
        self.assertEqual(campaign["status"], "measured")
        self.assertEqual(report["evaluation"], "unscored")
        self.assertEqual(report["repeats"], 2)
        self.assertEqual(len(report["cases"]), 1)
        case = report["cases"][0]
        self.assertEqual({key: case[key] for key in _PIN}, _PIN)
        self.assertEqual(len(case["before"]), 2)
        self.assertEqual(len(case["after"]), 2)
        self.assertEqual([run["verdict"] for run in case["before"]], ["defect", "defect"])
        self.assertEqual([run["verdict"] for run in case["after"]], ["clear", "clear"])
        self.assertGreaterEqual(evidence.call_count, 1)
        self.assertNotIn(_NATIVE_PAYLOAD, json.dumps(campaign))
        self.assertFalse(run_next_campaign(self.workspace, executable=executable, timeout=10))

    def test_unavailable_evidence_leaves_the_reported_verdict_unknown(self):
        campaign_id = self._campaign()
        self._run(self._codex(), fetch_evidence=lambda case, paths: [])

        report = get_campaign(self.workspace, campaign_id)["report"]
        self.assertEqual(report["retrieval"]["unresolved_cases"], 1)
        self.assertEqual(report["cases"][0]["after"][0]["verdict"], "unknown")

    def test_autocorrection_review_in_shadow_without_reference(self):
        campaign_id = self._campaign("autocorrect")
        self._run(self._codex())

        campaign = get_campaign(self.workspace, campaign_id)
        self.assertEqual(campaign["status"], "shadow")
        self.assertEqual(campaign["report"]["evaluation"], "unscored")
        self.assertEqual(campaign["report"]["proposals"], [{
            "case_id": "pr-1",
            "summary": "Lire la fonction appelée avant le verdict.",
        }])

    def test_missing_native_subagent_evidence_fails_the_campaign(self):
        campaign_id = self._campaign()
        executable = self._codex(spawn=False)
        self._run(executable)

        campaign = get_campaign(self.workspace, campaign_id)
        self.assertEqual(campaign["status"], "failed")
        self.assertIsNone(campaign["report"])
        self.assertFalse(run_next_campaign(self.workspace, executable=executable, timeout=10))

    def test_cli_failure_does_not_store_raw_diagnostics(self):
        campaign_id = self._campaign()
        self._run(self._codex(exit_code=3))

        campaign = get_campaign(self.workspace, campaign_id)
        self.assertEqual(campaign["status"], "failed")
        self.assertIsNone(campaign["report"])
        self.assertNotIn(_NATIVE_PAYLOAD, json.dumps(campaign))

    def test_only_one_worker_can_claim_a_campaign(self):
        campaign_id = self._campaign()
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(claim_dashboard_run, self.workspace, 60) for _ in range(2)]
        claims = [future.result() for future in futures]
        active = [claim for claim in claims if claim is not None]
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0][0]["id"], campaign_id)
        self.assertEqual(get_campaign(self.workspace, campaign_id)["status"], "running")

    def test_expired_worker_cannot_update_abandoned_campaign(self):
        abandoned = self._campaign()
        pending = self._campaign()
        with patch("factory.dashboard.time", return_value=100):
            _, expired_token = claim_dashboard_run(self.workspace, 10)

        with patch("factory.dashboard.time", return_value=111):
            resumed, _ = claim_dashboard_run(self.workspace, 10)
            self.assertFalse(update_dashboard_run(self.workspace, abandoned, expired_token, 10))

        self.assertEqual(resumed["id"], pending)
        campaign = get_campaign(self.workspace, abandoned)
        self.assertEqual(campaign["status"], "failed")
        self.assertEqual(campaign["events"][-1]["type"], "runner_failed")
