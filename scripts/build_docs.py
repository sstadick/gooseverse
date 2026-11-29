"""Build the Gooseverse library catalog, package guides and symbol references."""

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from urllib.parse import urlsplit
import re

from gooseverse.versions import SITE_URL, generated_output, write_redirect
from package_docs import verify
from workspace import catalog, checkout, git, load_snapshot, snapshot
from toolchain import build, default_lane

REPOSITORY = "https://github.com/sstadick/gooseverse"
ROOT = Path(__file__).resolve().parents[1]
ENTRY = re.compile(r'^<a id="(api-\d+)"></a>\n\n## `(\w+)::(\w+)`\n\n', re.M)
DECLARATION = re.compile(r"^\[source\]\(([^)]+)\)\n\n```goose\n(.+?)\n```\n\n(.+)$", re.S)
KINDS = {"struct": "Structs", "enum": "Enums", "type": "Type aliases", "fn": "Functions"}


@dataclass
class Declaration:
    anchor: str
    source: str
    signature: str
    documentation: str


def page(path, body, source_url):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nsource_url: {source_url}\n---\n\n{body.strip()}\n")


def declarations(project):
    api = (project / "API.md").read_text()
    entries = list(ENTRY.finditer(api))
    if not entries or len(entries) != len(re.findall(r'^<a id="api-\d+"></a>$', api, re.M)):
        raise ValueError(f"Unrecognized goose-doc reference: {project}")
    modules = defaultdict(lambda: defaultdict(list))
    for index, entry in enumerate(entries):
        anchor, namespace, name = entry.groups()
        end = entries[index + 1].start() if index + 1 < len(entries) else len(api)
        match = DECLARATION.fullmatch(api[entry.end():end].strip())
        if not match:
            raise ValueError(f"{project.name}: missing source, signature or documentation for {namespace}::{name}")
        modules[namespace][name].append(Declaration(anchor, *match.groups()))
    return modules


def symbol_file(name):
    # Keep the published paths, including type/constructor pairs on case-insensitive filesystems.
    return ("type-" if name[0].isupper() else "") + name + ".md"


def synopsis(markdown):
    paragraph = " ".join(markdown.split("\n\n", 1)[0].splitlines())
    # Treat inline code as a unit, including punctuation in literals and member accesses.
    return re.match(r"(?:`[^`]*`|[^.`]|\.(?!\s))*\.?(?=\s|$)", paragraph)[0]


def symbol_page(namespace, name, kind, overloads, types, project, base):
    parts = [f"Goose {kind}", f"# `{namespace}::{name}`"]
    related = set()
    for index, decl in enumerate(overloads, 1):
        if len(overloads) > 1:
            parts.append(f"## Overload {index} {{ #{decl.anchor} }}")
        else:
            parts.append(f'<a id="{decl.anchor}"></a>')
        parts.append(f"``` {{ .goose .api-signature }}\n{decl.signature}\n```")
        parts.append(package_links(decl.documentation, base, project, "../index.md"))
        if len(overloads) > 1:
            parts.append(f"[View overload source]({base}/{decl.source})")
        for qualifier, ident in re.findall(r"(?:(\w+)::)?\b([A-Z]\w*)\b", decl.signature):
            key = (qualifier or namespace, ident)
            if key in types and key != (namespace, name):
                related.add(key)
    if related:
        parts.extend(["## Related types", "\n".join(
            f"- [`{ns}::{ident}`](../{ns}/{symbol_file(ident)})" for ns, ident in sorted(related)
        )])
    return "\n\n".join(parts)


