#!/usr/bin/env python3
"""Execute the README's complete programs against current package branches."""

import argparse
import sys
import os
from pathlib import Path
import re
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from workspace import catalog, editable, load_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", nargs="+", default=["gcc", "clang"],
                        help="Native compilers to test (default: gcc clang); TinyCC always runs.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--local", action="store_true", help="use the editable checkouts, including uncommitted changes")
    mode.add_argument("--snapshot", type=Path, help="use the exact public commits in a workspace snapshot")
    args = parser.parse_args()
    fetch_flags = ["--offline"] if args.local else []
    record = load_snapshot(ROOT, args.snapshot) if args.snapshot else None
    readme = ROOT / "README.md"
    examples = re.findall(r"^```goose\n(.*?)^```$", readme.read_text(), re.M | re.S)
    if not examples:
        raise SystemExit("README.md contains no Goose examples")
    goose = os.environ.get("GOOSE", "goose")
    subprocess.run([goose, "--version"], check=True)
    with tempfile.TemporaryDirectory(prefix="gooseverse-") as directory:
        root = Path(directory)
        env = dict(os.environ, GOOSE_HOME=str(root / "packages"))
        if args.local:
            # Goose resolves a branch in GOOSE_HOME/pkg/<host>/<owner>/<repo>/<ref>.
            # Overlay only @main in this temporary cache. The import identities stay
            # intact so the compiler still checks the actual transitive requirements.
            for name, (url, _) in catalog(ROOT).items():
                path = editable(ROOT, name, url)
                cached = Path(env["GOOSE_HOME"]) / "pkg/github.com/sstadick" / name / "main"
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.symlink_to(path, target_is_directory=True)
        for index, code in enumerate(examples, 1):
            if record:
                for name, project in record["projects"].items():
                    code = code.replace(f"github.com/sstadick/{name}@main", f"github.com/sstadick/{name}@{project['commit']}")
            work = root / str(index)
            work.mkdir()
            source = work / "main.goose"
            source.write_text(code)
            print(f"Example {index}: TinyCC, {', '.join(args.cc)}", flush=True)
            subprocess.run([goose, "run", str(source), "--debug", *fetch_flags],
                           cwd=work, env=env, check=True, timeout=180)
            for cc in args.cc:
                executable = work / f"example-{cc}"
                subprocess.run([goose, "build", str(source), "--debug", "-O2", *fetch_flags,
                                "--cc", cc, "-o", str(executable)],
                               cwd=work, env=env, check=True, timeout=180)
                subprocess.run([str(executable)], cwd=work, env=env,
                               check=True, timeout=30)
    print(f"Passed {len(examples)} examples on TinyCC and {', '.join(args.cc)}.")


if __name__ == "__main__":
    main()
