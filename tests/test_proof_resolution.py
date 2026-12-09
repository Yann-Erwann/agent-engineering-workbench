"""Verify automatic evidence delivery from an approved Code Mode catalogue."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / ".agents/skills/skill-workshop/scripts/code_evidence.py"
SOURCE = "https://github.com/example/library/blob/" + "a" * 40 + "/behavior.txt"


class ProofResolutionTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = self.root / "store"
        (self.store / "results").mkdir(parents=True)
        self.index = []
        self.review_packet = []
        self.first = []
        self.routes = []
        self.output = self.root / "replay.json"
        self.trace = self.root / "trace.jsonl"

    def write_json(self, path, value):
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def resource(self, identifier, content):
        relative = f"results/{identifier}.txt"
        data = content.encode()
        (self.store / relative).write_bytes(data)
        self.index.append({
            "id": identifier, "file": relative, "label": "Documentation",
            "bytes": len(data), "lines": len(data.splitlines()), "source": SOURCE,
            "sha256": sha256(data).hexdigest(),
        })

    def case(self, identifier, verdict, *, needs_evidence=False):
        self.review_packet.append({
            "id": identifier, "repository": "example/project", "pull_request": 2,
            "sha": "a" * 40, "criterion": "Vérifier le comportement.", "context": "Contexte",
            "expectation": "Cette information ne doit pas parvenir à l’agent.",
        })
        self.first.append({
            "id": identifier, "verdict": verdict, "detail": "Analyse du premier agent",
            "needs_evidence": needs_evidence, "requested_path": "/dev/null",
        })

    def run_cli(self, *args, exit_code=0, planning=False, with_store=True):
        self.write_json(self.store / "index.json", {"schema_version": 1, "resources": self.index})
        flags = {
            "--packet": self.write_json(self.root / "packet.json", self.review_packet),
            "--first": self.write_json(self.root / "first.json", {"results": self.first}),
            "--routes": self.write_json(self.root / "routes.json", self.routes),
        }
        if not planning:
            flags.update({
                "--store": self.store if with_store else self.root / "no-cache",
                "--output": self.output, "--trace": self.trace,
            })
        command = [sys.executable, str(RUNNER)]
        for flag, value in flags.items():
            command.extend((flag, str(value)))
        result = subprocess.run(command + list(args), capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, exit_code, result.stderr)
        if exit_code:
            return result
        if planning:
            return json.loads(result.stdout)
        packet = json.loads(self.output.read_text(encoding="utf-8"))
        trace = [json.loads(line) for line in self.trace.read_text(encoding="utf-8").splitlines()]
        return packet, trace

    def test_reads_only_triggered_routes_and_blinds_first_pass(self):
        self.resource("docs", "one\né\nthree\n")
        self.case("suspected", "bug")
        self.case("certain", "clear")
        self.case("flagged", "clear", needs_evidence=True)
        self.case("missing", "unknown")
        self.routes = [
            {"case_id": identifier, "id": "docs", "start": 2, "end": 2}
            for identifier in ("suspected", "certain", "flagged")
        ]
        packet, trace = self.run_cli()
        self.assertEqual([case["id"] for case in packet["cases"]], ["suspected", "flagged"])
        self.assertEqual(packet["pending"], [{"id": "missing", "reason": "no_route"}])
        self.assertEqual(packet["summary"], {
            "triggered_cases": 3, "retrieved_cases": 2, "reads": 2, "bytes": 6,
            "unresolved_cases": 1,
        })
        for case in packet["cases"]:
            self.assertFalse({"verdict", "detail", "expectation", "requested_path"} & case.keys())
            item, = case["evidence"]
            self.assertEqual(item["text"], "é\n")
            self.assertEqual(item["sha256"], sha256("é\n".encode()).hexdigest())
            self.assertEqual(item["source"], SOURCE)
        self.assertEqual(sum(event["bytes"] for event in trace), 6)
        self.assertFalse(any("text" in event for event in trace))

    def test_limits_bytes_and_reports_partial_reads(self):
        self.resource("small", "é")
        self.resource("too_long", "123")
        self.case("gap", "unknown")
        self.routes = [{"case_id": "gap", "id": key} for key in ("small", "too_long")]
        packet, trace = self.run_cli("--max-bytes", "2")
        self.assertEqual([event["id"] for event in trace], ["small"])
        self.assertEqual(packet["pending"], [{"id": "gap", "reason": "budget_exceeded"}])
        self.assertEqual(packet["summary"]["unresolved_cases"], 1)

    def test_preserves_other_cases_when_a_resource_is_unavailable(self):
        self.resource("tampered", "original")
        (self.store / "results" / "tampered.txt").write_text("modified", encoding="utf-8")
        self.resource("intact", "safe")
        self.case("first", "unknown")
        self.case("second", "unknown")
        self.routes = [{"case_id": case, "id": asset} for case, asset in (
            ("first", "tampered"), ("first", "absent"), ("second", "intact"),
        )]
        packet, trace = self.run_cli()
        self.assertEqual([event["case_id"] for event in trace], ["second"])
        self.assertEqual(packet["pending"], [
            {"id": "first", "reason": "integrity_error, resource_unavailable"},
        ])

    def test_accepts_no_reads_and_refuses_a_preexisting_trace(self):
        self.case("clear", "clear")
        packet, trace = self.run_cli(with_store=False)
        self.assertEqual(packet["cases"], [])
        self.assertEqual(trace, [])
        self.output.unlink()
        self.trace.write_text("existing", encoding="utf-8")
        self.run_cli(exit_code=2)
        self.assertEqual(self.trace.read_text(encoding="utf-8"), "existing")
        self.assertFalse(self.output.exists())

    def test_marks_an_unavailable_capture_pending(self):
        self.case("gap", "unknown")
        self.routes = [{"case_id": "gap", "id": "not_yet_captured"}]
        packet, trace = self.run_cli(with_store=False)
        self.assertEqual(packet["cases"], [])
        self.assertEqual(packet["pending"], [{"id": "gap", "reason": "resource_unavailable"}])
        self.assertEqual(trace, [])

    def test_rejects_nonapproved_route_fields_and_missing_verdicts(self):
        self.case("case", "unknown")
        self.routes = [{"case_id": "case", "id": "docs", "path": "/tmp/external"}]
        self.run_cli(exit_code=2)
        self.routes = []
        self.first = []
        self.run_cli(exit_code=2)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.trace.exists())

    def test_plans_only_triggered_routes_without_reading_sources(self):
        self.case("gap", "unknown")
        self.case("certain", "clear")
        self.case("missing", "bug")
        route = {"case_id": "gap", "id": "not_yet_captured", "start": 2}
        self.routes = [route, {"case_id": "certain", "id": "other"}]
        plan = self.run_cli("--plan", planning=True)
        self.assertEqual(plan, {
            "schema_version": 1, "requests": [route],
            "pending": [{"id": "missing", "reason": "no_route"}],
        })
        self.run_cli("--plan", exit_code=2)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.trace.exists())


if __name__ == "__main__":
    unittest.main()
