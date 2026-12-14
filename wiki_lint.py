#!/usr/bin/env python3
"""wiki_lint.py: structure check for a markdown "LLM wiki": a folder of .md pages with [[wikilinks]],
frontmatter and an index page. Standard library only. It checks structure, not truth.

    python3 wiki_lint.py [WIKI_DIR] [--index index.md] [--required-fields type,status,updated]
                         [--stale-days 60] [--max-lines FILE:N] [--skip log,schema] [--strict]

ERROR: no frontmatter, a missing required field, an `updated` that is not YYYY-MM-DD, a [[link]] to no page,
       two pages with one name, a page the index does not list, an index entry with no page, a missing
       index, a file over its --max-lines limit.
WARN:  an orphan page (only the index links to it), an `updated` date older than --stale-days,
       a --max-lines file that does not exist.
Exit 1 on any ERROR (or any WARN with --strict), else 0.
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path

LINK = re.compile(r"\[\[([^\]|#]*)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")  # [[page]], [[page#h]], [[page|label]]
CODE = re.compile(r"(```|~~~).*?\1|`[^`\n]*`", re.S)  # links shown inside code are examples, not links
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def last_part(name):
    return name.strip().replace("\\", "/").rsplit("/", 1)[-1]


def key(name):
    """A page name the way Obsidian compares it: no folder, no .md, any case."""
    n = last_part(name)
    return (n[:-3] if n.lower().endswith(".md") else n).lower()


def read(path):
    return path.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")


def frontmatter(text):
    """The leading --- block as a dict (`key: value`, or `key:` then `- item` lines), or None if there is none."""
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    fm, k = {}, None
    for line in text[4:end].split("\n"):
        item = re.match(r"\s+-\s+(.*)", line)
        if item and k:
            fm[k] = (fm[k] if isinstance(fm[k], list) else []) + [item.group(1).strip()]
        elif ":" in line and not line.startswith((" ", "\t", "#")):
            k, _, v = line.partition(":")
            k = k.strip()
            fm[k] = v.strip().strip("'\"") or []
    return fm


def links(text):
    """Each distinct [[target]] in the text, outside code, in order."""
    found = (t.strip().rstrip("\\").strip() for t in LINK.findall(CODE.sub("", text)))  # [[page\|label]] in a table
    return list(dict.fromkeys(t for t in found if t))


def lint(wiki, index_name, required, stale_days, max_lines, skip):
    """Returns (errors, warnings, page count). Paths in messages start with the wiki folder as given."""
    errors, warns, pages, files = [], [], {}, set()
    for p in sorted(wiki.rglob("*")):
        if not p.is_file() or any(part.startswith(".") for part in p.relative_to(wiki).parts):
            continue  # skips .obsidian, .git, .trash and the like
        files.add(p.name.lower())
        if p.suffix.lower() == ".md":
            k = key(p.name)
            if k in pages:
                errors.append(f"{p}: duplicate page name, also {pages[k]}")
            else:
                pages[k] = p

    def resolves(target):  # a page, or an attachment such as [[diagram.png]]
        return key(target) in pages or last_part(target).lower() in files

    index_path, idx = wiki / index_name, key(index_name)
    meta = {idx} | set(skip)  # exempt from the frontmatter, index and orphan checks
    inbound = {k: set() for k in pages}
    for k, p in pages.items():
        text = read(p)
        for target in links(text):
            if key(target) in pages:
                if key(target) != k:
                    inbound[key(target)].add(k)
            elif k != idx and not resolves(target):  # the index's own links are checked below
                errors.append(f"{p}: broken link [[{target}]]")
        if k in meta:
            continue
        fm = frontmatter(text)
        if fm is None:
            errors.append(f"{p}: no frontmatter")
            continue
        for field in required:
            if not fm.get(field):
                errors.append(f"{p}: frontmatter missing `{field}`")
        updated = fm.get("updated")
        if isinstance(updated, str) and updated:
            try:
                if not DATE.match(updated):
                    raise ValueError
                age = (date.today() - date.fromisoformat(updated[:10])).days
            except ValueError:
                errors.append(f"{p}: `updated` is not YYYY-MM-DD: {updated}")
            else:
                if stale_days and age > stale_days:
                    warns.append(f"{p}: not updated for {age} days (updated {updated[:10]})")

    have_index = index_path.is_file()
    indexed = set()
    if have_index:
        entries = links(read(index_path))
        indexed = {key(t) for t in entries}
        errors += [f"{index_path}: entry [[{t}]] has no page" for t in entries if not resolves(t)]
    else:
        errors.append(f"{index_path}: index not found (use --index NAME)")
    for k, p in pages.items():
        if k in meta:
            continue
        if have_index and k not in indexed:
            errors.append(f"{p}: not listed in {index_name}")
        if not inbound[k] - {idx}:
            warns.append(f"{p}: orphan (only the index links to it)")

    for name, limit in max_lines:  # relative to the current folder, not the wiki
        path = Path(name)
        if not path.is_file():
            warns.append(f"{name}: file not found (--max-lines)")
        else:
            n = len(read(path).splitlines())
            if n > limit:
                errors.append(f"{name}: {n} lines, over the limit of {limit}")
    return errors, warns, len([k for k in pages if k not in meta])


def file_limit(spec):
    name, _, n = spec.rpartition(":")
    if not name or not n.isdigit():
        raise argparse.ArgumentTypeError(f"expected FILE:N, got {spec!r}")
    return name, int(n)


def names(text):
    return [n.strip() for n in text.split(",") if n.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Structure check for a markdown LLM wiki. Checks structure, not truth.")
    ap.add_argument("wiki_dir", nargs="?", default="wiki", help="folder of markdown pages (default ./wiki)")
    ap.add_argument("--index", default="index.md", help="index page, relative to the wiki folder (default index.md)")
    ap.add_argument("--required-fields", type=names, default=names("type,status,updated"),
                    help="comma-separated frontmatter fields every page needs (default type,status,updated)")
    ap.add_argument("--stale-days", type=int, default=60,
                    help="warn when `updated` is older than N days; 0 turns it off (default 60)")
    ap.add_argument("--max-lines", type=file_limit, action="append", default=[], metavar="FILE:N",
                    help="error when FILE has more than N lines; repeatable")
    ap.add_argument("--skip", type=lambda s: [key(n) for n in names(s)], default=["log", "schema"],
                    help="comma-separated page names with no frontmatter or index entry (default log,schema)")
    ap.add_argument("--strict", action="store_true", help="warnings fail too")
    args = ap.parse_args(argv)

    wiki = Path(args.wiki_dir)
    if not wiki.is_dir():
        print(f"ERROR  {wiki}: not a folder")
        return 1
    errors, warns, count = lint(wiki, args.index, args.required_fields, args.stale_days, args.max_lines, args.skip)
    for e in errors:
        print(f"ERROR  {e}")
    for w in warns:
        print(f"WARN  {w}")
    print(f"{count} pages, {len(errors)} errors, {len(warns)} warnings")
    return 1 if errors or (args.strict and warns) else 0


if __name__ == "__main__":
    sys.exit(main())
