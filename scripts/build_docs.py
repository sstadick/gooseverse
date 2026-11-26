"""Build the Gooseverse library catalog, package guides and symbol references."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit
import re

from gooseverse.site import build_site
from gooseverse.versions import generated_output
from package_docs import verify
from workspace import catalog, checkout, git, load_snapshot, snapshot
from toolchain import build, default_lane

REPOSITORY = "https://github.com/sstadick/gooseverse"
ROOT = Path(__file__).resolve().parents[1]
ENTRY = re.compile(r'^<a id="(api-\d+)"></a>\n\n## `(\w+)::(\w+)`\n\n', re.M)
SOURCE = re.compile(r'^\[source\]\(([^)]+)\)$', re.M)


def page(path, body, source_url):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nsource_url: {source_url}\n---\n\n{body.strip()}\n")


def reference(project_name, project, dest, base):
    api = (project / "API.md").read_text()
    entries = list(ENTRY.finditer(api))
    if not entries or len(entries) != len(re.findall(r'^<a id="api-\d+"></a>$', api, re.M)):
        raise ValueError(f"Unrecognized goose-doc reference: {project}")
    modules = defaultdict(lambda: defaultdict(list))
    for index, entry in enumerate(entries):
        anchor, namespace, name = entry.groups()
        end = entries[index + 1].start() if index + 1 < len(entries) else len(api)
        body = api[entry.end():end].strip()
        modules[namespace][name].append((anchor, body))
    navigation = []
    overview = [f"# {project_name} API", ""]
    for namespace, symbols in sorted(modules.items()):
        overview.append(f"- [`{namespace}`]({namespace}/_index.md)")
        listing = [f"# `{namespace}`", ""]
        symbols_nav = []
        for name, overloads in sorted(symbols.items()):
            # Type and constructor names can differ only in case on a Mac checkout.
            filename = ("type-" if name[0].isupper() else "") + name + ".md"
            path = dest / namespace / filename
            listing.append(f"- [`{name}`]({filename})")
            bodies = []
            for anchor, body in overloads:
                source = SOURCE.search(body)
                if not source:
                    raise ValueError(f"{project_name}: missing source for {namespace}::{name}")
                bodies.append(f'<a id="{anchor}"></a>\n\n' + package_links(body, base, project, "../index.md"))
            page(path, f"# `{namespace}::{name}`\n\n" + "\n\n".join(bodies),
                 f"{base}/{SOURCE.search(overloads[0][1])[1]}")
            symbols_nav.append({name: f"{project_name}/api/{namespace}/{filename}"})
        page(dest / namespace / "_index.md", "\n".join(listing), base + "/API.md")
        if len(symbols_nav) > 100:
            initials = defaultdict(list)
            for item in symbols_nav:
                name = next(iter(item))
                initials[name[0].upper()].append(item)
            symbols_nav = [{initial: links} for initial, links in initials.items()]
        navigation.append({namespace: [{"Overview": f"{project_name}/api/{namespace}/_index.md"}, *symbols_nav]})
    page(dest / "index.md", "\n".join(overview), base + "/API.md")
    return [{"API reference": f"{project_name}/api/index.md"}, *navigation]


def guide_links(markdown, urls, name):
    # Keep API navigation inside this version and all other public source links
    # on the exact package revision used to verify the guide.
    for project, (url, revision) in urls.items():
        if project == name:
            markdown = markdown.replace(f"]({url}/blob/main/API.md)", "](api/index.md)")
        markdown = markdown.replace(url + "/blob/main/", f"{url}/blob/{revision}/")
        markdown = markdown.replace(url + "#", f"{url}/tree/{revision}#")
        markdown = markdown.replace(f"]({url})", f"]({url}/tree/{revision})")
    return markdown


def package_links(markdown, base, project, api_index):
    # Resolve links relative to the original README or API.md before moving its content.
    def link(match):
        target = match[1]
        parsed = urlsplit(target)
        if target == "API.md":
            return f"]({api_index})"
        if not parsed.path or parsed.scheme or parsed.netloc:
            return match[0]
        prefix = base.replace("/blob/", "/tree/") if (project / parsed.path).is_dir() else base
        return f"]({prefix}/{target})"
    return re.sub(r"\]\(([^)\s]+)\)", link, markdown)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--version", help="nightly or stable-YYYY.N")
    parser.add_argument("--package", help="build a single project")
    parser.add_argument("--snapshot", type=Path, help="build the recorded public package revisions")
    args = parser.parse_args()
    root = args.source_root.resolve()
    readme = (root / "README.md").read_text()
    catalog_rows = catalog(root)
    record = load_snapshot(root, args.snapshot) if args.snapshot else None
    if record and not args.version:
        args.version = record["version"]
    if args.version and not record:
        record = snapshot(root, args.version)
    if record and record["version"] != args.version:
        parser.error("documentation version and snapshot version disagree")
    projects = list(catalog_rows) if not args.package else [args.package]
    if any(name not in catalog_rows for name in projects):
        parser.error("unknown package")
    compiler = build(root, args.version or default_lane(root))
    checkouts = {name: checkout(root, name, catalog_rows[name][0], record)
                 for name in dict.fromkeys(["goose-doc", *projects])}
    urls = {name: (catalog_rows[name][0], git("rev-parse", "HEAD", cwd=project))
            for name, project in checkouts.items()}
    commit = git("rev-parse", "HEAD", cwd=root)
    base = f"{REPOSITORY}/blob/{commit}"
    output = args.output or (root / "target" / (f"docs-{args.package}" if args.package else "docs"))
    with generated_output(output) as site:
        source = site.parent / "source"
        source.mkdir()
        nav = [{"Libraries and tools": "index.md"}]
        rows = ["| Project | Purpose | Documentation |", "| --- | --- | --- |"]
        for name in projects:
            url, description = catalog_rows[name]
            project = checkouts[name]
            package_base = f"{url}/blob/{urls[name][1]}"
            verify(name, project, compiler, checkouts["goose-doc"] / "main.goose")
            guide = re.search(rf"^### {re.escape(name)}\n(.*?)(?=^###? |\Z)", readme, re.M | re.S)
            if not guide:
                raise ValueError(f"No README example section for {name}")
            dest = source / name
            body = guide_links(guide[1], urls, name)
            if record and args.version != "nightly":
                for dependency, item in record["projects"].items():
                    body = body.replace(f"/{dependency}@main", f"/{dependency}@{item['ref']}")
            page(dest / "index.md", f"# {name}\n\n{body}\n\n[Package manual](manual.md)",
                 f"{base}/README.md#{name}")
            page(dest / "manual.md", package_links((project / "README.md").read_text(), package_base, project, "api/index.md"),
                 package_base + "/README.md")
            nav.append({name: [{"Guide & examples": f"{name}/index.md"}, {"Package manual": f"{name}/manual.md"},
                               *reference(name, project, dest / "api", package_base)]})
            rows.append(f"| {name} | {description} | [Guide]({name}/index.md) · [API]({name}/api/index.md) |")
        hub = (root / "docs/index.md").read_text().replace("<!-- package catalog -->", "\n".join(rows))
        hub = hub.replace(REPOSITORY + "#", f"{REPOSITORY}/tree/{commit}#").replace(REPOSITORY + "/blob/main/", base + "/")
        if record:
            hub += "\n[Download the tested source revisions](workspace.json).\n"
            (source / "workspace.json").write_text(json.dumps(record, indent=2) + "\n")
        page(source / "index.md", hub, base + "/docs/index.md")
        build_site(source, site, "Gooseverse", nav, catalog=True, version=args.version)
    print(f"Built {len(projects)} package guides and API references in {output}")


if __name__ == "__main__":
    main()
