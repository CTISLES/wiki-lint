# wiki-lint

A one-file linter for a markdown "LLM wiki": a folder of markdown pages that an AI agent such as Claude Code writes and keeps up, with Obsidian-style `[[wikilinks]]`, frontmatter at the top of each page, and an `index.md`.

It checks structure, not truth. A clean run means the wiki is well formed and cross-linked. It does not mean the pages are right.

The wiki pattern follows Andrej Karpathy's LLM-wiki idea.

## Why

A wiki that an agent edits drifts. Pages get renamed and links die. New pages never reach the index. Notes stop being updated and nobody notices. This tool finds those problems in one pass so the agent (or you) can fix them before the session ends.

## What it checks

Errors:
- a page with no frontmatter, or with a required field missing or empty (default fields: `type`, `status`, `updated`)
- an `updated:` value that is not `YYYY-MM-DD`
- a `[[link]]` that points at no page
- two pages with the same name
- a page the index does not list
- an index entry that points at no page, or an index file that does not exist
- a file over a line limit you set with `--max-lines`

Warnings:
- an orphan page, which only the index links to
- an `updated:` date older than 60 days
- a `--max-lines` file that cannot be found

Links inside code (inline or fenced) are ignored. Links match the way Obsidian matches them: by page name, ignoring folder and case. A link to an attachment such as `[[diagram.png]]` passes if that file exists in the wiki folder. Standard markdown links like `[text](page.md)` are not checked.

## Install

Download `wiki_lint.py`. It needs Python 3 (tested on 3.9) and nothing else. There is nothing to install.

## Use

```
python3 wiki_lint.py                 # checks ./wiki
python3 wiki_lint.py notes           # checks ./notes
python3 wiki_lint.py wiki --strict   # warnings fail too
python3 wiki_lint.py wiki --required-fields type,updated --stale-days 90
python3 wiki_lint.py wiki --max-lines CLAUDE.md:250 --max-lines AGENTS.md:200
```

Output looks like this:

```
ERROR  wiki/topics/auth.md: broken link [[sessions]]
ERROR  wiki/topics/billing.md: not listed in index.md
WARN  wiki/topics/old-idea.md: not updated for 94 days (updated 2026-09-10)
57 pages, 2 errors, 1 warnings
```

The exit code is 1 if there is any error (or any warning with `--strict`), otherwise 0.

## Flags

| Flag | Default | Meaning |
|---|---|---|
| `WIKI_DIR` | `./wiki` | folder of markdown pages |
| `--index NAME` | `index.md` | the index page, relative to the wiki folder |
| `--required-fields a,b,c` | `type,status,updated` | frontmatter fields every page needs |
| `--stale-days N` | `60` | warn when `updated` is older than N days; `0` turns it off |
| `--max-lines FILE:N` | none | error when FILE has more than N lines; repeat for more files; FILE is relative to where you run the command |
| `--skip a,b` | `log,schema` | page names that need no frontmatter and no index entry |
| `--strict` | off | warnings fail too |

The index page is always exempt from the frontmatter, index and orphan checks.

## Run it at the end of every session

Add it to whatever closes your agent sessions, for example a session-end script or a Claude Code hook, so the wiki is checked every time the agent finishes. Check the hook documentation for how your setup treats exit codes and output. A ready-made Claude Code skill is in `skills/wiki-lint/SKILL.md`; copy that folder into `.claude/skills/`.

## Tests

```
python3 -m unittest test_wiki_lint -v
```

## License

MIT. See `LICENSE`.
