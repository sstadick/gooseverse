"""Exercise synchronization and immutable tags against throwaway local Git remotes."""

import json
import os
from pathlib import Path
from contextlib import chdir
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from tag import publish
from workspace import editable, git, resolve


class Workspace(unittest.TestCase):
    def test_sync_preserves_work_and_tags_recover_exact_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote = root / "remote.git"
            git("init", "-q", "--bare", "--initial-branch=main", str(remote))
            upstream = root / "upstream"
            git("clone", "-q", str(remote), str(upstream))
            identity = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
                        "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}
            with patch.dict(os.environ, identity):
                testfile = upstream / "test.goose"
                testfile.write_text("first\n")
                git("add", ".", cwd=upstream)
                git("commit", "-qm", "first", cwd=upstream)
                git("tag", "-a", "v1.9.0", "-m", "first", cwd=upstream)
                git("push", "-q", "--tags", "origin", "main", cwd=upstream)
                url = remote.as_uri()
                local = editable(root, "goose-test", url, update=True)
                first = git("rev-parse", "HEAD", cwd=local)
                testfile.write_text("second\n")
                git("commit", "-qam", "second", cwd=upstream)
                git("tag", "v1.10.0", cwd=upstream)
                git("push", "-q", "--tags", "origin", "main", cwd=upstream)
                second = git("rev-parse", "HEAD", cwd=upstream)
                self.assertEqual(resolve(url, "stable-2026.4"), {"ref": "v1.10.0", "commit": second})
                (local / "test.goose").write_text("in progress\n")
                editable(root, "goose-test", url, update=True)
                self.assertEqual(git("rev-parse", "HEAD", cwd=local), first)
                self.assertEqual((local / "test.goose").read_text(), "in progress\n")
                git("restore", "test.goose", cwd=local)
                git("switch", "-qc", "topic", cwd=local)
                editable(root, "goose-test", url, update=True)
                self.assertEqual(git("rev-parse", "HEAD", cwd=local), first)
                git("switch", "-q", "main", cwd=local)
                editable(root, "goose-test", url, update=True)
                self.assertEqual(git("rev-parse", "HEAD", cwd=local), second)
                record = {"workspace": second, "projects": {"goose-test": {"ref": "main", "commit": second}}}
                with chdir(local):
                    publish("nightly-test", second, record, False)
                    publish("nightly-test", second, dict(record, compiler=first), False)
                annotation = git("--git-dir", str(remote), "for-each-ref", "--format=%(contents)", "refs/tags/nightly-test")
                self.assertEqual(json.loads(annotation), record)


if __name__ == "__main__":
    unittest.main()
