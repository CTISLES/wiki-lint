import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import wiki_lint

HERE = Path(__file__).resolve().parent


def page(body="", updated=None, **extra):
    fm = {"type": "note", "status": "current", "updated": updated or date.today().isoformat(), **extra}
    return "---\n" + "".join(f"{k}: {v}\n" for k, v in fm.items() if v is not None) + "---\n\n" + body + "\n"


INDEX = "# Index\n\n- [[a]]\n- [[b]]\n"


class LintTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.wiki = self.root / "wiki"
        self.wiki.mkdir()

    def write(self, files):
        for name, text in files.items():
            (self.wiki / name).write_text(text, encoding="utf-8")

    def clean(self):
        self.write({"index.md": INDEX, "a.md": page("See [[b]]."), "b.md": page("See [[a]].")})

    def run_lint(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = wiki_lint.main([str(self.wiki), *args])
        return code, out.getvalue()

    def test_clean_wiki_passes(self):
        self.clean()
        code, out = self.run_lint()
        self.assertEqual(code, 0, out)
        self.assertIn("2 pages, 0 errors, 0 warnings", out)

    def test_broken_link_errors(self):
        self.clean()
        self.write({"a.md": page("See [[nowhere]] and [[b]].")})
        code, out = self.run_lint()
        self.assertEqual(code, 1)
        self.assertIn("ERROR  ", out)
        self.assertIn("broken link [[nowhere]]", out)

    def test_link_in_code_is_ignored(self):
        self.clean()
        self.write({"a.md": page("See [[b]]. Example: `[[nowhere]]`\n\n```\n[[also-nowhere]]\n```")})
        code, out = self.run_lint()
        self.assertEqual(code, 0, out)

    def test_aliased_link_in_table_resolves(self):
        self.clean()
        self.write({"a.md": page("| x |\n|---|\n| [[b\\|the b page]] |"),
                    "index.md": "| page |\n|---|\n| [[a\\|A]] |\n| [[b\\|B]] |\n"})
        code, out = self.run_lint()
        self.assertEqual(code, 0, out)

    def test_page_missing_from_index_errors(self):
        self.clean()
        self.write({"c.md": page("See [[a]]."), "a.md": page("See [[b]] and [[c]].")})
        code, out = self.run_lint()
        self.assertEqual(code, 1)
        self.assertIn("c.md: not listed in index.md", out)

    def test_index_entry_to_missing_page_errors(self):
        self.clean()
        self.write({"index.md": INDEX + "- [[ghost]]\n"})
        code, out = self.run_lint()
        self.assertEqual(code, 1)
        self.assertIn("entry [[ghost]] has no page", out)
        self.assertEqual(out.count("ghost"), 1)  # reported once, not also as a broken link

    def test_missing_frontmatter_field_errors(self):
        self.clean()
        self.write({"a.md": page("See [[b]].", status=None)})
        code, out = self.run_lint()
        self.assertEqual(code, 1)
        self.assertIn("a.md: frontmatter missing `status`", out)

    def test_page_without_frontmatter_errors(self):
        self.clean()
        self.write({"a.md": "See [[b]].\n"})
        code, out = self.run_lint()
        self.assertEqual(code, 1)
        self.assertIn("a.md: no frontmatter", out)

    def test_required_fields_flag(self):
        self.clean()
        self.assertEqual(self.run_lint("--required-fields", "type,owner")[0], 1)
        self.assertEqual(self.run_lint("--required-fields", "type")[0], 0)

    def test_bad_date_errors(self):
        self.clean()
        self.write({"a.md": page("See [[b]].", updated="last week")})
        code, out = self.run_lint()
        self.assertEqual(code, 1)
        self.assertIn("not YYYY-MM-DD", out)

    def test_orphan_warns(self):
        self.clean()
        self.write({"index.md": INDEX + "- [[c]]\n", "c.md": page("Nothing links here.")})
        code, out = self.run_lint()
        self.assertEqual(code, 0, out)
        self.assertIn("WARN  ", out)
        self.assertIn("c.md: orphan", out)

    def test_stale_date_warns(self):
        self.clean()
        old = (date.today() - timedelta(days=100)).isoformat()
        self.write({"a.md": page("See [[b]].", updated=old)})
        code, out = self.run_lint()
        self.assertEqual(code, 0, out)
        self.assertIn("a.md: not updated for 100 days", out)
        self.assertNotIn("not updated", self.run_lint("--stale-days", "200")[1])

    def test_strict_turns_warning_into_failure(self):
        self.clean()
        old = (date.today() - timedelta(days=100)).isoformat()
        self.write({"a.md": page("See [[b]].", updated=old)})
        self.assertEqual(self.run_lint()[0], 0)
        self.assertEqual(self.run_lint("--strict")[0], 1)

    def test_max_lines(self):
        self.clean()
        big = self.root / "CLAUDE.md"
        big.write_text("one\ntwo\nthree\nfour\nfive\n", encoding="utf-8")
        self.assertEqual(self.run_lint("--max-lines", f"{big}:10")[0], 0)
        code, out = self.run_lint("--max-lines", f"{big}:3")
        self.assertEqual(code, 1)
        self.assertIn("5 lines, over the limit of 3", out)
        small = self.root / "AGENTS.md"
        small.write_text("x\n", encoding="utf-8")
        code, out = self.run_lint("--max-lines", f"{big}:3", "--max-lines", f"{small}:3")
        self.assertEqual(out.count("over the limit"), 1)  # repeatable, each file judged on its own

    def test_missing_index_errors_once(self):
        self.clean()
        (self.wiki / "index.md").unlink()
        code, out = self.run_lint()
        self.assertEqual(code, 1)
        self.assertIn("index not found", out)
        self.assertEqual(out.count("not listed"), 0)

    def test_command_line_exit_code(self):
        self.clean()
        run = lambda: subprocess.run([sys.executable, "-B", str(HERE / "wiki_lint.py"), str(self.wiki)],
                                     capture_output=True, text=True)
        self.assertEqual(run().returncode, 0)
        self.write({"a.md": page("See [[nowhere]] and [[b]].")})
        result = run()
        self.assertEqual(result.returncode, 1)
        self.assertIn("1 errors", result.stdout.splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
