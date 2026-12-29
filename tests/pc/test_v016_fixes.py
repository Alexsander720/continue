"""Regression tests for v0.1.6 production bug fixes:
1. A reader that proves a chapter but no place (Uncharted) still gets a card title.
2. plugin/main.py Plugin._is_standalone() defaults to standalone for Git/Decky Store builds without RELEASE.json,
   while preserving owner PC-hub mode when explicit owner markers exist.
3. deck_saves._dd() preserves and logs diagnostic reason when source_path is missing (e.g. Undertale).
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugin"
MODULES = PLUGIN / "py_modules"
DECK_TESTS = ROOT / "tests" / "deck"
for path in (MODULES, DECK_TESTS):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


def test_uncharted_lot_chapter_produces_hubcard_title():
    import deck_saves
    import hubcard

    sample = {
        "place": None,
        "chapter": "Chapter 6: Once a Thief...",
        "objective": None,
        "progress": {"completion_percent": 25},
        "facts": [{"id": "completion_percent", "icon": "pie", "label": "Completion", "value": "25%"}],
        "proven": ["chapter", "completion_percent"],
        "unproven": ["place", "difficulty"],
        "observed_at": 1700000000.0,
        "source_path": "/tmp/save.bin",
    }
    with mock.patch("reader_sandbox.read_card", return_value=sample):
        card = deck_saves.uncharted_lot("/tmp/data")
    assert card is not None
    # The transport claims no location: the title comes from the proven chapter.
    assert card["save"]["place"] is None
    assert card["save"]["chapter"] == "Chapter 6: Once a Thief..."
    assert card["save"]["unproven"] == ["place", "difficulty"]

    block = hubcard.block_from_save(card["save"])
    assert block is not None
    assert block["title"] == "Chapter 6: Once a Thief..."


def test_uncharted_lot_without_chapter_keeps_place_unproven():
    import deck_saves
    import hubcard

    sample = {
        "place": None,
        "chapter": None,
        "objective": None,
        "progress": {},
        "facts": [],
        "unproven": ["place"],
        "observed_at": 1700000000.0,
        "source_path": "/tmp/save.bin",
    }
    with mock.patch("reader_sandbox.read_card", return_value=sample):
        card = deck_saves.uncharted_lot("/tmp/data")
    assert card is not None
    assert card["save"]["place"] is None
    assert "place" in card["save"]["unproven"]
    assert hubcard.block_from_save(card["save"]) is None


def test_is_standalone_defaults_true_for_git_and_preserves_owner_markers(tmp_path):
    from test_support import main_module

    # 1. Public Git / Decky Store build: no RELEASE.json, no owner markers -> standalone True
    mod_git = main_module(tmp_path / "case_git")
    git_dir = tmp_path / "git_plugin"
    git_dir.mkdir()
    mod_git.__file__ = str(git_dir / "main.py")
    assert mod_git.Plugin._is_standalone() is True

    # 2. Owner build with deck_saves_private.py -> standalone False
    mod_priv = main_module(tmp_path / "case_priv")
    priv_dir = tmp_path / "priv_plugin"
    (priv_dir / "py_modules").mkdir(parents=True)
    (priv_dir / "py_modules" / "deck_saves_private.py").write_text("READERS = {}\n", encoding="utf-8")
    mod_priv.__file__ = str(priv_dir / "main.py")
    assert mod_priv.Plugin._is_standalone() is False

    # 3. Owner build with hub_cards.json in DATA -> standalone False
    mod_hub = main_module(tmp_path / "case_hub")
    hub_dir = tmp_path / "hub_plugin"
    hub_dir.mkdir()
    mod_hub.__file__ = str(hub_dir / "main.py")
    Path(mod_hub.DATA).mkdir(parents=True, exist_ok=True)
    (Path(mod_hub.DATA) / "hub_cards.json").write_text("{}\n", encoding="utf-8")
    assert mod_hub.Plugin._is_standalone() is False

    # 4. Explicit RELEASE.json always forces standalone True even if hub_cards.json exists
    (hub_dir / "RELEASE.json").write_text('{"version":"0.1.6","channel":"public"}\n', encoding="utf-8")
    assert mod_hub.Plugin._is_standalone() is True


def test_dd_records_and_logs_empty_save_reason(caplog):
    import deck_saves

    empty_payload = {
        "place": None,
        "objective": None,
        "chapter": None,
        "progress": {},
        "facts": [],
        "unproven": [],
        "observed_at": None,
        "reason": "Undertale: file0 missing in save folder",
    }
    with caplog.at_level(logging.INFO, logger="continue.deck_saves"):
        with mock.patch("reader_sandbox.read_card", return_value=empty_payload):
            assert deck_saves._dd("undertale") is None
            assert deck_saves._dd("undertale") is None
    said = [r for r in caplog.records if "empty save: reader_empty" in r.message and r.name == "continue.deck_saves"]
    assert len(said) == 1, "the same reason is written to the log once"
    assert all("file0 missing" not in r.message for r in caplog.records), "raw reader reasons must stay scrubbed"

    # After a successful read the same reason is news again.
    valid_payload = {
        "place": "Ruins",
        "objective": None,
        "chapter": None,
        "progress": {},
        "facts": [{"id": "lv", "icon": "lv", "label": "LV", "value": "1"}],
        "unproven": [],
        "observed_at": 1700000000.0,
        "source_path": "/tmp/file0",
    }
    with mock.patch("reader_sandbox.read_card", return_value=valid_payload):
        out = deck_saves._dd("undertale")
    assert out is not None
    assert "undertale" not in deck_saves._LAST_REASONS
