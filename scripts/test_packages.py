"""Run each project's native test entry points against its workspace dependencies."""

import argparse
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

import yaml

from workspace import catalog, checkout, clone, load_snapshot

ROOT = Path(__file__).resolve().parents[1]


def perbase(project):
    oracle = os.environ.get("PERBASE") or shutil.which("perbase")
    if not oracle:
        # Perbase owns the choice of Rust oracle for its differential tests.
        workflow = yaml.safe_load((project / ".github/workflows/ci.yml").read_text())
        refs = {step["with"]["ref"] for job in workflow["jobs"].values() for step in job.get("steps", [])
                if step.get("with", {}).get("repository") == "sstadick/perbase"}
        if len(refs) != 1 or not re.fullmatch(r"[0-9a-f]{40}", revision := refs.pop()):
            raise ValueError("Expected one pinned sstadick/perbase oracle in the package CI")
        repo = ROOT / "target/oracles/perbase" / revision
        if not repo.exists():
            clone("https://github.com/sstadick/perbase", repo, revision)
        subprocess.run(["cargo", "+1.98.1", "build", "--locked", "--release"], cwd=repo, check=True)
        oracle = repo / "target/release/perbase"
    for flags, binary in (([], "goose-perbase"), (["--check"], "goose-perbase-check")):
        subprocess.run([sys.executable, "scripts/build.py", *flags], cwd=project, check=True)
        subprocess.run([sys.executable, "tests/run.py", "--perbase", oracle,
                        "--goose", "build/" + binary], cwd=project, check=True)


def main():
    suites = {
        "goose-bgzf": [["tests/run.py"]],
        "goose-bio": [["tests/run.py", "--cc", "clang"]],
        "goose-bitvec": [["tests/run.py"]],
        "goose-bstr": [["tests/run.py", "--cc", "clang"], ["tests/differential.py"]],
        "goose-deflate": [["tests/run.py", "--cc", "clang"]],
        "goose-doc": [["tests/run.py", "--cc", "clang"]],
        "goose-io": [["tests/run.py", "--cc", "clang"]],
        "goose-opts": [["test/run.py", "--cc", "clang", "--zsh", "zsh"]],
        "goose-raylib": [["tools/generate.py", "--check"], ["tests/run.py"]],
        "goose-seqair": [["tests/checkfree.py"], ["tests/run.py", "--native-only", "--cc", "clang"],
                         ["tests/native_simd.py", "--sanitize"]],
        "goose-simd": [["test/run.py", "--cc", "clang"]],
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("projects", nargs="*", metavar="PROJECT")
    parser.add_argument("--graphics", action="store_true", help="include rendering tests on a display")
    parser.add_argument("--snapshot", type=Path, help="test an exact set of public revisions")
    args = parser.parse_args()
    record = load_snapshot(ROOT, args.snapshot) if args.snapshot else None
    projects = catalog(ROOT)
    if set(projects) != {*suites, "goose-perbase"}:
        raise ValueError("Update package test entry points for the public catalog")
    if args.graphics:
        suites["goose-raylib"][-1].append("--graphics")
    for name in args.projects or [*suites, "goose-perbase"]:
        if name not in projects:
            parser.error(f"unknown project: {name}")
        project = checkout(ROOT, name, projects[name][0], record)
        print(f"Testing {name} in {project}", flush=True)
        if name == "goose-perbase":
            perbase(project)
        else:
            for command in suites[name]:
                # Seqair added a transitive checkfree suite after its v0.4.0 release.
                if name == "goose-seqair" and command == ["tests/checkfree.py"] and not (project / command[0]).exists():
                    continue
                subprocess.run([sys.executable, *command], cwd=project, check=True)


if __name__ == "__main__":
    main()
