"""Select the push or PR revision for its lane and include every published stable branch."""

import argparse
import json
import re
import subprocess


def lanes(branch, revision, stable_branches, nightly):
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected a full commit SHA")
    stable = dict(stable_branches)
    if branch.startswith("stable/"):
        stable[branch] = revision
    else:
        nightly = revision
    # The current catalog can document the initial release before its maintenance
    # branch is cut. A published stable branch always supplies its own catalog.
    stable.setdefault("stable/2026.4", nightly)
    result = [{"version": "nightly", "branch": "main", "revision": nightly}]
    for name, sha in sorted(stable.items()):
        if not re.fullmatch(r"stable/\d{4}\.\d+", name):
            raise ValueError(f"Expected stable/YYYY.N: {name}")
        result.append({"version": name.replace("/", "-"), "branch": name, "revision": sha})
    return {"include": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("branch")
    parser.add_argument("revision")
    args = parser.parse_args()
    refs = subprocess.check_output(
        ["git", "for-each-ref", "--format=%(refname:lstrip=3) %(objectname)",
         "refs/remotes/origin/stable/"], text=True)
    nightly = subprocess.check_output(["git", "rev-parse", "refs/remotes/origin/main"], text=True).strip()
    print(json.dumps(lanes(args.branch, args.revision, (line.split() for line in refs.splitlines()), nightly)))


if __name__ == "__main__":
    main()
