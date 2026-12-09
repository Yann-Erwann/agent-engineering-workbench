"""Exercise immutable GitHub review inputs with a controlled REST response."""

import base64
from hashlib import sha256
import unittest
from unittest.mock import call, patch

from factory.dashboard_source import fetch_review_case, fetch_review_evidence


BASE = "1" * 40
HEAD = "2" * 40
MERGE_BASE = "3" * 40
BLOB = "4" * 40
PIN = {"repository": "example/demo", "pull_request": 42, "sha": HEAD}
PULL = {"base": {"sha": BASE}, "head": {"sha": HEAD}, "changed_files": 1,
        "title": "Review a change", "body": None}
COMPARE = {
    "base_commit": {"sha": BASE},
    "merge_base_commit": {"sha": MERGE_BASE},
    "files": [{"filename": "a.py", "status": "modified", "additions": 1, "deletions": 1,
               "patch": "@@ -1 +1 @@\n-previous\n+updated"}],
}


def _file(path: str, data: bytes) -> dict:
    return {"type": "file", "path": path, "size": len(data), "sha": BLOB,
            "content": base64.encodebytes(data).decode("ascii"), "encoding": "base64"}


class DashboardSourceTests(unittest.TestCase):
    @patch("factory.dashboard_source._gh_api")
    def test_prepares_case_using_pinned_compare_with_no_network_writes(self, gh_api):
        gh_api.side_effect = [(PULL, 100), (COMPARE, 100)]

        case = fetch_review_case(PIN, "case-1")

        self.assertEqual(case["id"], "case-1")
        self.assertEqual(case["sha"], HEAD)
        self.assertEqual(case["base_sha"], BASE)
        self.assertEqual(case["merge_base_sha"], MERGE_BASE)
        self.assertEqual(case["warnings"], [])
        self.assertEqual(case["diff"][0]["patch"], COMPARE["files"][0]["patch"])
        self.assertEqual(gh_api.call_args_list, [
            call(["--method", "GET", "repos/example/demo/pulls/42"]),
            call(["--method", "GET", f"repos/example/demo/compare/{BASE}...{HEAD}?per_page=1&page=1"]),
        ])

    @patch("factory.dashboard_source._gh_api")
    def test_stale_head_fails_before_diff_request(self, gh_api):
        gh_api.return_value = ({**PULL, "head": {"sha": MERGE_BASE}}, 100)
        with self.assertRaisesRegex(ValueError, "tête"):
            fetch_review_case(PIN, "case-1")
        self.assertEqual(gh_api.call_count, 1)

    @patch("factory.dashboard_source._gh_api")
    def test_file_list_truncation_cannot_pass_as_complete(self, gh_api):
        gh_api.side_effect = [(PULL, 100), ({**COMPARE, "files": []}, 100)]
        with self.assertRaisesRegex(ValueError, "incomplet"):
            fetch_review_case(PIN, "case-1")

    @patch("factory.dashboard_source._gh_api")
    def test_missing_and_partial_patches_are_reported(self, gh_api):
        files = [
            {**COMPARE["files"][0], "additions": 2},
            {"filename": "binary.png", "status": "added"},
        ]
        gh_api.side_effect = [({**PULL, "changed_files": 2}, 100), ({**COMPARE, "files": files}, 100)]
        case = fetch_review_case(PIN, "case-1")
        self.assertEqual(len(case["diff"]), 2)
        self.assertEqual(case["warnings"], [
            "Patch textuel incomplet pour a.py.", "Patch textuel indisponible pour binary.png.",
        ])

    @patch("factory.dashboard_source._gh_api")
    def test_evidence_requests_safe_deduplicated_paths_at_head(self, gh_api):
        name = "a dir/é#%.txt"
        data = "un résumé\n".encode("utf-8")
        gh_api.return_value = (_file(name, data), 100)

        found = fetch_review_evidence(PIN, ["../escape", "/absolute", "a//b", "a\\b", name, name])

        gh_api.assert_called_once_with([
            "--method", "GET", "--header", "Accept: application/vnd.github.object+json",
            f"repos/example/demo/contents/a%20dir/%C3%A9%23%25.txt?ref={HEAD}",
        ])
        self.assertEqual(found, [{
            "path": name, "label": name, "revision": HEAD, "sha": BLOB,
            "source": f"https://github.com/example/demo/blob/{HEAD}/a%20dir/%C3%A9%23%25.txt",
            "sha256": sha256(data).hexdigest(), "bytes": len(data), "text": data.decode("utf-8"),
        }])

    @patch("factory.dashboard_source._gh_api")
    def test_unavailable_evidence_is_skipped(self, gh_api):
        gh_api.side_effect = [
            ValueError("GitHub API request failed (HTTP 404)"),
            (_file("large.txt", b"x" * (16 * 1024 + 1)), 100),
            ({"type": "dir", "path": "directory", "entries": []}, 100),
        ]
        self.assertEqual(fetch_review_evidence(PIN, ["missing", "large.txt", "directory", "extra"]), [])
        self.assertEqual(gh_api.call_count, 3)

    @patch("factory.dashboard_source._gh_api")
    def test_systemic_evidence_failures_are_reported(self, gh_api):
        gh_api.side_effect = ValueError("GitHub API request failed (HTTP 403)")
        with self.assertRaisesRegex(ValueError, "403"):
            fetch_review_evidence(PIN, ["README.md"])
