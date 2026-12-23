#!/usr/bin/env python3
"""Check repository-local links without accessing the network."""

from __future__ import annotations

import argparse
import html.parser
import os
import re
import sys
import urllib.parse
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
SKIP_SCHEMES = {"http", "https", "mailto", "tel", "data", "javascript"}
SKIP_DIRS = frozenset({
    ".git",
    "cache",
    "dist",
    "node_modules",
    "__pycache__",
    ".venv",
    ".pytest_cache",
})


class Links(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.values: list[tuple[int, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if value and name.casefold() in {"href", "src", "poster"}:
                self.values.append((self.getpos()[0], value))


def normalize(raw: str) -> str | None:
    raw = raw.strip()
    if raw.startswith("<") and raw.endswith(">"):
        raw = raw[1:-1]
    # Markdown permits an optional quoted title after the destination.
    raw = re.sub(r'''\s+["'][^"']*["']\s*$''', "", raw).strip()
    if not raw or raw.startswith("#"):
        return None
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme.casefold() in SKIP_SCHEMES or parsed.netloc:
        return None
    path = urllib.parse.unquote(parsed.path).replace("\\", "/")
    return path or None


def destination(source: Path, raw: str, root: Path = ROOT) -> Path | None:
    path = normalize(raw)
    if path is None:
        return None
    if path.startswith("/"):
        # Absolute links in the website are rooted at site/, just like preview.py.
        return root / "site" / path.lstrip("/")
    return source.parent / path


def anchor(raw: str) -> str:
    raw = raw.strip().removeprefix("<").split(">", 1)[0]
    raw = re.sub(r'''\s+["'][^"']*["']\s*$''', "", raw).strip()
    return urllib.parse.unquote(urllib.parse.urlsplit(raw).fragment)


def heading_anchors(path: Path) -> set[str]:
    """The anchors GitHub gives to the headings of a Markdown file."""
    found: set[str] = set()
    fenced = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        found.update(re.findall(r"""<a\s+(?:id|name)=["']([^"']+)""", line))
        heading = None if fenced else re.match(r"#{1,6}\s+(.+?)\s*#*$", line)
        if heading:
            text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading.group(1))
            slug = base = re.sub(r"[^\w\- ]", "", text.casefold()).replace(" ", "-")
            number = 0
            while slug in found:
                number += 1
                slug = f"{base}-{number}"
            found.add(slug)
    return found


def markdown_links(path: Path) -> list[tuple[int, str]]:
    values: list[tuple[int, str]] = []
    fenced = False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        values.extend((number, match.group(1)) for match in MARKDOWN_LINK.finditer(line))
        parser = Links()
        parser.feed(line)
        values.extend((number, value) for _, value in parser.values)
    return values


def html_links(path: Path) -> list[tuple[int, str]]:
    parser = Links()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser.values


def iter_source_files(root: Path) -> list[Path]:
    md_files: list[Path] = []
    html_files: list[Path] = []
    for current, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        base = Path(current)
        for name in sorted(filenames):
            lower = name.casefold()
            if lower.endswith(".md"):
                md_files.append(base / name)
            elif lower.endswith(".html"):
                html_files.append(base / name)
    return sorted(md_files) + sorted(html_files)


def check_links(root: Path = ROOT) -> tuple[list[str], int, int]:
    root = root.resolve()
    errors: list[str] = []
    checked = 0
    anchors: dict[Path, set[str]] = {}
    files = iter_source_files(root)
    for source in files:
        links = markdown_links(source) if source.suffix.casefold() == ".md" else html_links(source)
        for line, raw in links:
            target = destination(source, raw, root=root)
            own = source.suffix.casefold() == ".md" and raw.strip().startswith("#")
            section = source if own else target
            wanted = anchor(raw) if section and section.suffix.casefold() == ".md" and section.is_file() else ""
            if wanted:
                if section not in anchors:
                    anchors[section] = heading_anchors(section)
                if wanted not in anchors[section]:
                    errors.append(f"{source.relative_to(root).as_posix()}:{line}: {raw} -> no such heading")
            if target is None:
                checked += own
                continue
            checked += 1
            if not target.exists():
                rel_source = source.relative_to(root).as_posix()
                rel_target = target.relative_to(root).as_posix() if target.is_relative_to(root) else str(target)
                errors.append(f"{rel_source}:{line}: {raw} -> missing {rel_target}")
    return errors, checked, len(files)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root to scan")
    args = parser.parse_args(argv)
    errors, checked, file_count = check_links(args.root)
    if errors:
        print("BROKEN LOCAL LINKS")
        print("\n".join(errors))
        return 1
    print(f"OK: {checked} local links across {file_count} Markdown/HTML files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
