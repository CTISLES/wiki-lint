---
name: wiki-lint
description: Check a markdown LLM wiki for broken links, unindexed pages and missing frontmatter. Use after adding, renaming, moving or editing wiki pages.
---

# wiki-lint

Run this after you change any page in the wiki, before you say the work is done.

1. Run `python3 wiki_lint.py <wiki dir>`. Use the real path to `wiki_lint.py` if it is not in the current folder. Pass `--index`, `--required-fields` or `--max-lines FILE:N` if the wiki's own rules say so.
2. Fix every `ERROR` line. A broken link means fix the link or write the page. A page missing from the index means add it to the index. Missing frontmatter means add the field.
3. Run it again. Repeat until it prints `0 errors`.
4. Read each `WARN` line. Link an orphan page from a related page. Only change an `updated:` date on a page you actually reviewed.
5. Report the final summary line (`N pages, E errors, W warnings`) with your result.

A clean run means the structure is sound. It does not mean the content is true.
