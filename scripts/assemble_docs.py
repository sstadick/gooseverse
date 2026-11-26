"""Assemble the nightly and stable-* directories produced by the lane builds."""

import argparse
from pathlib import Path

from gooseverse.versions import assemble_sites


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=Path("target/lanes"))
    parser.add_argument("--output", type=Path, default=Path("target/docs-versions"))
    args = parser.parse_args()
    sources = {"nightly": args.inputs / "nightly"}
    for path in sorted(args.inputs.glob("stable-*"), key=lambda p: tuple(map(int, p.name[7:].split("."))), reverse=True):
        sources[path.name] = path
    assemble_sites(sources, args.output)


if __name__ == "__main__":
    main()
