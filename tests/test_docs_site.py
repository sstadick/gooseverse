import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from build_docs import package_guide, reference
from docs_lanes import lanes
from gooseverse.versions import MARKER, assemble_sites


class PackageDocumentation(unittest.TestCase):
    def test_guide_and_reference_keep_package_content_and_deep_links(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = "https://github.com/sstadick/goose-sample"
            base = repo + "/blob/" + "a" * 40
            (root / "README.md").write_text("# Sample\n\n## Installation\n\n[API](API.md)\n")
            guide = package_guide("goose-sample", root, base,
                                  '### goose-sample\n\nimport sample from "github.com/sstadick/goose-sample@main";',
                                  {"goose-sample": (repo, "a" * 40)},
                                  {"version": "stable-2026.4", "projects": {"goose-sample": {"ref": "v1.0.0"}}})
            self.assertIn("## Installation", guide)
            self.assertIn("[API](api/index.md)", guide)
            self.assertIn('goose-sample@v1.0.0"', guide)
            blocks = [
                ("Reader", "struct Reader { .. }", "Owns its input."),
                ("read", "fn read(r: Reader&)", "Read the next byte. Advances the offset."),
                ("read", "fn read(r: Reader&, n: i64)", "Read up to n bytes."),
            ]
            (root / "API.md").write_text("\n".join(
                f'<a id="api-{i}"></a>\n\n## `sample::{name}`\n\n[source](sample.goose#L{i})\n\n'
                f'```goose\n{sig}\n```\n\n{doc}\n' for i, (name, sig, doc) in enumerate(blocks, 1)
            ))
            dest = root / "api"
            redirects = {}
            reference("goose-sample", root, dest, base, "Sample package.", redirects)
            listing = (dest / "index.md").read_text()
            self.assertIn("## Structs", listing)
            self.assertIn("[`read`](sample/read.md) — Read the next byte.", listing)
            symbol = (dest / "sample/read.md").read_text()
            self.assertIn("## Overload 2 { #api-3 }", symbol)
            self.assertIn("[`sample::Reader`](../sample/type-Reader.md)", symbol)
            self.assertIn(f"[View overload source]({base}/sample.goose#L3)", symbol)
            self.assertEqual(redirects["goose-sample/api/sample/_index.html"], "../index.html")


class VersionedSite(unittest.TestCase):
    def test_pr_replaces_only_its_lane(self):
        sha = "a" * 40
        stable = [("stable/2026.3", "b" * 40), ("stable/2026.4", "c" * 40)]
        matrix = lanes("stable/2026.4", sha, stable, "d" * 40)
        self.assertEqual({job["version"]: job["revision"] for job in matrix["include"]}, {
            "nightly": "d" * 40, "stable-2026.3": "b" * 40,
            "stable-2026.4": sha, "stable-2026.6": "d" * 40,
        })
        matrix = lanes("main", sha, [], "d" * 40)
        self.assertEqual({job["version"]: job["revision"] for job in matrix["include"]},
                         {"nightly": sha, "stable-2026.4": sha, "stable-2026.6": sha})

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
