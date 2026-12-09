"""Exercise the blinded replay merge and its benchmark scoring."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / ".agents/skills/skill-workshop/scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    from code_evidence_review import compare, merge


def result(identifier, verdict, **extra):
    return {"id": identifier, "verdict": verdict, "detail": "Constat de revue.", **extra}


class ProofReviewTests(unittest.TestCase):
    def setUp(self):
        self.first = {"results": [result("untouched", "clear"), result("replayed", "bug"),
                                  result("missing", "bug", needs_evidence=True)]}
        self.proof = {"id": "source", "source": "https://example.com/v1/source", "bytes": 20}
        self.summary = {"triggered_cases": 2, "retrieved_cases": 1, "reads": 1,
                        "bytes": 20, "unresolved_cases": 1}
        self.resolved = {
            "schema_version": 1,
            "cases": [{"id": "replayed", "evidence": [{**self.proof, "text": "Contenu de la preuve"}]}],
            "pending": [{"id": "missing", "reason": "resource_unavailable"}],
            "summary": self.summary,
        }

    def test_merge_keeps_untouched_verdicts_and_missing_proof_open(self):
        original = deepcopy(self.first)
        second = result("replayed", "clear")
        merged = merge(self.first, self.resolved, {"results": [second]})
        self.assertEqual(self.first, original)
        untouched, replayed, missing = merged["results"]
        self.assertEqual(untouched, original["results"][0])
        self.assertEqual(replayed, {**second, "resources": [self.proof]})
        self.assertEqual(missing["verdict"], "unknown")
        self.assertIn("resource_unavailable", missing["detail"])
        self.assertEqual(merged["retrieval"], self.summary)
        self.assertEqual(merged["pending"], self.resolved["pending"])

    def test_replay_must_cover_exactly_the_cases_that_received_proof(self):
        for replay in ([], [result("replayed", "clear"), result("missing", "bug")]):
            with self.subTest(replayed=[item["id"] for item in replay]):
                with self.assertRaisesRegex(ValueError, "exactement les cas"):
                    merge(self.first, self.resolved, {"results": replay})

    def test_compare_separates_false_alerts_misses_and_second_pass_control(self):
        packet = [
            {"id": identifier, "repository": f"example/{identifier}", "pull_request": 3,
             "sha": "b" * 40, "criterion": "Vérifier la régression."}
            for identifier in ("negative", "positive")
        ]
        reference = [
            {"id": identifier, "expectation": verdict,
             "evidence": {"verifier": "Independent", "source": "Diagnostic local", "detail": "Lié au SHA."}}
            for identifier, verdict in (("negative", "clear"), ("positive", "bug"))
        ]
        pair = {
            "before": {"reviewer": "Before", "results": [result("negative", " bug "), result("positive", "clear")]},
            "after": {"reviewer": "After", "retrieval": self.summary,
                      "results": [result("negative", "clear"), result("positive", "bug")]},
            "reread_without_evidence": {"reviewer": "Control",
                                        "results": [result("negative", "bug"), result("positive", "unknown")]},
        }
        report = compare(packet, reference, [pair], "benchmark")
        self.assertEqual(report["summary"], {
            "pull_requests": 2, "repositories": 2, "known_bugs": 1,
            "before": {"false_alerts": 1, "detected": 0, "missed": 1, "indeterminate": 0},
            "after": {"false_alerts": 0, "detected": 1, "missed": 0, "indeterminate": 0},
            "reread_without_evidence": {"false_alerts": 1, "detected": 0, "missed": 1, "indeterminate": 1},
        })
        self.assertEqual(report["retrieval"], self.summary)
        for reviewer in ("bEfOrE", "independent"):
            with self.subTest(reviewer=reviewer):
                pair["after"]["reviewer"] = reviewer
                with self.assertRaisesRegex(ValueError, "un seul passage"):
                    compare(packet, reference, [pair], "benchmark")


if __name__ == "__main__":
    unittest.main()
