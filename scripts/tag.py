"""Publish an immutable annotated workspace tag containing the tested package revisions."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import tempfile

from workspace import git, load_snapshot


def publish(tag, sha, record, stable):
    ref = "refs/tags/" + tag
    message = json.dumps(record, indent=2, sort_keys=True) + "\n"

    def existing():
        if not git("ls-remote", "--refs", "origin", ref):
            return False
        git("fetch", "--quiet", "--no-tags", "origin", ref)
        if git("cat-file", "-t", "FETCH_HEAD") != "tag" or git("rev-parse", "FETCH_HEAD^{commit}") != sha:
            raise ValueError(f"{tag} already names another object")
        old = json.loads(git("cat-file", "-p", "FETCH_HEAD").split("\n\n", 1)[1])
        if old != record:
            if stable:
                raise ValueError(f"{tag} already records different package revisions")
            print(f"{tag} retains the first passing package snapshot of this workspace commit.")
        return True

    if not existing():
        # Create the tag object without overwriting an existing local or remote ref.
        tagger = git("var", "GIT_COMMITTER_IDENT")
        data = f"object {sha}\ntype commit\ntag {tag}\ntagger {tagger}\n\n{message}"
        oid = subprocess.check_output(["git", "mktag"], input=data, text=True).strip()
        pushed = subprocess.run(["git", "push", "origin", f"{oid}:{ref}"])
        if pushed.returncode and not existing():
            pushed.check_returncode()
    if stable:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workspace.json"
            path.write_text(message)
            present = subprocess.run(["gh", "release", "view", tag], capture_output=True)
            if present.returncode:
                subprocess.run(["gh", "release", "create", tag, "--verify-tag", "--title", tag,
                                "--generate-notes", str(path)], check=True)
    print(f"{tag} -> {sha}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--records", type=Path, required=True)
    parser.add_argument("--release", default="")
    args = parser.parse_args()
    sha = git("rev-parse", "--verify", args.revision + "^{commit}")
    stable = args.branch.startswith("stable/")
    if args.branch == "main" and not args.release:
        timestamp = int(git("show", "-s", "--format=%ct", sha))
        date = datetime.fromtimestamp(timestamp, timezone.utc).date()
        tag, version = f"nightly-{date}-{sha[:7]}", "nightly"
    elif stable and re.fullmatch(r"stable/\d{4}\.\d+", args.branch):
        series = args.branch[7:]
        if not re.fullmatch(rf"goose-{re.escape(series)}-r[1-9]\d*", args.release):
            parser.error(f"release must be goose-{series}-rN on {args.branch}")
        tag, version = args.release, "stable-" + series
    else:
        parser.error("nightly tags use main and stable releases use stable/YYYY.N")
    path = args.records / ("sources-" + version) / "workspace.json"
    record = load_snapshot(Path.cwd(), path)
    if record["workspace"] != sha or record["version"] != version:
        parser.error("workspace snapshot and release target disagree")
    publish(tag, sha, record, stable)


if __name__ == "__main__":
    main()
