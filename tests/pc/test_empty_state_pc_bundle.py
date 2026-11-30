"""Verify empty-state UX, cardWithinDeadline ordering, and display.story=False in the real PC bundle."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PC_DIR = ROOT / "pc"
if str(PC_DIR) not in sys.path:
    sys.path.insert(0, str(PC_DIR))

import gamehub_bp  # noqa: E402
import public_preferences  # noqa: E402


import types


def _build_real_pc_bundle() -> str:
    cfg = types.SimpleNamespace(
        plugin=ROOT / "plugin",
        app=ROOT,
        media_url="http://127.0.0.1:8793/media/",
    )
    bundle, _version = gamehub_bp.build_bundle(cfg)
    return bundle


def test_real_pc_bundle_defines_card_within_deadline_before_use():
    bundle = _build_real_pc_bundle()
    decl_idx = bundle.find("async function cardWithinDeadline(")
    assert decl_idx >= 0, "async function cardWithinDeadline missing from built PC bundle"
    first_call_idx = bundle.find("cardWithinDeadline(", decl_idx + len("async function cardWithinDeadline("))
    assert first_call_idx > decl_idx, "cardWithinDeadline call site must appear after declaration"
    # Confirm no call site exists before the declaration.
    before_decl = bundle[:decl_idx]
    assert "cardWithinDeadline(" not in before_decl, "cardWithinDeadline called before its declaration"

    # Syntax-check the full built PC bundle with Node.
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tmp:
        tmp.write(bundle)
        tmp_path = Path(tmp.name)
    try:
        proc = subprocess.run(["node", "--check", str(tmp_path)], capture_output=True, text=True, encoding="utf-8")
        assert proc.returncode == 0, proc.stdout + proc.stderr
    finally:
        tmp_path.unlink(missing_ok=True)


def test_pc_hide_story_preference_suppresses_block_and_empty_state():
    bundle = _build_real_pc_bundle()
    # 1. Backend filter_card strips story block keys when story=False.
    raw_ready = {
        "appid": 2124490,
        "name": "SILENT HILL 2",
        "progress_state": "ready",
        "block": {
            "kicker": "WHERE YOU LEFT OFF",
            "title": "ROAD TO SILENT HILL",
            "sub": "Trail",
            "detail": "Saved on Nov 1",
        },
        "facts": [{"id": "played", "label": "In this save", "value": "12 min"}],
    }
    prefs_hide_story = public_preferences.effective_preferences({"story": False}, None)
    assert prefs_hide_story["story"] is False
    filtered = public_preferences.filter_card(raw_ready, prefs_hide_story)
    # Story fields removed; block must have no title/kicker/sub.
    blk = filtered.get("block") or {}
    assert not blk.get("title") and not blk.get("kicker") and not blk.get("sub")

    # 2. Execute the REAL empty-state & fallback-block logic from the built PC bundle in Node.
    node_script = r"""
const fs = require('fs');
const vm = require('vm');
const bundle = fs.readFileSync(process.argv[1], 'utf8');
const start = bundle.indexOf('// BEGIN EMPTY STATE UX');
const end = bundle.indexOf('// END EMPTY STATE UX');
if (start < 0 || end < 0) throw new Error('EMPTY STATE markers missing in PC bundle');
const ctx = {};
vm.runInNewContext(
  bundle.slice(start, end) + '\nthis.renderEmptyState = renderEmptyState; this.emptyMessage = emptyMessage; this.cardWithinDeadline = cardWithinDeadline;',
  ctx
);
const h = (tag, props, ...children) => ({ tag, props, children });

// With story=true, no_save and reader_error render localized empty state; unsupported stays clean (null).
const noSaveEl = ctx.renderEmptyState({ progress_state: 'no_save', display: { story: true } }, 'en', h);
if (!noSaveEl || noSaveEl.props['data-state'] !== 'no_save' || !noSaveEl.children[0].includes('Play once')) {
  throw new Error('no_save failed to render when story=true: ' + JSON.stringify(noSaveEl));
}
const errEl = ctx.renderEmptyState({ progress_state: 'reader_error', display: { story: true } }, 'en', h);
if (!errEl || errEl.props['data-state'] !== 'reader_error') {
  throw new Error('reader_error failed to render when story=true');
}
const unsupEl = ctx.renderEmptyState({ progress_state: 'unsupported', display: { story: true } }, 'en', h);
if (unsupEl !== null) throw new Error('unsupported should stay null');

// With story=false ("Hide story" on PC), ALL empty-state banners must return null AND block kicker stays empty.
for (const state of ['no_save', 'reader_error', 'unsupported', 'ready']) {
  const hidden = ctx.renderEmptyState({ progress_state: state, display: { story: false } }, 'en', h);
  if (hidden !== null) throw new Error('story=false leaked empty state for ' + state);
}
if (!bundle.includes('if (!block) block = { kicker: "", title: "", sub: "", detail: "" };')) {
  throw new Error('Expected empty fallback block kicker in PC bundle');
}
console.log('PC_EMPTY_STATE_AND_STORY_HIDE_OK');
"""
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tmp:
        tmp.write(bundle)
        tmp_path = Path(tmp.name)
    try:
        proc = subprocess.run(["node", "-e", node_script, str(tmp_path)], capture_output=True, text=True, encoding="utf-8")
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert "PC_EMPTY_STATE_AND_STORY_HIDE_OK" in proc.stdout
    finally:
        tmp_path.unlink(missing_ok=True)
