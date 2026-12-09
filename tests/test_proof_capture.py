"""Exercise the local Code Mode capture entry points."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / ".agents/skills/skill-workshop/scripts"


class ProofCaptureTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = self.root / "store"
        self.manifest = self.root / "manifest.json"
        self.source = b"first line\r\npreuve: \xc3\xa9\nlast line"
        (self.root / "inputs").mkdir()
        (self.root / "inputs/fixture.txt").write_bytes(self.source)
        self.entry = {
            "id": "fixture", "label": "Source de référence", "path": "inputs/fixture.txt",
            "source": "https://example.com/v1.0/fixture.txt",
        }

    def capture(self, *args, status=0):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "code_capture.py"), *map(str, args), "--output", str(self.store)],
            capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, status, result.stderr.decode())
        return result

    def write_manifest(self, entries):
        self.manifest.write_text(json.dumps(entries), encoding="utf-8")

    def resource(self):
        index = json.loads((self.store / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(index["schema_version"], 1)
        self.assertEqual(len(index["resources"]), 1)
        return index["resources"][0]

    def test_import_preserves_exact_source_bytes_and_provenance(self):
        self.write_manifest([self.entry])
        self.capture("--snapshots", self.manifest)
        self.assertEqual(self.resource(), {
            "id": "fixture", "label": "Source de référence", "operation": "snapshot",
            "source": self.entry["source"], "file": "results/fixture.txt", "lines": 3,
            "bytes": len(self.source), "sha256": hashlib.sha256(self.source).hexdigest(),
        })
        self.assertEqual((self.store / "results/fixture.txt").read_bytes(), self.source)
        index = (self.store / "index.json").read_bytes()
        self.capture("--snapshots", self.manifest, status=2)
        self.assertEqual((self.store / "index.json").read_bytes(), index)

    def test_invalid_metadata_cannot_publish_a_partial_store(self):
        variants = [
            {"path": "../other.txt"}, {"path": str(self.root / "inputs/fixture.txt")},
            {"source": "http://example.com/file"}, {"source": "https://name@example.com/file"},
            {"source": "https:///file"}, {"revision": "extra"},
        ]
        for variant in variants:
            with self.subTest(variant=variant):
                self.write_manifest([self.entry, {**self.entry, "id": "other", **variant}])
                self.capture("--snapshots", self.manifest, status=2)
                self.assertFalse(self.store.exists())

    def test_invalid_text_and_oversized_content_cannot_publish_a_partial_store(self):
        content = self.root / "invalid.txt"
        self.write_manifest([self.entry, {**self.entry, "id": "other", "path": "invalid.txt"}])
        for data in (b"\xff", b"\x00", b"a" * (256 * 1024 + 1)):
            with self.subTest(size=len(data)):
                content.write_bytes(data)
                self.capture("--snapshots", self.manifest, status=2)
                self.assertFalse(self.store.exists())

    def test_symlinked_source_is_rejected(self):
        try:
            (self.root / "alias").symlink_to(self.root / "inputs", target_is_directory=True)
        except (NotImplementedError, OSError):
            self.skipTest("Symbolic links unavailable")
        self.write_manifest([{**self.entry, "path": "alias/fixture.txt"}])
        self.capture("--snapshots", self.manifest, status=2)
        self.assertFalse(self.store.exists())

    @unittest.skipUnless(shutil.which("git"), "Git is required for repository capture")
    def test_existing_git_capture_keeps_its_schema(self):
        def git(*args):
            return subprocess.check_output(["git", "-C", str(self.root), *args], stderr=subprocess.PIPE)

        git("init", "-q")
        git("add", "inputs/fixture.txt")
        git("-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false",
            "commit", "-qm", "Capture fixture")
        revision = git("rev-parse", "HEAD").decode().strip()
        request = {
            "id": "fixture", "label": "Source Git", "operation": "show",
            "path": "inputs/fixture.txt", "revision": revision,
        }
        self.write_manifest([request])
        self.capture("--repo", self.root, "--requests", self.manifest)
        data = git("cat-file", "blob", f"{revision}:inputs/fixture.txt")
        self.assertEqual(self.resource(), {
            **request, "bytes": len(data), "lines": 3, "file": "results/fixture.txt",
        })
        self.assertEqual((self.store / "results/fixture.txt").read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
