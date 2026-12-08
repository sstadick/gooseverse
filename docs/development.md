# Working across Goose packages

Gooseverse is the shared checkout for agents and maintainers. The root README is the project list. Each linked repository owns its source, package tests, tags, issues, and pull requests.

## Prepare a workspace

```sh
git clone https://github.com/sstadick/gooseverse.git
cd gooseverse
pixi run sync
pixi run status
pixi run toolchain
```

`sync` clones libraries under `packages/` and Perbase under `bins/`. These are ordinary, independently editable Git repositories ignored by the parent. A later sync fast-forwards clean `main` branches. It reports dirty or topic branches and leaves them in place. A diverged main produces an error so its commits can be reconciled. Run `status` to see branches, commits and working changes across the catalog. To reuse an existing checkout, place a directory symlink at its workspace location before the first sync. The sync command verifies its origin.

Pixi supplies Python, CMake, Ninja, documentation tools and the Linux graphics development headers. Install Git, GCC and Clang on the host. The full Linux suite also uses Cargo, Rust 1.98.1, libclang and the compression libraries required by the Rust Perbase oracle. CI supplies Xvfb for rendering tests. Set `PERBASE` to an existing reference binary or let the package runner build the same oracle revision as Perbase CI.

## Make a coordinated change

1. Sync the checkouts and inspect their status. Use `pixi run deps` to see each cross-package import ref, its source location and any newer fetched package tag. Make changes on branches in the package repositories that own the code.
2. Run a package suite, for example `pixi run test-packages goose-bstr goose-io`. These checks exercise each package's own dependency declarations. For a combined check of unpublished changes, run `pixi run local-examples`. This runs the README programs with assertions using the editable checkouts for their `@main` imports in a temporary Goose cache. An edit saved in `packages/goose-bstr` is visible to the goose-io example immediately.
3. Run `pixi run docs-site --package goose-bstr` to check the reference, execute documentation examples and preview the guide. Run `pixi run test` and `pixi run docs-site` for the full workspace. `pixi run examples` tests the published moving branches in a fresh cache.
4. Release upstream dependencies through their own repositories in dependency order. Update downstream declarations when the new releases are available. Change the public README examples and shared conventions here when their contract changes. The [working-with-goose skill](../.agents/skills/working-with-goose/SKILL.md) describes package-specific practices.

Consumers continue to use Git imports such as `import bstr from "github.com/sstadick/goose-bstr@main";`. Goose currently looks for an entry file at the root of a Git package. Local directories can also be package roots. See the [upstream package design](https://github.com/aardappel/goose/blob/052dc6ff8d749decc0346ee1bb73dc2772385115/docs/design/packages.md#11-deferred-and-open).

## Add a project

Add the public repository to the README package table and give it a `### goose-name` example section. Register its native test entry point in `scripts/test_packages.py`. The docs builder takes the manual from the package README, checks `API.md` with `scripts/docs.sh --check` and runs `scripts/doctest.sh`. Use `pixi run sync` to bring the new checkout into the workspace.

## Nightly and stable

`main` follows the upstream development compiler selected by [goose-revision](../goose-revision). To advance it locally, run `python3 scripts/toolchain.py update` and the workspace checks. The **Update nightly compiler** manual workflow advances this file on main and dispatches the full pipeline. Daily scheduled checks also pick up changes to package main branches between Gooseverse commits.

A stable lane uses the upstream Goose tag `vYYYY.N` and the newest published `vMAJOR.MINOR.PATCH` tag of each package. Goose 2026.6 and 2026.4 each use the current catalog until their own maintenance branch is available. To maintain a series independently, branch from a tested Gooseverse revision as `stable/YYYY.N` and backport catalog changes there. The workspace workflow discovers published stable branches automatically.

CI resolves each lane once and shares its `workspace.json` between the workspace checks, documentation build and tagger. This records the Gooseverse commit, compiler commit, package refs and exact package commits. Frozen sources are separate from editable clones. From the matching Gooseverse checkout, these commands test and document an exact snapshot.

```sh
pixi run snapshot --version nightly --output target/workspace.json
pixi run python scripts/toolchain.py --version nightly run python tests/examples.py --snapshot target/workspace.json
pixi run python scripts/toolchain.py --version nightly run python scripts/test_packages.py --snapshot target/workspace.json
pixi run docs-site --version nightly --snapshot target/workspace.json
```

Replace `nightly` with `stable-2026.6` or `stable-2026.4` to test the released packages with that compiler. The catalog programs and the public import declarations remain the same. The snapshot runner substitutes the recorded public Git revisions in its temporary programs.

## Workspace tags

After both the Linux x86-64 and ARM64 checks and the versioned docs build pass, a push to `main` gets an annotated `nightly-YYYY-MM-DD-<short-sha>` tag. Its annotation records the first passing package snapshot for that commit. Scheduled checks refresh compatibility and documentation. They leave existing tags in place.

To replay a published tag, extract its source list into the matching checkout.

```sh
git fetch origin --tags
git switch --detach "$tag"
mkdir -p target
git for-each-ref --format='%(contents)' "refs/tags/$tag" > target/workspace.json
```

Use the snapshot commands above with the lane named in the annotation. For a stable GitHub Release, dispatch **Gooseverse workspace** on the maintained stable branch with a release name such as `goose-2026.6-r1`. The successful workflow attaches the tested snapshot to the release. Manage individual library releases in their own repositories.
