"""PC playback gate: a replaced or autoplaying background video must stop at once while a game runs."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(not shutil.which('node'), reason='node is required')
def test_new_video_is_gated_without_waiting_for_the_timer(tmp_path):
    suffix = (ROOT / 'pc/bp_suffix.js').read_text(encoding='utf-8')
    start = suffix.index('usePlaybackGate = function')
    gate = suffix[start:suffix.index('\n};\n', start) + 4]
    script = tmp_path / 'gate.cjs'
    script.write_text("""
const assert = require('node:assert/strict');
let usePlaybackGate, busy = false, cleanup, deps, last;
const setInterval = () => 1, clearInterval = () => {};
const pcBusy = () => busy;
const useEffect = (fn, d) => { if (last && d && d.every((x, i) => Object.is(x, last[i]))) return; cleanup?.(); cleanup = fn(); last = d; };
const video = () => { const on = {}; return {paused: true, ownerDocument: {}, on, pause() { this.paused = true; },
  play() { this.paused = false; on.play?.(); return Promise.resolve(); },
  addEventListener(n, f) { on[n] = f; }, removeEventListener(n) { delete on[n]; }}; };
%s
const ref = {current: video()}, first = ref.current;
usePlaybackGate(ref, true); assert.equal(first.paused, false);
busy = true; ref.current = video(); usePlaybackGate(ref, true);
assert.deepEqual(Object.keys(first.on), []);
ref.current.play(); assert.equal(ref.current.paused, true);
""" % gate, encoding='utf-8')
    result = subprocess.run(['node', str(script)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
