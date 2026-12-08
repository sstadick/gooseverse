# Documentation

Build the site from the repository root and serve it locally.

```sh
pixi run docs-site
python3 -m http.server 8767 --directory target/docs
```

Open <http://localhost:8767>. The landing page filters libraries and tools by name or purpose. Each package opens on its full usage guide, with a complete catalog example. Its sidebar groups the API by namespace and declaration kind. Search spans the whole compiler lane. API pages group overloads by qualified name and link to the defining source lines at the documented commit. The font and syntax highlighting are bundled locally. Code wraps by default and the wrap toggle preserves the text copied to the clipboard.

## Build one package

```sh
pixi run docs-site --package goose-bstr
python3 -m http.server 8767 --directory target/docs-goose-bstr
```

The combined and single-package builds check the committed `API.md` with goose-doc and execute the source examples, including their assertions, before replacing the previous generated site. The workspace README supplies the catalog entries and complete programs. Each package README is its guide. The generated API.md supplies the signatures, summaries, source locations and executable examples on the reference pages. Links from the package repositories enter the published guide and API directly. A local preview uses editable checkouts. Versioned builds resolve public Git revisions and include the tested source list in `workspace.json`. Run `pixi run examples` to exercise those programs with the native compilers and TinyCC.

The presentation lives in `src/gooseverse/site.py`, `theme/` and `assets/`. Zensical's classic theme provides search, light and dark modes, and mobile navigation. The Goose Pygments lexer runs at build time. Inter is distributed under the bundled [SIL Open Font License](../src/gooseverse/assets/fonts/OFL.txt).

## Versioned preview

```sh
pixi run docs-site --version nightly --output target/lanes/nightly
pixi run docs-versions
python3 -m http.server 8767 --directory target/docs-versions
```

Build both supported stable versions alongside nightly to exercise the version selector.

```sh
pixi run docs-site --version stable-2026.6 --output target/lanes/stable-2026.6
pixi run docs-site --version stable-2026.4 --output target/lanes/stable-2026.4
pixi run docs-versions
```

Pass `--source-root PATH` to use a separate maintenance worktree's catalog and compiler selection. Pass `--snapshot PATH` to replay the package revisions recorded by a previous build.

Each lane builds and runs with its checkout's compiler. The version selector reads `versions.json`. Unversioned page links open the corresponding nightly page and retain the query and anchor.

## Publish on GitHub Pages

Select **Settings → Pages → Build and deployment → Source → GitHub Actions**. The Gooseverse workspace workflow assembles nightly, Goose 2026.6, Goose 2026.4 and all published `stable/YYYY.N` branches into a single Pages artifact. Pull requests build previews. Successful pushes, scheduled checks and manual runs on those branches deploy when Pages is enabled. The project URL is <https://sstadick.github.io/gooseverse/>.
