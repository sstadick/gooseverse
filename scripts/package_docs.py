"""Check the committed goose-doc reference and execute its source examples."""

import os
from pathlib import Path
import subprocess
import sys


def verify(name, project, compiler, generator):
    env = dict(os.environ, GOOSE=str(compiler), GOOSE_DOC=str(generator))
    if name == "goose-doc":
        options = ["--symbols", "api.txt", "--require-examples"]
        check = [compiler, "run", generator, "--", "--title", "goose-doc API", *options,
                 "--require-docs", "--output", "API.md", "--check", "doc.goose"]
        examples = [sys.executable, "doctest.py", *options, "--preamble",
                    "tests/doc_preamble.goose", "doc.goose"]
    else:
        check = ["bash", "scripts/docs.sh", "--check"]
        examples = ["bash", "scripts/doctest.sh"]
    for command in (check, examples):
        subprocess.run(command, cwd=project, env=env, check=True)
