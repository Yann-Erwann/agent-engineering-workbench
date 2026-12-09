"""Exercise the installed autocorrection CLI and its managed workspace."""

import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / ".agents/skills/skill-workshop/scripts/autocorrect.py"
STABLE = "Revue fonctionnelle. Examiner chaque défaut documenté.\n"
CANDIDATE = "Revue fonctionnelle. Vérifier la preuve avant de conclure.\n"
REPEATS = 2


class AutocorrectTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.workspace = self.directory / "workbench"
        self.stable = self.directory / "stable.md"
        self.candidate = self.directory / "candidate.md"
        self.stable.write_text(STABLE, encoding="utf-8")
        self.candidate.write_text(CANDIDATE, encoding="utf-8")

    def run_cli(self, command, *args, campaign="experiment", code=0):
        arguments = [sys.executable, str(RUNNER), command, "--workspace", str(self.workspace)]
        if command != "active":
            arguments.extend(("--campaign", campaign))
        arguments.extend(str(argument) for argument in args)
        result = subprocess.run(arguments, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, code, result.stderr)
        if code == 2:
            return result.stderr
        if command == "active":
            return result.stdout
        return json.loads(result.stdout)

    def write_json(self, name, data):
        path = self.directory / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def prepare(self, campaign="experiment", *, init=True, two_holdout_repos=True):
        specimens = [
            ("incident", "incident", "fixture", "example/fixtures", "clear"),
            ("positive-control", "control", "fixture", "example/fixtures", "bug"),
            ("held-negative", "holdout", "github", "example/service", "clear"),
            ("held-positive", "holdout", "github",
             "example/worker" if two_holdout_repos else "example/service", "bug"),
        ]
        packet = []
        reference = []
        for number, (identifier, split, kind, repo, expectation) in enumerate(specimens, 1):
            packet.append({
                "id": identifier,
                "repository": repo,
                "pull_request": number,
                "sha": f"{number:040x}",
                "split": split,
                "kind": kind,
                "criterion": "Vérifier la condition de la régression.",
                "context": f"Contexte de revue pour {identifier}.",
            })
            reference.append({
                "id": identifier,
                "expectation": expectation,
                "evidence": {
                    "verifier": "independent-verifier",
                    "source": "Cas isolé avec résultat attendu.",
                    "detail": f"Résultat vérifié pour {identifier}.",
                },
            })
        arguments = [
            "--candidate", self.candidate,
            "--packet", self.write_json(f"{campaign}-packet.json", packet),
            "--reference", self.write_json(f"{campaign}-reference.json", reference),
            "--repeats", str(REPEATS),
        ]
        if init:
            arguments.extend(("--stable", self.stable))
        return self.run_cli("prepare", *arguments, campaign=campaign)

    def replays(self, campaign="experiment", *, overrides=None):
        verdicts = {
            "incident": "clear",
            "positive-control": "bug",
            "held-negative": "clear",
            "held-positive": "bug",
        }
        inputs = {mode: self.run_cli("input", "--mode", mode, campaign=campaign)
                  for mode in ("before", "after")}
        self.assertEqual(inputs["before"]["packet_sha256"], inputs["after"]["packet_sha256"])
        runs = []
        for mode, payload in inputs.items():
            for replay in range(1, REPEATS + 1):
                results = {**verdicts}
                if mode == "before":
                    results["incident"] = "bug"
                for (target_mode, target_replay, identifier), verdict in (overrides or {}).items():
                    if (mode, replay) == (target_mode, target_replay):
                        results[identifier] = verdict
                runs.append({
                    "mode": mode,
                    "replay": replay,
                    "reviewer": f"{mode}-{replay}",
                    "packet_sha256": payload["packet_sha256"],
                    "skill_sha256": payload["skill_sha256"],
                    "results": [
                        {"id": identifier, "verdict": verdict, "detail": "Condition examinée."}
                        for identifier, verdict in results.items()
                    ],
                })
        return runs

    def evaluate(self, runs, *, campaign="experiment", code=0):
        path = self.write_json(f"{campaign}-runs.json", runs)
        return self.run_cli("evaluate", "--runs", path, campaign=campaign, code=code)

    def audit(self, candidate, campaign="experiment"):
        finding = {
            "repository": "example/audited",
            "pull_request": 37,
            "sha": "a" * 40,
            "criterion": "Cas silencieux sélectionné après promotion.",
            "reviewer": "audit-reviewer",
            "skill_sha256": candidate,
            "verdict": "clear",
            "expectation": "bug",
            "evidence": {
                "verifier": "audit-verifier",
                "source": "Test correctif indépendant.",
                "detail": "Le résultat attendu diffère du cas observé.",
            },
        }
        path = self.write_json(f"{campaign}-audit.json", finding)
        return self.run_cli("audit", "--finding", path, campaign=campaign)

    def test_promotes_only_after_paired_blind_replays(self):
        prepared = self.prepare()
        self.assertEqual(prepared["status"], "prepared")
        self.assertEqual(self.run_cli("active"), STABLE)

        payload = self.run_cli("input", "--mode", "after")
        self.assertEqual(payload["guidance"], CANDIDATE)
        for case in payload["cases"]:
            self.assertTrue({"evidence", "expectation", "split", "kind"}.isdisjoint(case))

        runs = self.replays()
        report = self.evaluate(runs)
        self.assertEqual(report["status"], "promoted")
        self.assertEqual(report["summary"]["pull_requests"], 2)
        self.assertEqual(report["summary"]["repositories"], 2)
        self.assertEqual(report["summary"]["before"]["false_alerts"], REPEATS)
        self.assertEqual(report["summary"]["after"]["false_alerts"], 0)
        self.assertEqual(report["summary"]["after"]["detected"], 2 * REPEATS)
        self.assertEqual(report["summary"]["after"]["missed"], 0)
        self.assertTrue(all(rule["passed"] for rule in report["rules"]))
        self.assertEqual(self.run_cli("active"), CANDIDATE)
        self.assertEqual(self.evaluate(runs), report)
        self.assertEqual(self.prepare(), report)

    def test_candidate_remains_in_shadow_when_incident_does_not_recur(self):
        self.prepare()
        runs = self.replays(overrides={
            ("before", replay, "incident"): "clear" for replay in range(1, REPEATS + 1)
        })
        report = self.evaluate(runs, code=1)
        self.assertEqual(report["status"], "shadow")
        self.assertEqual(report["summary"]["after"]["false_alerts"], 0)
        self.assertEqual(report["summary"]["after"]["missed"], 0)
        self.assertEqual([rule["id"] for rule in report["rules"] if not rule["passed"]],
                         ["incident_reproduced"])
        self.assertEqual(self.run_cli("active"), STABLE)

    def test_rejects_repeated_false_alert_or_single_missed_bug(self):
        for label, case, verdict, rule in (
            ("false-alert", "incident", "bug", "no_false_alert"),
            ("missed-bug", "positive-control", "unknown", "no_known_miss"),
        ):
            with self.subTest(case=case):
                self.prepare(label)
                runs = self.replays(label, overrides={("after", 2, case): verdict})
                report = self.evaluate(runs, campaign=label, code=1)
                self.assertEqual(report["status"], "rejected")
                self.assertIn(rule, {item["id"] for item in report["rules"] if not item["passed"]})
                self.assertEqual(self.run_cli("active"), STABLE)

    def test_insufficient_external_sample_stays_in_shadow(self):
        self.prepare(two_holdout_repos=False)
        report = self.evaluate(self.replays(), code=1)
        self.assertEqual(report["status"], "shadow")
        self.assertIn("real_holdout", {rule["id"] for rule in report["rules"] if not rule["passed"]})
        self.assertEqual(self.run_cli("active"), STABLE)

    def test_rejects_wrong_fingerprint_or_nonindependent_agent(self):
        self.prepare()
        runs = self.replays()
        mutations = (
            ("packet_sha256", "0" * 64, "empreintes"),
            ("skill_sha256", "0" * 64, "empreintes"),
            ("reviewer", runs[1]["reviewer"], "sous-agent distinct"),
            ("reviewer", "INDEPENDENT-VERIFIER", "sous-agent distinct"),
        )
        for field, value, message in mutations:
            with self.subTest(field=field, value=value):
                invalid = copy.deepcopy(runs)
                invalid[0][field] = value
                self.assertIn(message, self.evaluate(invalid, code=2))
                self.assertEqual(self.run_cli("report")["status"], "prepared")
        self.assertEqual(self.evaluate(runs)["status"], "promoted")

    def test_confirmed_audit_rolls_back_once(self):
        prepared = self.prepare()
        promoted = self.evaluate(self.replays())
        rolled_back = self.audit(promoted["candidate"])
        self.assertEqual(rolled_back["status"], "rolled_back")
        self.assertEqual(rolled_back["active_version"], prepared["stable_version"])
        self.assertEqual(self.run_cli("active"), STABLE)
        self.assertEqual(rolled_back["events"][-1]["revision"]["pull_request"], 37)
        self.assertEqual(self.audit(promoted["candidate"]), rolled_back)

    def test_stale_audit_does_not_restore_an_older_active_version(self):
        self.prepare()
        first = self.evaluate(self.replays())
        next_guidance = CANDIDATE + "Rejouer les cas frontières.\n"
        self.candidate.write_text(next_guidance, encoding="utf-8")
        self.prepare("next", init=False)
        second = self.evaluate(self.replays("next"), campaign="next")

        audited = self.audit(first["candidate"])
        self.assertEqual(audited["active_version"], second["candidate"])
        self.assertEqual(audited["events"][-1]["type"], "audit")
        self.assertEqual(self.run_cli("active"), next_guidance)


if __name__ == "__main__":
    unittest.main()
