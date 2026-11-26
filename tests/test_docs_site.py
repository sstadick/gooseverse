import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from docs_lanes import lanes
from gooseverse.versions import MARKER, assemble_sites


class VersionedSite(unittest.TestCase):
    def test_pr_replaces_only_its_lane(self):
        sha = "a" * 40
        stable = [("stable/2026.3", "b" * 40), ("stable/2026.4", "c" * 40)]
        matrix = lanes("stable/2026.4", sha, stable, "d" * 40)
        self.assertEqual({job["version"]: job["revision"] for job in matrix["include"]},
                         {"nightly": "d" * 40, "stable-2026.3": "b" * 40, "stable-2026.4": sha})
        self.assertEqual(lanes("main", sha, [], "d" * 40)["include"][0]["revision"], sha)

    def test_assembly_keeps_page_urls_and_preserves_previous_output_on_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sources = {lane: root / lane for lane in ("nightly", "stable-2026.4")}
            for lane, path in sources.items():
                (path / "package").mkdir(parents=True)
                (path / MARKER).touch()
                (path / "index.html").write_text(lane)
                (path / "package/symbol.html").write_text(lane)
            output = root / "site"
            assemble_sites(sources, output)
            self.assertEqual(json.loads((output / "versions.json").read_text())[1]["title"], "Stable (Goose 2026.4)")
            self.assertEqual((output / "stable-2026.4/package/symbol.html").read_text(), "stable-2026.4")
            redirect = (output / "package/symbol.html").read_text()
            self.assertIn("../nightly/package/symbol.html", redirect)
            self.assertIn("location.search + location.hash", redirect)
            (sources["nightly"] / MARKER).unlink()
            with self.assertRaises(ValueError):
                assemble_sites(sources, output)
            self.assertEqual((output / "package/symbol.html").read_text(), redirect)


if __name__ == "__main__":
    unittest.main()