def reference(project_name, project, dest, base, description, redirects):
    modules = declarations(project)
    types = {(ns, name) for ns, symbols in modules.items() for name, items in symbols.items()
             if re.match(r"(struct|enum|type)\s", items[0].signature)}
    root = f"{project_name}/api"
    overview = [f"# {project_name} API", description, "## Namespaces"]
    module_nav = []
    for ns, symbols in sorted(modules.items()):
        source = project / f"{ns}.goose"
        summary = description
        module_source = base + "/API.md"
        if source.is_file():
            module_source = f"{base}/{source.name}"
            first_line = source.read_text().splitlines()[0]
            if len(modules) > 1 and first_line.startswith("// "):
                summary = first_line[3:].rstrip(":")
        single = len(modules) == 1
        prefix = f"{ns}/" if single else ""
        sections = defaultdict(list)
        for name, overloads in sorted(symbols.items()):
            kind = re.search(r"\b(fn|struct|enum|type)\b", overloads[0].signature)[1]
            label = {"fn": "function", "type": "type alias"}.get(kind, kind)
            filename = symbol_file(name)
            first = overloads[0]
            body = symbol_page(ns, name, label, overloads, types, project, base)
            page(dest / ns / filename, body, f"{base}/{first.source}")
            sections[kind].append((name, filename, synopsis(first.documentation)))
        listing = ["Goose namespace", f"# `{ns}`", summary]
        groups = []
        for kind, title in KINDS.items():
            items = sections[kind]
            if not items:
                continue
            listing.append(f"## {title}")
            children = []
            for initial, names in groupby(items, key=lambda row: row[0][0].upper() if len(items) > 100 else ""):
                if initial:
                    listing.append(f"### {initial}")
                links, nav = [], []
                for name, filename, brief in names:
                    links.append(f"- [`{name}`]({prefix}{filename}) — {brief}")
                    nav.append({name: f"{root}/{ns}/{filename}"})
                listing.append("\n".join(links))
                if initial:
                    children.append({initial: nav})
                else:
                    children.extend(nav)
            groups.append({title: children})
        overview_path = "index.md" if single else f"{ns}/_index.md"
        page(dest / overview_path, "\n\n".join(listing), module_source)
        if single:
            redirects[f"{root}/{ns}/_index.html"] = "../index.html"
            module_nav.extend(groups)
        else:
            overview.append(f"- [`{ns}`]({overview_path}) — {summary}")
            module_nav.append({ns: [{"Overview": f"{root}/{overview_path}"}, *groups]})
    if len(modules) > 1:
        page(dest / "index.md", "\n\n".join(overview[:3]) + "\n\n" + "\n".join(overview[3:]), base + "/API.md")
    return {"API reference": [{"Overview": f"{root}/index.md"}, *module_nav]}


def guide_links(markdown, urls, name):
    # Keep API navigation inside this version and all other public source links
    # on the exact package revision used to verify the guide.
    for project, (url, revision) in urls.items():
        if project == name:
            markdown = markdown.replace(f"]({url}/blob/main/API.md)", "](api/index.md)")
            markdown = markdown.replace(f"]({url}#", "](#")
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


def package_guide(name, project, base, readme, urls, record):
    section = re.search(rf"^### {re.escape(name)}\n(.*?)(?=^###? |\Z)", readme, re.M | re.S)
    if not section:
        raise ValueError(f"No README example section for {name}")
    example = "Command-line example" if name == "goose-perbase" else "Complete program"
    guide = package_links((project / "README.md").read_text(), base, project, "api/index.md")
    # Keep public README links inside the version the reader selected.
    guide = guide.replace(f"[Usage guide]({SITE_URL}{name}/)", f"[{example}](#catalog-example)")
    guide = guide.replace(f"]({SITE_URL}{name}/api/)", "](api/index.md)")
    body = f"{guide.rstrip()}\n\n## {example} {{ #catalog-example }}\n\n{guide_links(section[1], urls, name).strip()}"
    if record and record["version"] != "nightly":
        for dependency, item in record["projects"].items():
            body = body.replace(f"/{dependency}@main", f"/{dependency}@{item['ref']}")
    return body


def main():
    from gooseverse.site import build_site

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
        redirects = {}
        rows = ["| Project | Purpose | Documentation |", "| --- | --- | --- |"]
        for name in projects:
            url, description = catalog_rows[name]
            project = checkouts[name]
            package_base = f"{url}/blob/{urls[name][1]}"
            verify(name, project, compiler, checkouts["goose-doc"] / "main.goose")
            dest = source / name
            body = package_guide(name, project, package_base, readme, urls, record)
            page(dest / "index.md", body, package_base + "/README.md")
            redirects[f"{name}/manual.html"] = "index.html"
            api = reference(name, project, dest / "api", package_base, description, redirects)
            nav.append({name: [{"Guide & examples": f"{name}/index.md"}, api]})
            rows.append(f"| {name} | {description} | [Guide]({name}/index.md) · [API]({name}/api/index.md) |")
        hub = (root / "docs/index.md").read_text().replace("<!-- package catalog -->", "\n".join(rows))
        hub = hub.replace(REPOSITORY + "#", f"{REPOSITORY}/tree/{commit}#").replace(REPOSITORY + "/blob/main/", base + "/")
        if record:
            hub += "\n[Download the tested source revisions](workspace.json).\n"
            (source / "workspace.json").write_text(json.dumps(record, indent=2) + "\n")
        page(source / "index.md", hub, base + "/docs/index.md")
        build_site(source, site, "Gooseverse", nav, catalog=True, version=args.version)
        for old, target in redirects.items():
            write_redirect(site / old, target)
    print(f"Built {len(projects)} package guides and API references in {output}")


if __name__ == "__main__":
    main()
