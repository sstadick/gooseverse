# Gooseverse

This is the command center for the public Goose packages. Read
`.agents/skills/working-with-goose/SKILL.md` before changing examples or shared
conventions. README.md is the catalog and the source of the complete programs
executed by `python3 tests/examples.py`.

Start coordinated work with `pixi run sync` and `pixi run status`. Libraries
under `packages/` and applications under `bins/` are ignored, independently
editable Git clones. Keep source changes and package releases in their owning
repos. Use the root workspace for cross-package checks, docs and conventions.
See `docs/development.md` for the compiler lanes, snapshot format and release
procedure, and `docs/documentation.md` for the versioned Pages site.

Keep public package links and examples on moving branches. Keep generated
snapshots, dependency lockfiles, submodules, local paths, credentials, private
reports and unpublished projects out of this repository.

Run `python3 tests/examples.py` after changing catalog examples. Use
`pixi run local-examples` for unpublished coordinated changes. Both checks
execute real assertions in temporary working directories. Never replace an
assertion with a check that the program merely ran.
