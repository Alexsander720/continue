"""The music part of the shipped bundle, for the tests that run it alone."""
from pathlib import Path

BUNDLE = Path(__file__).resolve().parents[2] / "plugin/dist/index.js"


def music_js():
    text = BUNDLE.read_text(encoding="utf-8")
    start = text.index("// Music: setup of the downloader")
    return text[start:text.index("// Shared Deck / PC controls.", start)]
