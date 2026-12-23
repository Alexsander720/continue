"""Unit tests for tools/check_links.py directory exclusions and broken-link detection."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_check_links():
    spec = importlib.util.spec_from_file_location("check_links_tool", ROOT / "tools/check_links.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CheckLinksTests(unittest.TestCase):
    def test_ignores_cache_dist_git_node_modules_and_pycache(self):
        tool = load_check_links()
        with tempfile.TemporaryDirectory(prefix="continue-links-ok-") as temporary:
            root = Path(temporary)
            (root / "docs").mkdir()
            (root / "docs/guide.md").write_text("# Guide\n", encoding="utf-8")
            (root / "README.md").write_text("See [guide](docs/guide.md) and [web](https://example.com).\n", encoding="utf-8")

            ignored = [
                "cache/rails-node/node-v24/CHANGELOG.md",
                "cache/rails-node/lib/node_modules/npm/docs/index.html",
                "dist/preview.html",
                ".git/notes.md",
                "node_modules/pkg/README.md",
                "__pycache__/dump.md",
                ".venv/README.md",
                ".pytest_cache/README.md",
            ]
            for rel in ignored:
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                if rel.endswith(".md"):
                    path.write_text("[broken](does_not_exist.md)\n", encoding="utf-8")
                else:
                    path.write_text('<a href="missing.html">bad</a>\n', encoding="utf-8")

            errors, checked, file_count = tool.check_links(root)
            self.assertEqual(errors, [])
            self.assertEqual(checked, 1)
            self.assertEqual(file_count, 2)

            cli = subprocess.run(
                [sys.executable, str(ROOT / "tools/check_links.py"), "--root", str(root)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(cli.returncode, 0, cli.stdout + cli.stderr)
            self.assertIn("OK: 1 local links across 2 Markdown/HTML files", cli.stdout)

    def test_catches_a_link_to_a_heading_that_is_not_there(self):
        tool = load_check_links()
        with tempfile.TemporaryDirectory(prefix="continue-links-anchor-") as temporary:
            root = Path(temporary)
            (root / "guide.md").write_text(
                "# Guide\n## If something does not work\n## Якщо щось не працює\n## List (`a.py`)\n## Guide\n"
                "```\n# not a heading\n```\n[own](#guide-1) [gone](#removed)\n", encoding="utf-8")
            (root / "README.md").write_text(
                "[a](guide.md#if-something-does-not-work) [b](guide.md#якщо-щось-не-працює) [c](guide.md#list-apy)\n"
                "[d](guide.md#not-a-heading)\n", encoding="utf-8")
            errors, checked, _ = tool.check_links(root)
            self.assertEqual(checked, 6)
            self.assertEqual(sorted(errors), ["README.md:2: guide.md#not-a-heading -> no such heading",
                                              "guide.md:9: #removed -> no such heading"])

    def test_catches_real_broken_markdown_and_html_links_while_ignoring_cache(self):
        tool = load_check_links()
        with tempfile.TemporaryDirectory(prefix="continue-links-fail-") as temporary:
            root = Path(temporary)
            (root / "docs").mkdir()
            (root / "site").mkdir()
            (root / "cache/rails-node").mkdir(parents=True)
            (root / "cache/rails-node/CHANGELOG.md").write_text("[ignored](missing_in_cache.md)\n", encoding="utf-8")
            (root / "docs/guide.md").write_text("Broken [doc](missing_doc.md)\n```md\n[fenced](ignored.md)\n```\n", encoding="utf-8")
            (root / "site/app.js").write_text("// ok\n", encoding="utf-8")
            (root / "site/index.html").write_text(
                '<script src="/app.js"></script><img src="/missing.png">\n',
                encoding="utf-8",
            )

            errors, checked, file_count = tool.check_links(root)
            self.assertEqual(file_count, 2)
            self.assertEqual(checked, 3)
            self.assertEqual(len(errors), 2)
            joined = "\n".join(errors)
            self.assertIn("docs/guide.md:1: missing_doc.md", joined)
            self.assertIn("site/index.html:1: /missing.png", joined)
            self.assertNotIn("cache/", joined)
            self.assertNotIn("ignored.md", joined)

            cli = subprocess.run(
                [sys.executable, str(ROOT / "tools/check_links.py"), "--root", str(root)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(cli.returncode, 1)
            self.assertIn("BROKEN LOCAL LINKS", cli.stdout)
            self.assertIn("docs/guide.md:1: missing_doc.md", cli.stdout)
            self.assertNotIn("cache/", cli.stdout)

    def test_ancestor_named_cache_or_dist_does_not_skip_repository_files(self):
        tool = load_check_links()
        with tempfile.TemporaryDirectory(prefix="continue-links-parent-") as temporary:
            repo = Path(temporary) / "cache" / "dist" / "repo"
            repo.mkdir(parents=True)
            (repo / "README.md").write_text("[broken](nope.md)\n", encoding="utf-8")
            errors, checked, file_count = tool.check_links(repo)
            self.assertEqual(file_count, 1)
            self.assertEqual(checked, 1)
            self.assertEqual(len(errors), 1)
            self.assertIn("README.md:1: nope.md", errors[0])


if __name__ == "__main__":
    unittest.main()
