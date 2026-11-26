"""Select the Goose compiler for a workspace lane, build it, or run a command with it."""

import argparse
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "https://github.com/aardappel/goose.git"


def default_lane(root):
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=root, text=True).strip()
    return branch.replace("/", "-") if branch.startswith("stable/") else "nightly"


def revision(root, version):
    if version == "nightly":
        sha = (root / "goose-revision").read_text().strip()
    elif re.fullmatch(r"stable-\d{4}\.\d+", version):
        tag = "refs/tags/v" + version[7:]
        refs = subprocess.check_output(["git", "ls-remote", "--exit-code", UPSTREAM, tag, tag + "^{}"],
                                      text=True).splitlines()
        sha = refs[-1].split()[0]
    else:
        raise ValueError(f"Invalid compiler lane: {version}")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError(f"Invalid compiler commit: {sha}")
    return sha


def build(root, version):
    sha = revision(root, version)
    directory = root / "target/toolchain"
    if version != default_lane(root):
        directory /= version
    source, output = directory / "source", directory / "build"
    if not (source / ".git").is_dir():
        subprocess.run(["git", "init", "-q", str(source)], check=True)
    head = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=source,
                          text=True, capture_output=True)
    if head.stdout.strip() != sha:
        subprocess.run(["git", "fetch", "--depth=1", UPSTREAM, sha], cwd=source, check=True)
        subprocess.run(["git", "checkout", "--detach", sha], cwd=source, check=True)
    subprocess.run(["cmake", "-S", str(source), "-B", str(output), "-G", "Ninja",
                    "-DCMAKE_BUILD_TYPE=Release", "-DGOOSE_BUILTIN_LIBS="], check=True)
    subprocess.run(["cmake", "--build", str(output), "--parallel", "4"], check=True)
    compiler = output / "goose"
    subprocess.run([compiler, "--version"], check=True)
    return compiler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=default_lane(ROOT))
    parser.add_argument("action", choices=["build", "run", "update"])
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action == "update":
        if args.version != "nightly":
            parser.error("only nightly tracks upstream master")
        sha = subprocess.check_output(["git", "ls-remote", "--exit-code", UPSTREAM,
                                       "refs/heads/master"], text=True).split()[0]
        (ROOT / "goose-revision").write_text(sha + "\n")
        return
    compiler = build(ROOT, args.version)
    if args.action == "run":
        if not args.command:
            parser.error("run requires a command")
        env = dict(os.environ, PATH=str(compiler.parent) + os.pathsep + os.environ["PATH"], GOOSE=str(compiler))
        subprocess.run(args.command, check=True, env=env)


if __name__ == "__main__":
    main()
