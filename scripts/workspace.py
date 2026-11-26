"""Discover the public projects in README.md, synchronize editable clones and record tested revisions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
import tempfile

from toolchain import default_lane, revision

ROOT = Path(__file__).resolve().parents[1]
ROW = re.compile(r"^\| \[(goose-[\w-]+)\]\((https://github\.com/sstadick/\1)\) \| ([^|]+) \|", re.M)
STABLE = re.compile(r"stable-(\d{4}\.\d+)")
RELEASE = re.compile(r"refs/tags/(v(\d+)\.(\d+)\.(\d+))")


def catalog(root):
    rows = ROW.findall((root / "README.md").read_text())
    if not rows or len(set(name for name, _, _ in rows)) != len(rows):
        raise ValueError("Expected unique public package rows in README.md")
    return {name: (url, description.strip()) for name, url, description in rows}


def git(*args, cwd=None):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def working_path(root, name):
    return root / ("bins" if name == "goose-perbase" else "packages") / name


def check_origin(path, url):
    origin = git("remote", "get-url", "origin", cwd=path)
    if origin.removesuffix(".git").replace("git@github.com:", "https://github.com/") != url.removesuffix(".git"):
        raise ValueError(f"{path}: expected origin {url}, found {origin}")


def clone(url, path, revision=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".checkout-", dir=path.parent) as temp:
        stage = Path(temp) / "repo"
        if revision:
            git("init", "-q", str(stage))
            git("remote", "add", "origin", url, cwd=stage)
            git("fetch", "-q", "--depth=1", "origin", revision, cwd=stage)
            git("checkout", "-q", "--detach", revision, cwd=stage)
        else:
            git("clone", "-q", "--branch", "main", url, str(stage))
        try:
            stage.rename(path)
        except OSError:
            if not path.is_dir():
                raise
            check_origin(path, url)


def editable(root, name, url, update=False):
    path = working_path(root, name)
    if not path.exists():
        clone(url, path)
    check_origin(path, url)
    if update:
        git("fetch", "-q", "origin", "main", cwd=path)
        branch = git("branch", "--show-current", cwd=path)
        if branch != "main" or git("status", "--porcelain", cwd=path):
            print(f"{name}: kept working checkout ({branch or 'detached HEAD'})", flush=True)
        else:
            git("merge", "--ff-only", "refs/remotes/origin/main", cwd=path)
    return path


def resolve(url, version):
    if version == "nightly":
        ref = git("ls-remote", "--exit-code", url, "refs/heads/main")
        return {"ref": "main", "commit": ref.split()[0]}
    if not STABLE.fullmatch(version):
        raise ValueError(f"Invalid compiler lane: {version}")
    refs = {ref: sha for sha, ref in (line.split() for line in git("ls-remote", "--tags", url).splitlines())}
    releases = [m for ref in refs if (m := RELEASE.fullmatch(ref))]
    if not releases:
        raise ValueError(f"{url}: no published vMAJOR.MINOR.PATCH tag")
    latest = max(releases, key=lambda m: tuple(map(int, m.groups()[1:])))
    return {"ref": latest[1], "commit": refs.get(latest[0] + "^{}", refs[latest[0]])}


def snapshot(root, version):
    projects = catalog(root)
    with ThreadPoolExecutor(max_workers=6) as pool:
        refs = pool.map(lambda name: resolve(projects[name][0], version), projects)
        return {"workspace": git("rev-parse", "HEAD", cwd=root), "compiler": revision(root, version),
                "version": version, "projects": dict(zip(projects, refs))}


def load_snapshot(root, path):
    record = json.loads(path.read_text())
    if (set(record["projects"]) != set(catalog(root)) or
        record["workspace"] != git("rev-parse", "HEAD", cwd=root) or
        record["compiler"] != revision(root, record["version"])):
        raise ValueError(f"{path}: snapshot belongs to a different workspace or compiler")
    for project in record["projects"].values():
        if not re.fullmatch(r"[0-9a-f]{40}", project["commit"]):
            raise ValueError(f"{path}: expected full package commit hashes")
    return record


def checkout(root, name, url, record=None):
    if not record:
        return editable(root, name, url)
    revision = record["projects"][name]["commit"]
    path = root / "target/sources" / record["version"] / name / revision
    if not path.exists():
        clone(url, path, revision)
    check_origin(path, url)
    if git("rev-parse", "HEAD", cwd=path) != revision or git("status", "--porcelain", "--untracked-files=no", cwd=path):
        raise ValueError(f"{path}: frozen source differs from {revision}")
    return path


def dependencies(root, projects):
    """Show the refs actually declared by the working copies, including pending edits."""
    imports = re.compile(r'^\s*import\s+\w+\s+from\s+"(?:https://)?(?:github.com/)?sstadick/(goose-[\w-]+)@([^"]+)";')
    latest = {}
    for name in projects:
        path = working_path(root, name)
        if not path.is_dir():
            raise SystemExit(f"Missing {name}. Run pixi run sync first.")
        tags = git("tag", "--list", "v*", "--sort=-v:refname", cwd=path).splitlines()
        latest[name] = next((tag for tag in tags if RELEASE.fullmatch("refs/tags/" + tag)), "")
    for name in projects:
        path = working_path(root, name)
        files = git("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.goose", cwd=path)
        declared = {}
        for filename in sorted(filter(None, files.split("\0")), key=lambda f: (f.count("/"), f)):
            source = path / filename
            if not source.is_file() or "vendor" in Path(filename).parts:
                continue
            for line_number, line in enumerate(source.read_text().splitlines(), 1):
                match = imports.match(line)
                if match and match[1] in projects:
                    declared.setdefault(match.groups(), f"{filename}:{line_number}")
        for (dependency, ref), location in sorted(declared.items()):
            tag = latest[dependency]
            comparison = f" (newest fetched tag {tag})" if tag and ref != tag else ""
            print(f"{name} → {dependency}@{ref}{comparison}  {location}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("sync", "status", "deps"):
        sub.add_parser(cmd)
    snap = sub.add_parser("snapshot")
    snap.add_argument("--version", default=default_lane(ROOT))
    snap.add_argument("--output", type=Path, default=Path("target/workspace.json"))
    args = parser.parse_args()
    if args.command == "snapshot":
        record = snapshot(ROOT, args.version)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(record, indent=2) + "\n")
        print(args.output)
        return
    if args.command == "deps":
        dependencies(ROOT, catalog(ROOT))
        return
    errors = []
    for name, (url, _) in catalog(ROOT).items():
        try:
            path = working_path(ROOT, name)
            if args.command == "sync":
                path = editable(ROOT, name, url, update=True)
            if path.exists():
                print(f"{path.relative_to(ROOT)}  {git('rev-parse', '--short', 'HEAD', cwd=path)}  "
                      f"{git('status', '--short', '--branch', cwd=path)}", flush=True)
            else:
                print(f"{name}: no local checkout")
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            errors.append(str(error))
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    main()
